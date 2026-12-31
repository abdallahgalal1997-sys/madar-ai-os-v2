"""Loopback PostgreSQL-only rehearsal for migrated MADAR API routes."""
import json
import os
import re
from contextlib import closing, contextmanager

from madar import appearance, branding, core, customer_profiles, customer_statements, master_workspace, paper, postgres_branding, postgres_contacts, postgres_quotations, postgres_statements, postgres_storage as pg
from madar import postgres_transactions as transactions, postgres_write, print_documents, sales_documents
from madar import postgres_activation, postgres_tenant, postgres_sales_documents, postgres_live_http, master_access, restricted_views, automation, followups, visit_location, location, postgres_tracking, postgres_field, postgres_catalog, postgres_finance, treasury, expenses, postgres_procurement, postgres_stock_custody, postgres_dispatch_incidents, postgres_inventory_counts, inventory_valuation, stock_reconciliation, inventory_ledger, stock_custody
from madar.postgres_account_reader import AccountReader, WorkspaceReader
from madar.postgres_platform_reader import PlatformReader
from madar.postgres_auth import Authentication, revoke_company_sessions
from madar.postgres_receipt_writer import ReceiptWriter
from madar.postgres_sales_writer import SalesWriter

PLATFORM_DIRECTORY = ('/api/v1/master/automation-companies','/api/v1/master/companies')
PLATFORM_CONFIG = re.compile(r'/api/v1/master/companies/([a-f0-9-]+)/(workflow|workspace|branding|access|location-policy|event-automation)')
COMPANY_ROUTE = re.compile(r'/api/v1/companies/([a-f0-9-]+)(/.*)?')
CUSTOMER_ROUTE = re.compile(r'/customers/([a-f0-9-]+)(?:/(account|statement|receipts))?')
ORDER_ACTION = re.compile(r'/orders/([a-f0-9-]+)/(approve|ready|ship|deliver|cancel)')
RETURN_REQUEST = re.compile(r'/orders/([a-f0-9-]+)/returns')
RETURN_ACTION = re.compile(r'/returns/([a-f0-9-]+)/(approve|reject|receive)')
CUSTOMER_REFUND = re.compile(r'/customers/([a-f0-9-]+)/refunds')
QUOTE_ROUTE = re.compile(r'/quotations(?:/([a-f0-9-]+))?')
QUOTE_ACTION = re.compile(r'/quotations/([a-f0-9-]+)/(convert|void)')
STOCK_ACTION = re.compile(r'/stock-transfers/([a-f0-9-]+)/(approve|reject|receive|recover|schedule)')


INCIDENT_READ = re.compile(r'/stock-transfers/([a-f0-9-]+)/incidents(?:/([a-f0-9-]+))?')
INCIDENT_WRITE = re.compile(r'/stock-transfers/([a-f0-9-]+)/incidents(?:/([a-f0-9-]+)/(approve|dismiss))?')


MAIN_COUNT = re.compile(r'/products/([a-f0-9-]+)/inventory-counts(?:/([a-f0-9-]+)/(adjust|close))?')
CUSTODY_COUNT = re.compile(r'/stock-custody/([a-f0-9-]+)/products/([a-f0-9-]+)/counts(?:/([a-f0-9-]+)/(adjust|close))?')


