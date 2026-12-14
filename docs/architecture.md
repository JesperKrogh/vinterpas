# Arkitektur

> Version 2 · 14.12.2026 · gælder spec v9 og ADR-001 til ADR-019. Et ikke-teknisk overblik står i [overblik.md](overblik.md). Stakken er hovedsitets (ADR-011): Flask, ren SQL, vanilla TypeScript.

## Overblik

```mermaid
flowchart LR
  subgraph Klient["Telefon / browser (PWA)"]
    UI["web/src: skærme + IndexedDB-kø"]
    SW["Service worker<br/>app-skal, øvelser, push, sync"]
  end

  subgraph Feva["feva (Docker Compose pr. miljø)"]
    Caddy["Caddy<br/>TLS, HSTS"]
    subgraph Projekt["vinterpas-prod / vinterpas-test"]
      Web["web: nginx<br/>statisk PWA + proxy"]
      Api["api: gunicorn + Flask"]
      Worker["worker: python -m vinterpas.worker"]
      Mig["migrate (engangs)"]
      Db[("db: PostgreSQL 18")]
    end
  end

  Main["Hovedsitet www.kossejlsport.dk<br/>login (JWT), JWKS, bruger-API"]
  SMTP["Klubbens SMTP"]
  Push["Push-tjenester<br/>(Apple, FCM, Mozilla)"]

  UI --> Caddy --> Web
  Web -- "/api, /auth" --> Api
  Api --> Db
  Worker --> Db
  Mig --> Db
  Api -. "JWKS (cache 1 t)" .-> Main
  Browser2["Browser: kos_auth-cookie"] -. "login på hovedsitet" .-> Main
  Worker -- "bruger-API: e-mail slås op ved afsendelse" --> Main
  Api -- "invitationsmail" --> SMTP
  Worker -- "mandagsmail" --> SMTP
  Worker -- "Web Push (VAPID)" --> Push
  Push -.-> SW
```

Lokalt er billedet det samme, men uden Caddy: `web` er Vites dev-server, mail går til Mailpit, og login er `AUTH_MODE=dev`
(ingen kald til hovedsitet). Kun `web` og `mailpit` udgiver en port på værten; `api`, `worker` og `db` er kun på det interne netværk.

Hvorfor en separat `worker`: jobs må ikke afhænge af, at nogen kalder API'et, og skal kunne køre, mens API'et genstarter.
Både `api` og `worker` bygges af samme image (`Dockerfile.api`) og samme `.env`.

## Hvordan appen deler login med hovedsitet og Logbog (ADR-002)

Hovedsitet er identitetsudbyder. Der er ingen OIDC og ingen redirect-token; Vinterpas bruger samme cookie-mønster som Logbog.

```mermaid
sequenceDiagram
  participant B as Browser
  participant V as Vinterpas (web + api)
  participant H as Hovedsitet
  B->>V: GET /auth/login?next=/
  V->>B: 302 til AUTH_LOGIN_URL?return_to=…/auth/callback&prefer=code
  B->>H: magisk link eller 6-cifret kode
  H->>B: Set-Cookie kos_auth (Ed25519-JWT, 15 min, domæne .kossejlsport.dk)
  B->>V: GET /auth/callback (kos_auth følger med)
  V->>H: JWKS (kun hvis kid er ukendt eller cache udløbet)
  V->>V: verificér signatur, iss, aud ∋ vinterpas, exp (+60 s)
  V->>B: Set-Cookie vp_session (host-only, HttpOnly, Secure, SameSite=Lax, 90 dage rullende)
  B->>V: alle senere kald bruger kun vp_session
```

- `kos_auth` bruges **kun** ved login og til at forny roller. Sessionen er Vinterpas' egen række i `app_session` (kun hash af token), så forældre ikke logges ud, når hovedsitet er nede, og iOS-PWA'ens separate cookie-lager rammes ikke af 15-minutters-grænsen.
- Roller (`admin`, `vinterpas:admin`, `vinterpas:traener`) står i JWT'en. De stoles på højst 1 time efter sidste sete JWT (`ROLE_TTL`). Er de for gamle, svarer admin-ruter `401 reauth_required`, og appen sender brugeren til `/auth/login?next=…`, som fornyer rollen via hovedsitet (uden ny login-side, hvis man stadig er logget ind dér). `/api/me` har `principal.admin_stale`, så menuen stadig viser "Skift til admin", når rollen blot er for gammel (ADR-025). Forælderrettigheder udløber ikke.
- Test og produktion stoler på hvert sit hovedsite (`kos_auth_test` / `kos_auth`) og hver sin audience-konfiguration. Caddy fjerner produktionens cookies på testdomænet. Forudsætninger i hovedsitet: se ADR-003 og [operations.md](operations.md).
- Fornavn gemmes (første ord af `name`). E-mail gemmes **ikke**; den slås op via hovedsitets bruger-API (`USERS_API_URL` + servicetoken), når en mail skal sendes.
- **Børn under 15** rører aldrig SSO. En forælder parrer barnets enhed med en 6-cifret engangskode (10 min); enheden får cookien `vp_device` (180 dage rullende), bundet til ét barn. Tilbagekaldes enheden, får dens næste kald `401 device_revoked`. Cookien gælder kun Vinterpas' eget domæne.
- Kun én af `vp_session` og `vp_device` sættes ad gangen; at oprette den ene rydder den anden.
- CSRF: alle skrivende kald kræver headeren `X-Requested-With: vinterpas` og en `Origin`/`Referer`, der svarer til `PUBLIC_BASE_URL`.
- Rate limits (tabellen `login_attempt`): pariring 5 forkerte pr. IP pr. 15 min og et globalt loft; invitationsopslag 60 pr. 15 min; fejlrapporter 10 pr. time; medforælder-invitationer 5 pr. døgn.

