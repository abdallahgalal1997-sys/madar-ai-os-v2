CREATE TABLE workspace_releases (
 company TEXT NOT NULL REFERENCES companies(id), version INTEGER NOT NULL CHECK(version > 0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,version)
);
CREATE TABLE workspace_drafts (
 company TEXT PRIMARY KEY REFERENCES companies(id), id TEXT NOT NULL UNIQUE, base_version INTEGER NOT NULL CHECK(base_version >= 0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id)
);
