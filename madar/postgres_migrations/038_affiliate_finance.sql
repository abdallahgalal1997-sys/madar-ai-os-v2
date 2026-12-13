-- Disposable additive finance ledger extension. No external payment integration.
DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM tenant_bindings) THEN
        RAISE EXCEPTION 'Migration 038 requires fresh staging staff bindings';
    END IF;
END;
$guard$;
CREATE TABLE affiliate_finance_policies (
 company TEXT PRIMARY KEY REFERENCES companies(id), enabled BOOLEAN NOT NULL DEFAULT FALSE,
 review_days INTEGER NOT NULL CHECK(review_days BETWEEN 0 AND 365),
 revision BIGINT NOT NULL CHECK(revision>0), actor TEXT NOT NULL,
 FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
ALTER TABLE affiliate_payout_requests DROP CONSTRAINT affiliate_payout_requests_status_check;
ALTER TABLE affiliate_payout_requests ADD CONSTRAINT affiliate_payout_requests_status_check CHECK(status IN ('pending','approved','paid','rejected'));
ALTER TABLE affiliate_payout_requests ADD CONSTRAINT affiliate_payout_partner_key UNIQUE(company,id,partner);
INSERT INTO operating_accounts(code,standard_name,category,normal_side,display_order) VALUES
 ('AFFILIATE_EXPENSE','مصروف عمولات الشركاء','expense','debit',1010),
 ('AFFILIATE_PAYABLE','عمولات شركاء مستحقة','liability','credit',1020),
 ('AFFILIATE_RECOVERABLE','مبالغ شركاء مستردة','asset','debit',1030);
CREATE TABLE affiliate_financial_entries (
 company TEXT NOT NULL, id TEXT NOT NULL, partner TEXT NOT NULL, document TEXT, request TEXT,
 kind TEXT NOT NULL CHECK(kind IN ('affiliate_accrual','affiliate_reversal','affiliate_payout')),
 amount BIGINT NOT NULL CHECK(amount>0), debit TEXT NOT NULL REFERENCES operating_accounts(code),
 credit TEXT NOT NULL REFERENCES operating_accounts(code), actor TEXT NOT NULL,
 created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id),
 FOREIGN KEY(company,partner) REFERENCES affiliate_partners(company,partner),
 FOREIGN KEY(company,document,partner) REFERENCES affiliate_attributions(company,document,partner),
 FOREIGN KEY(company,request,partner) REFERENCES affiliate_payout_requests(company,id,partner),
 FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
 CHECK ((kind='affiliate_accrual' AND document IS NOT NULL AND request IS NULL AND debit='AFFILIATE_EXPENSE' AND credit IN ('AFFILIATE_PAYABLE','AFFILIATE_RECOVERABLE'))
 OR (kind='affiliate_reversal' AND document IS NOT NULL AND request IS NULL AND credit='AFFILIATE_EXPENSE' AND debit IN ('AFFILIATE_PAYABLE','AFFILIATE_RECOVERABLE'))
 OR (kind='affiliate_payout' AND document IS NULL AND request IS NOT NULL AND debit='AFFILIATE_PAYABLE' AND credit='CASH'))
);
CREATE UNIQUE INDEX affiliate_payout_once ON affiliate_financial_entries(company,request) WHERE request IS NOT NULL;
ALTER TABLE affiliate_finance_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE affiliate_financial_entries ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON affiliate_finance_policies,affiliate_financial_entries FROM PUBLIC;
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

 OR (kind='affiliate_accrual' AND debit='AFFILIATE_EXPENSE' AND credit IN ('AFFILIATE_PAYABLE','AFFILIATE_RECOVERABLE'))
 OR (kind='affiliate_reversal' AND credit='AFFILIATE_EXPENSE' AND debit IN ('AFFILIATE_PAYABLE','AFFILIATE_RECOVERABLE'))
 OR (kind='affiliate_payout' AND debit='AFFILIATE_PAYABLE' AND credit='CASH')
);
-- Match both sides of the immutable financial document to the central journal.
CREATE FUNCTION check_affiliate_journal() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE a record; j record; ref_id text;
BEGIN
    IF TG_TABLE_NAME='journal' THEN ref_id=NEW.ref; ELSE ref_id=NEW.id; END IF;
    EXECUTE format('SELECT kind,amount,debit,credit FROM %I.affiliate_financial_entries WHERE company=$1 AND id=$2',TG_TABLE_SCHEMA)
        INTO a USING NEW.company,ref_id;
    EXECUTE format('SELECT amount,debit,credit FROM %I.journal WHERE company=$1 AND kind=$2 AND ref=$3',TG_TABLE_SCHEMA)
        INTO j USING NEW.company,a.kind,ref_id;
    IF a.kind IS NULL OR (TG_TABLE_NAME='journal' AND NEW.kind IS DISTINCT FROM a.kind) OR j.amount IS DISTINCT FROM a.amount OR j.debit IS DISTINCT FROM a.debit OR j.credit IS DISTINCT FROM a.credit THEN
        RAISE EXCEPTION 'affiliate_journal_mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END;
