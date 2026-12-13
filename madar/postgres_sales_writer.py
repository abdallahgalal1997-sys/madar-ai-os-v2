"""Company-bound staff order writes for disposable PostgreSQL."""
import argparse
import os
from contextlib import closing, contextmanager
from functools import partial

from psycopg import sql

from madar import core, postgres_receipt_writer as receipts, postgres_storage as pg
from madar import postgres_tenant, postgres_transactions as transactions
from madar.postgres_inventory_counts import REVISION
from madar.postgres_account_reader import load_company_dsns


READ = {
    'location_devices': ('company','id','rep','credential_hash','revoked_at'),
    'tracking_sessions': ('company','id','rep','device','policy_version','started_at','expires_at','ended_at'),
    'location_events': ('company','id','session','captured_at','received_at','elapsed_ms','kind','latitude','longitude','accuracy','mock'),
    'field_performance_policies': ('company','scope','week','sales','collections','customers','commission_bps','bonus'),
    'field_territories': ('company','id','name','rep'),
    'notification_reads': ('company','user_id','event_id','read_at'),
    'automation_runs': ('company','followup','result'),
    'stock_dispatch_overdue_alerts': ('company','event_id','transfer','schedule_revision'),
    'weekly_plans': ('company','id','rep','week','status','review_note'),
    'plan_items': ('company','id','plan','customer','visit_date'),
    'visits': ('company','id','rep','customer','plan_item','notes','visit_date','created','source_sequence'),
    'followup_policies': ('company','enabled'),
    'customer_followups': ('company','id','customer','actor','due_date','reason','note','source','plan_item','created','completed_at','completed_by','outcome'),
    'visit_location_policies': ('company','required'),
    'customer_visit_sites': ('company','customer','first_visit','latitude','longitude'),
    'visit_location_checks': ('company','visit','distance','accuracy'),
    'field_target_defaults': ('company','week','target'),
    'field_target_overrides': ('company','rep','week','target'),
    'field_prospects': ('company','id','rep','name','region','phone','note','status','customer','created','updated','phase','next_followup','followup_note','loss_reason','latitude','longitude','accuracy','location_at','proposal'),
    'customer_tracking_sites': ('company','customer','id','version','label','latitude','longitude','active','reason','actor','changed_at'),
    'location_policies': ('company','version','settings'),
    'workspace_releases': ('company','version','config'),
    'customer_contacts': ('company','customer','phone','address','revision'),
    'product_categories': ('company','id','name'),
    'inventory_openings': ('company','product','quantity'),
    'operating_accounts': ('code','standard_name','category','normal_side','display_order'),
    'company_account_names': ('company','account','display_name','revision'),
    'cash_handovers': ('company','id','rep','amount','status','reviewed_by'),
    'expenses': ('company','id','actor','amount','source','status','reviewed_by'),
    'expense_categories': ('company','id','name','parent'),
    'sales_custody_check': ('company','rep','custody','pending'),
    'cash_counts': ('company','id','actor','expected','counted','journal_revision','source_sequence'),
    'cash_count_reviews': ('company','count_id','reviewer','decision'),
    'posting_period_locks': ('company','closed_through','cutoff_utc','revision','reason','changed_by','changed_at'),
    'suppliers': ('company','id','name'),
    'supplier_receipts': ('company','id','supplier','product','actor','qty','unit_cost'),
    'supplier_invoices': ('company','receipt','actor','amount','invoice_ref','created'),
    'supplier_invoice_receipts': ('company','receipt','invoice_receipt'),
    'supplier_returns': ('company','id','receipt','actor','qty','amount','credit_ref','created'),
    'unbilled_supplier_returns': ('company','id','receipt','actor','qty'),
    'sales_purchase_receipt_check': ('company','id','invoiceable_qty','remaining_qty','unbilled_returned','billed_returned'),
    'supplier_payments': ('company','id','supplier','actor','amount','note','created'),
    'supplier_refunds': ('company','id','supplier','actor','amount','note','created'),
    'financial_wallets': ('company','id','name','kind'),
    'financial_allocations': ('company','id','source','destination','amount','actor','receipt'),
    'sales_supplier_return_check': ('company','receipt','qty','state'),
    'purchase_orders': ('company','id','supplier','product','actor','qty','note','created','cancelled_at','cancel_reason','expected_on','schedule_revision'),
    'purchase_order_receipts': ('company','purchase_order','receipt'),
    'purchase_documents': ('company','id','supplier','actor','note','created','expected_on','schedule_revision'),
    'purchase_document_lines': ('company','document','order_id','line_no'),
    'inventory_counts': ('company','id','product','actor','expected','counted','movement_revision','stock_rep','source_sequence'),
    'inventory_count_reviews': ('company','count_id','reviewer','decision','source_sequence'),
    'customers': ('name',),
    'flows': ('company','version','approval','fulfillment'),
    'products': ('company','id','name','price','stock','reserved'),
    'product_settings': ('company','product','category','active','revision'),
    'product_reference_costs': ('company','product','unit_cost','revision'),
    'commercial_customers': ('company','customer','price_tier'),
    'commercial_policies': ('company','rep_discount_bps','rep_bonus_bps'),
    'commercial_products': ('company','product','pack_size','wholesale_price','retail_price','revision'),
    'orders': ('version','stock_rep','source_sequence'),
    'moves': ('company','source_sequence'),
    'stock_custody': ('company','product','rep','stock','reserved'),
    'stock_transfer_settings': ('company','approval'),
    'stock_transfers': ('company','id','product','rep','direction','qty','status','actor','reviewer',
                        'created','reviewed_at','expected_on','schedule_revision','source_sequence'),
    'stock_dispatches': ('company','transfer'),
    'stock_dispatch_movements': ('company','id','transfer','kind','qty','actor','source_sequence'),
    'stock_dispatch_incidents': ('company','id','transfer','qty','status','settled_qty','reporter','reviewer','source_sequence'),
    'sales_dispatch_progress': ('company','id','product','rep','received','recovered','lost','remaining','qty'),
    'journal': ('debit','credit'),
    'sales_returns': ('company','id','order_id','actor','status','qty','amount','stock_rep','source_sequence'),
    'customer_refunds': ('company','id','customer','actor','amount','source_sequence'),
    'sales_documents': ('company','id','kind','number','customer','actor','created','source_quote'),
    'sales_document_lines': ('company','document','order_id','quote_id','position','list_price',
                             'discount_per_unit','sale_unit','pack_size','paid_qty','bonus_qty',
                             'allocated_discount','price_tier'),
    'quotations': ('company','id','number','customer','product','qty','unit_price',
                   'status','valid_until','commercial_total','order_id'),
    'sales_team_members': ('company','rep','team'),
    'online_orders': ('company','document'),
    'affiliate_attributions': ('company','document','partner'),
}
INSERT = {
    'location_devices': ('company','id','rep','credential_hash'),
    'tracking_sessions': ('company','id','rep','device','policy_version','started_at','expires_at','ended_at'),
    'location_events': ('company','id','session','captured_at','received_at','elapsed_ms','kind','latitude','longitude','accuracy','mock'),
    'field_performance_policies': ('company','scope','week','sales','collections','customers','commission_bps','bonus'),
    'field_territories': ('company','id','name','rep'),
    'notification_reads': ('company','user_id','event_id','read_at'),
    'weekly_plans': ('company','id','rep','week','status','review_note'),
    'plan_items': ('company','id','plan','customer','visit_date'),
    'visits': ('company','id','rep','customer','plan_item','notes','visit_date','created','source_sequence'),
    'customer_followups': ('company','id','customer','actor','due_date','reason','note','source','plan_item','created','completed_at','completed_by','outcome'),
    'customer_visit_sites': ('company','customer','first_visit','latitude','longitude'),
    'visit_location_checks': ('company','visit','distance','accuracy'),
    'field_target_defaults': ('company','week','target'),
    'field_target_overrides': ('company','rep','week','target'),
    'field_prospects': ('company','id','rep','name','region','phone','note','status','customer','phase','next_followup','followup_note','loss_reason','latitude','longitude','accuracy','location_at','proposal'),
    'customer_tracking_sites': ('company','customer','id','version','label','latitude','longitude','active','reason','actor','changed_at'),
    'customers': ('company','id','name','rep'),
    'customer_contacts': ('company','customer','phone','address','revision'),
    'products': ('company','id','name','price','stock','reserved'),
    'inventory_openings': ('company','product','quantity'),
    'product_categories': ('company','id','name'),
    'product_settings': ('company','product','category','active','revision'),
    'commercial_products': ('company','product','pack_size','wholesale_price','retail_price','revision'),
    'commercial_customers': ('company','customer','price_tier'),
    'commercial_policies': ('company','rep_discount_bps','rep_bonus_bps'),
    'company_account_names': ('company','account','display_name','revision'),
    'cash_handovers': ('company','id','rep','amount','status','created','source_sequence'),
    'expenses': ('company','id','category','actor','source','amount','note','status','created','reviewed_by','reviewed_at','source_sequence'),
    'expense_categories': ('company','id','name','parent'),
    'financial_wallets': ('company','id','name','kind'),
    'financial_allocations': ('company','id','source','destination','amount','actor','reason','receipt'),
    'cash_counts': ('company','id','actor','expected','counted','journal_revision','note','created','source_sequence'),
    'cash_count_reviews': ('company','count_id','reviewer','decision','reason','created'),
    'posting_period_locks': ('company','closed_through','cutoff_utc','revision','reason','changed_by','changed_at'),
    'supplier_payments': ('company','id','supplier','actor','amount','note','created','source_sequence'),
    'supplier_refunds': ('company','id','supplier','actor','amount','note','created','source_sequence'),
    'supplier_returns': ('company','id','receipt','actor','qty','amount','credit_ref','created','source_sequence'),
    'unbilled_supplier_returns': ('company','id','receipt','actor','qty','reason','created','source_sequence'),
    'suppliers': ('company','id','name','phone'),
    'supplier_receipts': ('company','id','supplier','product','actor','qty','unit_cost','supplier_ref','created','source_sequence'),
    'supplier_invoices': ('company','receipt','actor','amount','invoice_ref','created','source_sequence'),
    'supplier_invoice_receipts': ('company','receipt','invoice_receipt'),
    'purchase_orders': ('company','id','supplier','product','actor','qty','note','created','schedule_revision','source_sequence'),
    'purchase_order_receipts': ('company','purchase_order','receipt'),
    'purchase_documents': ('company','id','supplier','actor','note','created','expected_on','schedule_revision'),
    'purchase_document_lines': ('company','document','order_id','line_no'),
    'product_reference_costs': ('company','product','unit_cost','revision'),
    'stock_transfer_settings': ('company','approval'),
    'inventory_counts': ('company','id','product','actor','expected','counted','movement_revision','note','created','stock_rep','source_sequence'),
    'inventory_count_reviews': ('company','count_id','reviewer','decision','reason','created','source_sequence'),
    'stock_transfers': ('company','id','product','rep','direction','qty','status','actor','created',
                        'expected_on','schedule_revision','source_sequence'),
    'stock_dispatches': ('company','transfer'),
    'stock_dispatch_movements': ('company','id','transfer','kind','qty','actor','note','created','source_sequence'),
    'stock_dispatch_incidents': ('company','id','transfer','qty','reason','reporter','created','status','settled_qty','source_sequence'),
    'stock_custody': ('company','product','rep','stock','reserved'),
    'sales_returns': ('company','id','order_id','actor','qty','amount','status','created','source_sequence'),
    'customer_refunds': ('company','id','customer','actor','amount','reason','created','source_sequence'),
    'quotations': ('company','id','number','customer','product','actor','qty','unit_price',
                   'issued_date','valid_until','status','commercial_total'),
    'orders': ('company','id','customer','product','actor','version','qty','total','status',
               'stock_rep','expected_delivery_on','delivery_schedule_revision','source_sequence'),
    'sales_documents': ('company','id','kind','number','customer','actor','source_quote'),
    'sales_document_lines': ('company','document','position','order_id','quote_id','list_price',
                             'discount_per_unit','sale_unit','pack_size','paid_qty','bonus_qty',
                             'allocated_discount','price_tier'),
    'order_sales_teams': ('company','order_id','team'),
    'order_reference_costs': ('company','order_id','unit_cost'),
    'order_delivery_details': ('company','order_id','recipient','note'),
    'moves': ('company','order_id','qty','source_sequence'),
}
UPDATE = {
    'location_devices': ('revoked_at',),
    'tracking_sessions': ('ended_at',),
    'field_performance_policies': ('sales','collections','customers','commission_bps','bonus'),
    'field_territories': ('rep',),
    'weekly_plans': ('status','review_note'),
    'customer_followups': ('due_date','completed_at','completed_by','outcome'),
    'field_target_defaults': ('target',),
    'field_target_overrides': ('target',),
    'field_prospects': ('status','phase','customer','next_followup','followup_note','loss_reason','updated','proposal','latitude','longitude','accuracy','location_at'),
    'customer_contacts': ('phone','address','revision'),
    'product_settings': ('category','active','revision'),
    'commercial_products': ('pack_size','wholesale_price','retail_price','revision'),
    'commercial_customers': ('price_tier',),
    'commercial_policies': ('rep_discount_bps','rep_bonus_bps'),
    'company_account_names': ('display_name','revision'),
    'cash_handovers': ('status','reviewed_by','reviewed_at'),
    'expenses': ('status','reviewed_by','reviewed_at'),
    'posting_period_locks': ('closed_through','cutoff_utc','revision','reason','changed_by','changed_at'),
    'purchase_orders': ('cancelled_at','cancel_reason','expected_on','schedule_revision'),
    'purchase_documents': ('expected_on','schedule_revision'),
    'product_reference_costs': ('unit_cost','revision'),
    'stock_transfer_settings': ('approval',),
    'stock_dispatch_incidents': ('status','settled_qty','review_reason','reviewer','reviewed_at'),
    'stock_transfers': ('status','reviewer','reviewed_at'),
    'stock_custody': ('stock','reserved'),
    'sales_returns': ('status','sellable_qty','stock_rep','received_at'),
    'quotations': ('status','order_id'),
    'products': ('price','stock','reserved'),
    'orders': ('status','stage'),
    'sales_documents': ('receipt_id',),
}
ADDED_SCOPE = ('commercial_customers','commercial_policies','commercial_products',
               'sales_documents','sales_document_lines','online_orders','affiliate_attributions','financial_wallets','financial_allocations','workspace_releases','customer_contacts','weekly_plans','plan_items','visits','customer_followups','customer_visit_sites','visit_location_checks','field_target_defaults','field_target_overrides','field_prospects','customer_tracking_sites','location_policies','automation_runs','field_performance_policies','field_territories','location_devices','tracking_sessions','location_events')

