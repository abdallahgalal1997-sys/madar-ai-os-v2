import argparse
import getpass
import json
import logging
import os
import re
from contextlib import closing
from functools import partial
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

from madar import blanca_gateway, cloud_connectivity, company_control, financial_wallets, restricted_views, master_access, master_workspace, sales_batch, sales_documents, commercial, business_intelligence
from madar import customer_workbook
from madar import automation, field_center, performance, growth, finance_workspace, __version__, account_ledger, appearance, branding, cash_counts, catalog, chart_accounts, core, customer_profiles, customer_statements, dispatch_overdue, expenses, fieldwork, followups, inventory_counts, inventory_ledger, inventory_valuation, item_reports, location, notifications, operations, posting_periods, print_documents, procurement, purchase_documents, purchase_orders, push_tests, quotations, receivables, reconciliation, reports, sales_margin, sales_returns, stock_custody, stock_reconciliation, stock_dispatch_incidents, storage, supplier_accounts, supplier_returns, teams, today, tracking_report, tracking_route, treasury, trial_balance, visit_intelligence, visit_location, web_push

WEB = Path(__file__).resolve().parents[1] / 'web'
STATIC = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css'), '/sw.js': ('sw.js', 'text/javascript'),
          '/connectivity.js': ('connectivity.js', 'text/javascript'),
          '/experiences.css': ('experiences.css', 'text/css'),
          '/madar-identity.webp': ('madar-identity.webp', 'image/webp'),
          '/blanca': ('blanca.html', 'text/html'), '/blanca/affiliate': ('blanca.html', 'text/html'), '/blanca/b2b': ('blanca.html', 'text/html'),
          '/blanca/manage': ('blanca.html', 'text/html'), '/blanca.css': ('blanca.css','text/css'),
          '/blanca.js': ('blanca.js','text/javascript')}


