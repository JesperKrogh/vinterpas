# API reference

> Version 1 · 2026-12-13 · Written from the route modules in `api/vinterpas/routes/` and `auth.py`. The machine-readable twin is [`openapi.yaml`](../openapi.yaml) (OpenAPI 3.1, `x-roles` per operation, `x-dev-only` on the dev routes); `make openapi-check` and CI fail when its routes differ from the Flask routes, so change both files with every route. When the code and this file disagree, the code wins and this file is the bug.

Base URL: the same origin as the web app (`PUBLIC_BASE_URL`). nginx (and Vite locally) proxies `/api/*`, `/auth/*` and `/dev/login-as` to the Flask app on port 5001. The API serves JSON except where noted.

## Conventions

**Authentication.** Cookies only; there are no API keys.

| Cookie | Set by | Who | Lifetime |
|---|---|---|---|
| `vp_session` | `GET /auth/login`, `/auth/callback`, `POST /dev/login-as` | guardians, youth, admin, trainer | 90 days, rolling (renewed after 1 day of use) |
| `vp_device` | `POST /api/child/pair`, `POST /dev/login-as` (child personas) | one child account on one device | 180 days, rolling |
| `vp_locale` | `POST /api/locale` | anyone | language choice |
| `kos_auth` / `kos_auth_test` | the main site (not this API) | read only at login and to refresh roles | 15 min |

All cookies are `HttpOnly`, `SameSite=Lax` and `Secure` (except on plain-http local). A revoked, expired or unknown `vp_device` makes every `/api/*` request answer `401 device_revoked` (except `POST /api/child/pair`) and clears the cookie.

**CSRF.** Every request that is not GET/HEAD/OPTIONS must send `X-Requested-With: vinterpas` and an `Origin` (or, without Origin, a `Referer`) equal to `PUBLIC_BASE_URL`. Otherwise `403 csrf`.

**Roles.** The principal kinds are `anon`, `guardian`, `child`, `youth`. Admin and trainer are flags on a `guardian` or `youth` principal that come from the main-site JWT roles (`admin` or `vinterpas:admin`; `vinterpas:traener`) and count only for 1 hour after the last JWT the server saw.

| In the tables below | Meaning |
|---|---|
| **public** | no login needed |
| **any** | any logged-in kind (guardian, youth, child), with or without a family |
| **member** | guardian, child or youth **with a family** (`409 needs_onboarding` without one) |
| **adult** | guardian or youth (never child; child gets 403) |
| **guardian** | guardian with a family (`require_guardian`); child and youth get 403 |
| **admin** | an admin whose roles were seen less than 1 hour ago. Anon `401 not_logged_in`; child 403; stale roles `401 reauth_required` with `login_url`; anyone else 403 |

**Errors.** Always `{"error": "<code>", "message": "errors.<code>"}` (the message is an i18n key the app translates; some errors add fields, e.g. `login_url`). Common codes:

| Status | Codes |
|---|---|
| 400 | `bad_request`, `invalid_*` (validation), `consent_required`, `invalid_code` |
| 401 | `not_logged_in`, `device_revoked`, `reauth_required` |
| 403 | `forbidden`, `csrf`, `push_not_allowed`, `must_take_part`, `undo_not_allowed`, `clock_not_allowed`, `invite_mismatch`, `invite_required`, `not_enrolled` |
| 404 | `not_found` (also for other families' ids, so existence is never revealed) |
| 409 | `needs_onboarding`, `already_onboarded`, `weeks_closed`, `family_not_active`, `no_tour_on_date`, `harbour_stay`, `id_conflict`, `push_off`, `feedback_already_sent`, `feedback_not_due`, `logout_first` |
| 413 | body larger than 256 KB |
| 429 | `rate_limited` (with `Retry-After`) |
| 503 | `db_unavailable` |

**Formats.** Dates `YYYY-MM-DD`, timestamps ISO 8601 with offset (Europe/Copenhagen), UUIDs as strings, numerics as JSON numbers. All `/api/`, `/auth/` and `/dev/` responses carry `Cache-Control: no-store`. Request bodies are JSON objects (`{}` otherwise `400 bad_request`), max 256 KB. Times in the product use the domain clock (`FAKE_NOW` outside production); see [architecture.md](architecture.md).

**Idempotency.** `POST /api/sessions` is an upsert on the client's UUID.

## System and session

| Method and path | Roles | Description |
|---|---|---|
| `GET /api/health` | public | `{ok, db, version}`; `200`, or `503` when the database does not answer. Used by Docker health checks |
| `GET /auth/login?next=/path` | public | Cookie mode: with a valid main-site cookie creates `vp_session` and redirects to `next`; without one redirects to `AUTH_LOGIN_URL?return_to=<callback>&prefer=code`. Dev mode: redirects to `/dev/login`. `next` must be a relative path (else `/`). `?pwa=1` or `source=pwa` in `next` marks the session as PWA. Logging in again from a browser that already holds a `vp_session` for the same user replaces that session row. Rate limit (with `/auth/callback`, cookie mode only): 30 per 15 min per IP |
| `GET /auth/callback?next=/path` | public | The return point from the main site. No valid cookie: redirects to `/?login=failed` (never loops back) |
| `POST /auth/logout` | any (anon allowed) | Deletes the session, clears `vp_session` and `vp_device`. `{ok, redirect}` (`AUTH_LOGOUT_URL` or `/`) |
| `GET /api/me` | public | The bootstrap call: `principal`, `locale`, `env` (`app_env`, `auth_mode`, `fake_now`, `now`, `today`), `mode` (`tour`, `harbour_stay`, `before_first_tour`, `after_last_tour`), `tour`, `harbour_stay`, `needs_onboarding`, `family` (id, name), `login_url`, `version` |
| `POST /api/locale` | public | `{locale: "da"\|"en"}`. Saves on the family for a guardian or youth with a family; always sets `vp_locale` |
| `GET /api/content` | public | The exercises (`content/pas.json`). ETag + `Cache-Control: public, max-age=300` |
| `GET /api/invite/<token>` | public | Is an invitation link still valid? `{valid, email_hint, coparent}` (masked hint such as `j***@g***.com`). 60 calls per 15 min per IP |
| `GET /api/email/unsubscribe?t=<token>` | public | One-click unsubscribe from the Monday mail. Returns a small **HTML** page (`200`, or `400` for a bad token). Turns `weekly_email_enabled` off for the family in the signed token |

### Dev login (exists only when `AUTH_MODE=dev` and `APP_ENV` is `local` or `test`; the routes are not registered otherwise)

| Method and path | Roles | Description |
|---|---|---|
| `GET /dev/login-as` | dev | The personas: `[{key, kind, name, roles, description_key}]` |
| `POST /dev/login-as` | dev | `{persona, next?}`. Child personas get a real paired device; others a `vp_session`. `{ok, kind, redirect}` |

## Onboarding and pairing

| Method and path | Roles | Description |
|---|---|---|
| `GET /api/onboarding` | guardian kind (no family needed) | Privacy-text version to accept, `invitation` (`{coparent: false}` when the club's pilot invitation matched the login e-mail, else `null`; a co-parent invitation only shows through its token, below), the tour to join |
| `POST /api/onboarding/invite` | guardian kind without a family | `{invite_token}`: what the link the user followed leads to, before anything is saved. `{coparent, family_name, inviter}` (family name and the inviter's first name for a co-parent invitation, else `null`). Errors as for `POST /api/onboarding`: `invalid_invite`, `invite_mismatch`, `already_onboarded` |
| `POST /api/onboarding` | guardian kind without a family | Create the family (or join one through a co-parent invitation). Body: `privacy_version` (required), `display_name` (required for a new family, 1-60), `pledge?`, `anchor1_dow`/`anchor1_text`/`anchor2_dow`/`anchor2_text`, `avatar_key?`, `invite_token?`. A family is only joined when the co-parent `invite_token` is sent; matching the login e-mail alone never joins anyone to a family (ADR-005). A token is accepted when its invitation went to the same address as an open invitation matched at login. Creates family, guardian, the guardian's adult participant and the tour enrolment, picks the smallest crew, logs `privacy_accepted`. `201 {family, participant}`. Errors: `already_onboarded`, `invalid_invite`, `invite_mismatch` (login e-mail is not the invited one), `invite_required` (invite-only tour) |
| `POST /api/child/pair` | public or child | `{token, label?}` (the 128-bit token from the QR, `/barn?t=…`) or `{code (6 digits), label?}`. Exchanges a pairing code for `vp_device`. Wrong, expired and used codes all answer `400 invalid_code`. **QR token:** only a loose limit of 20 failures per 15 min per IP; never blocked by the global limits, so scanning keeps working during an attack. **Typed code:** 5 failures per 15 min per IP and 20 per network (IPv4 /24, IPv6 /64); when more than 100 wrong codes arrive from everywhere within 15 min, a network that already had a wrong code gets `429`; above 300 every typed code gets `429`. Pressure is logged as a warning. A logged-in guardian/youth gets `409 logout_first`. `{participant}` |

## Home, chart, badges

| Method and path | Roles | Description |
|---|---|---|
| `GET /api/home?locale=da\|en` | member | Home payload built for the viewer: own week, buoys, streak, joker, total measured weeks, per sailor `days_trained` (dates in the current measuring week with a session; `week.first_day`/`last_day` bound it) and `active_days_total` (distinct training days across all tours, undone sessions excluded, prøvepas included), `practice` (`{first_day, last_day}`, the current Monday-Sunday, only before the first tour, ADR-021; then `days_trained` covers it), a notice `home.notice.tour_started` (with `name`) in the first measuring week for sailors with prøvepas, siblings as dots, joint weeks, week text, crew. A child gets only their own detail |
| `GET /api/chart` | any | The sea chart: route, ports, club distance, stage, crew standings (a crew below `min_crew_sailors` has `null` score). A family's own contribution is filled in only for that family |
| `GET /api/badges` | member | Earned badges (no criteria shown) and the number still locked |
| `POST /api/badges/seen` | member | `{keys?: string[]}` marks the viewer's unseen badges seen. `{ok, marked}` |

## Sessions (passes)

| Method and path | Roles | Description |
|---|---|---|
| `POST /api/sessions` | member | Log a session, idempotent on `id`. Body: `id` (client UUID), `performed_on`, `kind` (`A`,`B`,`long`,`micro`,`bonus`), `long_base?` (`A`/`B`, only with `long`), `fun?` (1-3), `participant_ids` (1-20 ids from the family), `logged_on?` (the app's today when it was saved offline; ADR-016). Rules are measured from `logged_on` if it is at most 14 days ago, else from today: not in the future; at most 7 days back (or back to the tour start while `today <= backfill_until`); inside a tour (T1), or before the FIRST tour starts as a prøvepas (ADR-021: no enrolment, `celebration.practice: true`, no points or badges); a child or youth must be among `participant_ids` (R2b); family must be `active`; an invite-only tour needs enrolment. `201 {session, celebration:{goal_reached, new_badges}}`; a repeated `id` answers `200` with the stored session and `duplicate: true`; another family's `id` is `409 id_conflict` |
| `GET /api/sessions?week_seq=N` | member | The sessions of one measuring week (default: the current; before the first tour: the current Monday-Sunday of prøvepas), newest first. A guardian sees the whole family, a child or youth only the sessions they were in. Each carries `can_undo` |
| `DELETE /api/sessions/<sid>` | member | Undo (soft delete; also before the first tour, but not in a harbour stay). A guardian within 7 days, the person who logged it within 24 hours (ADR-009). Undoing twice is fine. A closed week is recalculated at the next week close |

## Feedback (pilot)

| Method and path | Roles | Description |
|---|---|---|
| `POST /api/feedback/fun` | member | `{session_id, fun: 1-3}`. Replaces the "how was it" answer on a session the caller can see: a guardian any session of the family, a child or youth only sessions they took part in, and nobody in the family a session of a youth who trains independently (R2b, spec 2.5). Anything else is `404 not_found`. Children may answer |
| `GET /api/feedback/prompts` | adult | What is due now: `weekly_due` (Sunday evening to Monday end), `final_due` (4-6 Jan for pilot adults), plus the fixed `choices` and `questions` |
| `POST /api/feedback` | adult with family | `{kind: "weekly"\|"bug"\|"final", ...}`. `weekly`: `choice` (one of `no_time`, `forgot`, `child_unwilling`, `app_trouble`, `too_easy`, `too_hard`, `nothing`), `free_text?` (≤ 280). `bug`: `free_text` (required, ≤ 500), `tech_context?` (whitelisted keys), 10 per hour per user. `final`: `scores` (the six 1-5 questions), `free_text?` (≤ 500). `weekly` and `final` can be given once when open (`409 feedback_not_due` / `feedback_already_sent`). `201 {ok, id, kind}`. Rows are deleted on 2027-03-31 |

## Push

| Method and path | Roles | Description |
|---|---|---|
| `GET /api/push/key` | guardian, youth, child | `{enabled, public_key}`. A child gets `403 push_not_allowed` unless a guardian allowed push on the device |
| `POST /api/push/subscription` | guardian, youth, child | `{subscription: PushSubscription.toJSON()}`. Stores or moves the subscription (https endpoint, or http on localhost). `409 push_off` when the server has push off. A guardian's first subscription sets `push_opt_in_at` |
| `DELETE /api/push/subscription` | guardian, youth, child | `{endpoint?}`; without it all of the caller's subscriptions are removed. Only own rows. `{ok, removed}` |

## Family (guardian)

All of these are `guardian` (a child gets 403) and are scoped to the caller's own family; ids of other families give 404.

| Method and path | Description |
|---|---|
| `GET /api/family` | The family: settings, guardians, participants with age and paired devices |
| `PATCH /api/family` | `display_name`, `locale`, `anchor1_dow/text`, `anchor2_dow/text`, `reminders_enabled`, `daily_reminders` ("Lidt hver dag", ADR-020), `weekly_email_enabled`, `reminder_time_weekday/weekend` (`HH:MM`), `pledge` (bool). Returns `{family}` |
| `POST /api/family/status` | `{status: "active"\|"paused"\|"left"}`. From the week of the change the family is not counted (R3) |
| `POST /api/family/participants` | Add a person: `kind` (`sailor`, `adult`, `guest`), `nickname` (2-20), `avatar_key` (fixed set). A `sailor` is a child account and needs `consent: true` and `birth_year` + `birth_month` (age ≤ 14); consent is logged as `child_consent`. Max 12 people. `201 {participant}` |
| `PATCH /api/family/participants/<pid>` | Edit nickname, avatar, birth month/year, crew, `status` (`active`/`paused`). Youth accounts and other guardians' accounts cannot be edited (403) |
| `DELETE /api/family/participants/<pid>` | Remove a person. The row stays as `status='left'` without birth data (sessions shared with others must keep counting); their devices and codes are revoked. Guardian and youth accounts cannot be removed this way (403) |
| `DELETE /api/family/guardians/<gid>` | Remove a secondary guardian (a primary removes others; a secondary may leave; a primary cannot be removed). Their sessions end at once |
| `POST /api/family/coparent-invite` | `{email}`. Mails an invitation link (valid 14 days) to the other parent. 5 per day per family. `201 {ok, mail_sent}` (plus `dev_url` when `APP_ENV=local`). Mail failure does not fail the request |
| `POST /api/family/participants/<pid>/pairing-code` | A 6-digit code and a QR (`qr_svg`, `url`, `expires_at`) for pairing a child's own device; valid 10 minutes, single use, replaces an older unused code. Only for child accounts; `409 child_needs_own_account` after the child's 16th birthday. 10 per hour per family. `201` |
| `PATCH /api/devices/<did>` | `push_allowed` (bool) and/or `label`. Forbidding push also deletes the device's push subscriptions |
| `DELETE /api/devices/<did>` | Revoke a child's device; its next request answers `401 device_revoked` |
| `GET /api/family/export?format=json\|csv` | Download everything held about the family (attachment). Logged as `family_export`. The CSV has one row per person per session |
| `DELETE /api/family` | `{confirm_name}` must equal the family name. Hard delete with cascade, including the family's rate-limit rows in `login_attempt` (`coparent:<id>`, `paircode:<id>`). Logged as `family_deleted` (no content, no ids) |

## Admin

All `admin`. Tour create/update/regenerate, crew assignment and moves, invitation import, the feedback export, clock changes and job runs are recorded in `audit_event` as `admin.*` (port, week-text, single-crew and invitation send/withdraw edits are not). Admins never receive per-family scores; family display names and invitation e-mail addresses are the only personal data they see.

### Tours, weeks, ports, crews

| Method and path | Description |
|---|---|
| `GET /api/admin/tours` | All tours with counts of weeks, ports, crews, enrolled families |
| `POST /api/admin/tours` | Create a tour and generate its measuring weeks (T2). Fields: `key`, `name_da`, `name_en`, `start_date`, `end_date`, `joker_policy` (`per_tour`/`per_month`), `route_total_nm`, `is_pilot`, `invite_only`, `features`, `crew_competition_from_week`, `restart_week_seqs`, `participation_target`, `min_crew_sailors`, `backfill_until`. `201 {tour, weeks}`; overlapping tours `409 tour_overlap` |
| `GET /api/admin/tours/<tid>` | One tour with weeks, ports, crews (with counts) and week texts |
| `PATCH /api/admin/tours/<tid>` | Edit (same fields, except `key`). Changing dates regenerates the weeks, refused with `409 weeks_closed` once a week is closed |
| `POST /api/admin/tours/<tid>/weeks/regenerate` | Rebuild `tour_week` from the dates; `409 weeks_closed` once a week is closed |
| `GET /api/admin/tours/<tid>/week-texts` | "Knot of the week" texts per week |
| `PUT /api/admin/tours/<tid>/week-texts/<seq>` | `{text_da, text_en}` (≤ 200). Two empty texts remove it |
| `GET /api/admin/tours/<tid>/ports` · `POST` · `PATCH .../ports/<pid>` · `DELETE .../ports/<pid>` | Route ports (`seq`, names, `cumulative_nm`, `x`, `y`); every write returns the full `ports` list |
| `GET /api/admin/tours/<tid>/crews` (`?members=1`) | Crews with family and sailor counts; `members=1` adds enrolled families so one can be moved |
| `POST /api/admin/tours/<tid>/crews` · `PATCH .../crews/<cid>` · `DELETE .../crews/<cid>` | `key`, `name_da`, `name_en`, `color` (`#rrggbb`). Deleting leaves families and sailors without a crew |
| `POST /api/admin/tours/<tid>/crews/assign` | Spread enrolled families over the crews with equal sailor counts. `{reassign?: true}` places everyone again |
| `PUT /api/admin/families/<fid>/crew` | `{crew_id\|null}` move a whole family |
| `PUT /api/admin/participants/<pid>/crew` | `{crew_id\|null}` put one sailor in another crew than the family's |

### Invitations and pilot

| Method and path | Description |
|---|---|
| `POST /api/admin/invitations/import` | CSV of e-mail addresses (JSON `{csv, tour_id?, send?: true, locale?}` or a raw `text/csv` body; max 1000 rows). De-duplicated against open and used invitations; mails the links unless `send` is false. Returns counts (and the links when `APP_ENV=local`). `201` |
| `GET /api/admin/invitations?status=pending\|sent\|used\|expired` | Pilot invitations (not co-parent ones) with counts |
| `POST /api/admin/invitations/<iid>/send` | Send or re-send an unused invitation (a new link; the old one stops working). `409 invitation_used` if used |
| `DELETE /api/admin/invitations/<iid>` | Withdraw an unused invitation |
| `GET /api/admin/pilot?tour_id=` | The pilot status page: counts of families, activation, paired devices, push, bug reports, the latest answers and the fun distribution. No names, no per-family numbers |
| `GET /api/admin/feedback.csv?tour_id=` | Every feedback row as CSV (UTF-8 with BOM); no names, e-mail or family ids. Logged as `admin.feedback.export` |

### Clock and jobs

| Method and path | Description |
|---|---|
| `GET /api/admin/clock` | `{allowed, fake, fake_now, now, today, wall_now}`: the app's time, whether it is faked and whether faking is possible here |
| `PUT /api/admin/clock` | `{at: ISO\|null, running?: bool}` set or clear the fake time. **`403 clock_not_allowed` unless `APP_ENV` is `local` or `test`** |
| `POST /api/admin/jobs/close-week` | `{tour_id?, week_seq?}`: close a week now (default: the last finished week). Without `tour_id` also runs the nightly `close_due_weeks`. Recomputes from week 1; safe to repeat. Available in every environment |
| `POST /api/admin/jobs/send-reminders` | Send the reminders due at the app's current time (same rules and caps as the worker) |
| `POST /api/admin/jobs/update-chart` | `{tour_id?}` move the club boat now |

## Not in the API yet

Spec items without a route today: the trainer view (`require_trainer` exists but nothing uses it), the retention dashboard and its CSV export (spec 10), picture-code login on shared devices, the 15-year transition and youth-to-family linking (spec 2.4; the tables `picture_code` and `family_link_invite` exist but are unused), and an admin list of families. See [PRIVACY.md](../PRIVACY.md) section 8.