FUNCTIONS = """
    CREATE OR REPLACE FUNCTION {schema}.lock_staff_sale(company_id text)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM {schema}.tenant_bindings b
            WHERE b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=company_id
              AND b.company=pg_catalog.current_setting('madar.company',true)
        ) THEN
            RAISE EXCEPTION 'sales writer company mismatch' USING ERRCODE='42501';
        END IF;
        LOCK TABLE {locks} IN SHARE ROW EXCLUSIVE MODE;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_dispatch_can_report(company_id text,
          transfer_id text, reporter_id text, quantity bigint)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        -- The progress view reads incidents, so including it directly in the
        -- incident INSERT policy would recursively expand that policy.
        RETURN EXISTS (
            SELECT 1 FROM {schema}.sales_dispatch_progress d
            JOIN {schema}.members m ON m.company=d.company
            WHERE d.company=company_id AND d.id=transfer_id AND quantity BETWEEN 1 AND d.remaining
              AND m.user_id=reporter_id
              AND (m.role IN ('owner','accountant') OR (m.role='rep' AND d.rep=m.user_id)));
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_reschedule_dispatch(company_id text, actor_id text,
          transfer_id text, expected_revision bigint, new_date date)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    DECLARE previous_date date; event_id bigint;
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        IF NOT EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=company_id
                        AND m.user_id=actor_id AND m.role IN ('owner','accountant')) THEN
            RAISE EXCEPTION 'dispatch schedule actor denied' USING ERRCODE='42501';
        END IF;
        SELECT t.expected_on INTO previous_date FROM {schema}.stock_transfers t
          WHERE t.company=company_id AND t.id=transfer_id;
        UPDATE {schema}.stock_transfers t SET expected_on=new_date,schedule_revision=t.schedule_revision+1
        WHERE t.company=company_id AND t.id=transfer_id AND t.direction='issue'
          AND t.schedule_revision=expected_revision AND t.expected_on IS DISTINCT FROM new_date
          AND (t.status='pending' OR (t.status='posted' AND EXISTS (
              SELECT 1 FROM {schema}.sales_dispatch_progress d
              WHERE d.company=t.company AND d.id=t.id AND d.remaining>0)));
        IF NOT FOUND THEN RETURN false; END IF;
        -- The narrow privileged write must not be callable without its audit/outbox.
        INSERT INTO {schema}.audit(company,actor,action,subject)
          VALUES (company_id,actor_id,'stock_dispatch.rescheduled',transfer_id) RETURNING id INTO event_id;
        INSERT INTO {schema}.outbox(id,event,payload) VALUES (event_id,'stock_dispatch.rescheduled',
          json_build_object('company',company_id,'transfer',transfer_id,
                            'previous_expected_on',previous_date,'expected_on',new_date)::text);
        RETURN true;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_sale_sequence(company_id text, relation text)
    RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        CASE relation
          WHEN 'orders' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.orders);
          WHEN 'moves' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.moves);
          WHEN 'journal' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.journal);
          WHEN 'sales_returns' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.sales_returns);
          WHEN 'customer_refunds' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.customer_refunds);
          WHEN 'stock_transfers' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.stock_transfers);
          WHEN 'stock_dispatch_movements' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.stock_dispatch_movements);
          WHEN 'stock_dispatch_incidents' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.stock_dispatch_incidents);
          WHEN 'inventory_counts' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.inventory_counts);
          WHEN 'inventory_count_reviews' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.inventory_count_reviews);
          WHEN 'supplier_receipts' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.supplier_receipts);
          WHEN 'supplier_invoices' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.supplier_invoices);
          WHEN 'purchase_orders' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.purchase_orders);
          WHEN 'supplier_payments' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.supplier_payments);
          WHEN 'supplier_refunds' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.supplier_refunds);
          WHEN 'supplier_returns' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.supplier_returns);
          WHEN 'unbilled_supplier_returns' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.unbilled_supplier_returns);
          WHEN 'cash_handovers' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.cash_handovers);
          WHEN 'expenses' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.expenses);
          WHEN 'visits' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.visits);
          WHEN 'cash_counts' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.cash_counts);
          ELSE RAISE EXCEPTION 'unknown sales sequence' USING ERRCODE='22023';
        END CASE;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_remove_plan_item(company_id text, actor_id text, item_id text)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        DELETE FROM {schema}.plan_items i USING {schema}.weekly_plans p,{schema}.members m
        WHERE i.company=company_id AND i.id=item_id AND p.company=i.company AND p.id=i.plan
          AND p.status='draft' AND p.rep=actor_id AND m.company=p.company AND m.user_id=actor_id AND m.role='rep';
        IF NOT FOUND THEN RAISE EXCEPTION 'draft plan item not found' USING ERRCODE='42501'; END IF;
        INSERT INTO {schema}.audit(company,actor,action,subject) VALUES(company_id,actor_id,'plan.item_removed',item_id);
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_inventory_revision(company_id text, product_id text, rep_id text)
    RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        RETURN ({inventory_revision});
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_period_state(company_id text)
    RETURNS TABLE(closed_through date,revision bigint,reason text,changed_at timestamptz,changed_by text)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        RETURN QUERY SELECT p.closed_through,p.revision,p.reason,p.changed_at,u.email
        FROM {schema}.posting_period_locks p JOIN {schema}.users u ON u.id=p.changed_by
        WHERE p.company=company_id;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_sale_stock(company_id text, product_id text)
    RETURNS TABLE(stock bigint,reserved bigint,ledger_stock bigint,ledger_reserved bigint,main_stock bigint,main_reserved bigint)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        RETURN QUERY
            SELECT p.stock,p.reserved,s.stock::bigint,s.reserved::bigint,m.stock::bigint,m.reserved::bigint
            FROM {schema}.products p
            JOIN {schema}.sales_stock_check s ON s.company=p.company AND s.id=p.id
            JOIN {schema}.sales_main_stock_check m ON m.company=p.company AND m.id=p.id
            WHERE p.company=company_id AND p.id=product_id;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_return_custody_matches(company_id text, product_id text)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    DECLARE result boolean;
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        SELECT matches INTO result FROM ({custody_match}) match;
        RETURN result;
    END;
    $body$;
"""
ORDER_EVENTS = "'order.created','order.preparing','order.ready','order.shipped','order.delivered','order.cancelled','invoice.posted'"
DOCUMENT_EVENTS = """'sales_document.created','sales_document.approve','sales_document.ready',
                     'sales_document.ship','sales_document.deliver','sales_document.cancel'"""
TRANSFER_EVENTS = """'stock_transfer.requested','stock_transfer.posted','stock_transfer.rejected',
                     'stock_transfer.batch_requested','stock_dispatch.sent'"""
