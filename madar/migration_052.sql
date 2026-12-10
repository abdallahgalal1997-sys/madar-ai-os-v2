CREATE TABLE field_performance_policies (
 company TEXT NOT NULL REFERENCES companies(id), scope TEXT NOT NULL, week TEXT NOT NULL,
 sales INTEGER, collections INTEGER, customers INTEGER, commission_bps INTEGER, bonus INTEGER,
 PRIMARY KEY(company,scope,week),
 CHECK ((sales IS NULL AND collections IS NULL AND customers IS NULL AND commission_bps IS NULL AND bonus IS NULL AND scope<>'') OR
 (sales IS NOT NULL AND collections IS NOT NULL AND customers IS NOT NULL AND commission_bps IS NOT NULL AND bonus IS NOT NULL AND sales>=0 AND collections>=0 AND customers>=0 AND commission_bps BETWEEN 0 AND 10000 AND bonus>=0))
);
CREATE TABLE field_territories (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE,
 rep TEXT, PRIMARY KEY(company,id), UNIQUE(company,name), FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
