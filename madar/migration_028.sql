CREATE TABLE product_reference_costs (
    company TEXT NOT NULL,
    product TEXT NOT NULL,
    unit_cost INTEGER CHECK(unit_cost IS NULL OR unit_cost BETWEEN 0 AND 1000000000),
    revision INTEGER NOT NULL CHECK(revision>0),
    PRIMARY KEY(company,product),
    FOREIGN KEY(company,product) REFERENCES products(company,id)
);
