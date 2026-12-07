CREATE TABLE inventory_counts (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    product TEXT NOT NULL,
    actor TEXT NOT NULL,
    expected INTEGER NOT NULL CHECK(expected>=0),
    counted INTEGER NOT NULL CHECK(counted>=0),
    movement_revision INTEGER NOT NULL CHECK(movement_revision>=0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX inventory_counts_product ON inventory_counts(company,product);
