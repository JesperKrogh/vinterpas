-- 001_initial.sql – the whole data model of CLAUDE.md section 5 plus build-contract section 3.
-- Applied by `python -m vinterpas.migrate` (one transaction per file).
--
-- Deviations from the spec text, all deliberate:
--  * sailor_week / family_week / crew_week are keyed on (tour_id, week_seq) (ADR-008, NB in spec 5).
--  * tour_enrollment has its own id and can hold a family OR a participant (youth), contract 3.
--  * Extra columns that only make existing rules implementable are marked "-- extra:".
--  * Tables are ordered so every FK target exists first (spec 5 lists tour_enrollment before family).

CREATE EXTENSION IF NOT EXISTS btree_gist;   -- uuid "=" inside exclusion constraints

-- ── Tours and weeks ─────────────────────────────────────────────────────────

CREATE TABLE tour (                         -- a "tur": 'ven-rundt', 'sjaelland-rundt'
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key text NOT NULL UNIQUE,
  name_da text NOT NULL, name_en text NOT NULL,
  start_date date NOT NULL, end_date date NOT NULL,        -- both inclusive, Europe/Copenhagen
  is_pilot boolean NOT NULL DEFAULT false,
  invite_only boolean NOT NULL DEFAULT false,
  features jsonb NOT NULL DEFAULT '{}',                    -- feature flags (spec 1b.8)
  crew_competition_from_week smallint,                     -- tour_week.seq; NULL = no crew contest
  restart_week_seqs smallint[] NOT NULL DEFAULT '{}',      -- e.g. {6} = restart in ISO week 7
  joker_policy text NOT NULL CHECK (joker_policy IN ('per_tour','per_month')),
  participation_target numeric(3,2) NOT NULL DEFAULT 0.60 CHECK (participation_target > 0),
  route_total_nm numeric(6,1) NOT NULL CHECK (route_total_nm > 0),
  min_crew_sailors smallint NOT NULL DEFAULT 5,
  backfill_until date,
  created_at timestamptz NOT NULL DEFAULT now(),          -- extra: audit/ordering
  CHECK (end_date >= start_date),
  -- Tours never overlap (T1: one active tour per day).
  CONSTRAINT tour_no_overlap EXCLUDE USING gist (daterange(start_date, end_date, '[]') WITH &&)
);

CREATE TABLE tour_week (                    -- measuring weeks after rule T2, generated with the tour
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  seq smallint NOT NULL CHECK (seq >= 1),
  first_day date NOT NULL, last_day date NOT NULL,
  label_da text NOT NULL, label_en text NOT NULL,          -- "Uge 53 + 1" / "Week 53 + 1"
  PRIMARY KEY (tour_id, seq),
  CHECK (last_day >= first_day),
  CONSTRAINT tour_week_no_overlap
    EXCLUDE USING gist (tour_id WITH =, daterange(first_day, last_day, '[]') WITH &&)
);

CREATE TABLE route_port (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  seq smallint NOT NULL, name_da text NOT NULL, name_en text NOT NULL,
  cumulative_nm numeric(6,1) NOT NULL CHECK (cumulative_nm >= 0),
  x real NOT NULL, y real NOT NULL,                        -- SVG coordinates (viewBox 0 0 1000 700)
  UNIQUE (tour_id, seq)
);

CREATE TABLE crew (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  key text NOT NULL,                                       -- 'optimist','feva','ilca','wayfarer','yngling'
  name_da text NOT NULL, name_en text NOT NULL, color text NOT NULL,
  UNIQUE (tour_id, key)
);

-- ── Families, guardians, participants ───────────────────────────────────────

CREATE TABLE family (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  crew_id uuid REFERENCES crew ON DELETE SET NULL,
  display_name text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 60),  -- only family + trainers
  pledge_at timestamptz,
  anchor1_dow smallint CHECK (anchor1_dow BETWEEN 1 AND 7),                -- ISO weekday, 1 = Monday
  anchor1_text text CHECK (length(anchor1_text) <= 120),
  anchor2_dow smallint CHECK (anchor2_dow BETWEEN 1 AND 7),
  anchor2_text text CHECK (length(anchor2_text) <= 120),
  reminder_time_weekday time DEFAULT '17:30', reminder_time_weekend time DEFAULT '12:30',
  reminders_enabled boolean NOT NULL DEFAULT false,
  weekly_email_enabled boolean NOT NULL DEFAULT true,
  locale text NOT NULL DEFAULT 'da' CHECK (locale IN ('da','en')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','left')),
  status_changed_at timestamptz,
  joined_iso_year smallint NOT NULL, joined_iso_week smallint NOT NULL CHECK (joined_iso_week BETWEEN 1 AND 53),
  created_at timestamptz NOT NULL DEFAULT now()
);
-- anchorN_text is the ONLY free text (if-then sentence). The UI warns: no health information.

