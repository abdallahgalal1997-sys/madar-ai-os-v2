from datetime import datetime, timezone
from html import escape

from madar import branding, reports, master_workspace


def money(value):
    whole, fraction = divmod(abs(value), 100)
    prefix = '−' if value < 0 else ''
    return f'{prefix}{whole:,}.{fraction:02d} ج.م.'


def dated(value):
    if not value:
        return '—'
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(reports.CAIRO).strftime('%Y-%m-%d %H:%M')


def balance(value):
    if value == 0:
        return money(value)
    return money(abs(value)) + (' على العميل' if value > 0 else ' لصالح العميل')


def facts(pairs):
    return '<dl class="quote-facts">' + ''.join(
        f'<dt>{escape(label)}</dt><dd>{escape(str(value))}</dd>' for label, value in pairs) + '</dl>'


def table(headers, lines):
    headings = ''.join(f'<th scope="col">{escape(header)}</th>' for header in headers)
    rows = ''.join('<tr>' + ''.join(f'<td>{escape(str(value))}</td>' for value in line) + '</tr>' for line in lines)
    return f'<div class="print-table"><table><thead><tr>{headings}</tr></thead><tbody>{rows}</tbody></table></div>'


def document(db, company, title, details, body, summary=(), *, check_branding=None):
    title = master_workspace.document_title(db,company,title)
    identity = branding.settings(db, company)
    if check_branding is not None:
        identity = check_branding(identity)
    return branded_document(identity, title, details, body, summary)


def branded_document(identity, title, details, body, summary=()):
    organization = identity['public_name']
    logo_url = identity['logo_url']
    logo = f'<img class="print-logo" src="{escape(logo_url)}" alt="">' if logo_url else ''
    footer = f'<p class="document-footer">{escape(identity["footer"])}</p>' if identity['footer'] else ''
    summary_html = '<div class="print-summary">' + facts(summary) + '</div>' if summary else ''
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><link rel="stylesheet" href="/style.css">
</head>
<body class="quote-print" data-accent="{escape(identity['accent'])}">
<main>
<div class="print-brand">{logo}<p class="quote-company">{escape(organization)}</p></div>
<h1>{escape(title)}</h1>
{facts(details)}
{body}
{summary_html}
{footer}
<p class="quote-print-hint">يمكن طباعة المستند أو حفظه PDF من قائمة طباعة المتصفح.</p>
</main>
</body>
</html>"""
