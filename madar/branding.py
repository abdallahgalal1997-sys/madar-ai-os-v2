import base64
import binascii
import struct

from madar import core

ACCENTS = ('teal','blue','slate')
MAX_LOGO_BYTES = 512 * 1024
MAX_BODY_BYTES = 4 * ((MAX_LOGO_BYTES + 2) // 3) + 8192
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
PNG_END = b'\x00\x00\x00\x00IEND\xaeB\x60\x82'
JPEG_FRAMES = (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF)


SETTINGS_QUERY = """SELECT c.name,COALESCE(b.display_name,'') AS display_name,
                                  COALESCE(b.footer,'') AS footer,COALESCE(b.accent,'teal') AS accent,
                                  b.logo_type,COALESCE(b.revision,0) AS revision
                             FROM companies c LEFT JOIN company_branding b ON b.company=c.id WHERE c.id=?"""


def settings(db, company):
    return format_settings(core.one(db,SETTINGS_QUERY,company),company)


def format_settings(row, company):
    if row is None:
        raise core.Problem(404, 'company_not_found')
    branding = dict(row)
    branding['public_name'] = branding['display_name'] or branding['name']
    branding['logo_url'] = f"/companies/{company}/logo?v={branding['revision']}" if row['logo_type'] else None
    return branding


def logo(db, company, user, *, check_branding=None):
    role = None if user['master'] else core.role_for(db,company,user)
    row = core.one(db, 'SELECT logo,logo_type FROM company_branding WHERE company=?', company)
    if row is None or row['logo'] is None:
        raise core.Problem(404, 'logo_not_found')
    reference = (row['logo'],row['logo_type'])
    return check_branding(role,reference) if check_branding is not None else reference


def jpeg_dimensions(content):
    if not content.startswith(b'\xff\xd8') or not content.endswith(b'\xff\xd9'):
        return None
    index = 2
    while index < len(content) - 4 and content[index] == 0xff:
        while index < len(content) and content[index] == 0xff:
            index += 1
        if index + 3 >= len(content):
            return None
        marker = content[index]
        length = int.from_bytes(content[index+1:index+3], 'big')
        if length < 2 or index + 1 + length > len(content):
            return None
        if marker in JPEG_FRAMES and length >= 7:
            height, width = struct.unpack_from('>HH', content, index + 4)
            return width, height
        if marker in (0xda, 0xd9):
            return None
        index += 1 + length
    return None


def decode_logo(value):
    if not isinstance(value, str) or len(value) > 4 * ((MAX_LOGO_BYTES + 2) // 3):
        raise core.Problem(400, 'invalid_company_logo')
    try:
        content = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise core.Problem(400, 'invalid_company_logo') from None
    return logo_content_type(content), content


def logo_content_type(content):
    if not isinstance(content,bytes) or len(content) > MAX_LOGO_BYTES:
        raise core.Problem(400, 'invalid_company_logo')
    if content.startswith(PNG_SIGNATURE + b'\x00\x00\x00\x0dIHDR') and content.endswith(PNG_END) and len(content) >= 45:
        size = struct.unpack_from('>II', content, 16)
        content_type = 'image/png'
    else:
        size = jpeg_dimensions(content)
        content_type = 'image/jpeg'
    if size is None or not all(1 <= dimension <= 2048 for dimension in size):
        raise core.Problem(400, 'invalid_company_logo')
    return content_type


def optional_text(data, key, length):
    value = data[key]
    if not isinstance(value,str) or len(value.strip()) > length:
        raise core.Problem(400, 'invalid_branding_fields')
    return value.strip()


def update(db, company, user, data, *, postgres=False):
    from madar import procurement_storage as st, postgres_branding
    get_settings=postgres_branding.settings if postgres else settings
    current = get_settings(db, company)
    fields = {'display_name','footer','accent','revision'}
    if not fields <= set(data) <= fields | {'logo'}:
        raise core.Problem(400, 'invalid_branding_fields')
    if type(data['revision']) is not int:
        raise core.Problem(400, 'invalid_branding_fields')
    if data['revision'] != current['revision']:
        raise core.Problem(409, 'branding_changed')
    name = optional_text(data, 'display_name', 120)
    footer = optional_text(data, 'footer', 200)
    accent = data['accent']
    if accent not in ACCENTS:
        raise core.Problem(400, 'invalid_branding_fields')
    if 'logo' not in data:
        old = st.one(db, 'SELECT logo_type,logo FROM company_branding WHERE company=?', (company,),postgres=postgres)
        logo_type, content = (old['logo_type'],old['logo']) if old else (None,None)
    elif data['logo'] is None:
        logo_type, content = None, None
    else:
        logo_type, content = decode_logo(data['logo'])
    st.execute(db,"""INSERT INTO company_branding VALUES (?,?,?,?,?,?,?) ON CONFLICT(company) DO UPDATE SET
                  display_name=excluded.display_name,footer=excluded.footer,accent=excluded.accent,
                  logo_type=excluded.logo_type,logo=excluded.logo,revision=excluded.revision""",
               (company,name,footer,accent,logo_type,content,current['revision']+1),postgres=postgres)
    st.audit(db, company, user, 'company.branding_changed', company,postgres=postgres)
    return get_settings(db, company)
