CREATE TABLE financial_wallets (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
 name TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL CHECK(kind IN ('cash','bank','wallet')),
 PRIMARY KEY(company,id), UNIQUE(company,name)
);
CREATE TABLE financial_allocations (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
 source TEXT NOT NULL, destination TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
 actor TEXT NOT NULL REFERENCES users(id), reason TEXT NOT NULL,
 receipt TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id), UNIQUE(company,receipt), CHECK(source<>destination)
);
CREATE INDEX financial_allocations_company ON financial_allocations(company,created);
