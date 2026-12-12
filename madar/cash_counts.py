from madar import core, reports, treasury, financial_wallets, procurement_storage as st


def workspace(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    position = treasury.cash_position(db, company,postgres=postgres)
    statement = """SELECT c.id,c.expected,c.counted,c.counted-c.expected AS difference,
                                   c.note,c.created,u.email,c.journal_revision,
                                   c.rowid=(SELECT MAX(rowid) FROM cash_counts WHERE company=c.company) AS latest,
                                   r.decision,r.reason AS review_reason,reviewer.email AS reviewer,r.created AS reviewed_at
                              FROM cash_counts c JOIN users u ON u.id=c.actor
                              LEFT JOIN cash_count_reviews r ON r.company=c.company AND r.count_id=c.id
                              LEFT JOIN users reviewer ON reviewer.id=r.reviewer
                             WHERE c.company=? ORDER BY c.rowid DESC LIMIT ? OFFSET ?"""
    if postgres: statement=statement.replace("MAX(rowid)","MAX(source_sequence)")
    items=st.rows(db,statement,(company,reports.PAGE_SIZE,(page-1)*reports.PAGE_SIZE),postgres=postgres)
    count = st.scalar(db,'SELECT COUNT(*) FROM cash_counts WHERE company=?',(company,),postgres=postgres)
    for item in items:
        latest = item.pop('latest')
        revision = item.pop('journal_revision')
        item['can_adjust'] = bool(role == 'owner' and latest and item['difference']
                                  and item['decision'] is None and item['expected'] == position['expected']
                                  and revision == position['journal_revision'])
    return {'position': position, 'items': items, 'count': count,
            'page': page, 'page_size': reports.PAGE_SIZE}


def record(db, company, user, role, data, *, postgres=False, scoped=False):
    core.require_role(role, 'owner', 'accountant')
    if any(w['balance'] for w in financial_wallets.balances(db,company,postgres=postgres)[1:]):
        raise core.Problem(409, 'wallet_count_unsupported')
    if set(data) != {'counted', 'journal_revision', 'note'}:
        raise core.Problem(400, 'invalid_cash_count')
    counted, revision, note = data['counted'], data['journal_revision'], data['note']
    if (type(counted) is not int or not 0 <= counted <= 9_999_999_999
            or type(revision) is not int or revision < 0
            or not isinstance(note, str) or len(note.strip()) > 250):
        raise core.Problem(400, 'invalid_cash_count')
    position = treasury.cash_position(db, company,postgres=postgres)
    if position['journal_revision'] != revision:
        raise core.Problem(409, 'cash_count_changed')
    count_id = core.identifier()
    expected = position['expected']
    st.insert(db,'cash_counts',('company','id','actor','expected','counted','journal_revision','note'),
              (company,count_id,user['id'],expected,counted,revision,note.strip()),postgres=postgres,scoped=scoped)
    result = {'id': count_id, 'expected': expected, 'counted': counted, 'difference': counted-expected}
    st.audit(db,company,user,'cash_count.recorded',count_id,postgres=postgres)
    return result


def review(db, company, user, count_id, decision, data, *, postgres=False, scoped=False):
    if set(data) != {'reason'}:
        raise core.Problem(400, 'invalid_cash_count_review')
    reason = core.field(data, 'reason', 250)
    statement = """SELECT c.counted-c.expected AS difference,c.expected,c.journal_revision,r.decision,
                                   c.rowid=(SELECT MAX(rowid) FROM cash_counts WHERE company=c.company) AS latest
                              FROM cash_counts c LEFT JOIN cash_count_reviews r
                                ON r.company=c.company AND r.count_id=c.id
                             WHERE c.company=? AND c.id=?"""
    if postgres: statement=statement.replace("MAX(rowid)","MAX(source_sequence)")
    count=st.one(db,statement,(company,count_id),postgres=postgres)
    if count is None:
        raise core.Problem(404, 'cash_count_not_found')
    difference = count['difference']
    if not difference or count['decision'] is not None:
        raise core.Problem(409, 'cash_count_reviewed')
    if decision == 'adjust':
        if any(w['balance'] for w in financial_wallets.balances(db,company,postgres=postgres)[1:]):
            raise core.Problem(409, 'wallet_count_unsupported')
        position = treasury.cash_position(db, company,postgres=postgres)
        if (not count['latest'] or position['expected'] != count['expected']
                or position['journal_revision'] != count['journal_revision']):
            raise core.Problem(409, 'cash_count_stale')
    # Record the owner's decision in the same transaction before the journal
    # so the PostgreSQL INSERT policy can require the explicit approval.
    st.insert(db,'cash_count_reviews',('company','count_id','reviewer','decision','reason'),
              (company,count_id,user['id'],decision,reason),postgres=postgres,scoped=scoped)
    if decision == 'adjust':
        if difference < 0:
            st.post_journal(db,company,'cash_shortage',count_id,'CASH_SHORTAGE','CASH',-difference,postgres=postgres,scoped=scoped)
        else:
            st.post_journal(db,company,'cash_surplus',count_id,'CASH','CASH_SURPLUS',difference,postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'cash_count.reviewed',count_id,
             {'decision':decision,'reason':reason,'difference':difference},postgres=postgres)
    return {'id': count_id, 'decision': decision, 'difference': difference}
