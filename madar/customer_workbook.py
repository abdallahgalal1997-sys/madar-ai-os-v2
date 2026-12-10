"""Bounded, read-only XLSX input for the existing customer import engine."""
import base64
import binascii
from io import BytesIO
from zipfile import ZipFile, BadZipFile

from madar import core

MAX_FILE_BYTES = 512 * 1024
MAX_REQUEST_BYTES = 730 * 1024
MAX_EXPANDED_BYTES = 8 * 1024 * 1024
MAX_ROWS = 100
MAX_COLUMNS = 30


def inspect(data):
    if set(data) != {'file', 'sheet'} or not isinstance(data['file'], str) or type(data['sheet']) is not int:
        raise core.Problem(400, 'invalid_customer_workbook')
    try:
        raw = base64.b64decode(data['file'], validate=True)
        if not 0 < len(raw) <= MAX_FILE_BYTES:
            raise ValueError()
        with ZipFile(BytesIO(raw)) as archive:
            files = archive.infolist()
            if (len(files) > 256 or sum(f.file_size for f in files) > MAX_EXPANDED_BYTES
                    or len({f.filename for f in files}) != len(files)
                    or any(f.flag_bits & 1 or f.filename.lower().endswith('vbaproject.bin') for f in files)):
                raise ValueError()
            if '[Content_Types].xml' not in archive.namelist() or 'xl/workbook.xml' not in archive.namelist():
                raise ValueError()
    except (ValueError, BadZipFile, binascii.Error):
        raise core.Problem(400, 'invalid_customer_workbook') from None
    try:
        import openpyxl
        import defusedxml  # require the hardened XML parser
        from openpyxl.xml import DEFUSEDXML
        if not DEFUSEDXML:
            raise ImportError('defusedxml disabled')
    except ImportError:
        raise core.Problem(503, 'customer_workbook_unavailable') from None
    book = None
    try:
        book = openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        sheets = [sheet.title for sheet in book.worksheets]
        if not 0 <= data['sheet'] < len(sheets):
            raise ValueError()
        sheet = book.worksheets[data['sheet']]
        if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > MAX_COLUMNS:
            raise core.Problem(400, 'customer_workbook_limits')
        sheet.reset_dimensions()
        # A fixed bound also prevents oversized sparse coordinates from allocating large rows.
        rows = []
        for row_number, row in enumerate(sheet.iter_rows(max_col=MAX_COLUMNS + 1), 1):
            if row_number > MAX_ROWS + 1 or row[-1].value is not None:
                raise core.Problem(400, 'customer_workbook_limits')
            cells = []
            for cell in row[:-1]:
                val = cell.value
                if val is None:
                    cells.append('')
                elif cell.data_type == 's' and isinstance(val, str) and len(val) <= 500:
                    cells.append(val)
                else:
                    # Never guess the leading zeros of numeric telephone cells, or evaluate formulas.
                    cells.append(None)
            rows.append(cells)
        if not rows or not any(isinstance(x, str) and x.strip() for x in rows[0]):
            raise core.Problem(400, 'customer_workbook_header')
        width = max((i + 1 for row in rows for i, val in enumerate(row) if val != ''), default=0)
        result = [{'row': i, 'cells': row[:width]} for i, row in enumerate(rows[1:], 2) if any(val != '' for val in row)]
        if not result:
            raise core.Problem(400, 'customer_workbook_header')
        return {'sheets': sheets, 'headers': rows[0][:width], 'rows': result}
    except core.Problem:
        raise
    except Exception:
        # Malformed untrusted workbook: do not leak parser internals or cell data.
        raise core.Problem(400, 'invalid_customer_workbook') from None
    finally:
        if book is not None:
            book.close()
