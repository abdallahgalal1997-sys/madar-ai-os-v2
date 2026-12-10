CREATE TABLE order_reference_costs (
    company TEXT NOT NULL,
    order_id TEXT NOT NULL,
    unit_cost INTEGER NOT NULL CHECK(unit_cost BETWEEN 0 AND 1000000000),
    PRIMARY KEY(company,order_id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id)
);
