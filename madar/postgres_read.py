"""Guarded PostgreSQL reads for an explicitly configured synthetic HTTP pilot."""

import json
import logging
import re
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from madar import commercial, core, customer_profiles, postgres_contacts, postgres_branding, postgres_finance_reports, postgres_followups, postgres_location, postgres_notification_reads, postgres_product_catalog, postgres_quotations, postgres_storage as postgres, postgres_teams, postgres_tenant as tenant, postgres_workflow, reports


def _company_id(value):
    try:
        return str(UUID(value)) == value
    except (TypeError, ValueError, AttributeError):
        return False


def _unavailable():
    return core.Problem(503, 'postgres_pilot_unavailable')


def _match(actual, expected):
    if actual != expected:
        raise core.Problem(503, 'postgres_pilot_mismatch')


def _utc(value):
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


class SalesReadPilot:
    def __init__(self, schema, companies):
        self.schema = schema
        self.companies = dict(companies)

    @classmethod
    def load(cls, filename):
        try:
            settings = json.loads(Path(filename).read_text(encoding='utf-8'))
            if not isinstance(settings, dict) or set(settings) != {'schema', 'companies'}:
                raise ValueError()
            schema, companies = settings['schema'], settings['companies']
            if not isinstance(schema, str) or not re.fullmatch(r'madar_pilot_[a-z0-9_]{1,50}', schema):
                raise ValueError()
            if (not isinstance(companies, dict) or not companies
                    or any(not _company_id(key) or not isinstance(dsn, str) or not dsn.strip()
                           for key, dsn in companies.items())):
                raise ValueError()
        except (ValueError, OSError):
            raise ValueError('Invalid PostgreSQL read-pilot configuration file.') from None
        return cls(schema, companies)

    @contextmanager
    def _read(self, company, user, role):
        try:
            with closing(postgres.connect(self.companies[company], self.schema)) as db:
                db.execute("SET statement_timeout = '5s'")
                with tenant.tenant_transaction(db, self.schema, company):
                    active = postgres.one(db, """
                        SELECT row_security_active('customers') AND row_security_active('members')
                           AND row_security_active('products') AND row_security_active('journal')
                           AND row_security_active('orders') AND row_security_active('receipts')
                           AND COALESCE(row_security_active(to_regclass('sales_returns')),true)
                           AND COALESCE(row_security_active(to_regclass('customer_refunds')),true)
                           AND COALESCE(row_security_active(to_regclass('cash_handovers')),true)
                           AND COALESCE(row_security_active(to_regclass('expenses')),true)
                           AND COALESCE(row_security_active(to_regclass('expense_categories')),true)
                           AND COALESCE(row_security_active(to_regclass('suppliers')),true)
                           AND COALESCE(row_security_active(to_regclass('supplier_receipts')),true)
                           AND COALESCE(row_security_active(to_regclass('supplier_invoices')),true)
                           AND COALESCE(row_security_active(to_regclass('supplier_invoice_receipts')),true)
                           AND COALESCE(row_security_active(to_regclass('supplier_payments')),true)
                           AND COALESCE(row_security_active(to_regclass('supplier_returns')),true)
                           AND COALESCE(row_security_active(to_regclass('unbilled_supplier_returns')),true)
                           AND COALESCE(row_security_active(to_regclass('supplier_refunds')),true)
                           AND COALESCE(row_security_active(to_regclass('inventory_counts')),true)
                           AND COALESCE(row_security_active(to_regclass('inventory_count_reviews')),true)
                           AND COALESCE(row_security_active(to_regclass('cash_counts')),true)
                           AND COALESCE(row_security_active(to_regclass('cash_count_reviews')),true)
                           AND COALESCE(row_security_active(to_regclass('posting_period_locks')),true)
                           AND COALESCE(row_security_active(to_regclass('stock_custody')),true)
                           AND COALESCE(row_security_active(to_regclass('stock_transfers')),true)
                           AND COALESCE(row_security_active(to_regclass('stock_dispatches')),true)
                           AND COALESCE(row_security_active(to_regclass('stock_dispatch_movements')),true)
                           AND COALESCE(row_security_active(to_regclass('stock_dispatch_incidents')),true)
                           AND COALESCE(row_security_active(to_regclass('stock_dispatch_overdue_alerts')),true)
                           AND COALESCE(row_security_active(to_regclass('company_account_names')),true)
                           AND COALESCE(row_security_active(to_regclass('product_categories')),true)
                           AND COALESCE(row_security_active(to_regclass('product_settings')),true)
                           AND COALESCE(row_security_active(to_regclass('company_branding')),true)
                           AND COALESCE(row_security_active(to_regclass('workflow_drafts')),true)
                           AND COALESCE(row_security_active(to_regclass('sales_teams')),true)
                           AND COALESCE(row_security_active(to_regclass('sales_team_members')),true)
                           AND COALESCE(row_security_active(to_regclass('order_sales_teams')),true)
                           AND COALESCE(row_security_active(to_regclass('customer_contacts')),true)
                           AND COALESCE(row_security_active(to_regclass('weekly_plans')),true)
                           AND COALESCE(row_security_active(to_regclass('plan_items')),true)
                           AND COALESCE(row_security_active(to_regclass('visits')),true)
                           AND COALESCE(row_security_active(to_regclass('followup_policies')),true)
                           AND COALESCE(row_security_active(to_regclass('customer_followups')),true)
                           AND COALESCE(row_security_active(to_regclass('customer_visit_sites')),true)
                           AND COALESCE(row_security_active(to_regclass('visit_location_policies')),true)
                           AND COALESCE(row_security_active(to_regclass('visit_location_checks')),true)
                           AND COALESCE(row_security_active(to_regclass('quotations')),true)
                           AND COALESCE(row_security_active(to_regclass('notification_reads')),true) AS enabled
                    """)
                    if not active['enabled']:
                        raise _unavailable()
                    if role is None:
                        core.require_master(user)
                    else:
                        _match(postgres.one(db, 'SELECT role FROM members WHERE company=%s AND user_id=%s',
                                            company, user['id']), {'role': role})
                    yield db
        except postgres.DatabaseError as error:
            logging.warning('PostgreSQL read pilot failed (%s)', postgres.error_kind(error))
            raise _unavailable() from None
        except (PermissionError, ValueError):
            raise _unavailable() from None

    def statement(self, company, user, role, customer, reference):
        if company not in self.companies:
            return reference
        with self._read(company, user, role) as db:
            actual_customer = postgres.one(db, 'SELECT id,name,rep FROM customers WHERE company=%s AND id=%s',
                                           company, customer)
            _match(actual_customer, reference['customer'])
            period = reference.get('period')
            if period is None:
                rows = postgres.rows(db, """
                    SELECT ref,kind,debit,credit,posted_at,
                           SUM(debit-credit) OVER (ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS balance
                      FROM sales_account_entries
                     WHERE company=%s AND customer=%s ORDER BY source_sequence
                """, company, customer)
                opening = 0
            else:
                _, _, start, end = reports.cairo_period({'from': period['from'], 'to': period['to']})
                summary = postgres.one(db, """
                    SELECT COALESCE(SUM(debit-credit) FILTER (WHERE posted_at<%s::timestamptz),0) AS opening,
                           COUNT(*) FILTER (WHERE posted_at IS NULL) AS undated
                      FROM sales_account_entries WHERE company=%s AND customer=%s
                """, start, company, customer)
                opening = None if summary['undated'] else int(summary['opening'])
                _match((opening, summary['undated']), (period['opening'], period['undated']))
                rows = postgres.rows(db, """
                    SELECT ref,kind,debit,credit,posted_at,
                           %s::numeric + SUM(debit-credit) OVER (
                               ORDER BY posted_at,source_sequence ROWS UNBOUNDED PRECEDING) AS balance
                      FROM sales_account_entries
                     WHERE company=%s AND customer=%s
                       AND posted_at >= %s::timestamptz AND posted_at < %s::timestamptz
                     ORDER BY posted_at,source_sequence
                """, opening, company, customer, start, end)
            entries = []
            _match(len(rows), len(reference['entries']))
            for entry, prior in zip(rows, reference['entries'], strict=True):
                _match(entry['posted_at'], _utc(prior['posted_at']))
                entry['posted_at'] = prior['posted_at']
                if entry['balance'] is not None:
                    entry['balance'] = int(entry['balance'])
                _match(entry, prior)
                entries.append(entry)
            balance = entries[-1]['balance'] if entries else opening
            _match(balance, reference['balance'])
            return {**reference, 'customer': actual_customer, 'entries': entries, 'balance': balance}

    def finance(self, company, user, role, report, reference):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('sales_ledger_journal') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            if report == 'chart':
                actual = {'accounts':postgres_finance_reports.chart(db,company)}
            elif report == 'trial':
                actual = postgres_finance_reports.trial_report(db,company,reference)
            else:
                actual = postgres_finance_reports.ledger_report(db,company,reference)
                _match(len(actual['entries']),len(reference['entries']))
                for entry,original in zip(actual['entries'],reference['entries']):
                    _match(entry['posted_at'],_utc(original['posted_at']))
                    entry['posted_at'] = original['posted_at']
            _match(actual,reference)
            return actual

    def product_catalog(self, company, user, role, reference):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('product_settings') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            actual = postgres_product_catalog.projection(db,company,rep=user['id'] if role == 'rep' else None)
            if not postgres.one(db, "SELECT to_regclass('commercial_products') IS NOT NULL AS enabled")['enabled']:
                defaults = commercial.DEFAULT_PRODUCT_SETTINGS
                for product in actual['products']:
                    product.update(pack_size=defaults['pack_size'],
                                   wholesale_price=defaults['wholesale_price'],
                                   retail_price=defaults['retail_price'],
                                   commercial_revision=defaults['revision'])
            _match(actual,reference)
            return actual

    def company_branding(self, company, user, role, reference, *, logo=False):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('company_branding') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            actual = postgres_branding.asset(db,company) if logo else postgres_branding.settings(db,company)
            _match(actual,reference)
            return actual

    def workflow(self, company, user, reference):
        core.require_master(user)
        if company not in self.companies:
            return reference
        with self._read(company,user,None) as db:
            enabled = postgres.one(db,"SELECT to_regclass('workflow_drafts') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            _match(postgres_workflow.normalize(postgres_workflow.state(db,company)),
                   postgres_workflow.normalize(reference))
            return reference

    def sales_teams(self, company, user, role, reference, *, item_report=False):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('sales_teams') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            if item_report:
                rep = user['id'] if role=='rep' else None
                return_value = postgres_teams.item_report(db,company,rep,reference)
                _match(return_value,reference)
                return return_value
            _match(postgres_teams.workspace(db,company,role),postgres_teams.ordered_workspace(reference))
            return reference

    def customer_contact(self, company, user, role, reference):
        if company not in self.companies:
            return reference
        customer = reference['account']['customer']
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('customer_contacts') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            actual = postgres_contacts.profile_contact(db,company,customer['id'],customer['rep'])
            _match(actual,{key:reference['contact'][key] for key in postgres_contacts.FIELDS})
            if postgres.one(db,"SELECT to_regclass('visit_location_policies') IS NOT NULL AS enabled")['enabled']:
                rep = user['id'] if role=='rep' else None
                visits = postgres_location.read_visits(db,company,rep,customer=customer['id'])
                _match(visits,postgres_location.visible_fields(reference['visits']))
            if postgres.one(db,"SELECT to_regclass('quotations') IS NOT NULL AS enabled")['enabled']:
                rep = user['id'] if role=='rep' else None
                quotes = postgres_quotations.workspace(db,company,rep,customer=customer['id'],limit=customer_profiles.FEED_LIMIT)
                _match(quotes,reference['quotations'])
            return {**reference,'contact':{**reference['contact'],**actual}}

    def followups(self, company, user, role, reference, *, today=False):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('customer_followups') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            rep = user['id'] if role=='rep' else None
            if today:
                actual = postgres_followups.today_fields(db,company,rep,reference['date'])
                _match(actual,{key:reference[key] for key in actual})
            else:
                actual = postgres_followups.workspace(db,company,rep,reference['today'],reference['status'])
                _match(postgres_followups.normalize_listing(actual),postgres_followups.normalize_listing(reference))
            return reference

    def visit_location(self, company, user, role, reference):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('visit_location_policies') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            rep = user['id'] if role=='rep' else None
            _match(postgres_location.required(db,company),reference['location_required'])
            visits = postgres_location.read_visits(db,company,rep,week=reference['week'],end=reference['end'])
            _match(visits,postgres_location.visible_fields(reference['visits']))
            return reference

    def notification_reads(self, company, user, role, source):
        if company not in self.companies or role is None:
            return
        with self._read(company,user,role) as db:
            if postgres.one(db,"SELECT to_regclass('notification_reads') IS NOT NULL AS enabled")['enabled']:
                db.execute("SELECT pg_catalog.set_config('madar.notification_user',%s,true)", (user['id'],))
                _match(postgres_notification_reads.markers(db,company,user['id'],postgres=True),
                       postgres_notification_reads.markers(source,company,user['id']))

    def quotations(self, company, user, role, reference, *, document=False):
        if company not in self.companies:
            return reference
        with self._read(company,user,role) as db:
            enabled = postgres.one(db,"SELECT to_regclass('quotations') IS NOT NULL AS enabled")['enabled']
            if not enabled:
                return reference
            rep = user['id'] if role=='rep' else None
            if document:
                rows = postgres_quotations.read_quotes(db,company,rep,quote_id=reference['id'])
                _match(rows,[reference])
            else:
                _match(postgres_quotations.workspace(db,company,rep),reference)
            return reference

    def inventory(self, company, user, role, product, query, reference):
        if company not in self.companies:
            return reference
        # The legacy report has already validated the filter and the user's location scope.
        if reports.query_fields(query, ('from', 'to', 'page', 'location')).get('location', 'all') != 'all':
            return reference
        with self._read(company, user, role) as db:
            in_transit = 0
            if postgres.one(db,"SELECT to_regclass('sales_stock_transit_check') IS NOT NULL AS enabled")['enabled']:
                position = postgres.one(db, 'SELECT qty FROM sales_stock_transit_check WHERE company=%s AND product=%s',
                                        company,product)
                in_transit = int(position['qty']) if position else 0
            _match(reference['in_transit'],in_transit)
            row = postgres.one(db, """
                SELECT p.name,p.stock,p.reserved,s.stock AS reconstructed,s.reserved AS reconstructed_reserved
                  FROM products p JOIN sales_stock_check s ON s.company=p.company AND s.id=p.id
                 WHERE p.company=%s AND p.id=%s
            """, company, product)
            if row is None:
                raise core.Problem(503, 'postgres_pilot_mismatch')
            _match((row['stock'], row['reserved']), (row['reconstructed'], row['reconstructed_reserved']))
            _match(row['name'], reference['product']['name'])
            current = {'stock': row['stock'], 'reserved': row['reserved'], 'available': row['stock'] - row['reserved'] - in_transit}
            _match(current, reference['current'])
            return {**reference, 'current': current}
