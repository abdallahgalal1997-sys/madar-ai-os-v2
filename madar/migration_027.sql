CREATE TABLE inventory_count_reviews (
    company TEXT NOT NULL,
    count_id TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adjust','close')),
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,count_id),
    FOREIGN KEY(company,count_id) REFERENCES inventory_counts(company,id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id)
);
