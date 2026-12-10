ALTER TABLE inventory_counts ADD COLUMN stock_rep TEXT REFERENCES users(id);
CREATE INDEX inventory_counts_location ON inventory_counts(company,stock_rep,product);
