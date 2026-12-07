CREATE TABLE company_branding (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    display_name TEXT NOT NULL CHECK(length(display_name)<=120),
    footer TEXT NOT NULL CHECK(length(footer)<=200),
    accent TEXT NOT NULL CHECK(accent IN ('teal','blue','slate')),
    logo_type TEXT CHECK(logo_type IN ('image/png','image/jpeg')),
    logo BLOB CHECK(length(logo)<=524288),
    revision INTEGER NOT NULL CHECK(revision>0),
    CHECK((logo_type IS NULL) = (logo IS NULL))
);