SALE_EVENTS = {
    'journal': """(kind='invoice' AND debit='AR' AND credit='SALES' AND EXISTS (
        SELECT 1 FROM {schema}.orders o WHERE o.company=journal.company
          AND o.id=journal.ref AND o.total=journal.amount))
        OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR' AND EXISTS (
            SELECT 1 FROM {schema}.sales_returns r JOIN {schema}.orders o
              ON o.company=r.company AND o.id=r.order_id
            WHERE r.company=journal.company AND r.id=journal.ref AND r.amount=journal.amount
              AND r.status='received'))
        OR (kind='supplier_payment' AND debit='AP' AND credit='CASH' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_payments t WHERE t.company=journal.company AND t.id=journal.ref AND t.amount=journal.amount))
        OR (kind='supplier_refund' AND debit='CASH' AND credit='AP' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_refunds t WHERE t.company=journal.company AND t.id=journal.ref AND t.amount=journal.amount))
        OR (kind='supplier_return' AND debit='AP' AND credit='PURCHASES_CLEARING' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_returns t WHERE t.company=journal.company AND t.id=journal.ref AND t.amount=journal.amount))
        OR (kind='handover' AND debit='CASH' AND credit='REP_CUSTODY' AND EXISTS (
            SELECT 1 FROM {schema}.cash_handovers h WHERE h.company=journal.company AND h.id=journal.ref AND h.amount=journal.amount AND h.status='pending'))
        OR (kind='expense' AND debit='OPERATING_EXPENSE' AND EXISTS (
            SELECT 1 FROM {schema}.expenses e WHERE e.company=journal.company AND e.id=journal.ref AND e.amount=journal.amount
              AND ((e.source='cash' AND e.status='approved' AND credit='CASH') OR (e.source='custody' AND e.status='pending' AND credit='REP_CUSTODY'))))
        OR (kind IN ('cash_shortage','cash_surplus') AND EXISTS (
            SELECT 1 FROM {schema}.cash_counts c JOIN {schema}.cash_count_reviews r ON r.company=c.company AND r.count_id=c.id
            WHERE c.company=journal.company AND c.id=journal.ref AND r.decision='adjust'
              AND ((kind='cash_shortage' AND c.expected-c.counted=journal.amount AND debit='CASH_SHORTAGE' AND credit='CASH')
                OR (kind='cash_surplus' AND c.counted-c.expected=journal.amount AND debit='CASH' AND credit='CASH_SURPLUS'))))
        OR (kind='supplier_invoice' AND debit='PURCHASES_CLEARING' AND credit='AP' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_invoices i WHERE i.company=journal.company AND i.receipt=journal.ref AND i.amount=journal.amount))
        OR (kind='customer_refund' AND debit='AR' AND credit='CASH' AND EXISTS (
            SELECT 1 FROM {schema}.customer_refunds r
            WHERE r.company=journal.company AND r.id=journal.ref AND r.amount=journal.amount))""",
    'audit': """(action IN ({order_events},'order.approved')
        AND EXISTS (SELECT 1 FROM {schema}.orders o WHERE o.company=audit.company AND o.id=audit.subject))
        OR (action IN ({document_events}) AND EXISTS (
        SELECT 1 FROM {schema}.sales_documents d WHERE d.company=audit.company AND d.id=audit.subject
          AND (d.kind='orders' OR (d.kind='quotations' AND action='sales_document.created'))))
        OR (action IN ('quotation.created','quotation.converted','quotation.void') AND EXISTS (
            SELECT 1 FROM {schema}.quotations q WHERE q.company=audit.company AND q.id=audit.subject))
        OR (action IN ('sale_return.requested','sale_return.approved','sale_return.rejected','sale_return.received')
            AND EXISTS (SELECT 1 FROM {schema}.sales_returns r
                WHERE r.company=audit.company AND r.id=audit.subject
                  AND action=CASE WHEN r.status='pending' THEN 'sale_return.requested' ELSE 'sale_return.'||r.status END))
        OR (action='customer_refund.posted' AND EXISTS (
            SELECT 1 FROM {schema}.customer_refunds r
            WHERE r.company=audit.company AND r.id=audit.subject AND r.actor=audit.actor))
        OR (action IN ({transfer_events}) AND EXISTS (
            SELECT 1 FROM {schema}.stock_transfers t WHERE t.company=audit.company AND t.id=audit.subject))
        OR (action IN ('stock_dispatch.receive','stock_dispatch.recover') AND EXISTS (
            SELECT 1 FROM {schema}.stock_dispatch_movements m WHERE m.company=audit.company
              AND m.id=audit.subject AND m.actor=audit.actor AND action='stock_dispatch.'||m.kind))
        OR (action IN ('stock_dispatch.incident_reported','stock_dispatch.incident_approved','stock_dispatch.incident_dismissed') AND EXISTS (
            SELECT 1 FROM {schema}.stock_dispatch_incidents i WHERE i.company=audit.company AND i.id=audit.subject
              AND ((action='stock_dispatch.incident_reported' AND i.reporter=audit.actor AND i.status='pending')
                OR (action='stock_dispatch.incident_'||i.status AND i.status<>'pending' AND i.reviewer=audit.actor))))
        OR (action='stock_transfer.settings_changed' AND subject=audit.company AND EXISTS (
            SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner'))
        OR (action='plan.item_added' AND EXISTS (
            SELECT 1 FROM {schema}.plan_items i JOIN {schema}.weekly_plans p ON p.company=i.company AND p.id=i.plan
             WHERE i.company=audit.company AND i.id=audit.subject AND p.rep=audit.actor AND p.status='draft'))
        OR (action IN ('plan.submit','plan.approve','plan.revise') AND EXISTS (
            SELECT 1 FROM {schema}.weekly_plans p JOIN {schema}.members m ON m.company=p.company
            WHERE p.company=audit.company AND p.id=audit.subject AND m.user_id=audit.actor AND
            ((action='plan.submit' AND m.role='rep' AND p.rep=m.user_id AND p.status='submitted')
             OR (action='plan.approve' AND m.role IN ('owner','accountant') AND p.status='approved')
             OR (action='plan.revise' AND m.role IN ('owner','accountant') AND p.status='draft'))))
        OR (action='visit.recorded' AND EXISTS (SELECT 1 FROM {schema}.visits v WHERE v.company=audit.company AND v.id=audit.subject AND v.rep=audit.actor))
        OR (action IN ('followup.created','followup.complete','followup.reschedule') AND EXISTS (
            SELECT 1 FROM {schema}.customer_followups f JOIN {schema}.customers c ON c.company=f.company AND c.id=f.customer
            JOIN {schema}.members m ON m.company=f.company AND m.user_id=audit.actor
            WHERE f.company=audit.company AND f.id=audit.subject AND (m.role<>'rep' OR c.rep=m.user_id)
              AND ((action='followup.created' AND f.actor=audit.actor AND f.completed_at IS NULL)
                OR (action='followup.complete' AND f.completed_by=audit.actor AND f.completed_at IS NOT NULL)
                OR (action='followup.reschedule' AND f.completed_at IS NULL))))
        OR (action IN ('field.performance_policy','field.territory_assignment') AND EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner'))
        OR (action='field.target_configured' AND EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner'))
        OR (action IN ('prospect.created','prospect.followup','prospect.contacted','prospect.qualified','prospect.visited','prospect.negotiating','prospect.ready','prospect.lost','prospect.converted') AND EXISTS (
            SELECT 1 FROM {schema}.field_prospects p JOIN {schema}.members m ON m.company=p.company AND m.user_id=audit.actor
            WHERE p.company=audit.company AND p.id=audit.subject AND (m.role='owner' OR (m.role='rep' AND p.rep=m.user_id AND action<>'prospect.converted'))))
        OR (action IN ('location.device_enrolled','location.device_revoked') AND EXISTS (
            SELECT 1 FROM {schema}.location_devices d JOIN {schema}.members m ON m.company=d.company AND m.user_id=audit.actor
            WHERE d.company=audit.company AND d.id=audit.subject AND
            ((action='location.device_enrolled' AND d.rep=audit.actor AND m.role='rep' AND d.revoked_at IS NULL)
            OR (action='location.device_revoked' AND d.revoked_at IS NOT NULL AND (m.role='owner' OR d.rep=audit.actor)))))
        OR (action IN ('location.session_started','location.session_ended') AND EXISTS (
            SELECT 1 FROM {schema}.tracking_sessions t WHERE t.company=audit.company AND t.id=audit.subject AND t.rep=audit.actor
              AND ((action='location.session_started' AND t.ended_at IS NULL) OR (action='location.session_ended' AND t.ended_at IS NOT NULL))))
        OR (action='location.customer_site_changed' AND EXISTS (
            SELECT 1 FROM {schema}.customer_tracking_sites s JOIN {schema}.members m ON m.company=s.company AND m.user_id=s.actor
            WHERE s.company=audit.company AND s.customer=audit.subject AND s.actor=audit.actor AND m.role='owner'))
        OR (action IN ('customer.created','customer.contact_changed','customer.batch_imported','commercial.customer',
            'product.created','product_category.created','product.settings_changed','commercial.product','commercial.policy')
            AND EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor
                AND (m.role='owner' OR (m.role='accountant' AND action='customer.contact_changed')))
            AND ((action IN ('customer.created','customer.contact_changed','commercial.customer') AND EXISTS (
                    SELECT 1 FROM {schema}.customers c WHERE c.company=audit.company AND c.id=audit.subject))
                OR (action IN ('customer.batch_imported','commercial.policy') AND subject=audit.company)
                OR (action IN ('product.created','product.settings_changed','commercial.product') AND EXISTS (
                    SELECT 1 FROM {schema}.products p WHERE p.company=audit.company AND p.id=audit.subject))
                OR (action='product_category.created' AND EXISTS (
                    SELECT 1 FROM {schema}.product_categories c WHERE c.company=audit.company AND c.id=audit.subject))))
        OR (action='product.reference_cost_changed' AND EXISTS (
            SELECT 1 FROM {schema}.members m JOIN {schema}.product_reference_costs p ON p.company=m.company
            WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner' AND p.product=audit.subject))
        OR (action IN ('handover.requested','handover.approved','handover.rejected') AND EXISTS (
            SELECT 1 FROM {schema}.cash_handovers h WHERE h.company=audit.company AND h.id=audit.subject
              AND ((h.status='pending' AND action='handover.requested' AND h.rep=audit.actor)
                OR (h.status<>'pending' AND action='handover.'||h.status AND h.reviewed_by=audit.actor))))
        OR (action IN ('expense.pending','expense.approved','expense.rejected') AND EXISTS (
            SELECT 1 FROM {schema}.expenses e WHERE e.company=audit.company AND e.id=audit.subject AND action='expense.'||e.status
              AND ((e.status='pending' AND e.actor=audit.actor) OR (e.status<>'pending' AND e.reviewed_by=audit.actor))))
        OR (action IN ('expense_category.created','wallet.created') AND EXISTS (
            SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner')
            AND ((action='expense_category.created' AND EXISTS (SELECT 1 FROM {schema}.expense_categories c WHERE c.company=audit.company AND c.id=audit.subject))
              OR (action='wallet.created' AND EXISTS (SELECT 1 FROM {schema}.financial_wallets w WHERE w.company=audit.company AND w.id=audit.subject))))
        OR (action='wallet.allocated' AND EXISTS (SELECT 1 FROM {schema}.financial_allocations a WHERE a.company=audit.company AND a.id=audit.subject AND a.actor=audit.actor))
        OR (action='wallet.customer_refund' AND EXISTS (SELECT 1 FROM {schema}.customer_refunds r WHERE r.company=audit.company AND r.id=audit.subject AND r.actor=audit.actor))
        OR (action='cash_count.recorded' AND EXISTS (SELECT 1 FROM {schema}.cash_counts c WHERE c.company=audit.company AND c.id=audit.subject AND c.actor=audit.actor))
        OR (action='cash_count.reviewed' AND EXISTS (SELECT 1 FROM {schema}.cash_count_reviews r WHERE r.company=audit.company AND r.count_id=audit.subject AND r.reviewer=audit.actor))
        OR (action='ledger.account_renamed' AND EXISTS (
            SELECT 1 FROM {schema}.members m JOIN {schema}.company_account_names n ON n.company=m.company
            WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner' AND n.account=audit.subject))
        OR (action IN ('ledger.period_closed','ledger.period_reopened') AND subject=audit.company AND EXISTS (
            SELECT 1 FROM {schema}.posting_period_locks p WHERE p.company=audit.company AND p.changed_by=audit.actor
              AND ((action='ledger.period_closed' AND p.closed_through IS NOT NULL) OR (action='ledger.period_reopened' AND p.closed_through IS NULL))))
        OR (action='supplier.created' AND EXISTS (
            SELECT 1 FROM {schema}.suppliers s JOIN {schema}.members m ON m.company=s.company
            WHERE s.company=audit.company AND s.id=audit.subject AND m.user_id=audit.actor AND m.role='owner'))
        OR (action='supplier_receipt.posted' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_receipts r WHERE r.company=audit.company AND r.id=audit.subject AND r.actor=audit.actor))
        OR (action='supplier_payment.posted' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_payments t WHERE t.company=audit.company AND t.id=audit.subject AND t.actor=audit.actor))
        OR (action='supplier_refund.posted' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_refunds t WHERE t.company=audit.company AND t.id=audit.subject AND t.actor=audit.actor))
        OR (action='supplier_return.posted' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_returns t WHERE t.company=audit.company AND t.id=audit.subject AND t.actor=audit.actor))
        OR (action='unbilled_supplier_return.posted' AND EXISTS (
            SELECT 1 FROM {schema}.unbilled_supplier_returns t WHERE t.company=audit.company AND t.id=audit.subject AND t.actor=audit.actor))
        OR (action='supplier_invoice.posted' AND EXISTS (
            SELECT 1 FROM {schema}.supplier_invoices i WHERE i.company=audit.company AND i.receipt=audit.subject AND i.actor=audit.actor))
        OR (action='purchase_order.created' AND EXISTS (
            SELECT 1 FROM {schema}.purchase_orders o WHERE o.company=audit.company AND o.id=audit.subject AND o.actor=audit.actor))
        OR (action='purchase_document.created' AND EXISTS (
            SELECT 1 FROM {schema}.purchase_documents d WHERE d.company=audit.company AND d.id=audit.subject AND d.actor=audit.actor))
        OR (action IN ('purchase_order.cancelled','purchase_order.rescheduled') AND EXISTS (
            SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role IN ('owner','accountant'))
            AND (EXISTS (SELECT 1 FROM {schema}.purchase_orders o WHERE o.company=audit.company AND o.id=audit.subject)
              OR (action='purchase_order.rescheduled' AND EXISTS (SELECT 1 FROM {schema}.purchase_documents d WHERE d.company=audit.company AND d.id=audit.subject))))
        OR (action='inventory_count.recorded' AND EXISTS (
            SELECT 1 FROM {schema}.inventory_counts c WHERE c.company=audit.company AND c.id=audit.subject AND c.actor=audit.actor))
        OR (action IN ('inventory_count.adjusted','inventory_count.closed') AND EXISTS (
            SELECT 1 FROM {schema}.inventory_count_reviews r WHERE r.company=audit.company AND r.count_id=audit.subject
              AND r.reviewer=audit.actor AND action=CASE WHEN r.decision='adjust' THEN 'inventory_count.adjusted' ELSE 'inventory_count.closed' END))
        OR (action='affiliate.commission.updated' AND EXISTS (
        SELECT 1 FROM {schema}.affiliate_attributions t
        WHERE t.company=audit.company AND t.document=audit.subject))""",
    'outbox': """EXISTS (
        SELECT 1 FROM {schema}.audit a WHERE a.id=outbox.id AND a.action=outbox.event
          AND a.company=outbox.payload::jsonb->>'company'
          AND ((a.action IN ({order_events}) AND a.subject=outbox.payload::jsonb->>'order')
            OR (a.action IN ({document_events}) AND a.subject=outbox.payload::jsonb->>'document')
            OR (a.action IN ('quotation.created','quotation.converted','quotation.void') AND EXISTS (
                SELECT 1 FROM {schema}.quotations q WHERE q.company=a.company AND q.id=a.subject
                  AND ((a.action='quotation.created' AND q.customer=outbox.payload::jsonb->>'customer')
                    OR (a.action IN ('quotation.converted','quotation.void')
                        AND q.id=outbox.payload::jsonb->>'quotation'
                        AND q.order_id IS NOT DISTINCT FROM outbox.payload::jsonb->>'order'))))
            OR (a.action IN ('sale_return.requested','sale_return.approved','sale_return.rejected','sale_return.received')
                AND EXISTS (SELECT 1 FROM {schema}.sales_returns r WHERE r.company=a.company AND r.id=a.subject
                    AND r.id=outbox.payload::jsonb->>'return_id' AND r.order_id=outbox.payload::jsonb->>'order'))
            OR (a.action='customer_refund.posted' AND EXISTS (
                SELECT 1 FROM {schema}.customer_refunds r WHERE r.company=a.company AND r.id=a.subject
                    AND r.id=outbox.payload::jsonb->>'refund' AND r.customer=outbox.payload::jsonb->>'customer'))
            OR (a.action IN ({transfer_events}) AND a.subject=outbox.payload::jsonb->>'transfer')
            OR (a.action IN ('stock_dispatch.receive','stock_dispatch.recover') AND EXISTS (
                SELECT 1 FROM {schema}.stock_dispatch_movements m WHERE m.company=a.company AND m.id=a.subject
                    AND m.id=outbox.payload::jsonb->>'movement' AND m.transfer=outbox.payload::jsonb->>'transfer'))
            OR (a.action IN ('stock_dispatch.incident_reported','stock_dispatch.incident_approved','stock_dispatch.incident_dismissed') AND EXISTS (
                SELECT 1 FROM {schema}.stock_dispatch_incidents i WHERE i.company=a.company AND i.id=a.subject
                    AND i.id=outbox.payload::jsonb->>'incident' AND i.transfer=outbox.payload::jsonb->>'transfer'))
            OR (a.action='stock_transfer.settings_changed' AND a.subject=a.company AND EXISTS (
                SELECT 1 FROM {schema}.stock_transfer_settings t WHERE t.company=a.company
                  AND (t.approval=1)=(outbox.payload::jsonb->>'approval')::boolean))
            OR (a.action='product.reference_cost_changed' AND a.subject=outbox.payload::jsonb->>'product' AND EXISTS (
                SELECT 1 FROM {schema}.product_reference_costs c WHERE c.company=a.company AND c.product=a.subject
                  AND c.unit_cost IS NOT DISTINCT FROM (outbox.payload::jsonb->>'unit_cost')::bigint
                  AND c.revision=(outbox.payload::jsonb->>'revision')::bigint))
            OR (a.action='supplier_return.posted' AND EXISTS (
                SELECT 1 FROM {schema}.supplier_returns t WHERE t.company=a.company AND t.id=a.subject
                  AND t.receipt=outbox.payload::jsonb->>'receipt' AND t.qty=(outbox.payload::jsonb->>'qty')::bigint))
            OR (a.action='unbilled_supplier_return.posted' AND EXISTS (
                SELECT 1 FROM {schema}.unbilled_supplier_returns t WHERE t.company=a.company AND t.id=a.subject
                  AND t.receipt=outbox.payload::jsonb->>'receipt' AND t.qty=(outbox.payload::jsonb->>'qty')::bigint))
            OR (a.action IN ('handover.requested','handover.approved','handover.rejected') AND EXISTS (
                SELECT 1 FROM {schema}.cash_handovers h WHERE h.company=a.company AND h.id=a.subject
                  AND h.id=outbox.payload::jsonb->>'handover' AND h.rep=outbox.payload::jsonb->>'rep'))
            OR (a.action IN ('expense.pending','expense.approved','expense.rejected') AND a.subject=outbox.payload::jsonb->>'expense')
            OR (a.action='wallet.allocated' AND EXISTS (
                SELECT 1 FROM {schema}.financial_allocations t WHERE t.company=a.company AND t.id=a.subject
                  AND t.source=outbox.payload::jsonb->>'source' AND t.destination=outbox.payload::jsonb->>'destination'
                  AND t.amount=(outbox.payload::jsonb->>'amount')::bigint))
            OR (a.action='wallet.customer_refund' AND EXISTS (
                SELECT 1 FROM {schema}.customer_refunds r WHERE r.company=a.company AND r.id=a.subject
                  AND r.customer=outbox.payload::jsonb->>'customer' AND r.amount=(outbox.payload::jsonb->>'amount')::bigint))
            OR (a.action='cash_count.reviewed' AND EXISTS (SELECT 1 FROM {schema}.cash_count_reviews r
                WHERE r.company=a.company AND r.count_id=a.subject AND r.decision=outbox.payload::jsonb->>'decision'))
            OR (a.action IN ('plan.submit','plan.approve','plan.revise') AND a.subject=outbox.payload::jsonb->>'plan')
            OR (a.action='visit.recorded' AND EXISTS (SELECT 1 FROM {schema}.visits v WHERE v.company=a.company AND v.id=a.subject AND v.id=outbox.payload::jsonb->>'visit' AND v.customer=outbox.payload::jsonb->>'customer'))
            OR (a.action IN ('followup.created','followup.complete','followup.reschedule') AND EXISTS (SELECT 1 FROM {schema}.customer_followups f WHERE f.company=a.company AND f.id=a.subject AND f.customer=outbox.payload::jsonb->>'customer'))
            OR (a.action='field.performance_policy' AND EXISTS (SELECT 1 FROM {schema}.field_performance_policies p WHERE p.company=a.company AND p.week=outbox.payload::jsonb->>'week' AND COALESCE(NULLIF(p.scope,''),p.company)=a.subject))
            OR (a.action='field.territory_assignment' AND EXISTS (SELECT 1 FROM {schema}.field_territories t WHERE t.company=a.company AND t.id=a.subject AND t.rep IS NOT DISTINCT FROM outbox.payload::jsonb->>'rep'))
            OR (a.action='field.target_configured' AND (
                EXISTS (SELECT 1 FROM {schema}.field_target_defaults t WHERE t.company=a.company AND a.subject=a.company AND t.week=outbox.payload::jsonb->>'week' AND t.target=(outbox.payload::jsonb->>'target')::integer AND outbox.payload::jsonb->>'rep' IS NULL)
                OR EXISTS (SELECT 1 FROM {schema}.field_target_overrides t WHERE t.company=a.company AND t.rep=a.subject AND t.rep=outbox.payload::jsonb->>'rep' AND t.week=outbox.payload::jsonb->>'week' AND t.target IS NOT DISTINCT FROM (outbox.payload::jsonb->>'target')::integer)))
            OR (a.action LIKE 'prospect.%' AND EXISTS (SELECT 1 FROM {schema}.field_prospects p WHERE p.company=a.company AND p.id=a.subject))
            OR (a.action='location.customer_site_changed' AND EXISTS (SELECT 1 FROM {schema}.customer_tracking_sites s WHERE s.company=a.company AND s.customer=a.subject AND s.id=outbox.payload::jsonb->>'site' AND s.version=(outbox.payload::jsonb->>'version')::bigint))
            OR (a.action='customer.batch_imported' AND a.subject=a.company
                AND jsonb_typeof(outbox.payload::jsonb->'customers')='array'
                AND jsonb_array_length(outbox.payload::jsonb->'customers') BETWEEN 1 AND 100
                AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements_text(outbox.payload::jsonb->'customers') ids(id)
                    WHERE NOT EXISTS (SELECT 1 FROM {schema}.customers c WHERE c.company=a.company AND c.id=ids.id
                      AND c.rep IS NOT DISTINCT FROM outbox.payload::jsonb->>'rep')))
            OR (a.action='product.settings_changed' AND EXISTS (
                SELECT 1 FROM {schema}.products p JOIN {schema}.product_settings s ON s.company=p.company AND s.product=p.id
                WHERE p.company=a.company AND p.id=a.subject AND p.price=(outbox.payload::jsonb->'after'->>'price')::bigint
                    AND s.revision=(outbox.payload::jsonb->'after'->>'revision')::bigint
                    AND s.category IS NOT DISTINCT FROM outbox.payload::jsonb->'after'->>'category'
                    AND (s.active=1)=(outbox.payload::jsonb->'after'->>'active')::boolean))
            OR (a.action='commercial.product' AND EXISTS (
                SELECT 1 FROM {schema}.commercial_products p WHERE p.company=a.company AND p.product=a.subject
                    AND p.revision=(outbox.payload::jsonb->>'revision')::bigint+1
                    AND p.pack_size=(outbox.payload::jsonb->>'pack_size')::integer
                    AND p.wholesale_price IS NOT DISTINCT FROM (outbox.payload::jsonb->>'wholesale_price')::bigint
                    AND p.retail_price IS NOT DISTINCT FROM (outbox.payload::jsonb->>'retail_price')::bigint))
            OR (a.action='commercial.customer' AND EXISTS (
                SELECT 1 FROM {schema}.commercial_customers p WHERE p.company=a.company AND p.customer=a.subject
                    AND p.price_tier=outbox.payload::jsonb->>'price_tier'))
            OR (a.action='commercial.policy' AND a.subject=a.company AND EXISTS (
                SELECT 1 FROM {schema}.commercial_policies p WHERE p.company=a.company
                    AND p.rep_discount_bps=(outbox.payload::jsonb->>'rep_discount_bps')::integer
                    AND p.rep_bonus_bps=(outbox.payload::jsonb->>'rep_bonus_bps')::integer))
            OR (a.action='ledger.account_renamed' AND EXISTS (
                SELECT 1 FROM {schema}.company_account_names n JOIN {schema}.operating_accounts o ON o.code=n.account
                WHERE n.company=a.company AND n.account=a.subject AND n.account=outbox.payload::jsonb->>'account'
                    AND n.revision=(outbox.payload::jsonb->>'revision')::bigint
                    AND COALESCE(n.display_name,o.standard_name)=outbox.payload::jsonb->>'name'))
            OR (a.action IN ('ledger.period_closed','ledger.period_reopened') AND EXISTS (
                SELECT 1 FROM {schema}.posting_period_locks p WHERE p.company=a.company AND p.revision=(outbox.payload::jsonb->>'revision')::bigint))
            OR (a.action='supplier_receipt.posted' AND EXISTS (
                SELECT 1 FROM {schema}.supplier_receipts r WHERE r.company=a.company AND r.id=a.subject
                  AND r.product=outbox.payload::jsonb->>'product' AND r.supplier=outbox.payload::jsonb->>'supplier'))
            OR (a.action='purchase_document.created' AND EXISTS (
                SELECT 1 FROM {schema}.purchase_documents d WHERE d.company=a.company AND d.id=a.subject))
            OR (a.action IN ('purchase_order.cancelled','purchase_order.rescheduled') AND (
                EXISTS (SELECT 1 FROM {schema}.purchase_orders o WHERE o.company=a.company AND o.id=a.subject)
                OR EXISTS (SELECT 1 FROM {schema}.purchase_documents d WHERE d.company=a.company AND d.id=a.subject)))
            OR (a.action IN ('inventory_count.adjusted','inventory_count.closed') AND EXISTS (
                SELECT 1 FROM {schema}.inventory_counts c WHERE c.company=a.company AND c.id=a.subject
                  AND c.id=outbox.payload::jsonb->>'count' AND c.product=outbox.payload::jsonb->>'product'))
            OR (a.action='affiliate.commission.updated' AND EXISTS (
                SELECT 1 FROM {schema}.affiliate_attributions t WHERE t.company=a.company
                  AND t.document=a.subject AND t.document=outbox.payload::jsonb->>'document'
                  AND t.partner=outbox.payload::jsonb->>'partner'))))""",
}

