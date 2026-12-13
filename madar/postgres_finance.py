"""Company-scoped staff finance routing for the isolated schema-035 runtime."""
import re
from contextlib import closing
from madar import core, master_access, financial_wallets as wallets, cash_counts, posting_periods, expenses, treasury, chart_accounts, account_ledger, trial_balance, reconciliation, finance_workspace, receivables, opening_balances
from madar import postgres_storage as pg, postgres_transactions as tx, postgres_write as writer

WALLET_READ=re.compile(r'/financial-wallets/(main|[a-f0-9-]+)/movements')
WALLET_WRITES={
    '/financial-wallets':wallets.create,
    '/financial-wallets/transfers':wallets.transfer,
    '/financial-wallets/receipts':wallets.receive,
    '/financial-wallets/refunds':wallets.refund,
    '/financial-wallets/handovers':wallets.approve_handover,
}
HANDOVER=re.compile(r'/handovers/([a-f0-9-]+)/(approve|reject)')
EXPENSE=re.compile(r'/expenses/([a-f0-9-]+)/(approve|reject)')
COUNT=re.compile(r'/cash-counts/([a-f0-9-]+)/(adjust|close)')
PERIOD=re.compile(r'/posting-period/(close|reopen)')
OPENING=re.compile(r'/customers/([a-f0-9-]+)/opening-balance')
CHART=re.compile(r'/chart-of-accounts/([A-Z_]{1,40})')
READS=('/financial-wallets','/cash-counts','/posting-period','/chart-of-accounts','/account-ledger','/trial-balance','/reconciliation','/finance-receivables','/receivables')


def read_route(route):
    return route in READS or WALLET_READ.fullmatch(route or '') is not None or OPENING.fullmatch(route or '') is not None


def read(db,company,role,route,query,user):
    if OPENING.fullmatch(route): return opening_balances.read(db,company,role,OPENING.fullmatch(route)[1])
    if route=='/chart-of-accounts': return chart_accounts.report(db,company,role,postgres=True)
    if route=='/account-ledger': return account_ledger.report(db,company,role,query,postgres=True)
    if route=='/trial-balance': return trial_balance.report(db,company,role,query,postgres=True)
    if route=='/reconciliation': return reconciliation.report(db,company,role,query,postgres=True)
    if route=='/finance-receivables': return finance_workspace.workspace(db,company,user,role,postgres=True)
    if route=='/receivables': return receivables.workspace(db,company,user,role,query,postgres=True)
    if route=='/financial-wallets': return wallets.workspace(db,company,role,postgres=True)
    if route=='/cash-counts': return cash_counts.workspace(db,company,role,query,postgres=True)
    if route=='/posting-period': return posting_periods.state(db,company,role,postgres=True)
    return wallets.movements(db,company,role,WALLET_READ.fullmatch(route)[1],query,postgres=True)


def write_route(route):
    return route in WALLET_WRITES or route in ('/handovers','/expenses','/expense-categories','/cash-counts','/opening-balances/preview','/opening-balances/batch') or any(
        p.fullmatch(route or '') for p in (HANDOVER,EXPENSE,COUNT,PERIOD,CHART,OPENING))


def command(db,company,actor,key,route,data,*,scoped):
    role=writer._require_member(db,company,actor,'owner','accountant','rep')
    if not isinstance(data,dict): raise core.Problem(400,'invalid_finance_fields')
    master_access.require_command(tx.effective_access(db,company,actor,role),route,data)
    user={'id':actor}
    flags=dict(postgres=True,scoped=scoped)
    if route=='/opening-balances/preview': return opening_balances.batch_preview(db,company,role,data)
    def execute():
        if route=='/opening-balances/batch': return opening_balances.batch_post(db,company,user,role,data,scoped=scoped)
        if OPENING.fullmatch(route):
            return opening_balances.post(db,company,user,role,OPENING.fullmatch(route)[1],data,scoped=scoped)
        if CHART.fullmatch(route):
            return chart_accounts.rename(db,company,user,role,CHART.fullmatch(route)[1],data,postgres=True)
        if route in WALLET_WRITES:
            return WALLET_WRITES[route](db,company,user,role,data,**flags)
        if route=='/cash-counts':
            return cash_counts.record(db,company,user,role,data,**flags)
        if route=='/expense-categories':
            core.require_role(role,'owner')
            return expenses.add_category(db,company,user,data,postgres=True)
        if route=='/expenses':
            category=expenses.expense_category(data)
            if not pg.one(db,'SELECT id FROM expense_categories WHERE company=%s AND id=%s',company,category):
                raise core.Problem(404,'expense_category_not_found')
            amount,note=expenses.expense_details(data)
            return writer._create_expense(db,company,actor,role,category,amount,note,staging=True,scoped=scoped)
        if route=='/handovers':
            core.require_role(role,'rep')
            return writer._request_handover(db,company,actor,treasury.handover_amount(data),staging=True,scoped=scoped)
        match=HANDOVER.fullmatch(route) or EXPENSE.fullmatch(route)
        if match:
            core.require_role(role,'owner','accountant')
            if data: raise core.Problem(400,'invalid_handover_fields' if route.startswith('/handovers') else 'invalid_expense_fields')
            handler=writer._review_handover if route.startswith('/handovers') else writer._review_expense
            return handler(db,company,actor,match[1],'approved' if match[2]=='approve' else 'rejected',staging=True,scoped=scoped)
        match=COUNT.fullmatch(route)
        if match:
            core.require_role(role,'owner')
            return cash_counts.review(db,company,user,match[1],match[2],data,**flags)
        match=PERIOD.fullmatch(route)
        return posting_periods.change(db,company,user,role,match[1],data,**flags)
    # Verify role before replay as well as before mutation.
    if route in ('/financial-wallets','/expense-categories','/opening-balances/batch') or COUNT.fullmatch(route) or PERIOD.fullmatch(route) or CHART.fullmatch(route) or OPENING.fullmatch(route):
        core.require_role(role,'owner')
    elif route=='/handovers':
        core.require_role(role,'rep')
    elif route!='/expenses':
        core.require_role(role,'owner','accountant')
    return core.command(db,company,user,key,route,data,execute,backend=pg)


def write_staged(dsn,schema,company,actor,key,route,data):
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        return command(db,company,actor,key,route,data,scoped=False)
