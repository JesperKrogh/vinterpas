-- "Lidt hver dag" (ADR-020): an optional extra reminder on non-anchor days. Off by default (spec 11.7).
ALTER TABLE family ADD COLUMN daily_reminders boolean NOT NULL DEFAULT false;