RETURN_CHECKS = {
    'sales_returns': """status='pending' AND EXISTS (
        SELECT 1 FROM {schema}.orders o JOIN {schema}.customers c ON c.company=o.company AND c.id=o.customer
        JOIN {schema}.members m ON m.company=o.company AND m.user_id=sales_returns.actor
        WHERE o.company=sales_returns.company AND o.id=sales_returns.order_id
          AND o.status='invoiced' AND sales_returns.qty<=o.qty
          AND sales_returns.amount<=o.total
          AND (m.role IN ('owner','accountant') OR (m.role='rep' AND c.rep=m.user_id)))""",
    'customer_refunds': """EXISTS (
        SELECT 1 FROM {schema}.members m WHERE m.company=customer_refunds.company
          AND m.user_id=customer_refunds.actor AND m.role IN ('owner','accountant'))""",
}

FIELD_CHECKS = {
    'weekly_plans': "status='draft' AND EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=weekly_plans.company AND m.user_id=weekly_plans.rep AND m.role='rep')",
    'plan_items': """EXISTS (SELECT 1 FROM {schema}.weekly_plans p JOIN {schema}.customers c ON c.company=p.company AND c.rep=p.rep
        WHERE p.company=plan_items.company AND p.id=plan_items.plan AND p.status='draft' AND c.id=plan_items.customer
          AND plan_items.visit_date BETWEEN p.week AND p.week+6)""",
    'visits': """EXISTS (SELECT 1 FROM {schema}.customers c JOIN {schema}.members m ON m.company=c.company AND m.user_id=c.rep
        WHERE c.company=visits.company AND c.id=visits.customer AND c.rep=visits.rep AND m.role='rep')
        AND (plan_item IS NULL OR EXISTS (SELECT 1 FROM {schema}.plan_items i JOIN {schema}.weekly_plans p ON p.company=i.company AND p.id=i.plan
           WHERE i.company=visits.company AND i.id=visits.plan_item AND i.customer=visits.customer AND p.rep=visits.rep AND p.status='approved' AND i.visit_date=visits.visit_date))""",
    'customer_visit_sites': """EXISTS (SELECT 1 FROM {schema}.visits v WHERE v.company=customer_visit_sites.company AND v.id=customer_visit_sites.first_visit AND v.customer=customer_visit_sites.customer)""",
    'field_prospects': "status='new' AND customer IS NULL AND EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=field_prospects.company AND m.user_id=field_prospects.rep AND m.role='rep')",
    'customer_tracking_sites': "EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=customer_tracking_sites.company AND m.user_id=customer_tracking_sites.actor AND m.role='owner')",
    'customer_followups': """EXISTS (SELECT 1 FROM {schema}.customers c JOIN {schema}.members m ON m.company=c.company
        WHERE c.company=customer_followups.company AND c.id=customer_followups.customer AND m.user_id=customer_followups.actor
          AND (m.role<>'rep' OR c.rep=m.user_id))
        AND (source='manual' OR EXISTS (SELECT 1 FROM {schema}.plan_items i JOIN {schema}.weekly_plans p ON p.company=i.company AND p.id=i.plan
          WHERE i.company=customer_followups.company AND i.id=customer_followups.plan_item AND i.customer=customer_followups.customer AND p.status='approved'))""",
}

