CREATE TABLE operating_accounts (
    code TEXT PRIMARY KEY,
    standard_name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('asset','revenue','contra_revenue','expense')),
    normal_side TEXT NOT NULL CHECK (normal_side IN ('debit','credit')),
    display_order INTEGER NOT NULL UNIQUE
);
INSERT INTO operating_accounts VALUES
    ('CASH','الخزينة','asset','debit',10),
    ('REP_CUSTODY','عهد المناديب','asset','debit',20),
    ('AR','حسابات العملاء','asset','debit',30),
    ('SALES','المبيعات','revenue','credit',40),
    ('SALES_RETURNS','مرتجعات المبيعات','contra_revenue','debit',50),
    ('OPERATING_EXPENSE','المصروفات التشغيلية','expense','debit',60);
CREATE TABLE company_account_names (
    company TEXT NOT NULL REFERENCES companies(id),
    account TEXT NOT NULL REFERENCES operating_accounts(code),
    display_name TEXT CHECK (display_name IS NULL OR length(trim(display_name)) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK (revision>0),
    PRIMARY KEY (company,account)
);
