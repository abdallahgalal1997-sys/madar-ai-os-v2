CREATE TABLE inventory_openings (
    company TEXT NOT NULL,
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>=0),
    PRIMARY KEY(company,product),
    FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE INDEX orders_inventory_product ON orders(company,product);