CATALOG_CHECKS = {
    'customers': "rep IS NULL OR EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=customers.company AND m.user_id=customers.rep AND m.role='rep')",
    'products': "reserved=0",
    'inventory_openings': """EXISTS (SELECT 1 FROM {schema}.products p WHERE p.company=inventory_openings.company AND p.id=inventory_openings.product
        AND p.stock=inventory_openings.quantity AND p.reserved=0)""",
}

FINANCE_CHECKS = {
    'cash_handovers': """status='pending' AND EXISTS (SELECT 1 FROM {schema}.members m
        WHERE m.company=cash_handovers.company AND m.user_id=cash_handovers.rep AND m.role='rep')""",
    'expenses': """EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=expenses.company AND m.user_id=expenses.actor
        AND ((m.role='rep' AND source='custody' AND status='pending') OR
            (m.role IN ('owner','accountant') AND source='cash' AND status='approved' AND reviewed_by=expenses.actor)))""",
    'financial_wallets': "id<>'main'",
    'financial_allocations': """EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=financial_allocations.company
        AND m.user_id=financial_allocations.actor AND m.role IN ('owner','accountant'))
        AND (source='main' OR EXISTS (SELECT 1 FROM {schema}.financial_wallets w WHERE w.company=financial_allocations.company AND w.id=financial_allocations.source))
        AND (destination='main' OR EXISTS (SELECT 1 FROM {schema}.financial_wallets w WHERE w.company=financial_allocations.company AND w.id=financial_allocations.destination))
        AND (receipt IS NULL OR (source='main' AND destination<>'main' AND EXISTS (
          SELECT 1 FROM {schema}.receipts r WHERE r.company=financial_allocations.company AND r.id=financial_allocations.receipt
            AND r.actor=financial_allocations.actor AND r.amount=financial_allocations.amount)))""",
    'cash_counts': """EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=cash_counts.company AND m.user_id=cash_counts.actor AND m.role IN ('owner','accountant'))""",
    'cash_count_reviews': """EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=cash_count_reviews.company AND m.user_id=cash_count_reviews.reviewer AND m.role='owner') AND EXISTS (SELECT 1 FROM {schema}.cash_counts c WHERE c.company=cash_count_reviews.company AND c.id=cash_count_reviews.count_id AND c.counted<>c.expected)""",
    'posting_period_locks': """EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=posting_period_locks.company AND m.user_id=posting_period_locks.changed_by AND m.role='owner')""",
}

