CREATE TABLE product_categories (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE CHECK(length(trim(name)) BETWEEN 1 AND 100),
    PRIMARY KEY(company,id), UNIQUE(company,name)
);
CREATE TABLE product_settings (
    company TEXT NOT NULL, product TEXT NOT NULL, category TEXT,
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    revision INTEGER NOT NULL CHECK(revision>0),
    PRIMARY KEY(company,product),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,category) REFERENCES product_categories(company,id)
);
