CREATE TABLE order_delivery_details (
    company TEXT NOT NULL,
    order_id TEXT NOT NULL,
    recipient TEXT NOT NULL CHECK(length(recipient)<=120),
    note TEXT NOT NULL CHECK(length(note)<=250),
    PRIMARY KEY(company,order_id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    CHECK(recipient<>'' OR note<>'')
);