$body$;
CREATE CONSTRAINT TRIGGER affiliate_document_reconciles AFTER INSERT ON affiliate_financial_entries
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_affiliate_journal();
CREATE CONSTRAINT TRIGGER affiliate_journal_reconciles AFTER INSERT ON journal
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.kind IN ('affiliate_accrual','affiliate_reversal','affiliate_payout')) EXECUTE FUNCTION check_affiliate_journal();
CREATE TRIGGER affiliate_history_guard BEFORE UPDATE OR DELETE ON affiliate_financial_entries
    FOR EACH ROW EXECUTE FUNCTION immutable_opening_entry();
CREATE TRIGGER affiliate_journal_history_guard BEFORE UPDATE OR DELETE ON journal
    FOR EACH ROW WHEN (OLD.kind IN ('affiliate_accrual','affiliate_reversal','affiliate_payout')) EXECUTE FUNCTION immutable_opening_entry();
CREATE TRIGGER affiliate_journal_no_relabel BEFORE UPDATE ON journal
    FOR EACH ROW WHEN (NEW.kind IN ('affiliate_accrual','affiliate_reversal','affiliate_payout') AND OLD.kind NOT IN ('affiliate_accrual','affiliate_reversal','affiliate_payout')) EXECUTE FUNCTION immutable_opening_entry();

CREATE FUNCTION check_affiliate_paid_request() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE r record; e record; request_id text;
BEGIN
    IF TG_TABLE_NAME='affiliate_payout_requests' THEN request_id=NEW.id; ELSE request_id=NEW.request; END IF;
    EXECUTE format('SELECT status,amount,partner FROM %I.affiliate_payout_requests WHERE company=$1 AND id=$2',TG_TABLE_SCHEMA)
      INTO r USING NEW.company,request_id;
    EXECUTE format('SELECT amount,partner FROM %I.affiliate_financial_entries WHERE company=$1 AND request=$2',TG_TABLE_SCHEMA)
      INTO e USING NEW.company,request_id;
    IF r.status IS DISTINCT FROM 'paid' OR e.amount IS DISTINCT FROM r.amount OR e.partner IS DISTINCT FROM r.partner THEN
      RAISE EXCEPTION 'affiliate_paid_request_mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NULL;
END;
$body$;
CREATE CONSTRAINT TRIGGER affiliate_payout_entry_reconciles AFTER INSERT ON affiliate_financial_entries
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.kind='affiliate_payout') EXECUTE FUNCTION check_affiliate_paid_request();
CREATE CONSTRAINT TRIGGER affiliate_payout_request_reconciles AFTER INSERT OR UPDATE ON affiliate_payout_requests
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.status='paid') EXECUTE FUNCTION check_affiliate_paid_request();
CREATE TRIGGER paid_affiliate_request_immutable BEFORE UPDATE OR DELETE ON affiliate_payout_requests
 FOR EACH ROW WHEN (OLD.status='paid') EXECUTE FUNCTION immutable_opening_entry();