PROCUREMENT_CHECKS = {
    table: f"""EXISTS (SELECT 1 FROM {{schema}}.members m WHERE m.company={table}.company
        AND m.user_id={table}.actor AND m.role IN ('owner','accountant'))"""
    for table in ('supplier_receipts','supplier_invoices','purchase_orders','purchase_documents','supplier_payments','supplier_refunds','supplier_returns','unbilled_supplier_returns')
}
PROCUREMENT_CHECKS.update({
    'purchase_order_receipts': """EXISTS (
        SELECT 1 FROM {schema}.purchase_orders o JOIN {schema}.supplier_receipts r
          ON r.company=o.company AND r.supplier=o.supplier AND r.product=o.product
        WHERE o.company=purchase_order_receipts.company AND o.id=purchase_order_receipts.purchase_order
          AND r.id=purchase_order_receipts.receipt AND o.cancelled_at IS NULL)""",
    'purchase_document_lines': """EXISTS (
        SELECT 1 FROM {schema}.purchase_documents d JOIN {schema}.purchase_orders o
          ON o.company=d.company AND o.supplier=d.supplier
        WHERE d.company=purchase_document_lines.company AND d.id=purchase_document_lines.document
          AND o.id=purchase_document_lines.order_id)""",
    'supplier_invoice_receipts': """EXISTS (
        SELECT 1 FROM {schema}.supplier_invoices i JOIN {schema}.supplier_receipts a
          ON a.company=i.company AND a.id=i.receipt
        JOIN {schema}.supplier_receipts r ON r.company=a.company AND r.supplier=a.supplier
        WHERE i.company=supplier_invoice_receipts.company AND i.receipt=supplier_invoice_receipts.invoice_receipt
          AND r.id=supplier_invoice_receipts.receipt)""",
})

TRANSFER_CHECKS = {
    'inventory_counts': """EXISTS (
        SELECT 1 FROM {schema}.members m WHERE m.company=inventory_counts.company AND m.user_id=inventory_counts.actor
        AND (m.role IN ('owner','accountant') OR (m.role='rep' AND m.user_id=inventory_counts.stock_rep)))
        AND (stock_rep IS NULL OR EXISTS (SELECT 1 FROM {schema}.members m
          WHERE m.company=inventory_counts.company AND m.user_id=inventory_counts.stock_rep AND m.role='rep'))""",
    'inventory_count_reviews': """EXISTS (
        SELECT 1 FROM {schema}.members m JOIN {schema}.inventory_counts c ON c.company=m.company
        WHERE m.company=inventory_count_reviews.company AND m.user_id=inventory_count_reviews.reviewer
          AND m.role='owner' AND c.id=inventory_count_reviews.count_id AND c.counted<>c.expected)""",
    'stock_dispatch_incidents': """status='pending' AND settled_qty=0 AND
        {schema}.staff_dispatch_can_report(company,transfer,reporter,qty)""",
    'stock_transfers': """status='pending' AND EXISTS (
        SELECT 1 FROM {schema}.members m JOIN {schema}.members r ON r.company=m.company
        WHERE m.company=stock_transfers.company AND m.user_id=stock_transfers.actor
          AND r.user_id=stock_transfers.rep AND r.role='rep'
          AND (m.role IN ('owner','accountant') OR
               (m.role='rep' AND m.user_id=r.user_id AND direction='return')))""",
    'stock_dispatches': """EXISTS (
        SELECT 1 FROM {schema}.stock_transfers t WHERE t.company=stock_dispatches.company
          AND t.id=stock_dispatches.transfer AND t.direction='issue' AND t.status='posted')""",
    'stock_dispatch_movements': """EXISTS (
        SELECT 1 FROM {schema}.stock_transfers t JOIN {schema}.members m ON t.company=m.company
        WHERE t.company=stock_dispatch_movements.company AND t.id=stock_dispatch_movements.transfer
           AND t.direction='issue' AND t.status='posted' AND m.user_id=stock_dispatch_movements.actor
           AND ((kind='receive' AND m.role='rep' AND t.rep=m.user_id)
             OR (kind='recover' AND m.role IN ('owner','accountant'))))""",
}


OPENING_COLUMNS=('company','id','customer','actor','revision','previous_amount','amount','effective_on','effective_at','source','reason','created')
OPENING_INSERT=OPENING_COLUMNS[:-1]
OPENING_EVENTS={
    'journal': """(kind='opening_balance' AND EXISTS (
       SELECT 1 FROM {schema}.customer_opening_entries b WHERE b.company=journal.company AND b.id=journal.ref
         AND b.amount<>b.previous_amount AND abs(b.amount-b.previous_amount)=journal.amount
         AND b.effective_at=journal.posted_at AND debit=CASE WHEN b.amount>b.previous_amount THEN 'AR' ELSE 'OPENING_EQUITY' END
         AND credit=CASE WHEN b.amount>b.previous_amount THEN 'OPENING_EQUITY' ELSE 'AR' END))""",
    'audit': """(action='customer.opening_balance' AND EXISTS (
        SELECT 1 FROM {schema}.customer_opening_entries b WHERE b.company=audit.company AND b.id=audit.subject AND b.actor=audit.actor))""",
    'outbox': """EXISTS (SELECT 1 FROM {schema}.audit a JOIN {schema}.customer_opening_entries b
       ON b.company=a.company AND b.id=a.subject AND b.actor=a.actor
       WHERE a.id=outbox.id AND a.action='customer.opening_balance' AND outbox.event=a.action
         AND b.company=outbox.payload::jsonb->>'company' AND b.customer=outbox.payload::jsonb->>'customer'
         AND b.revision=(outbox.payload::jsonb->>'revision')::bigint
         AND b.amount-b.previous_amount=(outbox.payload::jsonb->>'delta')::bigint)""",
}



# 038 owner-managed affiliate financial commands use the same company-bound
# writer and journal sequence allocator as staff sales, never a privileged DSN.
AFFILIATE_READ={
    'affiliate_attributions': READ['affiliate_attributions']+('rate_bps',),
    'sales_documents': READ['sales_documents']+('receipt_id',),
    'affiliate_partners': ('company','partner','name','status'),
    'affiliate_order_receipts': ('company','document','receipt'),
    'commerce_identities': ('company','user_id','status'),
    'affiliate_finance_policies': ('company','enabled','review_days','revision','actor'),
    'affiliate_financial_entries': ('company','id','partner','document','request','kind','amount','debit','credit','actor'),
    'affiliate_payout_requests': ('company','id','partner','amount','status','created'),
}
AFFILIATE_INSERT={
    'affiliate_finance_policies': AFFILIATE_READ['affiliate_finance_policies'],
    'affiliate_financial_entries': AFFILIATE_READ['affiliate_financial_entries'],
}
AFFILIATE_UPDATE={'affiliate_finance_policies':('enabled','review_days','revision','actor'),
                  'affiliate_payout_requests':('status',)}
AFFILIATE_EVENTS={
    'journal': '''EXISTS (SELECT 1 FROM {schema}.affiliate_financial_entries e
       WHERE e.company=journal.company AND e.id=journal.ref AND e.kind=journal.kind
         AND e.amount=journal.amount AND e.debit=journal.debit AND e.credit=journal.credit
         AND e.actor=pg_catalog.current_setting('madar.affiliate_actor',true))''',
    'audit': '''(actor=pg_catalog.current_setting('madar.affiliate_actor',true) AND (
       EXISTS (SELECT 1 FROM {schema}.affiliate_financial_entries e WHERE e.company=audit.company
         AND e.id=audit.subject AND e.kind=audit.action AND e.actor=audit.actor)
       OR (action='affiliate.finance.policy' AND subject=company AND EXISTS
         (SELECT 1 FROM {schema}.affiliate_finance_policies p WHERE p.company=audit.company AND p.actor=audit.actor))
       OR EXISTS (SELECT 1 FROM {schema}.affiliate_payout_requests r WHERE r.company=audit.company
         AND r.id=audit.subject AND audit.action='affiliate.payout.'||r.status)))''',
    'outbox': '''EXISTS (SELECT 1 FROM {schema}.audit a WHERE a.id=outbox.id AND a.action=outbox.event
       AND a.company=outbox.payload::jsonb->>'company' AND a.actor=pg_catalog.current_setting('madar.affiliate_actor',true)
       AND a.action IN ('affiliate_accrual','affiliate_reversal','affiliate_payout','affiliate.payout.approved','affiliate.payout.paid','affiliate.payout.rejected'))''',
}

def _affiliate_bind(db,schema,login,oid,scope):
    namespace=sql.Identifier(schema)
    owner=sql.SQL("EXISTS (SELECT 1 FROM {}.members m WHERE m.company={}.company AND m.user_id=pg_catalog.current_setting('madar.affiliate_actor',true) AND m.role='owner')")
    for table in AFFILIATE_READ:
        if table in ('sales_documents','affiliate_attributions'):continue
        db.execute(sql.SQL('CREATE POLICY {} ON {} FOR SELECT TO {} USING ({})').format(
            sql.Identifier('affiliate_read_'+str(oid)),sql.Identifier(schema,table),login,scope))
    for table in AFFILIATE_INSERT:
        rule=owner.format(namespace,sql.Identifier(table))
        db.execute(sql.SQL("CREATE POLICY {} ON {} FOR INSERT TO {} WITH CHECK (({}) AND ({}) AND actor=pg_catalog.current_setting('madar.affiliate_actor',true))").format(
            sql.Identifier('affiliate_insert_'+str(oid)),sql.Identifier(schema,table),login,scope,rule))
    for table in AFFILIATE_UPDATE:
        rule=owner.format(namespace,sql.Identifier(table))
        old=sql.SQL(" AND status IN ('pending','approved')") if table=='affiliate_payout_requests' else sql.SQL('')
        new=sql.SQL(" AND status IN ('approved','paid','rejected')") if table=='affiliate_payout_requests' else sql.SQL(" AND actor=pg_catalog.current_setting('madar.affiliate_actor',true)")
        db.execute(sql.SQL('CREATE POLICY {} ON {} FOR UPDATE TO {} USING (({}) AND ({}){}) WITH CHECK (({}) AND ({}){})').format(
            sql.Identifier('affiliate_update_'+str(oid)),sql.Identifier(schema,table),login,scope,rule,old,scope,rule,new))


