CREATE TABLE visit_location_policies (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    required INTEGER NOT NULL CHECK(required IN (0,1))
);
CREATE TABLE customer_visit_sites (
    company TEXT NOT NULL, customer TEXT NOT NULL, first_visit TEXT NOT NULL,
    latitude REAL NOT NULL CHECK(latitude BETWEEN -90 AND 90),
    longitude REAL NOT NULL CHECK(longitude BETWEEN -180 AND 180),
    PRIMARY KEY(company,customer),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,first_visit) REFERENCES visits(company,id)
);
CREATE TABLE visit_location_checks (
    company TEXT NOT NULL, visit TEXT NOT NULL,
    distance REAL NOT NULL CHECK(distance BETWEEN 0 AND 100),
    accuracy REAL NOT NULL CHECK(accuracy>0 AND accuracy<=50),
    PRIMARY KEY(company,visit), FOREIGN KEY(company,visit) REFERENCES visits(company,id)
);
