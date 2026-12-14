# Build contract (internal, for the agents that build Vinterpas)

The spec is `CLAUDE.md` (v9). Decisions are in `DECISIONS.md` (ADR-011 below wins over ADR-001).
This file pins down the shared structure, so several agents can work in parallel without colliding.
When the contract and the spec disagree, the spec wins **except** where DECISIONS.md says otherwise.
If you must change something in this contract, change this file in the same edit and say so in your final report.

## 1. Stack (same as `../kossejlsport`)

- **API:** Python 3.15, Flask 3, gunicorn, psycopg 3 + psycopg-pool, **plain SQL (no ORM)**, PyJWT[crypto] (Ed25519 verify against the main site's JWKS), pywebpush (VAPID), segno (QR as SVG). Tests: pytest (`api/tests/unit`, `api/tests/integration`).
- **Web:** vanilla TypeScript + Vite (no UI framework), a hand-written service worker, an IndexedDB offline queue. Styling: plain CSS with tokens, following `../kossejlsport/DESIGN.md` and the brand tokens in `../kossejlsport/src/style/base.css`. Fonts are self-hosted (copied from `../kossejlsport/public/fonts`). There's no CDN.
- **DB:** PostgreSQL 18, database `vinterpas`. Migrations are numbered SQL files in `api/migrations/NNN_name.sql`, applied in order by `python -m vinterpas.migrate` (a `schema_migrations` table records what has run).
- **Images:** pinned like kossejlsport: `python:3.15.3-slim`, `node:26.14-alpine`, `nginx:1.31.10-alpine`, `postgres:18.7-alpine`, `axllent/mailpit`.
- **E2E:** Playwright in a container (`mcr.microsoft.com/playwright` image matching the npm version), run by `make test`.

## 2. Repository layout and who owns what

```
api/
  vinterpas/
    __init__.py         create_app() app factory, registers every blueprint below      [foundation]
    config.py           all env vars in one place (Settings)                            [foundation]
    clock.py            now(), today(), FAKE_NOW, admin override in app_setting         [foundation]
    db.py               pool, conn() context manager, tx helpers, rows as dicts         [foundation]
    migrate.py          migration runner                                                [foundation]
    i18n.py             loads locales/{da,en}/*.json, t(locale, key, **vars)           [foundation]
    auth.py             principals, vp_session/vp_device cookies, kos_auth verify, decorators [foundation]
    content.py          loads content/pas.json                                          [foundation]
    seed.py             `make seed` data (section 7)                                    [foundation]
    tours.py            create tour + generate tour_week (rule T2), active tour, harbour stay [scoring]
    scoring.py          pure functions R1-R6, S0-S7 (no DB)                             [scoring]
    stats.py            DB reads → scoring → home/child/chart payloads                  [scoring]
    jobs.py             close_week, update_chart (daily in pilot), award_badges, cleanup [scoring]
    badges.py           badge rules S7 (called by jobs and after a logged session)      [scoring]
    mailer.py           SMTP (Mailpit locally), templates per locale                    [notify]
    push.py             VAPID, send, 404/410 cleanup, caps                              [notify]
    reminders.py        who gets a reminder now (section 8 rules), Monday email         [notify]
    worker.py           scheduler loop: close_week Mon 03:00, reminders, daily chart, cleanup [notify]
    routes/
      auth_routes.py    /auth/login, /auth/callback, /auth/logout, /dev/*                [foundation]
      me.py             /api/me, /api/locale                                            [foundation]
      onboarding.py     invitations (public), privacy accept, pledge, family create     [core-api]
      family.py         family, participants, pairing codes, devices, co-parent, pause, delete, export [core-api]
      child.py          /api/child/pair, picture code (later)                           [core-api]
      sessions.py       log / list / undo sessions, idempotent sync                     [core-api]
      home.py           /api/home, /api/chart, /api/badges                              [core-api]
      content_routes.py /api/content                                                    [core-api]
      feedback.py       fun score, weekly, bug, final survey                            [admin-api]
      push_routes.py    vapid key, subscribe, unsubscribe                               [admin-api]
      admin.py          tours, weeks, ports, crews, invitations CSV, pilot status, feedback CSV, clock, run jobs [admin-api]
  migrations/001_initial.sql   the WHOLE data model from spec section 5 + section 3 below   [foundation]
  tests/unit/ tests/integration/  (conftest.py with a test DB fixture: [foundation])
web/
  index.html, vite.config.ts, tsconfig.json, package.json
  public/ fonts/, icons, manifest.webmanifest, animations/ (copied from assets/animations at build)
  src/
    main.ts             boot: load /api/me, i18n, router                                [foundation]
    router.ts           path → screen module (all routes pre-registered as stubs)       [foundation]
    api.ts              fetch wrapper, typed calls, error handling                      [foundation]
    i18n.ts             t(), setLocale(), date/week formatting                          [foundation]
    dom.ts              h() helper, escape, icons                                       [foundation]
    clock.ts            server-supplied now (respects FAKE_NOW)                         [foundation]
    style/              tokens.css, base.css, components.css                            [foundation]
    ui/                 shared components: button, sheet, card, buoy, avatar, toast, tabbar, topbar [foundation]
    offline/            queue.ts (IndexedDB), sync.ts                                   [web-core]
    sw.ts               service worker (app shell, /pas pages, animations)              [web-core]
    screens/
      landing.ts devlogin.ts                                                            [foundation]
      home.ts homeChild.ts logSheet.ts celebrate.ts                                     [web-core]
      onboarding.ts invite.ts family.ts settings.ts pairChild.ts (/barn) install.ts     [web-core]
      chart.ts badges.ts exercises.ts exercise.ts help.ts feedback.ts bugReport.ts      [web-more]
      admin.ts adminPilot.ts adminTour.ts adminInvites.ts                               [web-more]
      adminTime.ts (admin mode: fake time + jobs, local/test; ADR-023)                      [web-more]
locales/
  da/<area>.json  en/<area>.json   one file per area (common, home, log, onboarding, family, child,
                                   chart, badges, exercises, help, feedback, admin, push, email, errors)
docs/  README.md  DECISIONS.md  PRIVACY.md  CHANGELOG.md                                [docs]
docker-compose.yml  Makefile  .env.example  Dockerfile.api  Dockerfile.web  deploy/   [foundation]
scripts/check-i18n.mjs (fails on missing keys / unused files)                           [foundation]
```

Owners: **foundation** builds first. Then **scoring**, **core-api**, **admin-api/notify**, **web-core**, **web-more** and **docs** run in parallel. Touch only files you own. You may *add* keys to `locales/da/<your area>.json` and `locales/en/<your area>.json`. If you need a change in a foundation file, make the smallest edit and mention it in your final report. Don't run `git commit`.

## 3. Extra tables (beyond spec section 5, in 001_initial.sql)

```sql
CREATE TABLE app_session (           -- Vinterpas' own login session (guardian/youth/admin/trainer)
  id uuid PRIMARY KEY, token_hash text NOT NULL UNIQUE, user_id uuid NOT NULL,
  first_name text NOT NULL, roles text[] NOT NULL DEFAULT '{}', roles_checked_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(), last_seen_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL, is_pwa boolean NOT NULL DEFAULT false
);
CREATE TABLE app_setting (key text PRIMARY KEY, value jsonb NOT NULL);   -- fake_now override, week texts
CREATE TABLE family_flag (family_id uuid REFERENCES family ON DELETE CASCADE, flag text,
  set_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (family_id, flag));  -- 'pwa_seen', 'ios_guide_done'
CREATE TABLE week_text (tour_id uuid REFERENCES tour ON DELETE CASCADE, week_seq smallint,
  text_da text NOT NULL, text_en text NOT NULL, PRIMARY KEY (tour_id, week_seq));
CREATE TABLE login_attempt (key text, at timestamptz NOT NULL DEFAULT now());  -- rate limits (pairing, picture code)
```
`sailor_week`, `family_week` and `crew_week` use `(tour_id, week_seq)` (ADR-008). `sailor_week` also stores `tour_id`, `week_seq` and `pause_week boolean`. Order the `CREATE TABLE`s so every FK target exists first. Add `tour_enrollment` for youth too (`participant_id` nullable, `family_id` nullable, one set).

## 4. Auth and principals

Cookies (all `HttpOnly; SameSite=Lax; Path=/`, `Secure` except in `APP_ENV=local` over http):
- `vp_session`: random token → `app_session.token_hash` (sha256). 90 days, rolling (extend when last_seen > 1 day old).
- `vp_device`: random token → `child_device.token_hash`. 180 days, rolling. A revoked device gives 401 on the next request.
- Both are host-only (no `Domain`).

`AUTH_MODE=cookie` (test/prod): `GET /auth/login?next=/x` → if a valid `AUTH_COOKIE_NAME` JWT is present (verified via `AUTH_JWKS_URL`, `iss=AUTH_ISSUER`, `aud` contains `AUTH_AUDIENCE`, `exp` with 60 s leeway, only EdDSA/RS256), create `vp_session` and redirect to `next` (a relative path only). Otherwise redirect to `AUTH_LOGIN_URL?return_to=<PUBLIC_BASE_URL>/auth/callback?next=…&prefer=code`. `/auth/callback` does the same verification. Roles come from the JWT: `admin`/`vinterpas:admin` → admin, `vinterpas:traener` → trainer. Roles in `app_session` are refreshed from `kos_auth` whenever one is present and are trusted for at most 1 h. After that, admin/trainer rights need a fresh `kos_auth` (send the user through `/auth/login` again). Guardian rights don't expire.
`AUTH_MODE=dev` (local/test only; refuse to start in prod): `/dev/login-as` lists the seed personas; `POST /dev/login-as {persona}` creates a real `vp_session`, or for a child a real `child_device` + `vp_device`.

Principal (`g.principal`) has: `kind` ∈ `anon|guardian|child|youth`, plus `is_admin`, `is_trainer`, `user_id`, `participant_id`, `family_id`, `first_name`, `via` (`sso|child_device|picture_code`). A logged-in SSO user without a guardian/youth row is `guardian` with `family_id=null` → onboarding.
Decorators: `@require(kind=...)`, `@require_admin`, `@require_guardian`. **Children can never reach settings, other families, admin or export endpoints** (403).
CSRF: every state-changing request must carry the header `X-Requested-With: vinterpas` and have an `Origin`/`Referer` equal to `PUBLIC_BASE_URL`. `api.ts` sends the header.

## 5. API (JSON; errors are `{"error": "<code>", "message": "<i18n key>"}`)

All dates are ISO `YYYY-MM-DD` in Europe/Copenhagen. "now" always comes from `clock`.

| Method & path | Who | Request → response (main fields) |
|---|---|---|
| GET `/api/me` | all | `{principal, locale, env:{app_env, auth_mode, fake_now, now, today}, tour:{id,key,name,start_date,end_date,is_pilot,features,week:{seq,label,first_day,last_day}}|null, harbour_stay:{next_tour:{name,start_date}}|null, needs_onboarding, family:{id,display_name}|null, version}` |
| POST `/api/locale` | all | `{locale}`; saves on family when there is one, otherwise a `vp_locale` cookie |
| GET `/api/invite/<token>` | anon | `{valid, email_hint}` (hint like `j***@g***.com`) |
| POST `/api/onboarding` | guardian w/o family | `{invite_token?, privacy_version, display_name, anchor1_dow, anchor1_text, anchor2_dow, anchor2_text}` → creates family + guardian + adult participant (account_type guardian) + enrollment in the active/next tour; crew assignment is automatic (smallest crew) when crews exist |
| GET `/api/family` | guardian | `{family, guardians:[{id,first_name,role}], participants:[{id,kind,account_type,nickname,avatar_key,birth_year,birth_month,status,devices:[{id,label,created_at,last_seen_at,push_allowed}], age, offer_own_account}] }` |
| PATCH `/api/family` | guardian | pledge/anchors/reminders/weekly_email/locale/display_name |
| POST `/api/family/participants` | guardian | `{kind:'sailor'|'adult'|'guest', nickname, avatar_key, birth_year?, birth_month?}` → sailor = child account with consent (audit_event) |
| PATCH/DELETE `/api/family/participants/<id>` | guardian | edit, pause/resume (`status`), remove |
| POST `/api/family/participants/<id>/pairing-code` | guardian | → `{code:"123456", qr_svg, url, expires_at}` (10 min, single use, stored hashed) |
| PATCH/DELETE `/api/devices/<id>` | guardian | `push_allowed` / revoke |
| POST `/api/family/coparent-invite` | guardian | `{email}` → sends an invitation mail |
| POST `/api/family/status` | guardian | `{status:'active'|'paused'|'left'}` |
| DELETE `/api/family` | guardian | `{confirm_name}` → hard delete with cascade; audit_event without content |
| GET `/api/family/export?format=json|csv` | guardian | download |
| POST `/api/child/pair` | anon | `{code, label}` → sets `vp_device`, `{participant}`; rate-limited 5/15 min per IP |
| GET `/api/home` | guardian, child, youth | see 5.1 |
| POST `/api/sessions` | guardian, child, youth | `{id(uuid from client), performed_on, kind, long_base?, participant_ids[], fun?}` → upsert by id; `{session, celebration:{goal_reached:[participant_id], new_badges:[{key}]}}`; rules R1, R2b, T1, backfill |
| GET `/api/sessions?week_seq=` | guardian, child, youth | sessions of the family for that week, with `logged_by` nickname and `can_undo` |
| DELETE `/api/sessions/<id>` | guardian (7 d), logger (24 h) | soft delete |
| GET `/api/chart` | all logged in | `{tour, route_total_nm, nm_total, extra_lap, ports:[{seq,name,cumulative_nm,x,y,reached}], family_nm, week_progress:[{seq,nm_added}]}` |
| GET `/api/badges` / POST `/api/badges/seen` | guardian, child, youth | earned + `{locked_count}` (no criteria) |
| GET `/api/content` | all | `content/pas.json` |
| POST `/api/feedback/fun` | all logged in | `{session_id, fun 1-3}` |
| POST `/api/feedback` | guardian, youth | `{kind:'weekly'|'bug'|'final', choice?, scores?, free_text?, tech_context?}`; weekly ≤280, bug ≤500; children → 403 |
| GET `/api/feedback/prompts` | guardian, youth | `{weekly_due, final_due}` |
| GET `/api/push/key`, POST/DELETE `/api/push/subscription` | guardian, youth, child (only if push_allowed) | |
| `/api/admin/*` | admin | tours CRUD (+ regenerate weeks), ports, crews, week texts, invitations CSV import/list/send, pilot status, feedback CSV, clock GET/PUT (local/test only), POST jobs/close-week, jobs/send-reminders, jobs/update-chart |

### 5.1 `/api/home` payload
```json
{
  "mode": "tour|harbour_stay|before_first_tour|after_last_tour",
  "tour": {...}, "week": {"seq":2,"label":"Uge 52","first_day":"...","last_day":"...","days_left":3},
  "viewer": {"participant_id":"...","kind":"guardian|child|youth"},
  "sailors": [{"participant_id":"...","nickname":"Ida","avatar_key":"seal","sessions":1,"goal":2,
     "joint_sessions":1,"streak":3,"longest_streak":4,"weeks_total":7,
     "joker":{"available":true,"used_this_week":false,"label_key":"home.joker.ready"},
     "streak_note_key":null, "is_viewer":false}],
  "others": [{"participant_id":"...","nickname":"Far","avatar_key":"gull","trained_this_week":true}],
  "family": {"joint_weeks_total":2,"joint_this_week":true},
  "chart": {"nm_total":12.5,"route_total_nm":30,"next_port":{"name":"Kyrkbacken","nm_to":3.2},"family_nm":4.1},
  "crew": null,
  "week_text": "Ugens knob: Pælestik",
  "badges_unseen": [{"key":"first_session"}],
  "prompts": {"weekly_due":false,"final_due":false},
  "notices": [{"key":"home.notice.joker_took_over"}]
}
```
For a child, `sailors` contains only the child (`is_viewer: true`) and `others` holds the rest of the family (dots only, rule 2.5). Youth with `shares_with_family=false` are not visible to the family.

Scoring additions (set by scoring; rules in `docs/scoring.md`):
- **Calls:** `stats.home_payload(c, principal, today, locale)`, `stats.chart_payload(c, principal, today, locale)`, `stats.badges_payload(c, principal)`, `stats.mark_badges_seen(c, principal, keys=None)` (POST /api/badges/seen), `stats.goal_reached_by_session(c, session_id)` (celebration `goal_reached`), `jobs.award_badges_after_session(c, session_id)` (celebration `new_badges`), `stats.feedback_prompts(c, principal, today)` (`{weekly_due, final_due, weekly_week_seq, tour_id}`; also for GET /api/feedback/prompts). The worker calls `jobs.close_due_weeks(c, clock.today())` **daily** at 03:00 (merged weeks end on other days than Sunday), `jobs.update_chart` daily for pilot tours, and `jobs.run_cleanup` daily.
- **Home extra fields:** top-level `next_tour:{name,start_date}|null`. Each sailor also has `status`, `goal_met`, `pause_week` and `tours_total`, and `joker` also has `policy` and `month` (1-12 for `per_month`, else null). Each entry in `others` has `kind`. `chart.extra_lap:{nm}|null`. Notices: `{key, participant_id?, nickname?}` with keys `home.notice.joker_took_over` (child/youth), `home.notice.joker_took_over_for` (guardian, `{nickname}`) and `home.notice.new_stage`. `streak_note_key` is one of `home.streak.new_tour`, `home.streak.restart`, `home.streak.frozen` or null. `joker.label_key` is `home.joker.ready` or `home.joker.used`.
- **`crew`** is null unless `features.crews`, `crew_competition_from_week` is set and the current week is ≥ it. Otherwise it is `{week_seq, stage, own:{…}|null, crews:[{crew_id,key,name,color,score_pct|null,too_few,stage_avg_pct|null,is_own}], previous_stage_winner:{stage,name,color}|null}`. `crews` is sorted by score and has no rank numbers.
- **`/api/chart` extra fields:** `mode`, `next_port`, `week_progress[].label/nm_total/stage`. `family_nm` is null without a family. In a harbour stay the chart shows the tour that just ended.
- **`/api/badges`:** `{earned:[{key, participant_id|null, nickname|null, family, awarded_at, seen}], locked_count}`.
- **Enrollment:** core-api must set `tour_enrollment.enrolled_at` and `participant/family.joined_iso_*` from `clock.now()`/`clock.today()`, not the DB's `now()`, so late enrollment works with fake time.

## 6. Frontend rules

- Routes: `/` (home by principal; anon → landing), `/velkommen` (onboarding), `/invite/:token`, `/barn` (child pairing), `/sokort`, `/maerker`, `/pas`, `/pas/a`, `/pas/b`, `/pas/:pas/:exercise`, `/familie`, `/indstillinger`, `/hjaelp` (Sådan virker appen; there's a kids version toggle), `/installer`, `/feedback`, `/fejl`, `/admin`, `/admin/pilot`, `/admin/tur`, `/admin/invitationer`, `/dev/login` (local/test only). Use English route aliases too (`/chart`, `/badges`, `/exercises`, `/settings`, `/family`, `/kid`).
- Bottom tab bar (mobile first): Hjem · Søkort · Øvelser · Mærker · Mere. Touch targets ≥ 48 px. Max content width 560 px, centred on desktop.
- **Log pas** is a bottom sheet opened from the big button on Home: it must take ≤ 2 taps from Home with the defaults "i dag" and "alle deltagere" (tap 1: Log pas → sheet, pre-selected type is the week's suggested pas (A or B); tap 2: **Gem**).
- Celebration: a boat that speeds off (CSS/SVG animation; respects `prefers-reduced-motion`); a bigger one at 2/2.
- **Never** show the words "brudt"/"broken", "tabt"/"lost", red crosses or countdowns. Streak copy is positive ("Ny streak starter nu").
- All text comes from `t()`. No hard-coded UI strings. Danish is the default; the language switch (DA | EN) sits in the top bar and in settings and takes effect at once.
- Offline: `POST /api/sessions` goes through the IndexedDB queue (client UUID). Show "Gemt – sendes når du er online". Sync on `online`, on app open and with Background Sync when available.
- Look: KØS navy `#0b1f3a` / blue `#1a56db` / sun `#facc15` on light surfaces. Maritime motifs (buoys that fill, a sea chart, a small boat). Friendly, calm, generous whitespace, rounded cards, the Inter + Montserrat fonts from kossejlsport. Use the animations in `assets/animations/*.mp4` on exercise screens (`autoplay muted loop playsinline`). Use `design/skitser.html` as the visual reference.
- Web conventions (set by foundation-web): a screen module exports `render(root, params)` and may return a cleanup function. Routes and access rules live in `src/router.ts`; owners replace only their screen file. Screen-specific CSS sits next to the screen (`import './x.css'`). Use `src/ui/*` components, `h()` from `dom.ts` (never `innerHTML` with data), `api.ts` for every request, `clock.now()/today()` for time, and `t()` with keys `<area>.<path>`. Plurals are either `{n|# uge|# uger}` or `one`/`other` children chosen by `count`. `/dev/ui` shows every component.
- Accessibility: WCAG 2.2 AA, focus visible, labels on all controls, `lang` attribute follows the locale, Lighthouse a11y ≥ 90.

## 7. Seed (`make seed`), personas for `/dev/login`

Seed creates 2 tours: Ven Rundt (16.12.2026-05.01.2027, pilot, `features={"crews":false,"feedback":true,"picture_code":false}`, joker per_tour, route_total_nm 30.0 placeholder, ports Tuborg Havn 6, Kyrkbacken 13, Bäckviken 20, KØS 30) and Sjælland Rundt (10.01-31.03.2027, crews from week seq 2 (ISO week 3), restart at the seq for ISO week 7, joker per_month, route 390 nm placeholder, 10 ports from the spec). It also creates 3 crews per tour (Optimist, Feva, Wayfarer) and 6 families matching spec section 15, plus a trainer and an admin. Persona keys: `parent-anna` (1 child), `parent-bo` (2 siblings in different crews), `child-ida`, `child-noah`, `child-solo-ella`, `parent-solo` (child trains solo), `youth-in-family`, `youth-alone`, `parent-paused`, `trainer-tom`, `admin-alice`. Seed users have fixed UUIDs. Sessions are pre-logged for the first pilot week so Home isn't empty when `FAKE_NOW=2026-12-18T17:00:00+01:00`.

## 8. Local run (`.env.example` works unchanged)

`docker compose up -d` → services `db`, `mailpit` (UI 8025), `api` (Flask dev with reload, port 5001 internal), `worker`, `web` (Vite dev server on **8080**, proxies `/api`, `/auth`, `/dev` to api). Then `make migrate seed` → http://localhost:8080. `make test` = pytest (unit + integration against a `vinterpas_test` DB) + Playwright. `make reset`, `make logs`, `make check` (lint + i18n check). `.env.example`: `APP_ENV=local AUTH_MODE=dev FAKE_NOW= PUSH_ENABLED=false PUBLIC_BASE_URL=http://localhost:8080 SMTP_HOST=mailpit SMTP_PORT=1025 ...`. Production refuses to start with `FAKE_NOW` set or `AUTH_MODE=dev`.
If 8080/8025 are taken on a machine, set `WEB_PORT`, `MAILPIT_PORT` and `PUBLIC_BASE_URL` in `.env` (defaults stay 8080/8025). `make test-unit` runs all pytest tests (unit + integration); `make test-e2e` runs the `e2e` compose service (Playwright image, sharing the web container's network so the browser uses `http://localhost:8080`).

## 9. Backend conventions (set by foundation-backend)

- **Routes:** each `routes/<x>.py` has `bp = Blueprint(...)` with no URL prefix; spell out full paths (`@bp.get("/api/family")`). Wrap work in `with db.conn() as c:` (one transaction; commits on success, rolls back on any exception). Helpers: `db.one`, `db.all`, `db.value`, `db.execute`. Rows are dicts.
- **Errors:** `raise ApiError(status, "code")` from `vinterpas.errors` → `{"error": "code", "message": "errors.code"}`. Every code needs `errors.<code>` in `locales/{da,en}/errors.json` (the i18n check greps `ApiError(…, "code")`). A stub raising `NotImplementedError` answers 501 `not_implemented`.
- **JSON:** `date` → `YYYY-MM-DD`, `datetime` → ISO 8601, `UUID` → text, `Decimal` → number (custom provider in `create_app`).
- **Auth:** `auth.current()` / `g.principal`; decorators `auth.require(kind_or_kinds, family=False)`, `auth.require_guardian` (guardian *with* family), `auth.require_admin`, `auth.require_trainer`. Stale admin/trainer roles give 401 `reauth_required`. Rate limits: `auth.check_rate_limit(key, limit, window_s)` + `auth.record_attempt(key)` (committed at once). New devices: `auth.create_child_device(c, participant_id=, label=, created_by=)` sets `vp_device`. `principal.invitation_id` is the open invitation whose e-mail matched the JWT at login (ADR-005; no e-mail is stored).
- **Time:** `clock.now()` / `clock.today()` = domain time (FAKE_NOW / admin override). `clock.wall_now()` = real time, for expiry, rate limits and security windows only. `clock.set_override(c, at, running=False)` for `PUT /api/admin/clock` (refuses in prod). Nothing else calls `datetime.now()`.
- **Tours:** `tours.generate_tour_weeks`, `create_tour`, `write_tour_weeks`, `active_tour`, `tour_for_day`, `next_tour`, `previous_tour`, `week_for_day`, `tour_weeks`, `mode_for_day`, `seq_for_iso_week` are implemented (scoring owns the file and may refine them, keeping signatures).
- **i18n:** `i18n.t(locale, "area.key", **vars)` on the server, same files and plural forms as the web.
- **Seed ids:** fixed UUIDs as constants in `vinterpas.seed` (`seed.F_HOLM`, `seed.P_IDA`, `seed.U_ANNA`, …); `seed.PERSONAS` drives `/dev/login-as` (`GET` lists `{key, kind, name, roles, description_key}`; `POST {persona, next?}` → `{ok, kind, redirect}`). Extra persona `parent-new` (no family, matches the seeded invitation `/invite/velkommen-nina`). Avatar keys come from `web/src/ui/avatar.ts`. Route port `x`,`y` are in a `viewBox="0 0 1000 700"`.
- **Extra columns in 001_initial.sql** (beyond spec 5/contract 3): `tour.created_at`, `participant.status_changed_at` + `created_at`, `pairing_code.created_at`, `invitation.created_at` / `sent_at` / `tour_id` / `used_by_user_id`, `notification_log.recipient_key` (`guardian:<id>` | `device:<id>` | `youth:<id>`, for per-recipient caps), `feedback.week_seq`, `app_session.invitation_id`. `child_device.created_by` and `participant.consent_by_guardian` are nullable (`ON DELETE SET NULL`) so removing a co-parent keeps devices and consent; a child account still needs `consent_at`.
- **Tests:** fixtures in `api/tests/conftest.py`: `seeded`, `make_app(**settings)`, `client`, plus helpers `post(client, path, json)` (adds CSRF headers) and `login_as(client, persona)`.

## 10. Core API details (set by core-api)

Additions to section 5, nothing removed. All errors are `{"error","message"}` with `errors.<code>` keys.
- `GET /api/onboarding` (guardian): `{has_family, privacy_version, invitation:{coparent}|null, tour:{name,start_date,invite_only}|null}`. `POST /api/onboarding` sends `privacy_version` from it, `display_name`, anchors, optional `avatar_key`, `pledge` (default true) and `invite_token`; answers 201 `{family:{id,display_name}, participant}`. An invite-only tour (off by default; Ven Rundt is open since ADR-024) needs an invitation whose e-mail matched at login (`403 invite_required` / `invite_mismatch`). With a co-parent token the guardian joins that family as `secondary`.
- `GET /api/invite/<token>` also returns `coparent: bool`.
- `GET /api/family` returns `{family:{...settings, crew}, guardians, participants}` (participants as in section 5, plus `crew_id`). Writes (`PATCH /api/family`, participants, `POST /api/family/status`) return the changed `family` or `participant` object. Adding a `sailor` needs `consent: true` and `birth_year`/`birth_month` (age <= 14). `DELETE /api/family/participants/<id>` sets `status='left'` (history stays, birth data is cleared, devices revoked). New: `DELETE /api/family/guardians/<id>` (primary removes a co-parent; a secondary may leave). `PATCH /api/devices/<id>` also takes `label`.
- Pairing code: `POST .../pairing-code` -> 201 `{code, qr_svg (inline, viewBox, no size), url: <origin>/barn?code=..., expires_at}`. `POST /api/child/pair` -> `{participant:{id,kind,nickname,avatar_key}}`; every wrong code answers `400 invalid_code`, 5 failures per IP per 15 min give `429`. Local only: `POST /api/family/coparent-invite` also returns `dev_url`.
- `POST /api/sessions`: 201 for a new session, 200 with `duplicate: true` for a known uuid (nothing written). The session object has `participants[{id,kind,nickname,avatar_key}]`, `participant_ids`, `logged_by{id,nickname}`, `logged_via`, `iso_year/iso_week`, `is_joint`, `can_undo`, `deleted_at`. Dates: inside a tour (`409 no_tour_on_date` otherwise; `409 harbour_stay` when today is between tours, also for undo), not in the future, at most 7 days back unless today <= the tour's `backfill_until`. A child/youth must be in `participant_ids` (`403 must_take_part`). `GET /api/sessions?week_seq=` returns `{tour_id, week:{seq,label,first_day,last_day}, sessions:[...]}`; children and youth only get sessions they are in. Undo: guardian 7 days, logger 24 h (`403 undo_not_allowed`), measured from `created_at` on the app clock.
- `POST /api/badges/seen` takes an optional `{keys:[...]}` and marks the caller's own (guardian: whole family's) badges.

## 11. Push, mail and worker details (set by notify)

Additions only.
- `GET /api/push/key` -> `{enabled, public_key}` (child: 403 `push_not_allowed` until a guardian allowed the device). `POST /api/push/subscription` takes the browser's `PushSubscription.toJSON()` (bare or as `{subscription}`) -> 201; the same endpoint moves to the current owner. `DELETE /api/push/subscription {endpoint?}` removes the caller's own (all of theirs without a body) -> `{ok, removed}`. 409 `push_off` when the server has `PUSH_ENABLED=false`.
- Push payload (JSON for the service worker): `{title, body, url:"/", tag:"reminder"|"restart_invite", badge:1}`; texts in `locales/*/push.json`, generic, no names. TTL 6 h.
- Reminders go out only on the family's anchor days at the family time (2 h catch-up window); caps are per recipient (`notification_log.recipient_key`), push only, ISO week of the domain clock. The weekly cap counts the restart invitation (`kind='restart_invite'`).
- `GET /api/email/unsubscribe?t=<signed token>` (no login) switches `family.weekly_email_enabled` off and answers a small HTML page. The signing key lives in `app_setting['mail_signing_key']`; VAPID keys generated locally in `app_setting['vapid_keys']`.
- E-mail addresses are never stored: `mailer.resolve_email(user_id)` asks `USERS_API_URL/users/<id>` (Bearer `USERS_API_TOKEN`); in local dev it uses the seed persona.
- Worker: `update_chart` 00:15 (running pilot tours), `close_week` (`jobs.close_due_weeks`) 03:00 daily, `cleanup` 04:00, `monday_email` Monday 07:00 (catch-up until 18:00), `reminders` every tick. Daily jobs are claimed in `app_setting['worker:last:<job>']` before they run. Other modules send mail with `mailer.send_template(to, "invitation"|"coparent"|"weekly"|"restart", locale, **vars)` or `mailer.send_invitation(to, url, locale=)` / `send_coparent_invite(to, url, inviter=)`.

## 12. Admin and feedback API details (set by admin-api)

Additions only. All admin routes need `require_admin` (403 for guardian, child, trainer). Errors use `errors.<code>`.
- **Tours:** `GET/POST /api/admin/tours`, `GET/PATCH /api/admin/tours/<id>` (detail: tour, weeks, ports, crews with counts, week_texts), `POST .../weeks/regenerate`. Moving dates regenerates weeks, but gives `409 weeks_closed` once any `sailor_week` exists. Overlap gives `409 tour_overlap`. The `key` never changes.
- **Week texts:** `GET .../tours/<id>/week-texts`, `PUT .../week-texts/<seq> {text_da, text_en}` (both or neither; both empty deletes).
- **Ports / crews:** `GET/POST .../tours/<id>/ports`, `PATCH/DELETE .../ports/<pid>`; `GET/POST .../tours/<id>/crews` (`?members=1` adds the enrolled families with sailors, for manual moves), `PATCH/DELETE .../crews/<cid>`, `POST .../crews/assign {reassign?: bool}` (balances sailors per crew), `PUT /api/admin/families/<fid>/crew {crew_id|null}`, `PUT /api/admin/participants/<pid>/crew {crew_id|null}`.
- **Invitations:** `POST /api/admin/invitations/import {csv, tour_id?, send?=true, locale?}` (or a raw `text/csv` body; one address per line or a column named `email`) -> 201 `{created, sent, send_failed, already_invited, already_used, duplicate_in_file, invalid_lines[]}` (+ `dev_links` in local). `GET /api/admin/invitations?status=pending|sent|used|expired` -> `{invitations[], counts}`. `POST .../invitations/<id>/send` makes a new link (tokens are hashed) and mails it. `DELETE .../invitations/<id>`. Invitations live 14 days.
- **Pilot status:** `GET /api/admin/pilot?tour_id=` -> `{tour, families, invitations, activation{with_session,share,median_hours_to_first_session}, child_devices{...,share}, push{...,share}, bug_reports{count,latest[]}, feedback{latest[], weekly_choices, fun}}`. No names, ids or per-family scores.
- **Feedback export:** `GET /api/admin/feedback.csv?tour_id=` (UTF-8 BOM, no person ids, formulas neutralised).
- **Clock:** `GET /api/admin/clock` -> `{allowed, fake, fake_now, now, today, wall_now}`; `PUT {at: iso|null, running?}`; `403 clock_not_allowed` unless `APP_ENV` is local/test.
- **Jobs:** `POST /api/admin/jobs/close-week {tour_id?, week_seq?}` (default: running tour, last finished week), `jobs/send-reminders`, `jobs/update-chart {tour_id?}`.
- **Feedback:** `POST /api/feedback/fun {session_id, fun 1-3}` (any member of the session's family, children included; another family's session is 404). `POST /api/feedback {kind}`: `weekly {choice, free_text<=280}`, `bug {free_text 1-500, tech_context}` (only `app_version, browser, os, standalone, last_screen, locale, online` are kept), `final {scores{onboarding,log,reminders,pairing,chart,continue: 1-5}, free_text<=500}`. Weekly/final must be open per `stats.feedback_prompts` (`409 feedback_not_due` / `feedback_already_sent`). Weekly choice codes: `no_time, forgot, child_unwilling, app_trouble, too_easy, too_hard, nothing` (labels `feedback.choice.<code>`; final questions `feedback.final.<code>`). `GET /api/feedback/prompts` adds `choices[]` and `questions[]` to the `stats.feedback_prompts` result. Every row gets `delete_after = 2027-03-31`.

## 13. Integration additions (set by the integrator)

Additions only.
- `/api/me` `tour` and `/api/home` `tour` also carry `backfill_until` (the log sheet offers dates back to the tour start while today <= it).
- `/api/home` sailors have `joker: null` outside a tour (harbour stay, before/after); clients must handle it.
- Home shows "Ugens pas" from `GET /api/sessions?week_seq=` with undo (`DELETE /api/sessions/<id>` when `can_undo`), for guardians, children and youth.
- `POST /api/admin/jobs/close-week` without `tour_id` first runs `jobs.close_due_weeks(today)` (as the worker does) and reports those in `also_closed:[{tour_id,week_seq}]`; if only those were due it answers 200 with `tour_id: null`.
- `badges.badges_for_week` also awards the tour badge (safety net for sessions whose badge step did not run).
- Router: a guardian without a family who doesn't need onboarding (admin/trainer) is sent to `/admin` (admin) or `/velkommen`.
- E2E: `web/playwright.config.ts` + `web/e2e/*.spec.ts`; global setup freezes the clock at 2026-12-18T17:00+01:00 via `PUT /api/admin/clock`, teardown clears it. Needs a seeded stack.
