"""Exact company identity and logo verification for PostgreSQL 020."""
from hashlib import sha256

from madar import branding, core, postgres_migration

TABLE = postgres_migration.Table(
    'company_branding', ('company','display_name','footer','accent','logo_type','logo','revision'),
    ('company',), integers=('revision',), nullable=('logo_type','logo'), binary_columns=('logo',),
)


def settings(db, company):
    row = db.execute(branding.SETTINGS_QUERY.replace('c.id=?','c.id=%s'), (company,)).fetchone()
    return branding.format_settings(row, company)


def asset(db, company):
    row = db.execute('SELECT logo,logo_type FROM company_branding WHERE company=%s', (company,)).fetchone()
    return (row['logo'],row['logo_type']) if row is not None else (None,None)


def metrics(db, company, *, postgres=False):
    if postgres:
        identity, (logo,mime) = settings(db,company), asset(db,company)
    else:
        identity = branding.settings(db,company)
        row = db.execute('SELECT logo,logo_type FROM company_branding WHERE company=?', (company,)).fetchone()
        logo,mime = tuple(row) if row is not None else (None,None)
    if (logo is None) != (mime is None):
        raise ValueError('Company logo metadata and bytes must be present together.')
    if logo is not None:
        try:
            actual_type = branding.logo_content_type(logo)
        except core.Problem as error:
            raise ValueError('Company logo is not supported by the application.') from error
        if actual_type != mime:
            raise ValueError('Company logo format differs from its stored type.')
    return {'company_branding':{'settings':identity,'logo_sha256':sha256(logo).hexdigest() if logo else None}}