CREATE TABLE guardian (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  user_id uuid NOT NULL UNIQUE,                            -- SSO user (main site), no cross-DB FK
  first_name text NOT NULL,
  role text NOT NULL CHECK (role IN ('primary','secondary')),
  privacy_version text NOT NULL, privacy_accepted_at timestamptz NOT NULL,
  push_opt_in_at timestamptz
);
CREATE INDEX guardian_family_idx ON guardian (family_id);

CREATE TABLE participant (                  -- everybody who can take part in a session
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  -- 'sailor' = club member: child < 15 with child account or youth 15+; counts in crew score
  -- 'adult'  = adult participant (also guardians with an account); never counts
  -- 'guest'  = non-member (e.g. younger sibling), no account, whatever the age; never counts
  kind text NOT NULL CHECK (kind IN ('sailor','adult','guest')),
  account_type text NOT NULL DEFAULT 'none' CHECK (account_type IN ('none','child','youth','guardian')),
  user_id uuid UNIQUE,                                     -- only youth/guardian: SSO user
  nickname text NOT NULL CHECK (length(nickname) BETWEEN 2 AND 20),
  avatar_key text NOT NULL,
  birth_year smallint CHECK (birth_year BETWEEN 2005 AND 2024),
  birth_month smallint CHECK (birth_month BETWEEN 1 AND 12),  -- only for the 15-year transition
  crew_id uuid REFERENCES crew ON DELETE SET NULL,
  consent_by_guardian uuid REFERENCES guardian ON DELETE SET NULL,
  consent_at timestamptz,
  own_privacy_accepted_at timestamptz,
  shares_with_family boolean NOT NULL DEFAULT true,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','left')),
  status_changed_at timestamptz,                           -- extra: R3 "from the week the change happens"
  joined_iso_year smallint, joined_iso_week smallint,
  created_at timestamptz NOT NULL DEFAULT now(),           -- extra: ordering in the family list
  CHECK (account_type <> 'child' OR kind = 'sailor'),
  -- The guardian who consented may later be deleted (co-parent removed); consent_at stays as proof.
  CHECK (account_type <> 'child' OR consent_at IS NOT NULL),
  CHECK (account_type <> 'youth' OR (user_id IS NOT NULL AND own_privacy_accepted_at IS NOT NULL)),
  CHECK (account_type NOT IN ('youth','guardian') OR user_id IS NOT NULL)
);
CREATE INDEX participant_family_idx ON participant (family_id);
-- A youth training independently gets their own family row (household of one).
-- Guardians also have a participant row (kind='adult', account_type='guardian').

CREATE TABLE tour_enrollment (              -- who is on which tour (contract 3: family OR youth)
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  family_id uuid REFERENCES family ON DELETE CASCADE,
  participant_id uuid REFERENCES participant ON DELETE CASCADE,
  enrolled_at timestamptz NOT NULL DEFAULT now(),
  CHECK (num_nonnulls(family_id, participant_id) = 1),
  UNIQUE (tour_id, family_id),
  UNIQUE (tour_id, participant_id)
);

-- ── Child devices and codes ─────────────────────────────────────────────────

CREATE TABLE child_device (                 -- paired devices of child accounts (< 15)
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  participant_id uuid NOT NULL REFERENCES participant ON DELETE CASCADE,
  token_hash text NOT NULL UNIQUE,                         -- sha256 of the vp_device token
  label text NOT NULL CHECK (length(label) BETWEEN 1 AND 40),
  push_allowed boolean NOT NULL DEFAULT false,             -- set by a guardian only
  created_by uuid REFERENCES guardian ON DELETE SET NULL,  -- spec: NOT NULL; nullable so removing a co-parent keeps the device
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz, revoked_at timestamptz
);
CREATE INDEX child_device_participant_idx ON child_device (participant_id);

