CREATE TABLE field_target_defaults (
 company TEXT NOT NULL REFERENCES companies(id), week TEXT NOT NULL, target INTEGER NOT NULL CHECK(target BETWEEN 0 AND 10000),
 PRIMARY KEY(company,week)
);
CREATE TABLE field_target_overrides (
 company TEXT NOT NULL, rep TEXT NOT NULL, week TEXT NOT NULL, target INTEGER CHECK(target BETWEEN 0 AND 10000),
 PRIMARY KEY(company,rep,week), FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE TABLE field_prospects (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, rep TEXT NOT NULL, name TEXT NOT NULL,
 region TEXT NOT NULL, phone TEXT NOT NULL, note TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('new','contacted','qualified','lost','converted')),
 customer TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id), FOREIGN KEY(company,rep) REFERENCES members(company,user_id), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE INDEX field_prospects_scope ON field_prospects(company,rep,status);