Logbog bruger samme hovedsite og samme cookie, men har sin egen database og sine egne sessioner. De to apps deler ingen data.

## Hvad der ligger hvor

| Data | Sted | Bemærkning |
|---|---|---|
| Brugerkonti, e-mail, adgangskoder/koder | Hovedsitet | Vinterpas gemmer kun `user_id` (uuid) og fornavn |
| Familier, børn, pas, point, mærker, feedback | PostgreSQL `vinterpas` | Se [data-model.md](data-model.md) |
| Sessioner, enheder, parringskoder | PostgreSQL (`app_session`, `child_device`, `pairing_code`) | Kun hash af tokens og koder |
| Jobstatus ("kørt i dag") | PostgreSQL `app_setting` (`worker:last:<job>`) | Se [operations.md](operations.md) |
| Falsk tid (kun lokal/test) | `app_setting['fake_now']` | Tilsidesætter `FAKE_NOW` |
| VAPID-nøgler | Miljøvariabler (test/prod). Lokalt: `app_setting['vapid_keys']` | Aldrig i git |
| Signeringsnøgle til afmeldingslink | `app_setting['mail_signing_key']` | Genereres én gang |
| Øvelser (tekst, trin, "hvorfor i jollen", fokus for A/B, opvarmning/udstrækning som trin, tider: `format`, `types.*.minutes`, `time_summary`) | `content/pas.json` | Ligger i image'et, hentes via `GET /api/content` (ETag, 5 min cache) |
| Øvelsesanimationer (20 s pr. station, 15-30 s for opvarmning/udstrækning) | `assets/animations/*.mp4` | Serveres som `/animations/…`. Laves af `design/animationer-kilde/anim.py` med `make animations` (ADR-019) |
| Sprogvalg | Cookie `vp_locale` + `localStorage` (enhedens valg) og `family.locale` (mail/push) | Enhedens valg vinder ved visning (ADR-019) |
| Tekster da/en | `locales/{da,en}/<område>.json` | Flettes af både API (`i18n.py`) og web (`i18n.ts`); ADR-012 |
| Offline-kø for pas | Browserens IndexedDB (`vinterpas` / `outbox`) | Sendes igen med samme uuid; serveren upserter |
| Mails | Sendes via SMTP, gemmes ikke | `notification_log` har kun kanal, type og tidspunkt, aldrig indhold |
| Mailadresser | Kun i `invitation.email` indtil 30 dage efter brug/udløb | ADR-005 |

## Tid

`vinterpas.clock` er den eneste kilde til "nu" (ADR-007). To ure:

- `now()` / `today()`: domæneuret (Europe/Copenhagen). Kan være falsk i `local` og `test`. Bruges til uger, streaks, påmindelser og "må dette pas logges".
- `wall_now()`: rigtig tid. Bruges til udløb af sessioner, enheder, koder og rate limits, så falsk tid aldrig forlænger et login.

## Jobs

Worker og administrationsknapper kalder de samme funktioner. Skema og drift: [operations.md](operations.md). Reglerne bag: [scoring.md](scoring.md).

```mermaid
flowchart TD
  Tick["worker.tick() hvert 60. sekund<br/>(domæneuret)"] --> D1["00:15 update_chart<br/>(kun kørende pilot-tur)"]
  Tick --> D2["03:00 close_due_weeks<br/>sailor_week, family_week, crew_week, club_progress, mærker"]
  Tick --> D3["04:00 run_cleanup<br/>opbevaring, spec 11.10"]
  Tick --> D4["Mandag 07:00 send_monday_email"]
  Tick --> D5["hver tick: send_reminders<br/>(loft, tidsvinduer, genstartsinvitation)"]
  D1 & D2 & D3 & D4 --> Claim["claim i app_setting<br/>én gang pr. dag, genforsøg efter 10 min ved fejl"]
```

## Lag i API'et (`api/vinterpas/`)

