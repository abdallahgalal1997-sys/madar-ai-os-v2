-- Dedicated c07 rehearsal. No public/tenant database grants; no payment ledger.
CREATE TABLE affiliate_partners (
 company TEXT NOT NULL REFERENCES companies(id), partner TEXT NOT NULL REFERENCES users(id),
 name TEXT NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
 code TEXT NOT NULL CHECK (length(code)=32),
 status TEXT NOT NULL CHECK (status IN ('pending','active','disabled')),
 rate_bps INTEGER NOT NULL DEFAULT 0 CHECK (rate_bps BETWEEN 0 AND 10000),
 revision INTEGER NOT NULL DEFAULT 1 CHECK (revision>0),
 PRIMARY KEY(company,partner), UNIQUE(company,code)
);
CREATE TABLE affiliate_attributions (
 company TEXT NOT NULL, document TEXT NOT NULL, partner TEXT NOT NULL,
 rate_bps INTEGER NOT NULL CHECK (rate_bps BETWEEN 1 AND 10000),
 PRIMARY KEY(company,document), UNIQUE(company,document,partner),
 FOREIGN KEY(company,document) REFERENCES online_orders(company,document),
 FOREIGN KEY(company,partner) REFERENCES affiliate_partners(company,partner)
);
CREATE TABLE affiliate_order_receipts (
 company TEXT NOT NULL, document TEXT NOT NULL, receipt TEXT NOT NULL,
 PRIMARY KEY(company,receipt), FOREIGN KEY(company,document) REFERENCES affiliate_attributions(company,document),
 FOREIGN KEY(company,receipt) REFERENCES receipts(company,id)
);
CREATE TABLE affiliate_payout_requests (
 company TEXT NOT NULL, id TEXT NOT NULL, partner TEXT NOT NULL,
 amount BIGINT NOT NULL CHECK (amount>0), status TEXT NOT NULL CHECK (status IN ('pending','rejected')),
 created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id), FOREIGN KEY(company,partner) REFERENCES affiliate_partners(company,partner)
);
ALTER TABLE affiliate_partners ENABLE ROW LEVEL SECURITY;
ALTER TABLE affiliate_attributions ENABLE ROW LEVEL SECURITY;
ALTER TABLE affiliate_order_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE affiliate_payout_requests ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON affiliate_partners,affiliate_attributions,affiliate_order_receipts,affiliate_payout_requests FROM PUBLIC;
