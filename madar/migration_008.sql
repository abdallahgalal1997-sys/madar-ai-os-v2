CREATE TABLE sales_teams (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE CHECK(length(trim(name)) BETWEEN 1 AND 100),
    PRIMARY KEY(company,id), UNIQUE(company,name)
);
CREATE TABLE sales_team_members (
    company TEXT NOT NULL, rep TEXT NOT NULL, team TEXT NOT NULL,
    PRIMARY KEY(company,rep),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id),
    FOREIGN KEY(company,team) REFERENCES sales_teams(company,id)
);
CREATE TABLE order_sales_teams (
    company TEXT NOT NULL, order_id TEXT NOT NULL, team TEXT NOT NULL,
    PRIMARY KEY(company,order_id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    FOREIGN KEY(company,team) REFERENCES sales_teams(company,id)
);
CREATE INDEX order_sales_teams_team ON order_sales_teams(company,team);