```mermaid
flowchart LR
  Routes["routes/*.py<br/>tynde: tilladelse + validering"] --> Domain["scoring, tours, badges, stats, jobs, reminders"]
  Routes --> Infra["auth, db, clock, mailer, push, i18n"]
  Domain --> Infra
  Scoring["scoring.py<br/>rene funktioner, intet ur, ingen DB"] --- Domain
```

- Ren SQL med psycopg 3 og en connection pool; hver request bruger én transaktion (`db.conn()`), som committes ved succes.
- Fejl er altid `{"error": "<kode>", "message": "errors.<kode>"}`; beskeden er en i18n-nøgle, som web-appen oversætter.
- `scoring.py` har ingen DB og intet ur; alle regler har regel-id i docstring og test (`test_R2_cap_two` osv.).

## Mappestruktur

```
api/
  vinterpas/              Flask-app (create_app i __init__.py)
    config.py             alle miljøvariabler (Settings) og opstartstjek
    auth.py               JWT-verifikation, sessioner, enheder, CSRF, rate limits
    clock.py              det eneste "nu"
    db.py  migrate.py     pool/transaktioner; migrationskører
    scoring.py tours.py   reglerne (T1-T4, R1-R6, S0-S7) og ture/måleuger
    stats.py badges.py    payloads til Home/søkort/mærker; mærkereglerne
    jobs.py worker.py     ugelukning, søkort, oprydning; planlæggeren
    reminders.py push.py mailer.py   påmindelser og leverance
    i18n.py content.py    tekster og øvelser
    seed.py               testdata (afviser APP_ENV=prod)
    routes/               en blueprint pr. område (se docs/api.md)
  migrations/             001_initial.sql ... (nummererede SQL-filer)
  tests/unit, tests/integration
web/
  src/                    main.ts, router.ts, api.ts, screens/, ui/, offline/ (kø, sync, pwa), sw.ts
  e2e/                    Playwright
  nginx.conf              produktions-nginx (CSP, cache, proxy til api)
locales/da, locales/en    tekster pr. område
content/pas.json          øvelserne
assets/animations/        øvelsesvideoer
deploy/                   compose.prod.yml, README.md (Caddy, deploy/.env)
design/                   skitser og kildefiler til animationer (`make animations`; selve appen bruger kun assets/animations)
docs/                     denne dokumentation
scripts/check-i18n.mjs    nøgletjek (da/en og brugte nøgler)
docker-compose.yml        lokal stak; Dockerfile.api (dev/test/prod) og Dockerfile.web
```

## Træn nu (guidet pas)

Hjem ("I dag") foreslår dagens pas ud fra sejlerens uge og linker til `/traen/<a|b|micro|long|bonus>?min=…`. Skærmen `web/src/screens/train.ts` bygger trinene med `buildSteps()` i `trainSteps.ts` (opvarmning → 6 × (15 s skift + 20 s arbejde) pr. runde → udstrækning), så tiderne i `content/pas.json` og timeren altid stemmer (en test checker det). Timeren regner på tidsstempler, så den tåler baggrundsfaner. Den holder skærmen tændt med Wake Lock og pauser, hvis siden skjules. Til sidst gemmes passet via den samme offline-kø som Log pas. Hjem får `days_trained` og `active_days_total` fra `/api/home` til "Ugens dage" og "Træningsdage" (kun visning, påvirker ikke point; ADR-018).

## Frontend

Vanilla TypeScript med en History-API-router (`web/src/router.ts`); hver rute peger på et skærmmodul og har en adgangsklasse
(`public`, `user`, `adult`, `guardian`, `admin`, `dev`). Adgang håndhæves igen i API'et. "Log pas" skriver først til IndexedDB
(`web/src/offline/queue.ts`) med et klient-uuid og synkroniserer ved `online`, via Background Sync i service workeren eller ved næste åbning.
Produktionens nginx sætter CSP (`default-src 'self'`, ingen CDN, ingen tredjeparts-scripts) og cacher hashede filer permanent, men aldrig `sw.js` og manifestet.

Layoutet er mobile first med tre brudpunkter (ADR-022, `web/src/style/tokens.css`): telefon < 600 px har topbar og fanebar i bunden (`ui/tabbar.ts`); tablet 600-1023 px har en navigationsskinne og computer ≥ 1024 px en sidebjælke med alle menupunkter (`ui/sidenav.ts`). `shell.ts` lægger begge navigationer i DOM'en, og CSS-grid i `style/base.css` vælger. En rute kan have `width: 'wide'` (dashboards, 1200 px); ellers er indholdet læsebredde (720 px). Skærme med flere kolonner bygger grupper i telefonens rækkefølge og lader CSS placere dem side om side fra 1024 px. Bundark (`ui/sheet.ts`) er centrerede dialoger fra 600 px. `web/e2e/responsive.spec.ts` (`RESPONSIVE=1`) tager skærmbilleder i fire størrelser til `web/e2e/responsive/`.
