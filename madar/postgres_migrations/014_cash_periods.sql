CREATE TABLE cash_counts (
    company TEXT NOT NULL, id TEXT NOT NULL, actor TEXT NOT NULL,
    expected BIGINT NOT NULL, counted BIGINT NOT NULL CHECK(counted BETWEEN 0 AND 9999999999),
    journal_revision BIGINT NOT NULL CHECK(journal_revision>=0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE TABLE cash_count_reviews (
    company TEXT NOT NULL, count_id TEXT NOT NULL, reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adjust','close')),
    reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 250),
    created TIMESTAMPTZ NOT NULL,
    PRIMARY KEY(company,count_id),
    FOREIGN KEY(company,count_id) REFERENCES cash_counts(company,id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id)
);

CREATE TABLE posting_period_locks (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    closed_through DATE, cutoff_utc TIMESTAMPTZ,
    revision BIGINT NOT NULL CHECK(revision>0),
    reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 250),
    changed_by TEXT NOT NULL, changed_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY(company,changed_by) REFERENCES members(company,user_id),
    CHECK ((closed_through IS NULL) = (cutoff_utc IS NULL)),
    CHECK (cutoff_utc = ((closed_through+1)::timestamp AT TIME ZONE 'Africa/Cairo'))
);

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
);

CREATE VIEW sales_cash_count_check WITH (security_invoker=true) AS
    SELECT c.company,c.id,c.expected,c.counted,c.journal_revision,c.counted-c.expected AS difference,
           r.decision,j.kind AS posted_kind,j.amount AS posted_amount,j.debit AS posted_debit,j.credit AS posted_credit
    FROM cash_counts c
    LEFT JOIN cash_count_reviews r ON r.company=c.company AND r.count_id=c.id
    LEFT JOIN journal j ON j.company=c.company AND j.ref=c.id AND j.kind IN ('cash_shortage','cash_surplus');

CREATE FUNCTION guard_posting_period() RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    boundary timestamptz;
BEGIN
    -- Serialize a close or reopen with journal insertion for this company.
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Posting guard requires READ COMMITTED' USING ERRCODE='0A000';
    END IF;
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(TG_TABLE_SCHEMA || ':madar posting period:' || NEW.company,0));
    IF TG_TABLE_NAME='posting_period_locks' THEN
        RETURN NEW;
    END IF;
    EXECUTE format('SELECT cutoff_utc FROM %I.posting_period_locks WHERE company=$1',TG_TABLE_SCHEMA)
        INTO boundary USING NEW.company;
    IF boundary IS NOT NULL AND (NEW.posted_at IS NULL OR NEW.posted_at<boundary) THEN
        RAISE EXCEPTION 'posting_period_closed' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;

CREATE TRIGGER posting_period_journal_guard BEFORE INSERT ON journal
    FOR EACH ROW EXECUTE FUNCTION guard_posting_period();
CREATE TRIGGER posting_period_change_guard BEFORE INSERT OR UPDATE ON posting_period_locks
    FOR EACH ROW EXECUTE FUNCTION guard_posting_period();

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    table_name text;
    login_name name;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['cash_counts','cash_count_reviews','posting_period_locks']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,table_name);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,table_name,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,table_name);
    END LOOP;
    REVOKE ALL ON sales_cash_count_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,expected,counted,journal_revision) ON %I.cash_counts TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,count_id,decision) ON %I.cash_count_reviews TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,closed_through,cutoff_utc,revision) ON %I.posting_period_locks TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_cash_count_check TO %I',pilot_schema,login_name);
    END LOOP;
END;
$policies$;