CREATE TABLE pairing_code (                 -- single-use pairing code, 10 min
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  participant_id uuid NOT NULL REFERENCES participant ON DELETE CASCADE,
  code_hash text NOT NULL, expires_at timestamptz NOT NULL, used_at timestamptz,
  created_by uuid REFERENCES guardian ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX pairing_code_hash_idx ON pairing_code (code_hash) WHERE used_at IS NULL;

CREATE TABLE picture_code (                 -- optional picture code on a shared device
  participant_id uuid PRIMARY KEY REFERENCES participant ON DELETE CASCADE,
  code_hash text NOT NULL,                                 -- hash of 4 picture keys in order
  failed_attempts smallint NOT NULL DEFAULT 0, locked_until timestamptz
);

CREATE TABLE family_link_invite (           -- youth 15+ <-> family link (both must accept)
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid REFERENCES family ON DELETE CASCADE,
  youth_user_id uuid, initiated_by text CHECK (initiated_by IN ('guardian','youth')),
  expires_at timestamptz NOT NULL, accepted_at timestamptz
);

-- ── Sessions ────────────────────────────────────────────────────────────────

CREATE TABLE session_log (
  id uuid PRIMARY KEY,                                     -- generated by the client (idempotent sync)
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  performed_on date NOT NULL,
  iso_year smallint NOT NULL, iso_week smallint NOT NULL,  -- computed server-side, display only
  kind text NOT NULL CHECK (kind IN ('A','B','long','micro','bonus')),
  long_base text CHECK (long_base IN ('A','B')),
  fun smallint CHECK (fun BETWEEN 1 AND 3),
  logged_by_participant uuid NOT NULL REFERENCES participant ON DELETE CASCADE,
  logged_via text NOT NULL CHECK (logged_via IN ('sso','child_device','picture_code')),
  is_joint boolean NOT NULL,                               -- >= 2 participants from the family
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,                                  -- undo: guardian 7 days, logger 24 h (ADR-009)
  CHECK (long_base IS NULL OR kind = 'long')
);
CREATE INDEX session_log_family_week_idx ON session_log (family_id, iso_year, iso_week) WHERE deleted_at IS NULL;
CREATE INDEX session_log_family_day_idx ON session_log (family_id, performed_on) WHERE deleted_at IS NULL;
CREATE INDEX session_log_day_idx ON session_log (performed_on) WHERE deleted_at IS NULL;

CREATE TABLE session_participant (
  session_id uuid REFERENCES session_log ON DELETE CASCADE,
  participant_id uuid REFERENCES participant ON DELETE CASCADE,
  PRIMARY KEY (session_id, participant_id)
);
CREATE INDEX session_participant_participant_idx ON session_participant (participant_id);

-- ── Materialised weeks (ADR-008: keyed on the tour's measuring week) ─────────

CREATE TABLE sailor_week (                  -- written by close_week; one row per sailor and week
  participant_id uuid NOT NULL REFERENCES participant ON DELETE CASCADE,
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  week_seq smallint NOT NULL,
  sessions smallint NOT NULL,                              -- sessions the sailor took part in
  joint_sessions smallint NOT NULL,
  points smallint NOT NULL,                                -- min(sessions, 2)
  goal_met boolean NOT NULL,                               -- sessions >= 2
  joker_used boolean NOT NULL DEFAULT false,
  pause_week boolean NOT NULL DEFAULT false,               -- S2: neutral week
  streak_after smallint NOT NULL,
  counted_in_crew boolean NOT NULL,
  closed_at timestamptz NOT NULL,
  PRIMARY KEY (participant_id, tour_id, week_seq),
  -- FK on tour only: regenerating tour_week must not silently cascade closed weeks away.
  CHECK (points BETWEEN 0 AND 2)
);
CREATE INDEX sailor_week_tour_idx ON sailor_week (tour_id, week_seq);

CREATE TABLE family_week (                  -- family view and badges only; never in the score
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  week_seq smallint NOT NULL,
  sailors_active smallint NOT NULL,
  sailors_goal_met smallint NOT NULL,
  joint_sessions smallint NOT NULL,
  joint_week boolean NOT NULL,
  closed_at timestamptz NOT NULL,
  PRIMARY KEY (family_id, tour_id, week_seq)
);

CREATE TABLE crew_week (
  crew_id uuid NOT NULL REFERENCES crew ON DELETE CASCADE,
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  week_seq smallint NOT NULL,
  sailors_counted smallint NOT NULL, points_sum smallint NOT NULL,
  score numeric(4,3),                                      -- NULL when sailors_counted < min_crew_sailors
  PRIMARY KEY (crew_id, tour_id, week_seq)
);

CREATE TABLE club_progress (
  tour_id uuid NOT NULL REFERENCES tour ON DELETE CASCADE,
  week_seq smallint NOT NULL,
  nm_added numeric(6,1) NOT NULL CHECK (nm_added >= 0),   -- R5: the boat never sails backwards
  nm_total numeric(7,1) NOT NULL,
  PRIMARY KEY (tour_id, week_seq)
);

CREATE TABLE badge_award (                  -- a badge belongs to a sailor OR to the family
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  participant_id uuid REFERENCES participant ON DELETE CASCADE,
  family_id uuid REFERENCES family ON DELETE CASCADE,
  badge_key text NOT NULL, awarded_at timestamptz NOT NULL DEFAULT now(),
  seen_at timestamptz,
  CHECK ((participant_id IS NULL) <> (family_id IS NULL)),
  UNIQUE (participant_id, badge_key), UNIQUE (family_id, badge_key)
);

-- ── Push, mail, invitations ─────────────────────────────────────────────────

CREATE TABLE push_subscription (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  guardian_id uuid REFERENCES guardian ON DELETE CASCADE,
  child_device_id uuid REFERENCES child_device ON DELETE CASCADE,
  youth_participant_id uuid REFERENCES participant ON DELETE CASCADE,
  CHECK (num_nonnulls(guardian_id, child_device_id, youth_participant_id) = 1),
  endpoint text NOT NULL UNIQUE, p256dh text NOT NULL, auth text NOT NULL,
  user_agent text, created_at timestamptz NOT NULL DEFAULT now(), last_success_at timestamptz
);

CREATE TABLE notification_log (             -- for caps and measurement; no content
  id bigserial PRIMARY KEY,
  family_id uuid REFERENCES family ON DELETE CASCADE,
  channel text CHECK (channel IN ('push','email')), kind text, sent_at timestamptz NOT NULL,
  recipient_key text                                       -- extra: 'guardian:<id>' | 'device:<id>' | 'youth:<id>' for per-recipient caps
);
CREATE INDEX notification_log_family_idx ON notification_log (family_id, sent_at);
CREATE INDEX notification_log_recipient_idx ON notification_log (recipient_key, sent_at);

CREATE TABLE invitation (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text NOT NULL, token_hash text NOT NULL UNIQUE,
  family_id uuid REFERENCES family ON DELETE CASCADE,      -- set for a co-parent invitation
  expires_at timestamptz NOT NULL, used_at timestamptz, created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),           -- extra: admin list
  sent_at timestamptz,                                     -- extra: admin status "sendt"
  tour_id uuid REFERENCES tour ON DELETE SET NULL,         -- extra: which tour it invites to
  used_by_user_id uuid                                     -- extra: who accepted (ADR-005)
);
CREATE INDEX invitation_email_idx ON invitation (lower(email)) WHERE used_at IS NULL;

CREATE TABLE trainer_crew (
  user_id uuid NOT NULL, crew_id uuid NOT NULL REFERENCES crew ON DELETE CASCADE,
  PRIMARY KEY (user_id, crew_id)
);

CREATE TABLE audit_event (                  -- consent, deletion, export, role change (no content)
  id bigserial PRIMARY KEY, actor_user_id uuid, action text NOT NULL,
  target text, at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE feedback (                     -- pilot only; deleted automatically at delete_after
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tour_id uuid REFERENCES tour ON DELETE CASCADE,
  participant_id uuid REFERENCES participant ON DELETE CASCADE,  -- adults / youth 15+ only
  kind text NOT NULL CHECK (kind IN ('weekly','bug','final')),
  choice text, scores jsonb,
  free_text text CHECK (length(free_text) <= 500),
  tech_context jsonb,
  week_seq smallint,                                       -- extra: which week a 'weekly' answer is for
  created_at timestamptz NOT NULL DEFAULT now(),
  delete_after date NOT NULL DEFAULT '2027-03-31'
);
CREATE INDEX feedback_tour_idx ON feedback (tour_id, kind, created_at);

-- ── Contract section 3: app tables ──────────────────────────────────────────

CREATE TABLE app_session (                  -- Vinterpas' own login (guardian/youth/admin/trainer)
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  token_hash text NOT NULL UNIQUE,
  user_id uuid NOT NULL,
  first_name text NOT NULL,
  roles text[] NOT NULL DEFAULT '{}',
  roles_checked_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  is_pwa boolean NOT NULL DEFAULT false,
  -- extra: an open invitation whose e-mail matched the JWT at login (ADR-005); no e-mail is stored.
  invitation_id uuid REFERENCES invitation ON DELETE SET NULL
);
CREATE INDEX app_session_user_idx ON app_session (user_id);
CREATE INDEX app_session_expires_idx ON app_session (expires_at);

CREATE TABLE app_setting (key text PRIMARY KEY, value jsonb NOT NULL);   -- fake_now override, ...

CREATE TABLE family_flag (
  family_id uuid REFERENCES family ON DELETE CASCADE, flag text,
  set_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (family_id, flag)
);  -- 'pwa_seen', 'ios_guide_done'

CREATE TABLE week_text (
  tour_id uuid REFERENCES tour ON DELETE CASCADE, week_seq smallint,
  text_da text NOT NULL, text_en text NOT NULL, PRIMARY KEY (tour_id, week_seq)
);

CREATE TABLE login_attempt (key text NOT NULL, at timestamptz NOT NULL DEFAULT now());  -- rate limits
CREATE INDEX login_attempt_key_idx ON login_attempt (key, at);
