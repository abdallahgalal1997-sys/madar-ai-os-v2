-- Explicit owner opt-in. No automatic payout or production activation.
DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM tenant_bindings) THEN
        RAISE EXCEPTION 'Migration 039 requires fresh staging staff bindings';
    END IF;
END;
$guard$;
ALTER TABLE affiliate_finance_policies ADD COLUMN automatic_reconciliation BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE affiliate_finance_policies ADD CONSTRAINT automatic_requires_enabled CHECK (NOT automatic_reconciliation OR enabled);
