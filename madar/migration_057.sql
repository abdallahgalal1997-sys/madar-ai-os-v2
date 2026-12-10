ALTER TABLE field_prospects ADD COLUMN phase TEXT CHECK(phase IN ('visited','negotiating','ready'));
ALTER TABLE field_prospects ADD COLUMN next_followup TEXT;
ALTER TABLE field_prospects ADD COLUMN followup_note TEXT NOT NULL DEFAULT '';
ALTER TABLE field_prospects ADD COLUMN loss_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE field_prospects ADD COLUMN latitude REAL CHECK(latitude BETWEEN -90 AND 90);
ALTER TABLE field_prospects ADD COLUMN longitude REAL CHECK(longitude BETWEEN -180 AND 180);
ALTER TABLE field_prospects ADD COLUMN accuracy REAL CHECK(accuracy>0 AND accuracy<=50);
ALTER TABLE field_prospects ADD COLUMN location_at INTEGER;
ALTER TABLE field_prospects ADD COLUMN proposal TEXT NOT NULL DEFAULT '';
CREATE INDEX field_prospects_due ON field_prospects(company,rep,next_followup);
CREATE VIEW field_prospect_first_sale AS
 SELECT p.company,p.id AS prospect,MIN(COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company AND a.action='invoice.posted' AND a.subject=j.ref))) AS acquired_at
 FROM field_prospects p JOIN orders o ON o.company=p.company AND o.customer=p.customer
 JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
 WHERE p.status='converted' GROUP BY p.company,p.id;