def _extend(db, schema, login, oid):
    namespace = sql.Identifier(schema)
    opening=pg.opening_balances_available(db)
    affiliate_finance=pg.affiliate_finance_available(db)
    custody_match = sql.SQL(transactions.CUSTODY_MATCH).format(
        schema=sql.SQL('{}.').format(namespace),company=sql.SQL('company_id'),product=sql.SQL('product_id'))
    db.execute(sql.SQL(FUNCTIONS).format(schema=namespace,custody_match=custody_match,
        inventory_revision=sql.SQL(REVISION).format(schema=sql.SQL('{}.').format(namespace),
            company=sql.SQL('company_id'),product=sql.SQL('product_id'),rep=sql.SQL('rep_id')),locks=sql.SQL(', ').join(
        sql.Identifier(schema,table) for table in transactions.runtime_lock_tables(38 if pg.affiliate_finance_available(db) else 37 if pg.commerce_identity_available(db) else 36 if opening else 35))),prepare=False)
    for name, signature in (('lock_staff_sale','text'),('staff_sale_sequence','text,text'),
                            ('staff_sale_stock','text,text'),('staff_remove_plan_item','text,text,text'),('staff_period_state','text'),('staff_inventory_revision','text,text,text'),('staff_return_custody_matches','text,text'),
                            ('staff_dispatch_can_report','text,text,text,bigint'),
                            ('staff_reschedule_dispatch','text,text,text,bigint,date')):
        qualified = sql.Identifier(schema,name)
        db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(signature)))
        db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(qualified,sql.SQL(signature),login))
    for privilege, contracts in (('SELECT',READ|({'customer_opening_entries':OPENING_COLUMNS} if opening else {})|(AFFILIATE_READ if affiliate_finance else {})),('INSERT',INSERT|({'customer_opening_entries':OPENING_INSERT} if opening else {})|(AFFILIATE_INSERT if affiliate_finance else {})),('UPDATE',UPDATE|(AFFILIATE_UPDATE if affiliate_finance else {}))):
        for relation, columns in contracts.items():
            db.execute(sql.SQL('GRANT {} ({}) ON {} TO {}').format(
                sql.SQL(privilege),sql.SQL(', ').join(map(sql.Identifier,columns)),
                sql.Identifier(schema,relation),login))
    scope = sql.SQL(receipts.COMPANY_SCOPE).format(schema=namespace)
    policy = sql.Identifier('staff_sale_'+str(oid))
    for relation in ADDED_SCOPE:
        db.execute(sql.SQL('CREATE POLICY {} ON {} TO {} USING ({}) WITH CHECK ({})').format(
            policy,sql.Identifier(schema,relation),login,scope,scope))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} FOR INSERT TO {}
        WITH CHECK (({}) AND user_id=pg_catalog.current_setting('madar.notification_user',true))
    """).format(sql.Identifier('staff_notice_mark_'+str(oid)),sql.Identifier(schema,'notification_reads'),login,scope))
    # Restrict sensitive GPS records to the authenticated actor within the company-bound
    # service login. Company-bound role alone must not expose arbitrary rep locations.
    for relation in ('location_devices','tracking_sessions'):
        scoped_actor=sql.SQL("""(rep=pg_catalog.current_setting('madar.tracking_actor',true)
            OR EXISTS(SELECT 1 FROM {schema}.members m WHERE m.company={table}.company
                      AND m.user_id=pg_catalog.current_setting('madar.tracking_actor',true) AND m.role='owner'))""").format(
                          schema=namespace,table=sql.Identifier(relation))
        db.execute(sql.SQL("CREATE POLICY {} ON {} AS RESTRICTIVE FOR SELECT TO {} USING ({})").format(
            sql.Identifier('staff_tracking_read_'+str(oid)),sql.Identifier(schema,relation),login,scoped_actor))
        db.execute(sql.SQL("CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {} WITH CHECK (rep=pg_catalog.current_setting('madar.tracking_actor',true) AND EXISTS(SELECT 1 FROM {schema}.members m WHERE m.company={table}.company AND m.user_id={table}.rep AND m.role='rep'))").format(
            sql.Identifier('staff_tracking_insert_'+str(oid)),sql.Identifier(schema,relation),login,schema=namespace,table=sql.Identifier(relation)))
        state=sql.Identifier('revoked_at' if relation=='location_devices' else 'ended_at')
        db.execute(sql.SQL("CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {} USING (({}) AND {} IS NULL) WITH CHECK (({}) AND {} IS NOT NULL)").format(
            sql.Identifier('staff_tracking_update_'+str(oid)),sql.Identifier(schema,relation),login,scoped_actor,state,scoped_actor,state))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR SELECT TO {} USING (
            EXISTS (SELECT 1 FROM {schema}.tracking_sessions t WHERE t.company=location_events.company AND t.id=location_events.session))
    """).format(sql.Identifier('staff_tracking_event_read_'+str(oid)),sql.Identifier(schema,'location_events'),login,schema=namespace))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {} WITH CHECK (
            EXISTS (SELECT 1 FROM {schema}.tracking_sessions t JOIN {schema}.location_devices d
              ON d.company=t.company AND d.id=t.device AND d.rep=t.rep
              WHERE t.company=location_events.company AND t.id=location_events.session
                AND t.rep=pg_catalog.current_setting('madar.tracking_actor',true)
                AND d.revoked_at IS NULL AND captured_at>=t.started_at AND captured_at<COALESCE(t.ended_at,t.expires_at)))
    """).format(sql.Identifier('staff_tracking_event_'+str(oid)),sql.Identifier(schema,'location_events'),login,schema=namespace))
    # Migration 026 already provides scoped SELECT for quotations. Preserve that policy and
    # restrict mutations to issued lines and conversion to their matching order line.
    quote = sql.Identifier(schema,'quotations')
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} FOR INSERT TO {}
        WITH CHECK (({}) AND status='issued' AND order_id IS NULL)
    """).format(sql.Identifier('staff_quote_create_'+str(oid)),quote,login,scope))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} FOR UPDATE TO {}
        USING (({}) AND status='issued')
        WITH CHECK (({}) AND ((status='void' AND order_id IS NULL) OR (
            status='converted' AND EXISTS (
                SELECT 1 FROM {schema}.orders o
                JOIN {schema}.sales_document_lines l ON l.company=o.company AND l.order_id=o.id
                JOIN {schema}.sales_documents d ON d.company=l.company AND d.id=l.document
                JOIN {schema}.sales_document_lines ql ON ql.company=d.company AND ql.document=d.source_quote
                WHERE o.company=quotations.company AND o.id=quotations.order_id
                  AND ql.quote_id=quotations.id AND o.customer=quotations.customer
                  AND o.product=quotations.product AND o.qty=quotations.qty
                  AND o.total=COALESCE(quotations.commercial_total,quotations.qty::numeric*quotations.unit_price)))))
    """).format(sql.Identifier('staff_quote_advance_'+str(oid)),quote,login,scope,scope,schema=namespace))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {}
        WITH CHECK (source_quote IS NULL OR (kind='orders' AND EXISTS (
            SELECT 1 FROM {schema}.sales_document_lines l
            JOIN {schema}.quotations q ON q.company=l.company AND q.id=l.quote_id
            WHERE l.company=sales_documents.company AND l.document=sales_documents.source_quote
              AND q.customer=sales_documents.customer AND q.status='issued')))
    """).format(sql.Identifier('staff_sale_create_'+str(oid)),sql.Identifier(schema,'sales_documents'),
                login,schema=namespace))
    # The migrated policies already bind both relations to the company.
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {}
        WITH CHECK (EXISTS (
            SELECT 1 FROM {schema}.members m JOIN {schema}.customers c ON c.company=m.company
            WHERE m.company=orders.company AND m.user_id=orders.actor AND c.id=orders.customer
              AND (m.role IN ('owner','accountant') OR (m.role='rep' AND c.rep=m.user_id
                  AND (orders.stock_rep IS NULL OR orders.stock_rep=m.user_id))))
            AND (stock_rep IS NULL OR EXISTS (
                SELECT 1 FROM {schema}.members m WHERE m.company=orders.company
                  AND m.user_id=orders.stock_rep AND m.role='rep')))
    """).format(sql.Identifier('staff_order_insert_'+str(oid)),sql.Identifier(schema,'orders'),
                login,schema=namespace))
    for relation, rule in (RETURN_CHECKS|TRANSFER_CHECKS|PROCUREMENT_CHECKS|FINANCE_CHECKS|CATALOG_CHECKS|FIELD_CHECKS).items():
        db.execute(sql.SQL('CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {} WITH CHECK ({})').format(
            sql.Identifier('staff_return_insert_'+str(oid)),sql.Identifier(schema,relation),login,
            sql.SQL(rule).format(schema=namespace)))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {}
        USING (status IN ('pending','approved') AND stock_rep IS NULL)
        WITH CHECK (status IN ('approved','rejected','received') AND
            (stock_rep IS NULL OR EXISTS (
                SELECT 1 FROM {schema}.orders o JOIN {schema}.members m ON m.company=o.company
                WHERE o.company=sales_returns.company AND o.id=sales_returns.order_id
                  AND o.stock_rep IS NOT NULL AND m.user_id=sales_returns.stock_rep AND m.role='rep')))
    """).format(sql.Identifier('staff_return_update_'+str(oid)),sql.Identifier(schema,'sales_returns'),
                login,schema=namespace))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {}
        USING (status='pending')
        WITH CHECK (status IN ('posted','rejected') AND EXISTS (
            SELECT 1 FROM {schema}.members m WHERE m.company=stock_transfers.company
              AND m.user_id=stock_transfers.reviewer AND m.role IN ('owner','accountant')))
    """).format(sql.Identifier('staff_stock_review_'+str(oid)),sql.Identifier(schema,'stock_transfers'),
                login,schema=namespace))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {}
        WITH CHECK (stock>0 AND reserved=0 AND EXISTS (
            SELECT 1 FROM {schema}.members m WHERE m.company=stock_custody.company
              AND m.user_id=stock_custody.rep AND m.role='rep'))
    """).format(sql.Identifier('staff_return_custody_insert_'+str(oid)),sql.Identifier(schema,'stock_custody'),
                login,schema=namespace))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {}
        USING (EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=stock_custody.company
                        AND m.user_id=stock_custody.rep AND m.role='rep'))
        WITH CHECK (EXISTS (SELECT 1 FROM {schema}.members m WHERE m.company=stock_custody.company
                        AND m.user_id=stock_custody.rep AND m.role='rep'))
    """).format(sql.Identifier('staff_return_custody_update_'+str(oid)),sql.Identifier(schema,'stock_custody'),
                login,schema=namespace))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {}
        USING (status='pending')
        WITH CHECK (status IN ('approved','dismissed') AND EXISTS (
            SELECT 1 FROM {schema}.members m WHERE m.company=stock_dispatch_incidents.company
              AND m.user_id=stock_dispatch_incidents.reviewer AND m.role='owner'))
    """).format(sql.Identifier('staff_incident_review_'+str(oid)),sql.Identifier(schema,'stock_dispatch_incidents'),
                login,schema=namespace))
    for table in ('cash_handovers','expenses'):
        db.execute(sql.SQL("""CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {} USING (status='pending') WITH CHECK
            (status IN ('approved','rejected') AND EXISTS (SELECT 1 FROM {}.members m
             WHERE m.company={}.company AND m.user_id={}.reviewed_by AND m.role IN ('owner','accountant')))""").format(
            sql.Identifier('staff_finance_review_'+str(oid)),sql.Identifier(schema,table),login,namespace,sql.Identifier(table),sql.Identifier(table)))
    db.execute(sql.SQL('CREATE POLICY {} ON {} AS RESTRICTIVE FOR UPDATE TO {} WITH CHECK ({})').format(
        sql.Identifier('staff_period_change_'+str(oid)),sql.Identifier(schema,'posting_period_locks'),login,
        sql.SQL(FINANCE_CHECKS['posting_period_locks']).format(schema=namespace)))
    if affiliate_finance:
        _affiliate_bind(db,schema,login,oid,scope)
        if pg.affiliate_automation_available(db):
            db.execute(sql.SQL("GRANT SELECT(automatic_reconciliation),INSERT(automatic_reconciliation),UPDATE(automatic_reconciliation) ON {} TO {}").format(sql.Identifier(schema,"affiliate_finance_policies"),login))
    for relation, rule in SALE_EVENTS.items():
        condition = sql.SQL('({}) OR ({})').format(
            sql.SQL(receipts.CHECKS[relation]).format(schema=namespace),sql.SQL(rule).format(
                schema=namespace,order_events=sql.SQL(ORDER_EVENTS),document_events=sql.SQL(DOCUMENT_EVENTS),
                transfer_events=sql.SQL(TRANSFER_EVENTS)))
        if opening and relation in OPENING_EVENTS:
            condition=sql.SQL('({}) OR ({})').format(condition,sql.SQL(OPENING_EVENTS[relation]).format(schema=namespace))
        if affiliate_finance:
            condition=sql.SQL('({}) OR ({})').format(condition,sql.SQL(AFFILIATE_EVENTS[relation]).format(schema=namespace))
        db.execute(sql.SQL('ALTER POLICY {} ON {} WITH CHECK ({})').format(
            sql.Identifier('stage_receipts_'+str(oid)),sql.Identifier(schema,relation),condition))