def workspace(db, company, user, role):
    own = user['id'] if role == 'rep' else None
    params = (company, own) if own else (company,)
    scope = ' AND c.rep=?' if role == 'rep' else ''
    custody = stock_custody.workspace(db, company, user, role)
    products = catalog.products(db, company)
    for item in products:
        cfg = commercial.product_settings(db,company,item['id'])
        item.update(pack_size=cfg['pack_size'],wholesale_price=cfg['wholesale_price'],retail_price=cfg['retail_price'],commercial_revision=cfg['revision'])
    if role == 'rep':
        owned = {item['product']: item for item in custody['positions']}
        for item in products:
            balance = owned.get(item['id'], {'stock': 0, 'reserved': 0})
            item.update(stock=balance['stock'], reserved=balance['reserved'], available=balance['stock']-balance['reserved'])
            item.pop('damaged')
            item.pop('in_transit')
    return {
        'company': dict(core.one(db, 'SELECT id,name FROM companies WHERE id=?', company)),
        'branding': branding.settings(db, company),
        'flow': core.current_flow(db, company),
        'role': role,
        'workspace_config': master_workspace.for_role(db, company, role),
        'access_config': master_access.effective(db,company,user,role),
        'treasury': treasury.workspace(db, company, user, role),
        'expenses': expenses.workspace(db, company, user, role),
        'teams': teams.workspace(db, company, role),
        'sales_returns': sales_returns.workspace(db, company, user, role),
        'quotations': quotations.workspace(db, company, user, role),
        'sales_documents': sales_documents.workspace(db, company, user, role),
        'customers': core.rows(db, "SELECT c.id,c.name,c.rep,COALESCE(cc.price_tier,'standard') AS price_tier FROM customers c LEFT JOIN commercial_customers cc ON cc.company=c.company AND cc.customer=c.id WHERE c.company=?" + scope, *params),
        'commercial_policy': commercial.policy(db,company),
        'products': products,
        'stock_custody': custody,
        'product_categories': catalog.categories(db,company),
        'members': core.rows(db, '''SELECT u.id,u.email,m.role FROM members m JOIN users u ON u.id=m.user_id
                                   WHERE m.company=? ORDER BY m.role,u.email''', company) if role == 'owner' else [],
        'orders': core.rows(db, '''SELECT o.id,o.qty,o.total,o.status,o.version,o.stage,o.customer AS customer_id,c.name AS customer,
                                         p.name AS product,d.recipient AS delivery_recipient,d.note AS delivery_note,
                                         o.expected_delivery_on,o.delivery_schedule_revision,f.fulfillment AS requires_delivery,
                                         (SELECT MIN(a.created) FROM audit a WHERE a.company=o.company
                                          AND a.action='order.created' AND a.subject=o.id) AS created_at,
                                         COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=o.company
                                          AND a.action='invoice.posted' AND a.subject=o.id)) AS invoiced_at,
                                         CASE WHEN o.stock_rep IS NULL THEN 'main'
                                              WHEN ? IS NULL OR o.stock_rep=? THEN o.stock_rep END AS stock_source
                                  FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer
                                  JOIN products p ON p.company=o.company AND p.id=o.product
                                  JOIN flows f ON f.company=o.company AND f.version=o.version
                                  LEFT JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
                                  LEFT JOIN order_delivery_details d ON d.company=o.company AND d.order_id=o.id
                                  WHERE o.company=?''' + scope + ' ORDER BY o.rowid DESC', own, own, *params),
    }


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def session_cookie(self, value, age):
        secure = '; Secure' if self.server.secure_cookies else ''
        return f'madar={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}'

    def send(self, status, payload, content_type='application/json', cookie=None):
        self.send_headers(status,content_type,cookie=cookie,size=len(payload))
        self.wfile.write(payload)

    def send_headers(self, status, content_type, *, cookie=None, size=None, attachment=None):
        self.send_response(status)
        self.send_header('Content-Type', content_type if content_type.startswith('image/') else content_type + '; charset=utf-8')
        if size is None:
            self.close_connection = True
            self.send_header('Connection','close')
        else:
            self.send_header('Content-Length', str(size))
        if attachment is not None:
            self.send_header('Content-Disposition', f'attachment; filename="{attachment}"')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Madar-Release', __version__)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if self.server.secure_cookies:
            self.send_header('Strict-Transport-Security', 'max-age=31536000')
        if cookie is not None:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()

    def json(self, status, data, cookie=None):
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), cookie=cookie)

    def session(self):
        cookies = SimpleCookie(self.headers.get('Cookie', ''))
        return cookies['madar'].value if 'madar' in cookies else ''

    def body(self, path):
        origin = self.headers.get('Origin')
        if origin and origin != self.server.origin:
            raise core.Problem(403, 'invalid_origin')
        if self.headers.get_content_type() != 'application/json':
            raise core.Problem(415, 'json_required')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            limit = branding.MAX_BODY_BYTES if re.fullmatch(r'/api/v1/master/companies/[a-f0-9-]+/branding', path) else 16384
            if re.fullmatch(r'/api/v1/companies/[a-f0-9-]+/customers/import/workbook', path):
                limit = customer_workbook.MAX_REQUEST_BYTES
            elif re.fullmatch(r'/api/v1/companies/[a-f0-9-]+/(?:customers/import(?:/preview)?|opening-balances/(?:preview|batch))', path):
                limit = 256 * 1024
            if not 1 <= size <= limit:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (ValueError, UnicodeError):
            raise core.Problem(400, 'invalid_json') from None

    def handle_request(self, method):
        target = urlsplit(self.path)
        path = target.path
        if method == 'GET' and path == '/healthz':
            self.json(200, {'status':'ok'})
            return
        if self.server.postgres_runtime is not None:
            if self.server.blanca_pilot is not None:
                if path==blanca_gateway.PREFIX or path.startswith(blanca_gateway.PREFIX+'/'):
                    self.blanca_request(method,path,target.query)
                    return
                if method=='GET' and path in ('/blanca','/blanca/affiliate','/blanca/b2b','/blanca/manage','/blanca.js','/blanca.css'):
                    filename,kind=STATIC[path]
                    self.send(200,(WEB/filename).read_bytes(),kind)
                    return
            self.postgres_request(method, path, target.query)
            return
        if method == 'GET' and path == '/push-readyz':
            try:
                with closing(operations.open_readonly(self.server.database)) as db:
                    state = web_push.worker_status(db, self.server.secure_cookies)
            except (OSError, storage.DatabaseError):
                state = 'worker_unavailable'
            self.json(200 if state == 'ready' else 503, {'status': state})
            return
        if method == 'GET' and path == '/readyz':
            try:
                with closing(operations.open_readonly(self.server.database)) as db:
                    ready = operations.schema_version(db) == len(core.MIGRATIONS)
                    if ready:
                        db.execute('SELECT 1 FROM companies LIMIT 1').fetchone()
            except (OSError, storage.DatabaseError):
                ready = False
            self.json(200 if ready else 503, {'status':'ready' if ready else 'unavailable'})
            return
        if path == blanca_gateway.PREFIX or path.startswith(blanca_gateway.PREFIX + '/'):
            self.blanca_request(method,path,target.query)
            return
        if method == 'GET' and path in STATIC:
            filename, kind = STATIC[path]
            self.send(200, (WEB / filename).read_bytes(), kind)
            return
        try:
            data = self.body(path) if method == 'POST' else {}
            with closing(core.connect(self.server.database)) as db:
                if method == 'POST' and path == '/api/v1/login':
                    token = core.login(db, data)
                    self.json(200, {'ok': True}, self.session_cookie(token, 28800))
                    return
                if method == 'POST' and path == '/api/v1/logout':
                    with core.write(db):
                        web_push.revoke_session(db,self.session(),data.get('push_endpoint'))
                        core.revoke_session(db, self.session())
                    self.json(200, {'ok': True}, self.session_cookie('', 0))
                    return
                ack = re.fullmatch(r'/api/v1/push-tests/([a-f0-9-]{36})/ack', path)
                if method == 'POST' and ack:
                    with core.write(db):
                        result = push_tests.acknowledge(db, ack[1], data, self.server.secure_cookies)
                    self.json(200, result)
                    return
                if method == 'GET':
                    with storage.read(db):
                        self.read_request(db, path, target.query)
                    return
                preview = re.fullmatch(r'/api/v1/companies/[a-f0-9-]+/customers/import/(?:workbook|preview)', path)
                with (storage.read(db) if preview else core.write(db)):
                    result = self.write_api(db, core.identity(db, self.session()), path, data)
                self.json(200, result)
        except core.Problem as exc:
            self.json(exc.status, {'error': exc.code})
        except (BrokenPipeError, ConnectionResetError):
            return
        except storage.DatabaseError as error:
            logging.exception('Database request failed (%s)', storage.error_kind(error))
            self.json(500, {'error': 'internal_error'})
        except Exception:
            logging.exception('Request failed')
            self.json(500, {'error': 'internal_error'})

    def postgres_request(self, method, path, query):
        runtime = self.server.postgres_runtime
        try:
            if method == 'GET' and path in ('/', '/app.js', '/style.css', '/experiences.css', '/connectivity.js', '/madar-identity.webp'):
                filename, kind = STATIC[path]
                self.send(200, (WEB / filename).read_bytes(), kind)
                return
            logo = re.fullmatch(r'/companies/([a-f0-9-]+)/logo', path)
            if method == 'GET' and logo:
                image, kind = runtime.logo(self.session(), logo[1])
                self.send(200, image, kind)
                return
            quote_print = re.fullmatch(r'/companies/([a-f0-9-]+)/sales-documents/([a-f0-9-]+)/print', path)
            if method == 'GET' and quote_print:
                if query:
                    raise core.Problem(400, 'unexpected_query')
                self.send(200, runtime.quote_print(self.session(), *quote_print.groups()), 'text/html')
                return
            return_print = re.fullmatch(r'/companies/([a-f0-9-]+)/returns/([a-f0-9-]+)/print', path)
            if method == 'GET' and return_print:
                if query:
                    raise core.Problem(400, 'unexpected_query')
                self.send(200, runtime.return_print(self.session(), *return_print.groups()), 'text/html')
                return
            statement_print = re.fullmatch(r'/companies/([a-f0-9-]+)/customers/([a-f0-9-]+)/print', path)
            if method == 'GET' and statement_print:
                self.send(200, runtime.statement_print(self.session(), *statement_print.groups(), query), 'text/html')
                return
            export = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-dispatch-incident-report[.]csv', path)
            if method == 'GET' and export:
                with runtime.incident_csv(self.session(),export[1],query) as (filename,chunks):
                    self.send_headers(200,'text/csv',attachment=filename)
                    for chunk in chunks:
                        self.wfile.write(chunk)
                return
            if method == 'GET' and path == '/readyz':
                ready = runtime.ready()
                self.json(200 if ready else 503, {'status':'ready' if ready else 'unavailable'})
                return
            if method == 'GET':
                self.json(200, runtime.read(self.session(), path, query))
                return
            if query:
                raise core.Problem(400, 'unexpected_query')
            data = self.body(path)
            if path == '/api/v1/login':
                token = runtime.login(data)
                self.json(200, {'ok':True}, self.session_cookie(token, 28800))
            elif path == '/api/v1/logout':
                runtime.logout(self.session())
                self.json(200, {'ok':True}, self.session_cookie('', 0))
            else:
                self.json(200, runtime.write(self.session(), path, self.headers.get('Idempotency-Key'), data,self.headers.get('X-Madar-Device')))
        except core.Problem as exc:
            self.json(exc.status, {'error':exc.code})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (runtime.database_error, ValueError, RuntimeError):
            logging.warning('Isolated PostgreSQL HTTP operation unavailable')
            self.json(503, {'error':'postgres_staging_unavailable'})

    def blanca_request(self, method, path, query):
        gateway = self.server.blanca_pilot
        if gateway is None:
            self.json(503, {'error':'blanca_not_ready','mode':'UNAVAILABLE'})
            return
        try:
            if query:
                raise core.Problem(400,'unexpected_query')
            route=path[len(blanca_gateway.PREFIX):]
            cookies=SimpleCookie(self.headers.get('Cookie',''))
            token=cookies[blanca_gateway.COOKIE].value if blanca_gateway.COOKIE in cookies else ''
            data={}
            if method=='POST':
                if self.headers.get('Origin')!=self.server.origin:
                    raise core.Problem(403,'invalid_origin')
                data=self.body(path)
            def cookie(value,age):
                return f'{blanca_gateway.COOKIE}={value}; Path={blanca_gateway.PREFIX}; HttpOnly; SameSite=Strict; Max-Age={age}'
            if method=='POST' and route=='/login':
                result=(gateway.login(data,peer=self.client_address[0]) if isinstance(gateway,blanca_gateway.BlancaGateway) else gateway.login(data))
                self.json(200,{'ok':True},cookie(result,28800))
            elif method=='POST' and route=='/register' and isinstance(gateway,blanca_gateway.BlancaGateway):
                self.json(200,gateway.register(data,self.client_address[0]))
            elif method=='POST' and route=='/logout':
                gateway.logout(token)
                self.json(200,{'ok':True},cookie('',0))
            else:
                self.json(200,gateway.dispatch(method,route,token,self.headers.get('Idempotency-Key'),data))
        except core.Problem as exc:
            self.json(exc.status,{'error':exc.code})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            logging.exception('Isolated BLANCA gateway request failed')
            self.json(503,{'error':'blanca_service_unavailable'})

    def checked_branding(self, company, user, role, reference, *, logo=False):
        pilot = self.server.postgres_read_pilot
        if pilot is None:
            return reference
        return pilot.company_branding(company,user,role,reference,logo=logo)

    def read_request(self, db, path, query):
        user = core.identity(db, self.session())
        # Non-JSON document/export routes must not bypass the restricted workspace.
        outside = re.fullmatch(r'/companies/([a-f0-9-]+)(/.*)', path)
        csv_export = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-dispatch-incident-report[.]csv', path)
        special = outside or csv_export
        if special and not (outside and outside[2]=='/logo'):
            role = core.role_for(db,special[1],user)
            access = master_access.effective(db,special[1],user,role)
            if access['read'] is not None:
                raise core.Problem(403,'profile_read_denied')
        logo = re.fullmatch(r'/companies/([a-f0-9-]+)/logo', path)
        if logo:
            company = logo[1]
            check = partial(self.checked_branding,company,user,logo=True)
            image, content_type = branding.logo(db,company,user,check_branding=check)
            self.send(200, image, content_type)
            return
        export = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-dispatch-incident-report[.]csv', path)
        if export:
            company = export[1]
            role = core.role_for(db, company, user)
            filename, chunks = stock_dispatch_incidents.csv_report(db, company, role, query)
            self.send_headers(200,'text/csv',attachment=filename)
            for chunk in chunks:
                self.wfile.write(chunk)
            return
        unified = re.fullmatch(r'/companies/([a-f0-9-]+)/sales-documents/([a-f0-9-]+)/print', path)
        if unified:
            company, reference = unified.groups()
            role = core.role_for(db, company, user)
            html = sales_documents.document(db,company,user,role,reference,check_branding=partial(self.checked_branding,company,user,role))
            self.send(200,html.encode(),'text/html')
            return
        invoice_day = re.fullmatch(r'/companies/([a-f0-9-]+)/orders/([a-f0-9-]+)/print-with-receipts', path)
        if invoice_day:
            company, order = invoice_day.groups()
            role = core.role_for(db, company, user)
            check = partial(self.checked_branding,company,user,role)
            group = sales_documents.for_child(db,company,'orders',order)
            html = (sales_documents.document(db,company,user,role,group,with_day_summary=True,check_branding=check) if group else print_documents.invoice(db, company, user, role, order, with_day_summary=True, check_branding=check))
            self.send(200, html.encode(), 'text/html')
            return
        printable = re.fullmatch(
            r'/companies/([a-f0-9-]+)/(quotations|orders|returns|customers)/([a-f0-9-]+)/print', path)
        if printable:
            company, kind, reference = printable.groups()
            render = {'quotations':quotations.document, 'orders':print_documents.invoice,
                      'returns':print_documents.sale_return, 'customers':print_documents.statement}[kind]
            role = core.role_for(db, company, user)
            options = {'check_branding':partial(self.checked_branding,company,user,role)}
            if kind == 'customers':
                options['query'] = query
            pilot = self.server.postgres_read_pilot
            if kind == 'quotations' and pilot is not None:
                options['check_quote'] = partial(pilot.quotations,company,user,role,document=True)
            group = sales_documents.for_child(db,company,kind,reference) if kind in ('orders','quotations') else None
            html = (sales_documents.document(db,company,user,role,group,check_branding=options['check_branding']) if group else render(db, company, user, role, reference, **options))
            self.send(200, html.encode(), 'text/html')
            return
        self.json(200, self.read_api(db, user, path, query))

    def read_api(self, db, user, path, query):
        if path == '/api/v1/mobile/status':
            return cloud_connectivity.mobile_status(db, user)
        mobile = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/mobile/field-access', path)
        if mobile:
            return cloud_connectivity.mobile_field_access(db, mobile[1], user)
        if path == '/api/v1/connectivity':
            return cloud_connectivity.connection(db)
        live = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/live-state', path)
        if live:
            return cloud_connectivity.live_state(db, live[1], user, self.session())
        revision = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/outbox-revisions', path)
        if revision:
            return cloud_connectivity.revisions(db, revision[1], user, self.session())
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/event-automation', path)
        if match:
            core.require_master(user)
            if self.server.postgres_read_pilot is not None: raise core.Problem(409,'automation_sqlite_only')
            return automation.state(db,match[1],user)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/access', path)
        if match: return master_access.state(db,match[1],user)
        gated = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)(/.*)?',path)
        if gated:
            company, action = gated.groups()
            role = core.role_for(db,company,user)
            access = master_access.effective(db,company,user,role)
            if action=='/mobile/warehouse':
                return restricted_views.native_warehouse(db,company,user,role,access,query)
            if access['read'] is not None:
                if action is None:
                    return restricted_views.workspace(db,company,role,access)
                view = re.fullmatch(r'/restricted-view/([a-z]+)',action)
                if view:
                    return restricted_views.read(db,company,user,role,view[1],query,access)
                raise core.Problem(403,'profile_read_denied')
            if action and master_access.module_for(action):
                master_access.guard(db,company,user,role,action)

        if gated and action == '/company-control':
            return company_control.snapshot(db, company, user, role)

        if path == '/api/v1/me':
            return {
                'email': user['email'],
                'appearance': appearance.settings(db, user),
                'master': bool(user['master']),
                'companies': core.rows(db, '''SELECT c.id,c.name,m.role FROM companies c JOIN members m
                                               ON c.id=m.company WHERE m.user_id=? ORDER BY c.name''', user['id']),
            }
        if path == '/api/v1/master/companies':
            core.require_master(user)
            return core.rows(db, '''SELECT c.id,c.name,f.version,f.approval,f.fulfillment,
                                    COALESCE(g.required,0) AS location_required, COALESCE(fp.enabled,0) AS automatic_followups
                                    FROM companies c LEFT JOIN followup_policies fp ON fp.company=c.id
                                    LEFT JOIN visit_location_policies g ON g.company=c.id JOIN flows f ON c.id=f.company AND f.version=(SELECT MAX(v.version) FROM flows v
                                                                     WHERE v.company=c.id) ORDER BY c.rowid DESC''')
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/(overview|workspace|configuration-status)', path)
        if match:
            handler = {'overview':master_workspace.overview,'workspace':master_workspace.state,'configuration-status':master_workspace.health}[match[2]]
            return handler(db, match[1], user)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/location-policy', path)
        if match:
            return location.master_policy(db, match[1], user)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/location/sessions', path)
        if match:
            company = match[1]
            return tracking_report.sessions(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/location/sessions/([a-f0-9-]{36})/route', path)
        if match:
            company, session = match.groups()
            return tracking_route.read(db, company, user, core.role_for(db, company, user), session)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/location/sessions/([a-f0-9-]{36})/analysis', path)
        if match:
            company, session = match.groups()
            return visit_intelligence.summary(db, company, user, core.role_for(db, company, user), session)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/customers/([a-f0-9-]+)/tracking-evidence', path)
        if match:
            company, customer = match.groups()
            return visit_intelligence.current_customer_evidence(db, company, user, core.role_for(db, company, user), customer)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/customers/([a-f0-9-]+)/tracking-sites', path)
        if match:
            company, customer = match.groups()
            return location.customer_sites(db, company, user, core.role_for(db, company, user), customer)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/branding', path)
        if match:
            core.require_master(user)
            return self.checked_branding(match[1],user,None,branding.settings(db,match[1]))
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/workflow', path)
        if match:
            company = match[1]
            reference = core.workflow_details(db,company,user)
            pilot = self.server.postgres_read_pilot
            return pilot.workflow(company,user,reference) if pilot is not None else reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/orders/([a-f0-9-]+)/history', path)
        if match:
            company, order = match.groups()
            return core.order_history(db, company, user, core.role_for(db, company, user), order)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/customers/([a-f0-9-]+)/profile', path)
        if match:
            company, customer = match.groups()
            role = core.role_for(db,company,user)
            reference = customer_profiles.workspace(db,company,user,role,customer)
            pilot = self.server.postgres_read_pilot
            return pilot.customer_contact(company,user,role,reference) if pilot is not None else reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/customers/([a-f0-9-]+)/statement', path)
        if match:
            company, customer = match.groups()
            role = core.role_for(db, company, user)
            statement = customer_statements.read(db, company, user, role, customer, query)
            pilot = self.server.postgres_read_pilot
            return pilot.statement(company, user, role, customer, statement) if pilot else statement
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/push/test/([a-f0-9-]{36})', path)
        if match:
            company, test_id = match.groups()
            core.role_for(db, company, user)
            return push_tests.status(db, company, user, self.session(), test_id)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/push', path)
        if match:
            company = match[1]
            core.role_for(db,company,user)
            return web_push.settings(db,company,user,self.session(),self.server.secure_cookies)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/notifications/([0-9]{1,18})', path)
        if match:
            company, event = match.groups()
            role = core.role_for(db,company,user)
            reference = notifications.event(db,company,user,role,int(event))
            if self.server.postgres_read_pilot:
                self.server.postgres_read_pilot.notification_reads(company,user,role,db)
            return reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/notifications', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            reference = notifications.workspace(db,company,user,role,query)
            if self.server.postgres_read_pilot:
                self.server.postgres_read_pilot.notification_reads(company,user,role,db)
            return reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/today', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            core.require_role(role,'rep')
            reference = today.workspace(db,company,user)
            pilot = self.server.postgres_read_pilot
            return pilot.followups(company,user,role,reference,today=True) if pilot is not None else reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/delivery-overview', path)
        if match:
            company = match[1]
            return today.delivery_overview(db, company, core.role_for(db, company, user))
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/delivery-performance', path)
        if match:
            company = match[1]
            return today.delivery_performance(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/delivery-performance/orders', path)
        if match:
            company = match[1]
            return today.delivery_performance_orders(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/financial-wallets/(main|[a-f0-9-]+)/movements', path)
        if match:
            company, wallet = match.groups()
            return financial_wallets.movements(db, company, core.role_for(db, company, user), wallet, query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/financial-wallets', path)
        if match:
            company = match[1]
            return financial_wallets.workspace(db, company, core.role_for(db,company,user))
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/finance-receivables', path)
        if match:
            company = match[1]
            return finance_workspace.workspace(db, company, user, core.role_for(db, company, user))
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/receivables', path)
        if match:
            company = match[1]
            return receivables.workspace(db, company, user, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/followups', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            reference = followups.workspace(db,company,user,role,query)
            pilot = self.server.postgres_read_pilot
            return pilot.followups(company,user,role,reference) if pilot is not None else reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/daily-closing', path)
        if match:
            company = match[1]
            core.role_for(db,company,user)
            raise core.Problem(404,'feature_excluded')
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/field-center', path)
        if match:
            company = match[1]
            return field_center.workspace(db,company,user,core.role_for(db,company,user),query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/field-performance', path)
        if match:
            company = match[1]
            return performance.workspace(db,company,user,core.role_for(db,company,user),query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/field-prospects', path)
        if match:
            company = match[1]
            return {'prospects':growth.prospects(db,company,user,core.role_for(db,company,user))}
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/fieldwork', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            reference = fieldwork.workspace(db,company,user,role,query)
            pilot = self.server.postgres_read_pilot
            return pilot.visit_location(company,user,role,reference) if pilot is not None else reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-custody-counts', path)
        if match:
            company = match[1]
            return inventory_counts.pending_custody(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-custody/([a-f0-9-]+)/products/([a-f0-9-]+)/counts', path)
        if match:
            company, rep, product = match.groups()
            role = core.role_for(db, company, user)
            inventory_counts.custody_scope(db, company, user, role, rep)
            return inventory_counts.workspace(db, company, role, product, query, rep)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/products/([a-f0-9-]+)/inventory-counts', path)
        if match:
            company, product = match.groups()
            return inventory_counts.workspace(db, company, core.role_for(db, company, user), product, query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/products/([a-f0-9-]+)/inventory-ledger', path)
        if match:
            company, product = match.groups()
            role = core.role_for(db, company, user)
            inventory = inventory_ledger.report(db, company, role, product, query, user)
            pilot = self.server.postgres_read_pilot
            return pilot.inventory(company, user, role, product, query, inventory) if pilot else inventory
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-transfers/([a-f0-9-]+)/incidents/([a-f0-9-]+)', path)
        if match:
            company, transfer, incident = match.groups()
            role = core.role_for(db, company, user)
            return stock_dispatch_incidents.detail(db, company, user, role, transfer, incident)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-transfers/([a-f0-9-]+)/incidents', path)
        if match:
            company, transfer = match.groups()
            role = core.role_for(db, company, user)
            return stock_dispatch_incidents.history(db, company, user, role, transfer, query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-transfers/([a-f0-9-]+)', path)
        if match:
            company, transfer = match.groups()
            return stock_custody.history(db, company, user, core.role_for(db, company, user), '', transfer)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-transfers', path)
        if match:
            company = match[1]
            return stock_custody.history(db, company, user, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/inventory-valuation', path)
        if match:
            company = match[1]
            return inventory_valuation.report(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/suppliers/([a-f0-9-]+)/uninvoiced-receipts', path)
        if match:
            company, supplier = match.groups()
            return supplier_accounts.uninvoiced_receipts(db, company, core.role_for(db, company, user), supplier, query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/suppliers/([a-f0-9-]+)/statement', path)
        if match:
            company, supplier = match.groups()
            return supplier_accounts.statement(db, company, core.role_for(db, company, user), supplier, query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/supplier-balances', path)
        if match:
            company = match[1]
            return supplier_accounts.overview(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/purchase-documents', path)
        if match:
            company = match[1]
            return purchase_documents.workspace(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/purchase-orders', path)
        if match:
            company = match[1]
            return purchase_orders.workspace(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/procurement', path)
        if match:
            company = match[1]
            return procurement.workspace(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/item-report', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            reference = item_reports.report(db,company,user,role,query)
            pilot = self.server.postgres_read_pilot
            return pilot.sales_teams(company,user,role,reference,item_report=True) if pilot is not None else reference
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/cash-counts', path)
        if match:
            company = match[1]
            return cash_counts.workspace(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/posting-period', path)
        if match:
            company = match[1]
            return posting_periods.state(db, company, core.role_for(db, company, user))
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/chart-of-accounts', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            result = chart_accounts.report(db,company,role)
            pilot = self.server.postgres_read_pilot
            return pilot.finance(company,user,role,'chart',result) if pilot else result
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/sales-margin', path)
        if match:
            company = match[1]
            return sales_margin.report(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-reconciliation', path)
        if match:
            company = match[1]
            return stock_reconciliation.report(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/reconciliation', path)
        if match:
            company = match[1]
            return reconciliation.report(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/account-ledger', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            result = account_ledger.report(db,company,role,query)
            pilot = self.server.postgres_read_pilot
            return pilot.finance(company,user,role,'ledger',result) if pilot else result
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/trial-balance', path)
        if match:
            company = match[1]
            role = core.role_for(db,company,user)
            result = trial_balance.report(db,company,role,query)
            pilot = self.server.postgres_read_pilot
            return pilot.finance(company,user,role,'trial',result) if pilot else result
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/stock-dispatch-incident-report', path)
        if match:
            company = match[1]
            return stock_dispatch_incidents.report(db, company, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/business-intelligence', path)
        if match:
            company = match[1]
            return business_intelligence.workspace(db,company,user,core.role_for(db,company,user),query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)/reports', path)
        if match:
            company = match[1]
            return reports.report(db, company, user, core.role_for(db, company, user), query)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)', path)
        if match:
            company = match[1]
            role = core.role_for(db, company, user)
            result = workspace(db, company, user, role)
            access = result['access_config']
            if role == 'owner' and access['read'] is None and all(access['modules'].values()):
                result['live_revisions'] = cloud_connectivity.live_projection(db, company, self.session())['revisions']
            pilot = self.server.postgres_read_pilot
            if pilot is not None:
                fields = {key:result[key] for key in ('products','product_categories')}
                result.update(pilot.product_catalog(company,user,role,fields))
                result['branding'] = pilot.company_branding(company,user,role,result['branding'])
                result['teams'] = pilot.sales_teams(company,user,role,result['teams'])
                result['quotations'] = pilot.quotations(company,user,role,result['quotations'])
            return result
        raise core.Problem(404, 'not_found')

    def write_api(self, db, user, path, data):
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/event-automation/(rules|run|rules/([a-f0-9-]+)/disable)', path)
        if match:
            core.require_master(user)
            if self.server.postgres_read_pilot is not None: raise core.Problem(409,'automation_sqlite_only')
            if match[2]=='rules': return automation.create(db,match[1],user,data)
            if match[2]=='run': return automation.run(db,match[1],user,data)
            return automation.disable(db,match[1],user,match[3],data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/access/(draft|publish)',path)
        if match:
            return (master_access.save if match[2]=='draft' else master_access.publish)(db,match[1],user,data)
        if path == '/api/v1/me/appearance':
            return appearance.update(db, user, data)
        if path == '/api/v1/master/companies':
            return core.provision(db, user, data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/workspace/(draft|publish)', path)
        if match:
            handler = master_workspace.save if match[2] == 'draft' else master_workspace.publish
            return handler(db, match[1], user, data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/location-policy', path)
        if match:
            return location.set_policy(db, match[1], user, data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/branding', path)
        if match:
            core.require_master(user)
            return branding.update(db, match[1], user, data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/automatic-followups', path)
        if match:
            core.require_master(user)
            return followups.set_policy(db, match[1], user, data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/visit-location', path)
        if match:
            core.require_master(user)
            return visit_location.set_policy(db, match[1], user, data)
        match = re.fullmatch(r'/api/v1/master/companies/([a-f0-9-]+)/workflow/(draft|publish)', path)
        if match:
            handler = core.save_draft if match[2] == 'draft' else core.publish
            return handler(db, match[1], user, data)
        match = re.fullmatch(r'/api/v1/companies/([a-f0-9-]+)(/.*)', path)
        if not match:
            raise core.Problem(404, 'not_found')
        company, action = match.groups()
        role = core.role_for(db, company, user)
        master_access.guard_command(db,company,user,role,action,data)
        if action == '/location/devices':
            return location.enroll(db, company, user, role, data)
        device = re.fullmatch(r'/location/devices/([a-f0-9-]{36})/revoke', action)
        if device:
            return location.revoke(db, company, user, role, device[1], data)
        if action == '/location/sessions':
            return location.start(db, company, user, role, data, self.headers.get('X-Madar-Device'))
        session = re.fullmatch(r'/location/sessions/([a-f0-9-]{36})/(stop|events)', action)
        if session:
            handler = location.stop if session[2] == 'stop' else location.ingest
            return handler(db, company, user, role, session[1], data, self.headers.get('X-Madar-Device'))
        site = re.fullmatch(r'/customers/([a-f0-9-]+)/tracking-sites', action)
        if site:
            return location.save_site(db, company, user, role, site[1], data)
        period = re.fullmatch(r'/posting-period/(close|reopen)', action)
        if period:
            return posting_periods.change(db, company, user, role, period[1], data)
        account = re.fullmatch(r'/chart-of-accounts/([A-Z_]{1,40})', action)
        if account:
            return chart_accounts.rename(db, company, user, role, account[1], data)
        if action == '/push':
            return web_push.subscribe(db,company,user,self.session(),data,self.server.secure_cookies)
        if action == '/push/test':
            return push_tests.start(db, company, user, self.session(), data, self.server.secure_cookies)
        if action == '/push/unsubscribe':
            return web_push.unsubscribe(db,company,user,data)
        notice = re.fullmatch(r'/notifications/(all|[0-9]{1,18})/read', action)
        if notice:
            if data:
                raise core.Problem(400, 'invalid_inbox_filter')
            event = None if notice[1] == 'all' else int(notice[1])
            return notifications.mark(db,company,user,role,event)
        if action in ('/members', '/customers', '/products'):
            core.require_role(role, 'owner')
            method = {'/members':core.add_member, '/customers':core.add_customer, '/products':core.add_product}[action]
            return method(db, company, user, data)
        review = re.fullmatch(r'/handovers/([a-f0-9-]+)/(approve|reject)', action)
        return_review = re.fullmatch(r'/returns/([a-f0-9-]+)/(approve|reject|receive)', action)
        purchase_schedule = re.fullmatch(r'/purchase-documents/([a-f0-9-]+)/schedule', action)
        purchase_order = re.fullmatch(r'/purchase-orders/([a-f0-9-]+)/(receive|cancel)', action)
        consolidated_invoice = re.fullmatch(r'/suppliers/([a-f0-9-]+)/invoices', action)
        unbilled_return = re.fullmatch(r'/supplier-receipts/([a-f0-9-]+)/unbilled-returns', action)
        supplier_return = re.fullmatch(r'/supplier-receipts/([a-f0-9-]+)/returns', action)
        supplier_invoice = re.fullmatch(r'/supplier-receipts/([a-f0-9-]+)/invoice', action)
        supplier_refund = re.fullmatch(r'/suppliers/([a-f0-9-]+)/refunds', action)
        supplier_payment = re.fullmatch(r'/suppliers/([a-f0-9-]+)/payments', action)
        product_cost = re.fullmatch(r'/products/([a-f0-9-]+)/reference-cost', action)
        custody_count = re.fullmatch(r'/stock-custody/([a-f0-9-]+)/products/([a-f0-9-]+)/counts'
                                     r'(?:/([a-f0-9-]+)/(adjust|close))?', action)
        inventory_review = re.fullmatch(r'/products/([a-f0-9-]+)/inventory-counts/([a-f0-9-]+)/(adjust|close)', action)
        inventory_count = re.fullmatch(r'/products/([a-f0-9-]+)/inventory-counts', action)
        count_review = re.fullmatch(r'/cash-counts/([a-f0-9-]+)/(adjust|close)', action)
        expense_review = re.fullmatch(r'/expenses/([a-f0-9-]+)/(approve|reject)', action)
        plan_review = re.fullmatch(r'/weekly-plans/([a-f0-9-]+)/(submit|approve|revise)', action)
        remove_item = re.fullmatch(r'/weekly-plan-items/([a-f0-9-]+)/remove', action)
        manual_followup = re.fullmatch(r'/followups/([a-f0-9-]+)/(complete|reschedule)', action)
        missed_followup = re.fullmatch(r'/missed-visit-followups/([a-f0-9-]+)/complete', action)
        quote_action = re.fullmatch(r'/quotations/([a-f0-9-]+)/(convert|void)', action)
        product_settings = re.fullmatch(r'/products/([a-f0-9-]+)/settings', action)
        stock_incident = re.fullmatch(r'/stock-transfers/([a-f0-9-]+)/incidents(?:/([a-f0-9-]+)/(approve|dismiss))?', action)
        stock_schedule = re.fullmatch(r'/stock-transfers/([a-f0-9-]+)/schedule', action)
        stock_dispatch = re.fullmatch(r'/stock-transfers/([a-f0-9-]+)/(receive|recover)', action)
        stock_review = re.fullmatch(r'/stock-transfers/([a-f0-9-]+)/(approve|reject)', action)
        if action == '/customers/import/workbook':
            core.require_role(role, 'owner')
            return customer_workbook.inspect(data)
        if action == '/customers/import/preview':
            return customer_profiles.preview_import(db, company, role, data)
        if action == '/customers/import':
            operation = lambda: customer_profiles.import_batch(db,company,user,role,data)
        elif action == '/stock-transfer-settings':
            operation = lambda: stock_custody.configure(db, company, user, role, data)
        elif action == '/stock-transfers/batch':
            operation = lambda: stock_custody.create_batch(db, company, user, role, data)
        elif action == '/stock-transfers':
            operation = lambda: stock_custody.create(db, company, user, role, data)
        elif stock_incident:
            transfer, incident, decision = stock_incident.groups()
            if decision:
                operation = lambda: stock_dispatch_incidents.review(db, company, user, role, transfer, incident, decision, data)
            else:
                operation = lambda: stock_dispatch_incidents.create(db, company, user, role, transfer, data)
        elif stock_schedule:
            operation = lambda: stock_custody.reschedule(db, company, user, role, stock_schedule[1], data)
        elif stock_dispatch:
            operation = lambda: stock_custody.move_dispatch(db, company, user, role, *stock_dispatch.groups(), data)
        elif stock_review:
            operation = lambda: stock_custody.review(db, company, user, role, *stock_review.groups(), data)
        elif action == '/product-categories':
            core.require_role(role,'owner')
            operation = lambda: catalog.create_category(db,company,user,data)
        elif product_settings:
            core.require_role(role,'owner')
            operation = lambda: catalog.update_product(db,company,user,product_settings[1],data)
        elif action == '/commercial-policy':
            operation = lambda: commercial.configure(db,company,user,role,data)
        elif re.fullmatch(r'/products/[a-f0-9-]+/commercial',action):
            operation = lambda: commercial.configure_product(db,company,user,role,action.split('/')[2],data)
        elif re.fullmatch(r'/customers/[a-f0-9-]+/commercial',action):
            operation = lambda: commercial.configure_customer(db,company,user,role,action.split('/')[2],data)
        elif action in ('/sales-documents/orders', '/sales-documents/quotations'):
            operation = lambda: sales_documents.create(db,company,user,role,data,action.split('/')[-1])
        elif action in ('/orders/batch', '/quotations/batch'):
            operation = lambda: sales_batch.create(db, company, user, role, data, action.split('/')[1])
        elif action == '/quotations':
            operation = lambda: quotations.create(db, company, user, role, data)
        elif quote_action:
            group = sales_documents.for_child(db,company,'quotations',quote_action[1])
            operation = (lambda: sales_documents.advance(db,company,user,role,group,quote_action[2],data)) if group else (lambda: quotations.advance(db, company, user, role, *quote_action.groups(), data))
        elif action == '/followups':
            operation = lambda: followups.create(db, company, user, role, data)
        elif manual_followup:
            operation = lambda: followups.update(db, company, user, role, manual_followup[1], manual_followup[2], data)
        elif missed_followup:
            operation = lambda: followups.complete_missed(db, company, user, role, missed_followup[1], data)
        elif action == '/field-performance-policy':
            operation = lambda: performance.configure(db,company,user,role,data)
        elif action == '/field-territories':
            operation = lambda: performance.territory(db,company,user,role,data)
        elif action == '/field-targets':
            operation = lambda: growth.configure(db,company,user,role,data)
        elif action == '/field-prospects':
            operation = lambda: growth.create(db,company,user,role,data)
        elif re.fullmatch(r'/field-prospects/[a-f0-9-]+/followup',action):
            operation = lambda: growth.followup(db,company,user,role,action.split('/')[2],data)
        elif re.fullmatch(r'/field-prospects/[a-f0-9-]+/advance',action):
            operation = lambda: growth.advance(db,company,user,role,action.split('/')[2],data)
        elif action in ('/weekly-plan-items', '/visits'):
            core.require_role(role, 'rep')
            handler = fieldwork.add_item if action == '/weekly-plan-items' else fieldwork.record_visit
            operation = lambda: handler(db, company, user, data)
        elif remove_item:
            core.require_role(role, 'rep')
            if data:
                raise core.Problem(400, 'invalid_plan_fields')
            operation = lambda: fieldwork.remove_item(db, company, user, remove_item[1])
        elif plan_review:
            allowed = ('rep',) if plan_review[2] == 'submit' else ('owner', 'accountant')
            core.require_role(role, *allowed)
            operation = lambda: fieldwork.transition(db, company, user, plan_review[1], plan_review[2], data)
        elif action in ('/sales-teams', '/sales-team-members'):
            core.require_role(role, 'owner')
            handler = teams.create if action == '/sales-teams' else teams.assign
            operation = lambda: handler(db, company, user, data)
        elif action == '/suppliers':
            core.require_role(role, 'owner')
            operation = lambda: procurement.add_supplier(db, company, user, data)
        elif purchase_schedule:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: purchase_documents.reschedule(db, company, user, purchase_schedule[1], data)
        elif action == '/purchase-documents':
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: purchase_documents.create(db, company, user, data)
        elif action == '/purchase-orders':
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: purchase_orders.create(db, company, user, data)
        elif purchase_order:
            core.require_role(role, 'owner', 'accountant')
            handler = purchase_orders.receive if purchase_order[2] == 'receive' else purchase_orders.cancel
            operation = lambda: handler(db, company, user, purchase_order[1], data)
        elif consolidated_invoice:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: supplier_accounts.consolidated_invoice(db, company, user, consolidated_invoice[1], data)
        elif unbilled_return:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: supplier_returns.post_unbilled(db, company, user, unbilled_return[1], data)
        elif supplier_return:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: supplier_returns.post(db, company, user, supplier_return[1], data)
        elif supplier_invoice:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: supplier_accounts.invoice(db, company, user, supplier_invoice[1], data)
        elif supplier_refund:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: supplier_accounts.refund(db, company, user, supplier_refund[1], data)
        elif supplier_payment:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: supplier_accounts.pay(db, company, user, supplier_payment[1], data)
        elif action == '/supplier-receipts':
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: procurement.receive(db, company, user, data)
        elif product_cost:
            core.require_role(role, 'owner')
            operation = lambda: inventory_valuation.set_cost(db, company, user, product_cost[1], data)
        elif custody_count:
            rep, product, count, decision = custody_count.groups()
            inventory_counts.custody_scope(db, company, user, role, rep)
            if decision:
                core.require_role(role, 'owner')
                operation = lambda: inventory_counts.review(db, company, user, product, count, decision, data, rep)
            else:
                operation = lambda: inventory_counts.record(db, company, user, product, data, rep)
        elif inventory_review:
            core.require_role(role, 'owner')
            product, count, decision = inventory_review.groups()
            operation = lambda: inventory_counts.review(db, company, user, product, count, decision, data)
        elif inventory_count:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: inventory_counts.record(db, company, user, inventory_count[1], data)
        elif action in ('/financial-wallets', '/financial-wallets/transfers', '/financial-wallets/receipts',
                        '/financial-wallets/handovers', '/financial-wallets/refunds'):
            handler = {'/financial-wallets':financial_wallets.create,
                       '/financial-wallets/transfers':financial_wallets.transfer,
                       '/financial-wallets/receipts':financial_wallets.receive,
                       '/financial-wallets/handovers':financial_wallets.approve_handover,
                       '/financial-wallets/refunds':financial_wallets.refund}[action]
            operation = lambda: handler(db,company,user,role,data)
        elif action == '/cash-counts':
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: cash_counts.record(db, company, user, role, data)
        elif count_review:
            core.require_role(role, 'owner')
            operation = lambda: cash_counts.review(db, company, user, count_review[1], count_review[2], data)
        elif action == '/expense-categories':
            core.require_role(role, 'owner')
            operation = lambda: expenses.add_category(db, company, user, data)
        elif action == '/expenses':
            operation = lambda: expenses.create(db, company, user, role, data)
        elif expense_review:
            core.require_role(role, 'owner', 'accountant')
            if data:
                raise core.Problem(400, 'invalid_expense_fields')
            decision = 'approved' if expense_review[2] == 'approve' else 'rejected'
            operation = lambda: expenses.review(db, company, user, expense_review[1], decision)
        elif action == '/handovers':
            core.require_role(role, 'rep')
            operation = lambda: treasury.request_handover(db, company, user, data)
        elif review:
            core.require_role(role, 'owner', 'accountant')
            if data:
                raise core.Problem(400, 'invalid_handover_fields')
            operation = lambda: treasury.review_handover(db, company, user, review[1],
                                                         'approved' if review[2] == 'approve' else 'rejected')
        elif return_review:
            core.require_role(role, 'owner', 'accountant')
            operation = lambda: sales_returns.advance(db, company, user, return_review[1], return_review[2], data)
        elif action == '/orders':
            operation = lambda: core.create_order(db, company, user, role, data)
        else:
            customer = re.fullmatch(r'/customers/([a-f0-9-]+)/(receipts|refunds|profile)', action)
            if customer:
                core.permitted_customer(db, company, user, role, customer[1])
                if customer[2] == 'profile':
                    core.require_role(role, 'owner', 'accountant')
                    operation = lambda: customer_profiles.update_contact(db, company, user, customer[1], data)
                elif customer[2] == 'refunds':
                    core.require_role(role, 'owner', 'accountant')
                    operation = lambda: treasury.refund_customer(db, company, user, customer[1], data)
                else:
                    operation = lambda: core.receive(db, company, user, role, customer[1], data)
            else:
                order = re.fullmatch(r'/orders/([a-f0-9-]+)/(approve|ready|ship|deliver|cancel|returns|delivery-schedule)', action)
                if not order:
                    raise core.Problem(404, 'not_found')
                sale = core.permitted_order(db, company, user, role, order[1])
                group = sales_documents.for_child(db,company,'orders',order[1])
                if group and order[2] != 'returns':
                    operation = lambda: sales_documents.advance(db,company,user,role,group,order[2],data)
                elif order[2] == 'returns':
                    operation = lambda: sales_returns.request_return(db, company, user, sale, data)
                elif order[2] == 'approve':
                    core.require_role(role, 'owner', 'accountant')
                    operation = lambda: core.approve_order(db, company, user, role, order[1])
                elif order[2] == 'deliver':
                    operation = lambda: core.deliver_order(db, company, user, role, sale, data)
                elif order[2] == 'delivery-schedule':
                    core.require_role(role, 'owner', 'accountant')
                    operation = lambda: core.reschedule_delivery(db, company, user, role, sale, data)
                else:
                    roles = core.FULFILLMENT[order[2]][1] if order[2] != 'cancel' else ('owner',)
                    core.require_role(role, *roles)
                    operation = lambda: core.advance_order(db, company, user, role, order[1], order[2])
        intent = {key:value for key,value in data.items() if key != 'location'} if action == '/visits' else data
        return core.command(db, company, user, self.headers.get('Idempotency-Key'), action, intent, operation)

    def do_GET(self):
        self.handle_request('GET')

    def do_POST(self):
        self.handle_request('POST')


def configured_origin(value, bind):
    local = bind in ('127.0.0.1','localhost')
    if value is None:
        if not local:
            raise ValueError('Outside loopback, specify an HTTPS public origin.')
        return None
    try:
        url = urlsplit(value)
        host = url.hostname or ''
        port = url.port
        if (url.scheme not in ('http','https') or (not local and url.scheme != 'https')
                or not re.fullmatch(r'[a-z0-9.-]+', host)
                or url.username is not None or url.password is not None
                or url.path not in ('','/') or url.query or url.fragment or not re.fullmatch(r'[a-z0-9.:-]+', url.netloc, re.I)
                or port == 0):
            raise ValueError()
    except ValueError:
        raise ValueError('Set a valid public origin, for example https://madar.example.com.') from None
    default_port = 443 if url.scheme == 'https' else 80
    suffix = f':{port}' if port is not None and port != default_port else ''
    return f'{url.scheme}://{host}{suffix}'


class MadarServer(ThreadingHTTPServer):
    def serve_forever(self, poll_interval=0.5):
        stop = Event()
        workers=[]
        if self.postgres_runtime is not None:
            runtime=self.postgres_runtime
            if os.environ.get('MADAR_STAGING_DISPATCH_OVERDUE')=='1':
                scoped=getattr(runtime,'dispatch_overdue_worker',None)
                if scoped is not None:
                    workers.append(Thread(target=scoped.run,args=(stop,),
                                          name='madar-pg-staging-dispatch-overdue',daemon=True))
                else:
                    logging.warning('Scoped overdue worker configuration required; shared connection not used')
            if self.native_push_transport is not None:
                from madar import postgres_native_push
                workers.append(Thread(target=postgres_native_push.run,
                    args=(runtime.dsn,runtime.schema,self.native_push_transport,stop),
                    name='madar-pg-staging-native-push',daemon=True))
            gateway=self.blanca_pilot
            if (gateway is not None and gateway.finance_enabled and
                    os.environ.get('MADAR_STAGING_AFFILIATE_AUTO')=='1'):
                from madar import postgres_affiliate_finance
                workers.append(Thread(target=postgres_affiliate_finance.run_automatic,
                    args=(gateway.finance_writer,gateway.company,stop),name='madar-pg-staging-affiliate',daemon=True))
        else:
            workers.append(Thread(target=dispatch_overdue.run,args=(self.database,stop),name='madar-dispatch-overdue',daemon=True))
        for worker in workers:worker.start()
        try:
            super().serve_forever(poll_interval)
        finally:
            stop.set()
            for worker in workers:worker.join()


def make_server(database, port, *, bind='127.0.0.1', public_origin=None, postgres_read_config=None,
                blanca_pilot=None, postgres_staging_schema=None, postgres_staging_account_read_config=None,
                postgres_staging_auth_config=None, postgres_staging_receipt_write_config=None,
                postgres_staging_sales_write_config=None, postgres_staging_workspace_read_config=None,
                postgres_staging_platform_read_config=None, postgres_staging_overdue_worker_config=None):
    environment = os.environ.get('MADAR_ENV', 'development')
    cloud_connectivity.require_runtime(environment, engine=os.environ.get('MADAR_DATABASE_ENGINE', 'sqlite'),
                                       pilot=postgres_read_config is not None)
    postgres_runtime = None
    if (postgres_staging_schema is None and (postgres_staging_account_read_config is not None
                                            or postgres_staging_auth_config is not None
                                            or postgres_staging_receipt_write_config is not None
                                            or postgres_staging_sales_write_config is not None
                                            or postgres_staging_workspace_read_config is not None
                                            or postgres_staging_platform_read_config is not None
                                            or postgres_staging_overdue_worker_config is not None)):
        raise ValueError('Dedicated PostgreSQL credentials require PostgreSQL HTTP staging.')
    if postgres_staging_schema is not None:
        if blanca_pilot is not None and (not isinstance(blanca_pilot,blanca_gateway.BlancaGateway) or not blanca_pilot.current_snapshot):
            raise ValueError('Only the explicit C14 BLANCA pilot can share the PostgreSQL staging runtime.')
        if (environment != 'test' or bind != '127.0.0.1' or public_origin is not None
                or postgres_read_config is not None):
            raise ValueError('PostgreSQL HTTP staging requires a test-only loopback server without other pilots.')
        try:
            from madar.postgres_http import StagingRuntime
        except ModuleNotFoundError as error:
            if error.name != 'psycopg':
                raise
            raise ValueError('Install the optional PostgreSQL driver for HTTP staging.') from None
        postgres_runtime = StagingRuntime(postgres_staging_schema, postgres_staging_account_read_config,
                                          postgres_staging_auth_config, postgres_staging_receipt_write_config,
                                          postgres_staging_sales_write_config,
                                          workspace_read_config=postgres_staging_workspace_read_config,
                                          platform_read_config=postgres_staging_platform_read_config,
                                          overdue_worker_config=postgres_staging_overdue_worker_config)
        if blanca_pilot is not None:
            if (not isinstance(blanca_pilot,blanca_gateway.BlancaGateway) or not blanca_pilot.current_snapshot
                    or blanca_pilot.schema!=postgres_runtime.schema or blanca_pilot.dsn!=postgres_runtime.dsn
                    or postgres_runtime.sales_writer is None or blanca_pilot.company not in postgres_runtime.sales_writer.dsns):
                raise ValueError('BLANCA must use the same isolated C14 database and verified company writer.')
            postgres_runtime.blanca_company=blanca_pilot.company
            blanca_pilot.finance_writer=postgres_runtime.sales_writer
    if isinstance(blanca_pilot,blanca_gateway.BlancaGateway) and blanca_pilot.current_snapshot and postgres_runtime is None:
        raise ValueError('C14 BLANCA requires the same PostgreSQL staging HTTP runtime.')
    if blanca_pilot is not None and (os.environ.get('MADAR_ENV')!='test' or bind!='127.0.0.1' or public_origin is not None):
        raise ValueError('BLANCA pilot is test-only and loopback-only.')
    pilot = None
    if postgres_read_config is not None:
        if bind != '127.0.0.1' or public_origin is not None:
            raise ValueError('The PostgreSQL read pilot requires a local loopback server.')
        try:
            from madar.postgres_read import SalesReadPilot
        except ModuleNotFoundError as error:
            if error.name != 'psycopg':
                raise
            raise ValueError('Install the optional PostgreSQL driver for the read pilot.') from None
        pilot = SalesReadPilot.load(postgres_read_config)
    origin = configured_origin(public_origin, bind)
    native_push_transport=None
    if os.environ.get('MADAR_STAGING_NATIVE_FCM_PILOT')=='yes':
        if postgres_runtime is None:
            raise ValueError('Native FCM pilot requires isolated PostgreSQL HTTP staging.')
        from madar import postgres_native_push
        native_push_transport=postgres_native_push.configured_transport(postgres_runtime.dsn,postgres_runtime.schema)
    if postgres_runtime is None:
        core.initialize(database)
    server = MadarServer((bind, port), Handler)
    server.database = database if postgres_runtime is None else None
    server.postgres_runtime = postgres_runtime
    server.native_push_transport = native_push_transport
    server.postgres_read_pilot = pilot
    server.blanca_pilot = blanca_pilot
    server.origin = origin or f'http://{bind}:{server.server_port}'
    server.secure_cookies = server.origin.startswith('https://')
    return server


def main():
    parser = argparse.ArgumentParser(description='MADAR server')
    parser.add_argument('--database', default=os.environ.get('MADAR_DATABASE','madar.sqlite3'))
    parser.add_argument('--port', default=os.environ.get('MADAR_PORT','8000'), type=int)
    parser.add_argument('--bind', default=os.environ.get('MADAR_BIND','127.0.0.1'))
    parser.add_argument('--public-origin', default=os.environ.get('MADAR_PUBLIC_ORIGIN'))
    parser.add_argument('--create-master', metavar='EMAIL')
    parser.add_argument('--postgres-read-pilot-config', metavar='PRIVATE_JSON',
                        help='Enable the isolated PostgreSQL read pilot on loopback only.')
    parser.add_argument('--postgres-staging-schema', metavar='SCHEMA',
                        help='Run the PostgreSQL-only HTTP rehearsal on a disposable C14 schema.')
    parser.add_argument('--postgres-staging-account-read-config', metavar='PRIVATE_JSON',
                        help='Use dedicated company-bound logins for customer account, statement and print reads.')
    parser.add_argument('--postgres-staging-workspace-read-config', metavar='PRIVATE_JSON',
                        help='Use dedicated company-bound logins for staff customer, order and statement projections.')
    parser.add_argument('--postgres-staging-platform-read-config', metavar='PRIVATE_JSON',
                        help='Use a dedicated read-only login for the staging platform directory and configuration.')
    parser.add_argument('--postgres-staging-overdue-worker-config', metavar='PRIVATE_JSON',
                        help='Use dedicated company-bound logins for the staging overdue dispatch worker.')
    parser.add_argument('--postgres-staging-auth-config', metavar='PRIVATE_JSON',
                        help='Separate PostgreSQL authentication and session permissions in staging.')
    parser.add_argument('--postgres-staging-receipt-write-config', metavar='PRIVATE_JSON',
                        help='Use company-bound PostgreSQL credentials for independent customer receipts.')
    parser.add_argument('--postgres-staging-sales-write-config', metavar='PRIVATE_JSON',
                        help='Use company-bound PostgreSQL credentials for staff order creation and fulfillment.')
    args = parser.parse_args()
    if args.create_master:
        if (args.postgres_staging_schema is not None or args.postgres_staging_account_read_config is not None
                or args.postgres_staging_auth_config is not None
                or args.postgres_staging_receipt_write_config is not None
                or args.postgres_staging_sales_write_config is not None
                or args.postgres_staging_workspace_read_config is not None
                or args.postgres_staging_platform_read_config is not None
                or args.postgres_staging_overdue_worker_config is not None):
            parser.error('--create-master is unavailable in PostgreSQL HTTP staging.')
        try:
            cloud_connectivity.require_runtime(os.environ.get('MADAR_ENV', 'development'),
                                               engine=os.environ.get('MADAR_DATABASE_ENGINE', 'sqlite'))
        except ValueError as error:
            parser.exit(1, str(error) + '\n')
        core.initialize(args.database)
        password = getpass.getpass('Master password (12+ characters): ')
        try:
            with closing(core.connect(args.database)) as db, core.write(db):
                core.new_user(db, {'email': args.create_master, 'password': password}, master=True)
        except core.Problem as error:
            parser.exit(1, error.code + '\n')
        print('Master account created.')
        return
    try:
        server = make_server(args.database, args.port, bind=args.bind, public_origin=args.public_origin,
                             postgres_read_config=args.postgres_read_pilot_config,
                             postgres_staging_schema=args.postgres_staging_schema,
                             postgres_staging_account_read_config=args.postgres_staging_account_read_config,
                             postgres_staging_auth_config=args.postgres_staging_auth_config,
                             postgres_staging_receipt_write_config=args.postgres_staging_receipt_write_config,
                             postgres_staging_sales_write_config=args.postgres_staging_sales_write_config,
                             postgres_staging_workspace_read_config=args.postgres_staging_workspace_read_config,
                             postgres_staging_platform_read_config=args.postgres_staging_platform_read_config,
                             postgres_staging_overdue_worker_config=args.postgres_staging_overdue_worker_config)
    except ValueError as error:
        parser.exit(1, str(error) + '\n')
    with server:
        print(server.origin, flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
