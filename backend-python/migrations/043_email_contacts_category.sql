-- Share admin_email_contacts between the "user" and "qc" mail lists.
-- The same address may appear once per category.
ALTER TABLE admin_email_contacts
  ADD COLUMN IF NOT EXISTS category VARCHAR(20) NOT NULL DEFAULT 'user';

ALTER TABLE admin_email_contacts
  DROP CONSTRAINT IF EXISTS admin_email_contacts_category_check;
ALTER TABLE admin_email_contacts
  ADD CONSTRAINT admin_email_contacts_category_check CHECK (category IN ('user', 'qc'));

ALTER TABLE admin_email_contacts
  DROP CONSTRAINT IF EXISTS admin_email_contacts_email_key;

CREATE UNIQUE INDEX IF NOT EXISTS admin_email_contacts_category_email_key
  ON admin_email_contacts (category, email);
