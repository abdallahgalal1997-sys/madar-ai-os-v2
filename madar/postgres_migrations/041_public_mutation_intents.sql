-- Isolated public ingress authorizations, not a sales/finance ledger.
-- No payload, session hash, raw credential or execution result is stored here.
DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM tenant_bindings) THEN
        RAISE EXCEPTION 'Migration 041 requires fresh staging bindings';
    END IF;
END;
$guard$;
CREATE TABLE public_mutation_intents (
    company TEXT NOT NULL, command_key TEXT NOT NULL,
    actor TEXT NOT NULL, customer TEXT,
    operation TEXT NOT NULL CHECK(operation IN ('checkout','affiliate.apply','affiliate.payout')),
    fingerprint TEXT NOT NULL CHECK(fingerprint ~ '^[0-9a-f]{64}$'),
    session_proof TEXT NOT NULL CHECK(session_proof ~ '^[0-9a-f]{64}$'),
    expires_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    PRIMARY KEY(company,command_key),
    FOREIGN KEY(company,actor) REFERENCES commerce_identities(company,user_id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    CHECK(operation<>'checkout' OR customer IS NOT NULL)
);
CREATE INDEX public_mutation_intents_actor ON public_mutation_intents(company,actor,expires_at);
ALTER TABLE public_mutation_intents ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public_mutation_intents FROM PUBLIC;