class StagingRuntime:
    database_error = pg.DatabaseError

    def __init__(self, schema, account_read_config=None, auth_config=None, receipt_write_config=None,
                 sales_write_config=None, *, workspace_read_config=None, platform_read_config=None, overdue_worker_config=None):
        if not isinstance(schema, str) or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}', schema):
            raise ValueError('Use a dedicated C14 PostgreSQL staging schema.')
        from tools.run_staging_acceptance import preflight
        try:
            preflight()
            self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
            self.schema = schema
            self.auth = Authentication(self.dsn, schema, auth_config)
            ready = self.ready()
        except pg.DatabaseError:
            raise ValueError('PostgreSQL staging database is unavailable.') from None
        if not ready:
            raise ValueError('PostgreSQL staging schema 035–041 is unavailable.')
        self.blanca_company=None
        self.account_reader = AccountReader(self.dsn, schema, account_read_config) if account_read_config is not None else None
        self.workspace_reader = (WorkspaceReader(self.dsn, schema, workspace_read_config)
                                 if workspace_read_config is not None else None)

        self.platform_reader = (PlatformReader(self.dsn, schema, platform_read_config)
                                if platform_read_config is not None else None)

        self.receipt_writer = (ReceiptWriter(self.dsn, schema, receipt_write_config)
                               if receipt_write_config is not None else None)

        self.sales_writer = (SalesWriter(self.dsn, schema, sales_write_config)
                             if sales_write_config is not None else None)
        self.dispatch_overdue_worker = None
        if overdue_worker_config is not None:
            from madar.postgres_dispatch_overdue import ScopedOverdueWorker
            self.dispatch_overdue_worker = ScopedOverdueWorker(self.dsn,schema,overdue_worker_config)

    def connect(self):
        return pg.connect(self.dsn, self.schema)

    def ready(self):
        with closing(self.connect()) as db, pg.read(db):
            versions = pg.rows(db, 'SELECT version FROM storage_migrations ORDER BY version')
            if [row['version'] for row in versions] not in (list(range(1,36)),list(range(1,37)),list(range(1,38)),list(range(1,39)),list(range(1,40)),list(range(1,41)),list(range(1,42))):
                return False
        if self.auth.restricted:
            with self.auth.connection():
                pass
        return True

    def login(self, data):
        return self.auth.login(data)

    def logout(self, token):
        self.auth.logout(token)

    def read(self, token, path, query):
        if query and not (re.fullmatch(r'/api/v1/companies/[a-f0-9-]+/restricted-view/[a-z]+',path) or path.endswith('/statement') or path.endswith('/incidents') or path.endswith('/stock-dispatch-incident-report') or path.endswith('/stock-transfers/history') or path.endswith(('/inventory-counts','/counts','/stock-custody-counts','/inventory-valuation','/stock-reconciliation','/inventory-ledger','/procurement','/purchase-orders','/purchase-documents','/supplier-balances','/uninvoiced-receipts','/cash-counts','/movements','/account-ledger','/trial-balance','/reconciliation','/receivables','/fieldwork','/followups','/notifications','/field-performance','/delivery-performance','/delivery-performance/orders','/reports','/business-intelligence','/location/sessions'))):
            raise core.Problem(400, 'unexpected_query')
        user = self.auth.identity(token)
        platform = PLATFORM_CONFIG.fullmatch(path)
        if path in PLATFORM_DIRECTORY or platform:
            core.require_master(user)
            company, kind = platform.groups() if platform else (None,None)
            with self.platform_connection(token,company) as db:
                return self.platform_projection(db,user,company,kind)
        with closing(self.connect()) as db, pg.read(db):
            if path=='/api/v1/connectivity':return postgres_live_http.connection()
            if path=='/api/v1/mobile/status':
                result=postgres_live_http.mobile_status(db,user)
                for company in result['companies']:
                    if postgres_activation.requested(db,company['id']):
                        company['activation_state']=postgres_activation.state(db,company['id'],self.sales_writer)
                        if company['activation_state']=='PENDING_WRITER':
                            company['field_allowed']=False
                            company['notifications_unread']=None
                return result
            if path == '/api/v1/me':
                return self.me(db, user)
            route = COMPANY_ROUTE.fullmatch(path)
            if route is None:
                raise core.Problem(404, 'not_found')
            company, action = route.groups()
            actor = user['id']
            role, access = postgres_live_http.access(db, company, user)
            postgres_activation.require_ready(db,company,self.sales_writer)
            if action=='/live-state': return postgres_live_http.live_state(db,company,user,token)
            if action=='/mobile/field-access':return postgres_live_http.mobile_field_access(db,company,user)
            if action=='/mobile/native-push':
                from madar import postgres_native_push
                return postgres_native_push.status(db,company,actor,core.digest(token))
            if action=='/mobile/business-context':
                from madar import postgres_mobile_business
                if self.sales_writer is None or company not in self.sales_writer.dsns:
                    raise core.Problem(503,'postgres_staging_unavailable')
                return postgres_mobile_business.context(db,company,user,role,access)
            if action=='/outbox-revisions':
                if role!='owner' or access['read'] is not None or not all(access['modules'].values()):
                    raise core.Problem(403,'event_scope_unavailable')
                return postgres_live_http.outbox_revisions(db,company,token)
            if access['read'] is not None:
                if action is None:return restricted_views.workspace(db,company,role,access,postgres=True)
                match=re.fullmatch(r'/restricted-view/([a-z]+)',action)
                if match:return restricted_views.read(db,company,user,role,match[1],query,access,postgres=True)
                raise core.Problem(403,'profile_read_denied')
            rep = actor if role == 'rep' else None
            if action=='/mobile/returns-context':
                core.require_role(role,'owner','accountant','rep')
                # Same bounded invoice and return projections as the authorized web workspace.
                # Only fields needed by the native read journey leave the server.
                with self.workspace_read(db, company, user, role, access) as data_db:
                    documents=self.order_documents(data_db,company,rep,role,access)
                return self.return_context(db,company,actor,rep,role,access,documents=documents)
            if action=='/mobile/custody-context':
                core.require_role(role,'owner','accountant','rep')
                # Match existing company-workspace inventory authorization and treasury scope.
                stock_allowed=access['write'] is None or bool({'sales','inventory','procurement'}.intersection(access['write']))
                positions=[]
                if stock_allowed:
                    positions=pg.rows(db, """SELECT s.rep,s.product,p.name AS product_name,u.email,
                        s.stock::bigint AS stock,s.reserved::bigint AS reserved
                        FROM stock_custody s JOIN products p ON p.company=s.company AND p.id=s.product
                        JOIN users u ON u.id=s.rep WHERE s.company=%s AND (%s::text IS NULL OR s.rep=%s)
                        ORDER BY p.name,p.id,s.rep LIMIT 100""",company,rep,rep)
                cash=treasury.workspace(db,company,{'id':actor},role,postgres=True)
                return {'company':company,'account_id':actor,'role':role,'limit':100,
                        'stock_available':stock_allowed,'positions':positions,
                        'transfers':postgres_stock_custody.staff_transfers(db,company,rep) if stock_allowed else [],
                        'balances':cash['balances'][:100],'handovers':cash['handovers'][:100],
                        'cash':cash['cash'] if rep is None else None}
            if action is None:
                with self.workspace_read(db, company, user, role, access) as data_db:
                    customers = self.customers(data_db, company, rep)
                    orders = self.order_documents(data_db, company, rep, role, access)
                result=self.company_workspace(db, company, role, access, rep, customers, orders)
                result['live_revisions']=postgres_live_http.live_state(db,company,user,token).get('revisions')
                return result
            module=master_access.module_for(action)
            if module and not access['modules'][module]:raise core.Problem(403,'module_disabled')
            if action=='/members':
                core.require_role(role,'owner')
                return master_access.members(db,company,postgres=True)
            if action=='/live-summary':
                with self.workspace_read(db, company, user, role, access) as data_db:
                    records=self.order_documents(data_db,company,rep,role,access)[:10]
                inventory=[]
                if access['write'] is None or {'sales','inventory','procurement'}.intersection(access['write']):
                    if rep is None:
                        inventory=pg.rows(db,'''SELECT p.name,COALESCE(s.stock,0)::bigint AS stock,COALESCE(s.reserved,0)::bigint AS reserved
                        FROM sales_main_stock_check s JOIN products p ON p.company=s.company AND p.id=s.id
                        WHERE s.company=%s ORDER BY p.name,p.id LIMIT 10''',company)
                    else:
                        inventory=pg.rows(db,'''SELECT p.name,s.stock,s.reserved FROM stock_custody s JOIN products p ON p.company=s.company AND p.id=s.product
                        WHERE s.company=%s AND s.rep=%s ORDER BY p.name,p.id LIMIT 10''',company,rep)
                from madar import notifications
                return {'orders':[{k:o[k] for k in ('id','number','customer_name','total','state','channel','acquisition_source')} for o in records],
                        'inventory':inventory,'notifications_unread':notifications.unread_count(db,company,user,role,postgres=True)}
            if action=='/business-intelligence' and not access['modules'].get('analytics',True):
                raise core.Problem(403,'module_disabled')
            if postgres_tracking.read_route(action):return postgres_tracking.read(db,company,user,role,action,query)
            if postgres_field.read_route(action):
                return postgres_field.read(db,company,user,role,action,query)
            if postgres_finance.read_route(action):
                return postgres_finance.read(db,company,role,action,query,user)
            if postgres_procurement.read_route(action):
                return postgres_procurement.read(db,company,role,access,action,query)
            if action == '/products':
                return postgres_catalog.management(db,company,role)
            if action == '/customers':
                with self.workspace_read(db, company, user, role, access) as data_db:
                    return self.customers(data_db, company, rep)
            ledger = re.fullmatch(r'/products/([a-f0-9-]+)/inventory-ledger',action)
            if ledger:
                return inventory_ledger.report(db,company,role,ledger[1],query,user,postgres=True)
            if action == '/stock-reconciliation':
                return stock_reconciliation.report(db,company,role,query,postgres=True)
            if action == '/inventory-valuation':
                return inventory_valuation.report(db,company,role,query,postgres=True)
            main_count = MAIN_COUNT.fullmatch(action)
            custody_count = CUSTODY_COUNT.fullmatch(action)
            if action == '/stock-custody-counts' or main_count or custody_count:
                if action == '/stock-custody-counts':
                    return postgres_inventory_counts.pending_custody(db,company,role,query)
                if main_count and main_count[2] is None:
                    return postgres_inventory_counts.workspace(db,company,actor,role,main_count[1],query,None)
                if custody_count and custody_count[3] is None:
                    return postgres_inventory_counts.workspace(db,company,actor,role,custody_count[2],query,custody_count[1])
                raise core.Problem(404,'not_found')
            if action == '/stock-transfers/history':
                return postgres_stock_custody.staff_history(db,company,actor,role,query)
            if action == '/stock-transfers':
                return postgres_stock_custody.staff_transfers(db,company,rep)
            if action == '/stock-dispatch-incident-report':
                return postgres_dispatch_incidents.report(db,company,role,query)
            incident = INCIDENT_READ.fullmatch(action)
            if incident:
                return postgres_dispatch_incidents.read(db,company,actor,role,*incident.groups(),query)
            customer_path = CUSTOMER_ROUTE.fullmatch(action)
            if customer_path and customer_path[2] != 'receipts':
                with self.customer_read(db, company, user, role, access) as data_db:
                    customer = self.customer(data_db, company, customer_path[1], rep)
                    if customer_path[2] == 'statement':
                        return self.statement(data_db, company, customer, query)
                    if customer_path[2] == 'account':
                        return self.customer_account(data_db, company, customer)
                    return customer
            quote_path = QUOTE_ROUTE.fullmatch(action)
            if quote_path:
                if not quote_path[1]:
                    return postgres_quotations.workspace(db, company, rep)
                rows = postgres_quotations.read_quotes(db, company, rep, quote_id=quote_path[1])
                if not rows:
                    raise core.Problem(404, 'quotation_not_found')
                return rows[0]
            raise core.Problem(404, 'not_found')

    @contextmanager
    def platform_connection(self, token, company):
        if self.platform_reader is not None:
            with self.platform_reader.transaction(token,company) as db:
                yield db
        else:
            with closing(self.connect()) as db, pg.read(db):
                yield db

    def platform_projection(self, db, user, company, kind):
        if company is None:
            records = pg.rows(db, """
                SELECT c.id,c.name,COALESCE(f.enabled,0) AS automatic_followups,
                       COALESCE(v.required,0) AS location_required
                FROM companies c LEFT JOIN followup_policies f ON f.company=c.id
                LEFT JOIN visit_location_policies v ON v.company=c.id
                ORDER BY c.name,c.id
            """)
            for record in records:
                record['activation_state'] = postgres_activation.state(db,record['id'],self.sales_writer)
            return records
        if kind=='branding':
            return postgres_branding.settings(db,company)
        if kind=='access':
            member_reader = self.platform_reader.members if self.platform_reader is not None else None
            return master_access.state(db,company,user,postgres=True,member_reader=member_reader)
        handler = {'workflow':core.workflow_details,'workspace':master_workspace.state,
                   'location-policy':location.master_policy,'event-automation':automation.state}[kind]
        return handler(db,company,user,postgres=True)

    def company_access(self, db, company, user):
        actor = user['id']
        role = postgres_write._require_member(db, company, actor, 'owner', 'accountant', 'rep')
        postgres_activation.require_ready(db,company,self.sales_writer)
        access = transactions.effective_access(db, company, actor, role)
        if access['read'] is not None:
            raise core.Problem(403, 'profile_read_denied')
        return role, access

    @contextmanager
    def incident_csv(self, token, company, query):
        user = self.auth.identity(token)
        with closing(self.connect()) as db, pg.read(db):
            role, _ = self.company_access(db, company, user)
            yield postgres_dispatch_incidents.csv_report(db,company,role,query)

    def logo(self, token, company):
        user = self.auth.identity(token)
        with closing(self.connect()) as db, pg.read(db):
            if not user['master']:
                postgres_live_http.access(db, company, user)
                postgres_activation.require_ready(db,company,self.sales_writer)
            image, mime = postgres_branding.asset(db, company)
            if image is None:
                raise core.Problem(404, 'logo_not_found')
            return image, mime

    @contextmanager
    def workspace_read(self, db, company, user, role, access):
        if self.workspace_reader is None:
            yield db
            return
        try:
            with self.workspace_reader.transaction(company) as data_db:
                if postgres_live_http.access(data_db, company, user) != (role, access):
                    raise core.Problem(403, 'forbidden')
                yield data_db
        except PermissionError:
            raise core.Problem(503,'postgres_staging_unavailable') from None

    def customer_read(self, db, company, user, role, access):
        if self.workspace_reader is not None:
            return self.workspace_read(db, company, user, role, access)
        return self.account_read(db, company, user['id'], role)

    @contextmanager
    def account_read(self, db, company, actor, role):
        reader_configured=self.account_reader is not None and company in self.account_reader.dsns
        if not reader_configured and postgres_activation.requested(db,company):
            # Newly activated companies never use the privileged account-read fallback.
            try:
                dsn=self.sales_writer.dsns.get(company) if self.sales_writer else None
                if dsn is None:raise PermissionError()
                with closing(pg.connect(dsn,self.schema)) as data_db,postgres_tenant.tenant_transaction(data_db,self.schema,company):
                    self.sales_writer.require_role(data_db)
                    if postgres_write._require_member(data_db,company,actor,'owner','accountant','rep')!=role:
                        raise core.Problem(403,'forbidden')
                    yield data_db
            except PermissionError:
                raise core.Problem(503,'postgres_staging_unavailable') from None
            return
        if self.account_reader is None:
            yield db
            return
        try:
            with self.account_reader.transaction(company) as data_db:
                member = postgres_write._require_member(data_db, company, actor, 'owner', 'accountant', 'rep')
                if member != role:
                    raise core.Problem(403, 'forbidden')
                yield data_db
        except PermissionError:
            raise core.Problem(503, 'postgres_staging_unavailable') from None

    @staticmethod
    def customer(db, company, customer_id, rep):
        customer = pg.one(db, """
            SELECT id,name,rep FROM customers
            WHERE company=%s AND id=%s AND (%s::text IS NULL OR rep=%s)
        """, company, customer_id, rep, rep)
        if customer is None:
            raise core.Problem(404, 'customer_not_found')
        return customer

    @staticmethod
    def statement(db, company, customer, query=''):
        bounds = customer_statements.period(query) if query else None
        account = postgres_statements.statement(db, company, customer, bounds)
        for entry in account['entries']:
            if entry['posted_at'] is not None:
                entry['posted_at'] = entry['posted_at'].isoformat()
        return account

    @classmethod
    def customer_account(cls, db, company, customer):
        contact = postgres_contacts.profile_contact(db, company, customer['id'], customer['rep'])
        orders = pg.rows(db, """
            SELECT o.id,o.qty,o.total,o.status,o.stage,p.name AS product
            FROM orders o JOIN products p ON p.company=o.company AND p.id=o.product
            WHERE o.company=%s AND o.customer=%s ORDER BY o.source_sequence DESC LIMIT %s
        """, company, customer['id'], customer_profiles.FEED_LIMIT)
        return {'account': cls.statement(db, company, customer), 'contact': contact, 'orders': orders}

    @staticmethod
    def branded_print(db, company, title, content):
        release = pg.one(db, """
            SELECT config FROM workspace_releases WHERE company=%s ORDER BY version DESC LIMIT 1
        """, company)
        config = json.loads(release['config']) if release else {}
        settings = config.get('_settings', master_workspace.settings_defaults())
        title = master_workspace.format_document_title(settings, title)
        return paper.branded_document(postgres_branding.settings(db, company), title, *content).encode()

    def statement_print(self, token, company, customer_id, query):
        user = self.auth.identity(token)
        with closing(self.connect()) as db, pg.read(db):
            role, access = self.company_access(db, company, user)
            with self.customer_read(db, company, user, role, access) as data_db:
                customer = self.customer(data_db, company, customer_id, user['id'] if role == 'rep' else None)
                account = self.statement(data_db, company, customer, query)
            return self.branded_print(db, company, 'كشف حساب عميل', print_documents.statement_content(account))

    def quote_print(self, token, company, document):
        user = self.auth.identity(token)
        with closing(self.connect()) as db, pg.read(db):
            role, _ = self.company_access(db, company, user)
            kind=pg.one(db,'SELECT kind FROM sales_documents WHERE company=%s AND id=%s',company,document)
            if kind and kind['kind']=='orders':
                title,content=postgres_sales_documents.read_order(db,company,document,user['id'] if role=='rep' else None)
                return self.branded_print(db,company,title,content)
            quote = postgres_quotations.read_document(db, company, document, user['id'] if role == 'rep' else None)
            content = sales_documents.document_content(quote, quote['lines'][0]['valid_until'])
            return self.branded_print(db, company, 'عرض سعر موحد M-'+str(quote['number']), content)

    def return_print(self, token, company, reference):
        user = self.auth.identity(token)
        with closing(self.connect()) as db, pg.read(db):
            role, _ = self.company_access(db, company, user)
            rep = user['id'] if role == 'rep' else None
            record = pg.one(db, """
                SELECT r.order_id,r.qty,r.sellable_qty,c.name AS customer,p.name AS product,
                       a.credit, to_char(a.posted_at AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS') AS posted_at,
                       (SELECT COALESCE(SUM(b.debit-b.credit),0)::bigint FROM sales_account_entries b
                        WHERE b.company=a.company AND b.customer=a.customer AND b.source_sequence<a.source_sequence) AS previous
                FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                JOIN products p ON p.company=o.company AND p.id=o.product
                JOIN customers c ON c.company=o.company AND c.id=o.customer
                JOIN sales_account_entries a ON a.company=r.company AND a.ref=r.id AND a.kind='sale_return'
                WHERE r.company=%s AND r.id=%s AND r.status='received'
                  AND (%s::text IS NULL OR c.rep=%s)
            """, company, reference, rep, rep)
            if record is None:
                raise core.Problem(404,'document_not_posted')
            return self.branded_print(db, company, 'مرتجع بيع',
                print_documents.return_content(reference,record,record['customer'],record['product'],record))

    @staticmethod
    def customers(db, company, rep):
        return pg.rows(db, """
            SELECT c.id,c.name,c.rep,COALESCE(cc.price_tier,'standard') AS price_tier
            FROM customers c LEFT JOIN commercial_customers cc
              ON cc.company=c.company AND cc.customer=c.id
            WHERE c.company=%s AND (%s::text IS NULL OR c.rep=%s)
            ORDER BY c.name,c.id
        """, company, rep, rep)

    def company_workspace(self, db, company, role, access, rep, customers, orders):
        identity = postgres_branding.settings(db, company)
        flow = pg.one(db, """
            SELECT version,approval,fulfillment FROM flows
            WHERE company=%s ORDER BY version DESC LIMIT 1
        """, company)
        policy = pg.one(db, """
            SELECT rep_discount_bps,rep_bonus_bps FROM commercial_policies WHERE company=%s
        """, company)
        products, categories, stock = [], [], []
        if access['write'] is None or {'sales','inventory','procurement'}.intersection(access['write']):
            products = pg.rows(db, """
                SELECT p.id,p.name,p.price,p.category,p.active,
                       COALESCE(cp.pack_size,1) AS pack_size,cp.wholesale_price,cp.retail_price
                FROM sales_product_catalog p LEFT JOIN commercial_products cp
                  ON cp.company=p.company AND cp.product=p.id
                WHERE p.company=%s AND p.active=1 ORDER BY p.name,p.id
            """, company)
            categories = pg.rows(db, """
                SELECT id,name FROM product_categories WHERE company=%s ORDER BY name,id
            """, company)
            if rep is None:
                stock = pg.rows(db, """
                    SELECT 'main' AS rep,id AS product,stock::bigint,reserved::bigint
                    FROM sales_main_stock_check WHERE company=%s
                """, company)
            stock.extend(pg.rows(db, """
                SELECT rep,product,stock,reserved FROM stock_custody
                WHERE company=%s AND (%s::text IS NULL OR rep=%s)
            """, company, rep, rep))
        return {
            'mode': 'postgres_staging',
            'commerce_pilot_enabled':role=='owner' and self.blanca_company==company,
            'opening_balances_enabled':pg.opening_balances_available(db),
            'company': {'id': company, 'name': identity['name']},
            'branding': identity, 'role': role, 'access_config': access, 'flow': flow,
            'treasury':treasury.workspace(db,company,{'id':rep},role,postgres=True),
            'expenses':expenses.workspace(db,company,{'id':rep},role,postgres=True),
            'customers': customers, 'products': products,
            'members':master_access.members(db,company,postgres=True) if role=='owner' else [],
            'required_contact':master_workspace.settings(db,company,postgres=True)['required_contact'],
            'product_categories': categories, 'commercial_policy': policy,
            'stock_custody': {'positions': stock},
            'stock_transfer_approval': stock_custody.approval_required(db,company,postgres=True),
            'stock_transfers': postgres_stock_custody.staff_transfers(db,company,rep),
            'return_locations': self.return_locations(db,company,rep),
            'order_documents': orders,
            'quote_documents': postgres_quotations.documents(db, company, rep),
            'sales_returns': self.sales_return_rows(db,company,rep),
        }

    @classmethod
    def return_context(cls, db, company, actor, rep, role, access, *, documents=None, read_only=False):
        """Same projection in native staging and the explicitly read-only preview."""
        if documents is None:
            documents=cls.order_documents(db,company,rep,role,access)
        invoices=[]
        remaining=100
        for document in documents:
            if not document['returnable'] or remaining<=0:
                continue
            lines=document['returnable'][:remaining]
            remaining-=len(lines)
            invoices.append({**{k:document[k] for k in ('id','number','customer_name')},
                             'returnable':lines})
        can_request=not read_only and (access['write'] is None or 'sales' in access['write'])
        can_review=can_request and role in ('owner','accountant')
        return {'company':company,'account_id':actor,'role':role,'limit':100,
                'can_request':can_request,'can_review':can_review,
                'locations':cls.return_locations(db,company,None)[:100] if can_review else [],
                'invoices':invoices,'returns':cls.sales_return_rows(db,company,rep)}

    @staticmethod
    def return_locations(db, company, rep):
        return pg.rows(db, """
                SELECT m.user_id AS id,u.email
                FROM members m JOIN users u ON u.id=m.user_id
                WHERE m.company=%s AND m.role='rep' AND (%s::text IS NULL OR m.user_id=%s)
                ORDER BY u.email,m.user_id
            """, company, rep, rep)

    @staticmethod
    def sales_return_rows(db, company, rep):
        return pg.rows(db, """
                SELECT r.id,r.order_id,r.qty,r.amount,r.status,r.sellable_qty,
                       c.name AS customer,p.name AS product,
                       o.stock_rep IS NOT NULL AS custody_source,
                       CASE WHEN loc.rep IS NULL THEN 'main'
                            WHEN %s::text IS NULL OR loc.rep=%s THEN loc.rep END AS stock_rep
                FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                JOIN products p ON p.company=o.company AND p.id=o.product
                JOIN customers c ON c.company=o.company AND c.id=o.customer
                CROSS JOIN LATERAL (
                    SELECT CASE WHEN r.status='received' THEN r.stock_rep ELSE o.stock_rep END AS rep
                ) loc
                WHERE r.company=%s AND (%s::text IS NULL OR c.rep=%s)
                ORDER BY r.source_sequence DESC LIMIT 100
            """, rep, rep, company, rep, rep)

    @staticmethod
    def order_documents(db, company, rep, role, access):
        records = pg.rows(db, """
            SELECT d.id,d.number,d.customer,c.name AS customer_name,
                   x.channel AS channel,x.acquisition_source,
                   SUM(o.total)::bigint AS total,
                   (array_agg(o.id ORDER BY l.position))[1] AS first_line,
                   MIN(COALESCE(o.stage,o.status)) AS state,
                   BOOL_AND(o.status='waiting') AS open_order,
                   COUNT(DISTINCT (o.status,o.stage))=1 AS uniform,
                   BOOL_AND(f.approval=1) AS approval,
                   BOOL_AND(f.fulfillment=1) AS fulfillment,
                   COALESCE(jsonb_agg(jsonb_build_object(
                       'id',o.id,'product',p.name,'remaining',o.qty-COALESCE(returned.qty,0)) ORDER BY l.position)
                       FILTER (WHERE o.status='invoiced' AND o.qty>COALESCE(returned.qty,0)),
                       '[]'::jsonb) AS returnable
            FROM sales_documents d JOIN customers c ON c.company=d.company AND c.id=d.customer
            LEFT JOIN online_orders x ON x.company=d.company AND x.document=d.id
            JOIN sales_document_lines l ON l.company=d.company AND l.document=d.id
            JOIN orders o ON o.company=l.company AND o.id=l.order_id
            JOIN products p ON p.company=o.company AND p.id=o.product
            JOIN flows f ON f.company=o.company AND f.version=o.version
            LEFT JOIN LATERAL (
                SELECT SUM(r.qty)::bigint AS qty FROM sales_returns r
                WHERE r.company=o.company AND r.order_id=o.id AND r.status<>'rejected'
            ) returned ON true
            WHERE d.company=%s AND d.kind='orders' AND (%s::text IS NULL OR c.rep=%s)
            GROUP BY d.id,d.number,d.customer,c.name,d.created,x.channel,x.acquisition_source
            ORDER BY d.created DESC,d.number DESC LIMIT 100
        """, company, rep, rep)
        can_write = access['write'] is None or 'sales' in access['write']
        for record in records:
            state = record['state'] if record.pop('uniform') else 'mixed'
            open_order = record.pop('open_order')
            approval, fulfillment = record.pop('approval'), record.pop('fulfillment')
            actions = []
            if can_write and open_order:
                if state == 'waiting' and approval:
                    actions.append('approve')
                if fulfillment:
                    actions.extend(action for action, (before, _) in core.FULFILLMENT.items() if state == before)
                if state in ('waiting', 'preparing', 'ready'):
                    actions.append('cancel')
            record.update(state=state, actions=[action for action in actions
                                                if role in transactions.ORDER_ACTION_ROLES[action]])
        return records

    def me(self, db, user):
        settings = pg.one(db, '''
            SELECT mode,light_theme,dark_theme,font_size,revision
            FROM appearance_preferences WHERE user_id=%s
        ''', user['id'])
        result = {
            'email': user['email'],
            'account_id': user['id'],
            'mode': 'postgres_staging',
            'appearance': settings if settings is not None else appearance.DEFAULT.copy(),
            'master': bool(user['master']),
            'companies': pg.rows(db, '''
                SELECT c.id,c.name,m.role FROM companies c JOIN members m ON c.id=m.company
                WHERE m.user_id=%s ORDER BY c.name
            ''', user['id']),
        }
        for company in result['companies']:
            if postgres_activation.requested(db,company['id']):
                company['activation_state']=postgres_activation.state(db,company['id'],self.sales_writer)
        return result

    def write(self, token, path, key, data, credential=None):
        if path=='/api/v1/master/companies':
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    user=pg.one(db,'SELECT id,email,master FROM users WHERE id=%s',actor)
                    return postgres_activation.prepare(db,self.schema,user,data)
        if path=='/api/v1/me/appearance':
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    user=pg.one(db,'SELECT id FROM users WHERE id=%s FOR UPDATE',actor)
                    return appearance.update(db,user,data,postgres=True)
        revoke=re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/members/([a-f0-9-]+)/revoke-sessions',path)
        if revoke:
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    return revoke_company_sessions(db,self.schema,revoke[1],actor,revoke[2],data,platform=True)
        master_config=re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/(workflow/(draft|publish)|workspace/(draft|publish)|branding)',path)
        if master_config:
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    user=pg.one(db,'SELECT id,email,master FROM users WHERE id=%s',actor)
                    core.require_master(user)
                    transactions._lock_runtime(db,self.schema)
                    handler={'workflow/draft':core.save_draft,'workflow/publish':core.publish,'workspace/draft':master_workspace.save,'workspace/publish':master_workspace.publish,'branding':branding.update}[master_config[2]]
                    return handler(db,master_config[1],user,data,postgres=True)
        access_path=re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/access/(draft|publish)',path)
        if access_path:
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    user=pg.one(db,'SELECT id,email,master FROM users WHERE id=%s',actor)
                    core.require_master(user)
                    transactions._lock_runtime(db,self.schema)
                    handler=master_access.save if access_path[2]=='draft' else master_access.publish
                    return handler(db,access_path[1],user,data,postgres=True)
        policy=re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/(automatic-followups|visit-location|location-policy)',path)
        if policy:
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    user=pg.one(db,'SELECT id,email,master FROM users WHERE id=%s',actor)
                    core.require_master(user)
                    transactions._lock_runtime(db,self.schema)
                    handler={'automatic-followups':followups.set_policy,'visit-location':visit_location.set_policy,'location-policy':location.set_policy}[policy[2]]
                    return handler(db,policy[1],user,data,postgres=True)
        auto=re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/event-automation/(rules|run|rules/([a-f0-9-]+)/disable)',path)
        if auto:
            with self.auth.command_actor(token) as actor:
                with closing(self.connect()) as db,pg.write(db):
                    user=pg.one(db,'SELECT id,email,master FROM users WHERE id=%s',actor)
                    core.require_master(user)
                    transactions._lock_runtime(db,self.schema)
                    if auto[2]=='rules': return automation.create(db,auto[1],user,data,postgres=True)
                    if auto[2]=='run': return automation.run(db,auto[1],user,data,postgres=True)
                    return automation.disable(db,auto[1],user,auto[3],data,postgres=True)
        route = COMPANY_ROUTE.fullmatch(path)
        if route is None:
            raise core.Problem(404, 'not_found')
        company, action = route.groups()
        with self.auth.command_actor(token) as actor:
            with closing(self.connect()) as db,pg.read(db):
                postgres_write._require_member(db,company,actor,'owner','accountant','rep')
                postgres_activation.require_ready(db,company,self.sales_writer)
            if action in ('/mobile/native-push/register','/mobile/native-push/revoke','/mobile/native-push/ack'):
                from madar import postgres_native_push
                with closing(self.connect()) as db,pg.write(db):
                    transactions._lock_runtime(db,self.schema)
                    handler={'/mobile/native-push/register':postgres_native_push.register,'/mobile/native-push/revoke':postgres_native_push.revoke,'/mobile/native-push/ack':postgres_native_push.acknowledge}[action]
                    return handler(db,company,actor,core.digest(token),data)
            if action=='/mobile/business-command':
                from madar import postgres_mobile_business
                return postgres_mobile_business.command(self.sales_writer,company,actor,key,data)
            if postgres_tracking.write_route(action):
                if self.sales_writer is not None:return self.sales_writer.tracking(company,actor,action,data,credential)
                return postgres_tracking.write_staged(self.dsn,self.schema,company,actor,action,data,credential)
            return self._command(company, action, actor, key, data)

    def _command(self, company, action, actor, key, data):
        revoke=re.fullmatch(r'/members/([a-f0-9-]+)/revoke-sessions',action or '')
        if revoke:
            with closing(self.connect()) as db,pg.write(db):
                return revoke_company_sessions(db,self.schema,company,actor,revoke[1],data)
        if action=='/members':
            with closing(self.connect()) as db,pg.write(db):
                transactions._lock_runtime(db,self.schema)
                role=postgres_write._require_member(db,company,actor,'owner')
                master_access.require_command(transactions.effective_access(db,company,actor,role),action,data)
                if set(data)!={'email','password','role'}:raise core.Problem(400,'invalid_member_fields')
                # Do not create a new account on a company with no verified scoped writer.
                if self.sales_writer is None or company not in self.sales_writer.dsns:
                    raise core.Problem(503,'postgres_staging_unavailable')
                return core.add_member(db,company,{'id':actor},data,postgres=True)
        if postgres_field.write_route(action):
            if self.sales_writer is not None:
                return self.sales_writer.field(company,actor,key,action,data)
            return postgres_field.write_staged(self.dsn,self.schema,company,actor,key,action,data)
        if postgres_catalog.write_route(action):
            if self.sales_writer is not None:
                return self.sales_writer.catalog(company,actor,key,action,data)
            return postgres_catalog.write_staged(self.dsn,self.schema,company,actor,key,action,data)
        if postgres_finance.write_route(action):
            if self.sales_writer is not None:
                return self.sales_writer.finance(company,actor,key,action,data)
            return postgres_finance.write_staged(self.dsn,self.schema,company,actor,key,action,data)
        if postgres_procurement.operation(action):
            if self.sales_writer is not None:
                return self.sales_writer.procurement(company,actor,key,action,data)
            return postgres_procurement.write_staged(self.dsn,self.schema,company,actor,key,action,data)
        cost = re.fullmatch(r'/products/([a-f0-9-]+)/reference-cost',action or '')
        if cost or action == '/stock-transfer-settings':
            scope = {'product':cost[1]} if cost else {}
            if self.sales_writer is not None:
                return self.sales_writer.inventory_settings(company,actor,key,action,data,**scope)
            return postgres_inventory_counts.write_settings_staged(self.dsn,self.schema,company,actor,key,action,data,**scope)
        main_count = MAIN_COUNT.fullmatch(action or '')
        custody_count = CUSTODY_COUNT.fullmatch(action or '')
        if main_count or custody_count:
            scope = (dict(product=main_count[1],count_id=main_count[2],decision=main_count[3]) if main_count
                else dict(rep=custody_count[1],product=custody_count[2],count_id=custody_count[3],decision=custody_count[4]))
            if self.sales_writer is not None:
                return self.sales_writer.inventory_count(company,actor,key,action,data,**scope)
            return postgres_inventory_counts.write_staged(self.dsn,self.schema,company,actor,key,action,data,**scope)
        incident = INCIDENT_WRITE.fullmatch(action or '')
        if incident:
            scope=dict(reference=incident[1],incident=incident[2],action=incident[3],incident_route=True)
            if self.sales_writer is not None:
                return self.sales_writer.transfer(company,actor,key,action,data,**scope)
            return postgres_stock_custody.write_staged(self.dsn,self.schema,company,actor,key,action,data,**scope)
        transfer = STOCK_ACTION.fullmatch(action or '')
        if transfer or action in ('/stock-transfers','/stock-transfers/batch'):
            scope = {'reference':transfer[1],'action':transfer[2]} if transfer else {}
            if self.sales_writer is not None:
                return self.sales_writer.transfer(company,actor,key,action,data,**scope)
            return postgres_stock_custody.write_staged(self.dsn,self.schema,company,actor,key,action,data,**scope)
        if action == '/sales-documents/orders':
            if self.sales_writer is not None:
                return self.sales_writer.create(company, actor, key, data)
            return transactions.create_order_document(
                self.dsn, self.schema, company, actor, key, data)
        if action == '/sales-documents/quotations':
            if self.sales_writer is not None:
                return self.sales_writer.create_quote(company, actor, key, data)
            return transactions.create_quote_document(
                self.dsn, self.schema, company, actor, key, data)
        quote = QUOTE_ACTION.fullmatch(action or '')
        if quote:
            if self.sales_writer is not None:
                return self.sales_writer.advance_quote(company, actor, quote[1], key, quote[2], data)
            return transactions.advance_quote_line(
                self.dsn, self.schema, company, actor, quote[1], key, quote[2], data)
        transition = ORDER_ACTION.fullmatch(action or '')
        if transition:
            if self.sales_writer is not None:
                return self.sales_writer.transition(company, actor, transition[1], key, transition[2], data)
            return transactions.advance_order_line(
                self.dsn, self.schema, company, actor, transition[1], key, transition[2], data)
        request_return = RETURN_REQUEST.fullmatch(action or '')
        if request_return:
            if self.sales_writer is not None:
                return self.sales_writer.request_return(company,actor,request_return[1],key,data)
            return transactions.request_order_return(self.dsn,self.schema,company,actor,request_return[1],key,data)
        advance_return = RETURN_ACTION.fullmatch(action or '')
        if advance_return:
            if self.sales_writer is not None:
                return self.sales_writer.advance_return(company,actor,advance_return[1],key,advance_return[2],data)
            return transactions.advance_order_return(self.dsn,self.schema,company,actor,advance_return[1],key,
                                                     advance_return[2],data)
        refund = CUSTOMER_REFUND.fullmatch(action or '')
        if refund:
            if self.sales_writer is not None:
                return self.sales_writer.refund(company,actor,refund[1],key,data)
            return transactions.refund_customer(self.dsn,self.schema,company,actor,refund[1],key,data)
        customer = CUSTOMER_ROUTE.fullmatch(action or '')
        if customer and customer[2] == 'receipts':
            if self.receipt_writer is not None and company in self.receipt_writer.dsns:
                return self.receipt_writer.receive(company, actor, customer[1], key, data)
            if self.sales_writer is not None:
                return self.sales_writer.receive(company,actor,customer[1],key,data)
            if self.receipt_writer is not None:
                raise core.Problem(503,'postgres_staging_unavailable')
            return transactions.receive_for_customer(
                self.dsn, self.schema, company, actor, customer[1], key, data)
        raise core.Problem(404, 'not_found')
