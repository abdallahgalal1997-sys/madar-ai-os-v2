CREATE TABLE quotations (
    company TEXT NOT NULL, id TEXT NOT NULL, number INTEGER NOT NULL CHECK(number>0),
    customer TEXT NOT NULL, product TEXT NOT NULL, actor TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty>0), unit_price INTEGER NOT NULL CHECK(unit_price>0),
    issued_date TEXT NOT NULL, valid_until TEXT,
    status TEXT NOT NULL CHECK(status IN ('issued','converted','void')),
    order_id TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,number), UNIQUE(company,order_id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    CHECK((status='converted') = (order_id IS NOT NULL))
);
CREATE INDEX quotations_customer ON quotations(company,customer,number);