def bind(dsn, schema, principal, company):
    receipts.bind(dsn,schema,principal,company,extend=_extend)


class SalesWriter:
    def __init__(self, dsn, schema, filename):
        self.schema = schema
        try:
            self.dsns = load_company_dsns(dsn,filename)
            for company, company_dsn in self.dsns.items():
                with closing(pg.connect(company_dsn,schema)) as db, postgres_tenant.tenant_transaction(db,schema,company):
                    self.require_role(db)
        except (OSError, ValueError, pg.DatabaseError):
            raise ValueError('Invalid or unavailable PostgreSQL staging sales writer configuration.') from None

    def require_role(self, db):
        opening=pg.opening_balances_available(db)
        affiliate_finance=pg.affiliate_finance_available(db)
        read_columns=READ|({'customer_opening_entries':OPENING_COLUMNS} if opening else {})|(AFFILIATE_READ if affiliate_finance else {})
        insert_columns=INSERT|({'customer_opening_entries':OPENING_INSERT} if opening else {})|(AFFILIATE_INSERT if affiliate_finance else {})
        if opening and not pg.one(db,"SELECT has_column_privilege('customer_opening_entries','amount','SELECT') AND has_column_privilege('customer_opening_entries','amount','INSERT') AS ok")['ok']:
            raise PermissionError('Migration 036 needs a fresh sales writer binding.')
        if affiliate_finance:
            for permission,contract in (('SELECT',AFFILIATE_READ),('INSERT',AFFILIATE_INSERT),('UPDATE',AFFILIATE_UPDATE)):
                for relation,columns in contract.items():
                    if not pg.one(db,"SELECT bool_and(has_column_privilege(%s,c,%s)) AS ok FROM unnest(%s::text[]) c",relation,permission,list(columns))['ok']:
                        raise PermissionError('Migration 038 requires fresh finance writer binding.')
        if pg.affiliate_automation_available(db) and not pg.one(db,"SELECT has_column_privilege('affiliate_finance_policies','automatic_reconciliation','SELECT') AND has_column_privilege('affiliate_finance_policies','automatic_reconciliation','INSERT') AND has_column_privilege('affiliate_finance_policies','automatic_reconciliation','UPDATE') AS ok")['ok']:
            raise PermissionError('Migration 039 requires a fresh finance writer binding.')
        if postgres_tenant.eligible_role(db,self.schema,db.info.user) is None:
            raise PermissionError('Sales writer requires an eligible login.')
        if not pg.one(db, """
            SELECT bool_and(row_security_active(name::regclass))
              AND has_function_privilege('lock_staff_sale(text)','EXECUTE')
              AND has_function_privilege('staff_period_state(text)','EXECUTE')
              AND has_function_privilege('staff_inventory_revision(text,text,text)','EXECUTE')
              AND has_function_privilege('staff_reschedule_dispatch(text,text,text,bigint,date)','EXECUTE')
              AND NOT EXISTS (
                  SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                  WHERE n.nspname=current_schema() AND c.relkind IN ('r','p','v','m','f')
                    AND (has_table_privilege(c.oid,'DELETE,TRUNCATE,REFERENCES,TRIGGER')
                      OR has_any_column_privilege(c.oid,'REFERENCES')
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'SELECT'))
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'INSERT'))
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'UPDATE')))
              ) AS safe
            FROM unnest(%s::text[]) AS tables(name)
        """,sorted(receipts.READ_COLUMNS.keys()|read_columns.keys()),sorted(receipts.INSERT_COLUMNS.keys()|insert_columns.keys()),
            list(UPDATE|(AFFILIATE_UPDATE if affiliate_finance else {})),sorted((receipts.READ_COLUMNS.keys()|receipts.INSERT_COLUMNS.keys()|read_columns.keys()|insert_columns.keys())-
                                {'sales_account_entries','sales_dispatch_progress','sales_purchase_receipt_check','sales_supplier_return_check','sales_custody_check','operating_accounts'}))['safe']:
            raise PermissionError('Sales writer has missing or unsafe privileges.')

    @contextmanager
    def locked_company(self, company):
        dsn = self.dsns.get(company)
        if dsn is None:
            raise core.Problem(503, 'postgres_staging_unavailable')
        try:
            with closing(pg.connect(dsn,self.schema)) as db, postgres_tenant.tenant_transaction(
                    db,self.schema,company,writable=True):
                self.require_role(db)
                db.execute('SELECT lock_staff_sale(%s)',(company,))
                yield db
        except PermissionError:
            raise core.Problem(503, 'postgres_staging_unavailable') from None

    def receive(self, company, actor, customer, key, data):
        core.receipt_amount(data)
        with self.locked_company(company) as db:
            sequences=pg.one(db,'SELECT * FROM receipt_write_sequences(%s)',company)
            return transactions.authorized_command(db,company,actor,key,f'/customers/{customer}/receipts',data,
                partial(transactions.receipt_operation,sequences=sequences),customer_lookup=lambda conn,c:customer)

    def run(self, company, actor, key, route, data, operation, **scope):
        with self.locked_company(company) as db:
            return transactions.authorized_command(db,company,actor,key,route,data,operation,**scope)

    def tracking(self,company,actor,route,data,credential):
        from madar import postgres_tracking
        with self.locked_company(company) as db:
            return postgres_tracking.command(db,company,actor,route,data,credential)

    def field(self,company,actor,key,route,data):
        from madar import postgres_field
        with self.locked_company(company) as db:
            return postgres_field.command(db,company,actor,key,route,data,scoped=True)

    def catalog(self,company,actor,key,route,data):
        from madar import postgres_catalog
        with self.locked_company(company) as db:
            return postgres_catalog.command(db,company,actor,key,route,data)

    def finance(self,company,actor,key,route,data):
        from madar import postgres_finance
        with self.locked_company(company) as db:
            return postgres_finance.command(db,company,actor,key,route,data,scoped=True)

    def procurement(self,company,actor,key,route,data):
        from madar import postgres_procurement
        with self.locked_company(company) as db:
            return postgres_procurement.command(db,company,actor,key,route,data,scoped=True)

    def inventory_settings(self,company,actor,key,route,data,**scope):
        from madar import postgres_inventory_counts
        with self.locked_company(company) as db:
            return postgres_inventory_counts.settings_command(db,company,actor,key,route,data,**scope)

    def inventory_count(self,company,actor,key,route,data,**scope):
        from madar import postgres_inventory_counts
        with self.locked_company(company) as db:
            return postgres_inventory_counts.write_command(db,company,actor,key,route,data,scoped=True,**scope)

    def transfer(self,company,actor,key,route,data,**scope):
        from madar import postgres_stock_custody
        with self.locked_company(company) as db:
            return postgres_stock_custody.write_command(db,company,actor,key,route,data,scoped=True,**scope)

    def create(self, company, actor, key, data):
        transactions.validate_order_document(data)
        return self.run(company,actor,key,'/sales-documents/orders',data,
                        partial(transactions._sale,lifecycle=True,scoped=True))

    def create_quote(self, company, actor, key, data):
        transactions.validate_quote_document(data)
        return self.run(company,actor,key,'/sales-documents/quotations',data,transactions._quote)

    def advance_quote(self, company, actor, quote, key, action, data):
        return transactions.run_quote_line(self.run,company,actor,quote,key,action,data,scoped=True)

    def transition(self, company, actor, order, key, action, data):
        roles = transactions._order_action_roles(action,data)

        def advance(db, company, actor, role, customer, data):
            line = pg.one(db, """
                SELECT l.document FROM sales_document_lines l
                JOIN sales_documents d ON d.company=l.company AND d.id=l.document
                LEFT JOIN online_orders o ON o.company=d.company AND o.document=d.id
                WHERE l.company=%s AND l.order_id=%s AND (%s <> 'approve' OR o.document IS NULL)
            """, company, order, action)
            if line is None:
                raise core.Problem(409,'postgres_write_scope')
            return transactions._advance(db,company,actor,role,customer,line['document'],action,data,scoped=True)

        return self.run(company,actor,key,f'/orders/{order}/{action}',data,advance,roles=roles,
                        customer_lookup=lambda db,c:transactions._order_customer(db,c,order))


    def request_return(self,company,actor,order,key,data):
        return transactions.run_order_return(self.run,company,actor,order,key,data,scoped=True)

    def advance_return(self,company,actor,reference,key,action,data):
        return transactions.run_return_transition(self.run,company,actor,reference,key,action,data,scoped=True)

    def refund(self,company,actor,customer,key,data):
        return transactions.run_customer_refund(self.run,company,actor,customer,key,data,scoped=True)


def main():
    parser = argparse.ArgumentParser(description='Bind a dedicated staff sales writer to one staging company.')
    parser.add_argument('schema')
    parser.add_argument('login')
    parser.add_argument('company')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login,args.company)
    except (ValueError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging sales writer. Check the schema, login and company.\n')


if __name__ == '__main__':
    main()
