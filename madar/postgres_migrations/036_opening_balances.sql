-- Additive customer opening and correction documents. No historical row replacement.
DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM tenant_bindings) THEN
        RAISE EXCEPTION 'Migration 036 requires fresh staging staff bindings';
    END IF;
END;
$guard$;
CREATE TABLE customer_opening_entries (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL, actor TEXT NOT NULL,
    revision BIGINT NOT NULL CHECK (revision>0),
    previous_amount BIGINT NOT NULL CHECK (previous_amount BETWEEN -1000000000000 AND 1000000000000),
    amount BIGINT NOT NULL CHECK (amount BETWEEN -1000000000000 AND 1000000000000),
    effective_on DATE NOT NULL, effective_at TIMESTAMPTZ NOT NULL,
    source TEXT NOT NULL CHECK (length(btrim(source)) BETWEEN 1 AND 250),
    reason TEXT NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 250),
    created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id), UNIQUE(company,customer,revision),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    CHECK ((revision=1 AND previous_amount=0) OR (revision>1 AND amount<>previous_amount)),
    CHECK (effective_at=effective_on::timestamp AT TIME ZONE 'Africa/Cairo')
);
ALTER TABLE operating_accounts DROP CONSTRAINT operating_accounts_category_check;
ALTER TABLE operating_accounts ADD CONSTRAINT operating_accounts_category_check
    CHECK (category IN ('asset','liability','revenue','contra_revenue','expense','equity'));
INSERT INTO operating_accounts(code,standard_name,category,normal_side,display_order)
    VALUES ('OPENING_EQUITY','حقوق الملكية الافتتاحية','equity','credit',1000);

ALTER TABLE journal DROP CONSTRAINT journal_accounts_by_kind;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit IN ('CASH','REP_CUSTODY') AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
    OR (kind='customer_refund' AND debit='AR' AND credit='CASH')
    OR (kind='handover' AND debit='CASH' AND credit='REP_CUSTODY')
    OR (kind='expense' AND debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))
    OR (kind='supplier_invoice' AND debit='PURCHASES_CLEARING' AND credit='AP')
    OR (kind='supplier_payment' AND debit='AP' AND credit='CASH')
    OR (kind='supplier_return' AND debit='AP' AND credit='PURCHASES_CLEARING')
    OR (kind='supplier_refund' AND debit='CASH' AND credit='AP')
    OR (kind='cash_shortage' AND debit='CASH_SHORTAGE' AND credit='CASH')
    OR (kind='cash_surplus' AND debit='CASH' AND credit='CASH_SURPLUS')
   OR (kind='opening_balance' AND ((debit='AR' AND credit='OPENING_EQUITY') OR (debit='OPENING_EQUITY' AND credit='AR')))
);

CREATE OR REPLACE VIEW sales_account_entries WITH (security_invoker=true) AS
    SELECT j.company,o.customer,j.source_sequence,j.ref,j.kind,j.amount AS debit,0::BIGINT AS credit,
           COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company
                     AND a.action='invoice.posted' AND a.subject=j.ref)) AS posted_at
    FROM journal j JOIN orders o ON o.company=j.company AND o.id=j.ref WHERE j.kind='invoice'
    UNION ALL
    SELECT j.company,r.customer,j.source_sequence,j.ref,j.kind,0::BIGINT,j.amount,COALESCE(j.posted_at,r.created)
    FROM journal j JOIN receipts r ON r.company=j.company AND r.id=j.ref WHERE j.kind='receipt'
    UNION ALL
    SELECT j.company,o.customer,j.source_sequence,j.ref,j.kind,0::BIGINT,j.amount,COALESCE(j.posted_at,r.received_at)
    FROM journal j JOIN sales_returns r ON r.company=j.company AND r.id=j.ref
    JOIN orders o ON o.company=r.company AND o.id=r.order_id WHERE j.kind='sale_return'
    UNION ALL
    SELECT j.company,r.customer,j.source_sequence,j.ref,j.kind,j.amount,0::BIGINT,COALESCE(j.posted_at,r.created)
    FROM journal j JOIN customer_refunds r ON r.company=j.company AND r.id=j.ref WHERE j.kind='customer_refund'
    UNION ALL
    SELECT j.company,b.customer,j.source_sequence,j.ref,j.kind,
           CASE WHEN b.amount>b.previous_amount THEN j.amount ELSE 0::BIGINT END,
           CASE WHEN b.amount<b.previous_amount THEN j.amount ELSE 0::BIGINT END,j.posted_at
    FROM journal j JOIN customer_opening_entries b ON b.company=j.company AND b.id=j.ref
    WHERE j.kind='opening_balance';

ALTER TABLE customer_opening_entries ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON customer_opening_entries USING (
    company=(SELECT b.company FROM tenant_bindings b
       WHERE b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
         AND b.company=pg_catalog.current_setting('madar.company',true))
);
REVOKE ALL ON customer_opening_entries FROM PUBLIC;

