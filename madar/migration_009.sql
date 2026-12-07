CREATE TABLE weekly_plans (
    company TEXT NOT NULL, id TEXT NOT NULL, rep TEXT NOT NULL,
    week TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('draft','submitted','approved')),
    review_note TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,rep,week),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE TABLE plan_items (
    company TEXT NOT NULL, id TEXT NOT NULL, plan TEXT NOT NULL, customer TEXT NOT NULL,
    visit_date TEXT NOT NULL,
    PRIMARY KEY(company,id), UNIQUE(company,plan,customer,visit_date),
    FOREIGN KEY(company,plan) REFERENCES weekly_plans(company,id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE TABLE visits (
    company TEXT NOT NULL, id TEXT NOT NULL, rep TEXT NOT NULL, customer TEXT NOT NULL,
    plan_item TEXT, notes TEXT NOT NULL CHECK(length(notes)<=250),
    visit_date TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id), UNIQUE(company,plan_item),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,plan_item) REFERENCES plan_items(company,id)
);
CREATE INDEX field_visits_date ON visits(company,visit_date,rep);
CREATE INDEX field_visits_created ON visits(company,created);
