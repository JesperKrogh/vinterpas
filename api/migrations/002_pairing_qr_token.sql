-- The QR code carries a long random token (128 bit) besides the 6 typed digits, so scanning needs
-- no global brute-force limit and keeps working while typed codes are under attack (spec 2.3, 11.5).
ALTER TABLE pairing_code ADD COLUMN qr_token_hash text;
CREATE UNIQUE INDEX pairing_code_qr_token_idx ON pairing_code (qr_token_hash) WHERE qr_token_hash IS NOT NULL;