-- Serialize opening revisions and verify provenance, role, effective date and
-- accounting period even for an explicit zero opening with no monetary journal.
CREATE FUNCTION validate_opening_entry() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE prior record; boundary timestamptz; role_name text;
BEGIN
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(TG_TABLE_SCHEMA || ':madar posting period:' || NEW.company,0));
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(TG_TABLE_SCHEMA || ':opening:' || NEW.company || ':' || NEW.customer,0));
    EXECUTE format('SELECT role FROM %I.members WHERE company=$1 AND user_id=$2',TG_TABLE_SCHEMA)
        INTO role_name USING NEW.company,NEW.actor;
    IF role_name IS DISTINCT FROM 'owner' THEN RAISE EXCEPTION 'opening_owner_required' USING ERRCODE='42501'; END IF;
    EXECUTE format('SELECT cutoff_utc FROM %I.posting_period_locks WHERE company=$1',TG_TABLE_SCHEMA)
        INTO boundary USING NEW.company;
    IF NEW.effective_at<boundary THEN RAISE EXCEPTION 'posting_period_closed' USING ERRCODE='23514'; END IF;
    IF NEW.effective_on>(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date THEN
        RAISE EXCEPTION 'invalid_opening_date' USING ERRCODE='23514';
    END IF;
    EXECUTE format('SELECT revision,amount,effective_on FROM %I.customer_opening_entries WHERE company=$1 AND customer=$2 ORDER BY revision DESC LIMIT 1',TG_TABLE_SCHEMA)
        INTO prior USING NEW.company,NEW.customer;
    IF NEW.revision<>COALESCE(prior.revision,0)+1 OR NEW.previous_amount<>COALESCE(prior.amount,0)
       OR (prior.effective_on IS NOT NULL AND NEW.effective_on<prior.effective_on) THEN
        RAISE EXCEPTION 'opening_changed' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$body$;
CREATE TRIGGER opening_revision_guard BEFORE INSERT ON customer_opening_entries
    FOR EACH ROW EXECUTE FUNCTION validate_opening_entry();

CREATE FUNCTION immutable_opening_entry() RETURNS trigger LANGUAGE plpgsql AS $body$
BEGIN
    RAISE EXCEPTION 'opening_history_immutable' USING ERRCODE='23514';
END;
$body$;
CREATE TRIGGER opening_history_guard BEFORE UPDATE OR DELETE ON customer_opening_entries
    FOR EACH ROW EXECUTE FUNCTION immutable_opening_entry();
CREATE TRIGGER opening_journal_history_guard BEFORE UPDATE OR DELETE ON journal
    FOR EACH ROW WHEN (OLD.kind='opening_balance') EXECUTE FUNCTION immutable_opening_entry();

-- Both sides of the relationship are checked at transaction commit.
CREATE FUNCTION check_opening_journal() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE b record; j record; ref_id text;
BEGIN
    IF TG_TABLE_NAME='journal' THEN ref_id=NEW.ref; ELSE ref_id=NEW.id; END IF;
    EXECUTE format('SELECT amount,previous_amount,effective_at FROM %I.customer_opening_entries WHERE company=$1 AND id=$2',TG_TABLE_SCHEMA)
        INTO b USING NEW.company,ref_id;
    EXECUTE format('SELECT amount,debit,credit,posted_at FROM %I.journal WHERE company=$1 AND kind=''opening_balance'' AND ref=$2',TG_TABLE_SCHEMA)
        INTO j USING NEW.company,ref_id;
    IF b.amount IS NULL OR (b.amount=b.previous_amount AND j.amount IS NOT NULL)
       OR (b.amount<>b.previous_amount AND
           (j.amount IS DISTINCT FROM abs(b.amount-b.previous_amount)
            OR j.posted_at IS DISTINCT FROM b.effective_at
            OR j.debit IS DISTINCT FROM CASE WHEN b.amount>b.previous_amount THEN 'AR' ELSE 'OPENING_EQUITY' END
            OR j.credit IS DISTINCT FROM CASE WHEN b.amount>b.previous_amount THEN 'OPENING_EQUITY' ELSE 'AR' END)) THEN
        RAISE EXCEPTION 'opening_journal_mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END;
$body$;
CREATE CONSTRAINT TRIGGER opening_document_reconciles AFTER INSERT ON customer_opening_entries
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_opening_journal();
CREATE CONSTRAINT TRIGGER opening_journal_reconciles AFTER INSERT ON journal
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.kind='opening_balance') EXECUTE FUNCTION check_opening_journal();
CREATE TRIGGER opening_journal_no_relabel BEFORE UPDATE ON journal
    FOR EACH ROW WHEN (NEW.kind='opening_balance' AND OLD.kind<>'opening_balance')
    EXECUTE FUNCTION immutable_opening_entry();
