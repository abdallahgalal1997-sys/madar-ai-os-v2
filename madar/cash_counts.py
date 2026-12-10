from madar import core, reports, treasury, financial_wallets


def workspace(db, company, role, query):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    position = treasury.cash_position(db, company)
    items = core.rows(db, """SELECT c.id,c.expected,c.counted,c.counted-c.expected AS difference,
                                   c.note,c.created,u.email,c.journal_revision,
                                   c.rowid=(SELECT MAX(rowid) FROM cash_counts WHERE company=c.company) AS latest,
                                   r.decision,r.reason AS review_reason,reviewer.email AS reviewer,r.created AS reviewed_at
                              FROM cash_counts c JOIN users u ON u.id=c.actor
                              LEFT JOIN cash_count_reviews r ON r.company=c.company AND r.count_id=c.id
                              LEFT JOIN users reviewer ON reviewer.id=r.reviewer
                             WHERE c.company=? ORDER BY c.rowid DESC LIMIT ? OFFSET ?""",
                      company, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE)
    count = db.execute('SELECT COUNT(*) FROM cash_counts WHERE company=?', (company,)).fetchone()[0]
    for item in items:
        latest = item.pop('latest')
        revision = item.pop('journal_revision')
        item['can_adjust'] = bool(role == 'owner' and latest and item['difference']
                                  and item['decision'] is None and item['expected'] == position['expected']
                                  and revision == position['journal_revision'])
    return {'position': position, 'items': items, 'count': count,
            'page': page, 'page_size': reports.PAGE_SIZE}


def record(db, company, user, role, data):
    core.require_role(role, 'owner', 'accountant')
    if any(w['balance'] for w in financial_wallets.balances(db,company)[1:]):
        raise core.Problem(409, 'wallet_count_unsupported')
    if set(data) != {'counted', 'journal_revision', 'note'}:
        raise core.Problem(400, 'invalid_cash_count')
    counted, revision, note = data['counted'], data['journal_revision'], data['note']
    if (type(counted) is not int or not 0 <= counted <= 9_999_999_999
            or type(revision) is not int or revision < 0
            or not isinstance(note, str) or len(note.strip()) > 250):
        raise core.Problem(400, 'invalid_cash_count')
    position = treasury.cash_position(db, company)
    if position['journal_revision'] != revision:
        raise core.Problem(409, 'cash_count_changed')
    count_id = core.identifier()
    expected = position['expected']
    db.execute("""INSERT INTO cash_counts (company,id,actor,expected,counted,journal_revision,note)
                  VALUES (?,?,?,?,?,?,?)""",
               (company, count_id, user['id'], expected, counted, revision, note.strip()))
    result = {'id': count_id, 'expected': expected, 'counted': counted, 'difference': counted-expected}
    core.audit(db, company, user['id'], 'cash_count.recorded', count_id)
    return result


def review(db, company, user, count_id, decision, data):
    if set(data) != {'reason'}:
        raise core.Problem(400, 'invalid_cash_count_review')
    reason = core.field(data, 'reason', 250)
    count = core.one(db, """SELECT c.counted-c.expected AS difference,c.expected,c.journal_revision,r.decision,
                                   c.rowid=(SELECT MAX(rowid) FROM cash_counts WHERE company=c.company) AS latest
                              FROM cash_counts c LEFT JOIN cash_count_reviews r
                                ON r.company=c.company AND r.count_id=c.id
                             WHERE c.company=? AND c.id=?""", company, count_id)
    if count is None:
        raise core.Problem(404, 'cash_count_not_found')
    difference = count['difference']
    if not difference or count['decision'] is not None:
        raise core.Problem(409, 'cash_count_reviewed')
    if decision == 'adjust':
        if any(w['balance'] for w in financial_wallets.balances(db,company)[1:]):
            raise core.Problem(409, 'wallet_count_unsupported')
        position = treasury.cash_position(db, company)
        if (not count['latest'] or position['expected'] != count['expected']
                or position['journal_revision'] != count['journal_revision']):
            raise core.Problem(409, 'cash_count_stale')
        if difference < 0:
            core.post_journal(db, company, 'cash_shortage', count_id, 'CASH_SHORTAGE', 'CASH', -difference)
        else:
            core.post_journal(db, company, 'cash_surplus', count_id, 'CASH', 'CASH_SURPLUS', difference)
    db.execute('INSERT INTO cash_count_reviews (company,count_id,reviewer,decision,reason) VALUES (?,?,?,?,?)',
               (company, count_id, user['id'], decision, reason))
    core.audit(db, company, user['id'], 'cash_count.reviewed', count_id,
               {'decision': decision, 'reason': reason, 'difference': difference})
    return {'id': count_id, 'decision': decision, 'difference': difference}
