# DECISIONS – KØS Vinterpas

Arkitekturbeslutninger i kort ADR-form. Nummereret, aldrig slettet, kun erstattet ("ADR-0xx erstatter ADR-0yy").
Specifikationen er `CLAUDE.md` (version 9). Afvigelser fra den står her med begrundelse.

---

## Undersøgelse (afsnit 0, første opgave) – 13.12.2026

**Logbog** (`../logbog`, `JesperKrogh/kos-logbog`):
- Backend: Python 3.12, FastAPI, SQLAlchemy 2 (async) + psycopg 3, Alembic, pydantic-settings, PyJWT[crypto], pywebpush, segno (QR). Pakkestyring med `uv`. Lint: ruff, mypy. Tests: pytest, pytest-asyncio, hypothesis.
- Frontend: SvelteKit (adapter-static) som PWA med `@vite-pwa/sveltekit`/Workbox, pnpm, Vitest, Playwright. API-typer genereres fra `backend/openapi.json` (`openapi-typescript`).
- i18n: fælles `i18n/da.json` og `i18n/en.json` (flade nøgler, fx `"common.yes"`), brugt af både UI og push/SMS.
- Auth: læser access-cookien (`AUTH_COOKIE_NAME`, `kos_auth`/`kos_auth_test`), verificerer JWT mod hovedsitets JWKS (`AUTH_JWKS_URL`), tjekker `iss`/`aud`/`exp` med leeway (`logbog/auth.py`, `deps.py`). Fornyelse via hovedsitets `/auth/refresh`. `dev/mock-idp/` til lokal udvikling.
- Deploy: ét Docker-image (FastAPI serverer den byggede PWA), Docker Compose pr. miljø på `feva` (`deploy/test`, `deploy/prod`), Caddy som reverse proxy, daglige databasedumps. CI: `.github/workflows/ci.yml` (i Logbog; Vinterpas kører CI lokalt, ADR-017).

**Brugeradministrationen = hovedsitet** (`../kossejlsport`, Flask + PostgreSQL):
- Test kører på `https://www.test.kossejlsport.dk` (ikke `test.kossejlsport.dk`, som blot redirecter). Produktion: `https://www.kossejlsport.dk`.
- Login: magisk link + 6-cifret kode (virker i installeret iOS-PWA). Udsteder Ed25519-JWT i cookien `kos_auth` på `.kossejlsport.dk` (test: `kos_auth_test` på `.test.kossejlsport.dk`), 15 min, plus refresh-cookie kun på www. JWKS på `/.well-known/jwks.json`. Kontrakten står i `../logbog/login-kontrakt-kossejlsport.md` (v1.3).
- **Ingen OIDC og ingen redirect-/engangstoken-udstedelse** til apps på andre domæner.
- `AUTH_AUDIENCE` er en miljøvariabel (standard `www,logbog`). `return_to` accepterer allerede alle `*.kossejlsport.dk` i produktion. CORS for `POST /auth/refresh` følger audience.
- Skrivebeskyttet bruger-API `GET /api/v1/users[/<id>]` med service-token pr. app (oprettes af admin under `/admin/brugere`). API'et kan ikke oprette brugere. Ukendte e-mails kan ikke logge ind.
- Roller er fri tekst med app-præfiks (fx `logbog:traener`); `admin` er admin i alle apps.
- Testmiljøet overskrives med `release.sh copy-data prod test` og sender kun mail til `TEST_MAIL_ALLOW`.

---

## ADR-001 – Samme stack som Logbog (13.12.2026)
**Beslutning:** FastAPI + SQLAlchemy + Alembic + PostgreSQL i backend; SvelteKit-PWA (adapter-static, vite-pwa) i frontend; ét image, hvor FastAPI serverer PWA'en; `i18n/da.json` + `en.json` i Logbogs format; pywebpush (VAPID); Playwright + pytest.
**Begrundelse:** Afsnit 0 kræver genbrug. Samme drift på `feva`.
**Alternativer:** Flask som hovedsitet – fravalgt, Logbog er den nærmeste "app ved siden af hovedsitet".

## ADR-002 – Login: Logbogs cookie-mønster mod produktionens hovedsite (13.12.2026)
**Beslutning:** Vinterpas produktion stoler på `https://www.kossejlsport.dk` (ikke testmiljøet), præcis som Logbog: læs `kos_auth`, verificér mod JWKS, kræv `aud` ∋ `vinterpas`, forny via `/auth/refresh`. Vinterpas test stoler på `www.test.kossejlsport.dk` (`kos_auth_test`). Ud over den korte access-cookie opretter Vinterpas **sin egen** host-only session-cookie (90 dage rullende, `Secure; HttpOnly; SameSite=Lax`), så forældre ikke logges ud, hvis hovedsitet er nede.
Alt styres af miljøvariabler: `AUTH_MODE` (`cookie` | `dev`), `AUTH_ISSUER`, `AUTH_JWKS_URL`, `AUTH_AUDIENCE`, `AUTH_COOKIE_NAME`, `AUTH_LOGIN_URL`, `USERS_API_URL`, `USERS_API_TOKEN`.
**Begrundelse (beslutning taget af Jesper 13.12):** Afsnit 0a ville lade produktion bruge testmiljøets brugeradministration. Undersøgelsen viste tre problemer: testdatabasen overskrives af `copy-data prod test`, testmiljøet sender kun mail til en whitelist (pilotforældre ville ikke få login-mails), og produktionens login er allerede i drift for Logbog. Pilotforældrene har allerede konti på hovedsitet.
**Afvigelse fra spec:** Redirect + signeret engangstoken (0a, trin 1-4) bygges ikke nu. Hovedsitets kode ændres ikke. Hvis en instans på et andet basisdomæne skal bruges senere, skal der laves en ny ADR (handoff-endpoint i hovedsitet). `AUTH_MODE` er lavet, så en `redirect`-tilstand kan tilføjes uden at ændre resten.
**Konsekvens:** Risikoafsnittet i 0a om "produktion bruger testmiljø" bortfalder. `make remap-users` er ikke nødvendig.

## ADR-003 – Forudsætninger i hovedsitet (kun konfiguration, Jesper udfører) (13.12.2026)
Ingen kodeændringer i `kossejlsport`. Der skal gøres følgende:
1. Tilføj `vinterpas` til `AUTH_AUDIENCE` i `/srv/kos/prod/.env` og `/srv/kos/test/.env` (fx `www,logbog,vinterpas`) og genstart api.
2. Opret et service-token for app `vinterpas` under `/admin/brugere` i hvert miljø → `USERS_API_TOKEN`.
3. Tildel rollerne `vinterpas:admin` og `vinterpas:traener` til de relevante brugere (`admin` virker også).
4. Tjek, at Caddy fjerner `kos_auth`/`kos_refresh` på `vinterpas.test.kossejlsport.dk` (som for `logbog.test`).

## ADR-004 – Roller (13.12.2026)
`admin` eller `vinterpas:admin` → admin. `vinterpas:traener` → træner. Alle andre brugere med konto kan være forælder (`guardian`) eller ung 15+ (`youth`), afhængigt af deres data i Vinterpas. Rollerne læses fra JWT'en ved hvert kald (de lever højst 15 min), så "cache højst 1 time" er opfyldt.

## ADR-005 – Invitationer (13.12.2026)
Pilotforældrene har allerede konti på hovedsitet. Admin importerer e-mails (CSV) i Vinterpas, og Vinterpas sender en invitationsmail med et link til `/invite/<token>`. Linket sender videre til hovedsitets login (`AUTH_LOGIN_URL?return_to=…&prefer=code`). Ved første login kobles brugeren til invitationen, når e-mailen i JWT'en matcher invitationens e-mail. Invitationens e-mail slettes 30 dage efter brug eller udløb. Hvis en e-mail ikke har en konto på hovedsitet, skal admin oprette brugeren der. Det løses for Sjælland Rundt i en senere ADR.

*Præcisering (13.12.2026, sikkerhed):* Alle forældre kan invitere en hvilken som helst e-mail som medforælder, så e-mail-matchet ved login er kun et bevis på adressen (`app_session.invitation_id`, klubbens pilotinvitation foretrækkes). Et token, brugeren selv har fulgt, accepteres, når dets invitation gik til samme adresse. En familie tilsluttes kun med medforælder-tokenet, og velkomsten viser familiens navn og den inviterende først, så man bekræfter, før man bliver en del af den.

## ADR-006 – Lokal opstart kun med Docker (13.12.2026)
**Beslutning:** `docker compose up -d` starter `app` (FastAPI med hot reload + Vite dev-server), `postgres` og `mailpit`. `make migrate seed test reset logs` kører i containerne. `AUTH_MODE=dev` giver `/dev/login-as` uden netværk. Afviger fra Logbog (som bruger uv/pnpm på værtsmaskinen i tre terminaler), fordi afsnit 15 kræver, at kun Docker og make er nødvendige.

## ADR-007 – Ét clock-modul og FAKE_NOW (13.12.2026)
Al "nu"-logik går gennem `vinterpas.clock.now()`/`today()` i Europe/Copenhagen. `FAKE_NOW` er kun tilladt, når `APP_ENV` er `local` eller `test`. Appen nægter at starte i `prod`, hvis den er sat. I test kan admin ændre den falske tid i en tabel (`app_setting`), så den kan skiftes uden genstart.

## ADR-008 – Scoringtabeller nøgles på måleuge (13.12.2026)
`sailor_week`, `family_week` og `crew_week` nøgles på `(tour_id, week_seq)` som anført i NB'en i afsnit 5, ikke på ISO-uge. `session_log` beholder `iso_year`/`iso_week` til visning.

## ADR-009 – Uklarheder i spec, valgt fortolkning (13.12.2026)
- **Jokerens måned (S3 vs. "torsdagsreglen" i afsnit 12):** S3 er præcis: en måleuge hører til den måned, dens **sidste dag** ligger i. Testen i afsnit 12 implementeres efter S3. Ordet "torsdagsreglen" er ikke defineret andre steder.
- **Fortryd et pas:** R2b siger, at en forælder kan fortryde inden for 7 dage. Kommentaren i `session_log` siger 24 timer. Valg: forælder 7 dage, den der loggede passet (barn/ung) 24 timer. Passet bliver soft-deleted (`deleted_at`), og en lukket uge genberegnes ved næste ugelukning.
- **Fritekst i feedback:** Databasen tillader op til 500 tegn (fejlrapport). Ugespørgsmålet begrænses til 280 i API'et.
- **Ven Rundt-måleuger:** seq 1 = uge 51 (16.-20.12), seq 2 = uge 52, seq 3 = uge 53 + uge 1 (28.12-5.1).
- **Distancer og havne** er pladsholdere i seed, indtil de er målt på søkort (LAES-FOERST).
- **Gamle indstillingsfelter:** `family.reminder_time_*` m.fl. er med fra start, så migreringen efter 23.12 kan undgås (fase 2-reglen).

## ADR-010 – Leverance og ansvar (13.12.2026)
Claude Code committer og pusher til `JesperKrogh/vinterpas`. Jesper står for `feva`, DNS, Caddy, `.env`-hemmeligheder og deploy til test og produktion efter `docs/operations.md`. Pilotomfanget er afsnit 14 som skrevet. Push er med, hvis det er stabilt tirsdag aften. Ellers kører piloten på mandags-e-mail, og push følger senest 21.12.

## ADR-011 – Samme stack som hovedsitet (erstatter ADR-001) (13.12.2026)
**Beslutning:** Jesper har bedt om hovedsitets stack: Flask 3 + gunicorn + psycopg 3 (ren SQL, ingen ORM) i API'et, vanilla TypeScript + Vite som PWA (håndskrevet service worker), nginx til frontend, PostgreSQL 18, pytest + Playwright, de samme designtokens og selvhostede fonte som `kossejlsport` (`DESIGN.md`). Login følger stadig Logbogs cookie-mønster (ADR-002). Migrationer er nummererede SQL-filer i `api/migrations/`.
**Begrundelse:** Én stack at vedligeholde for de frivillige. Samme Docker-images og samme mønstre som hovedsitet.
**Detaljer:** `docs/build-contract.md`.

## ADR-012 – Oversættelser opdelt pr. område (13.12.2026)
**Beslutning:** Teksterne ligger i `locales/da/<område>.json` og `locales/en/<område>.json` i stedet for én `locales/da.json`. API og frontend fletter filerne ved indlæsning. `scripts/check-i18n.mjs` fejler i CI, hvis en nøgle mangler på et af sprogene.
**Begrundelse:** Flere udviklere (og agenter) kan arbejde på hver sin skærm uden konflikter i én stor fil. Spec'ens krav (ingen hardkodede strenge, CI-tjek) er uændret.

## ADR-013 – Fortolkninger i point, joker og mærker (13.12.2026)
Valgt under bygningen af `scoring`. Detaljer og tests er i `docs/scoring.md`.
- **Jokeren** bruges kun, når der er en streak at beskytte (streak mindst 1). Ellers gemmes den til senere.
- **"Måleuger i alt"** tæller kun uger, hvor målet 2/2 er nået. Jokeruger tæller ikke med.
- **Havnemærker** gives til alle familier, der har logget mindst ét sejlerpas i etapen frem til den uge, hvor båden nåede havnen.
- **`stormvejr`** gives i turens genstartsuge (`restart_week_seqs`), så intet ugenummer er hardkodet.
- **`pilot`** gives, når familien har givet feedback af en hvilken som helst slags, også en smiley efter et pas.
- **Ugelukning** kører dagligt kl. 03:00 (`jobs.close_due_weeks`), ikke kun mandag, fordi sammenlagte uger (fx "Uge 53 + 1") slutter på andre dage end søndag.

## ADR-014 – Øvelseskort (PDF) og offline-forhåndscache er ikke klar til pilotstart (13.12.2026)
Spec 4.8 og afsnit 8 nævner PDF-kort og forhåndscache af øvelser. `content/pas.json` har ingen PDF-links endnu, og PDF'erne er ikke leveret. Til piloten vises øvelserne i appen (tekst og video-link, når de findes); servicearbejderen cacher `/api/content` og PDF'er efter første brug. Når PDF'erne er klar, tilføjes `pdf_url` (da/en) i `content/pas.json`, en knap på `/pas/a` og `/pas/b`, og indholdet lægges i precache.

## ADR-015 – Dev-login bag admin-login på testmiljøet (14.12.2026)
**Beslutning:** Testmiljøet kører `AUTH_MODE=cookie` (rigtigt login via `www.test.kossejlsport.dk`) med `DEV_LOGIN_BEHIND_ADMIN=true`. Så findes `/dev/login-as`, men alle `/dev`-routes kræver en session med en frisk `vinterpas:admin`-rolle og svarer ellers `403 admin_required`. `/api/me` viser `env.dev_login` (`open`/`admin`/`off`), så skærmen kan forklare det. Flaget gælder kun `APP_ENV=test`, og produktion nægter at starte med det.
**Begrundelse:** Spec 15: "Dev-login: Ja, bag admin-login". Testerne skal kunne se appen som barn, ung og træner uden rigtige konti, uden at alle på internettet kan.
**Alternativer:** `AUTH_MODE=dev` på test (alle kan blive admin, afvist). Basic auth i Caddy (endnu en hemmelighed at dele, og skjuler ikke `/dev` for indloggede ikke-admins).

## ADR-016 – Sent synkroniserede offline-pas (14.12.2026)
**Beslutning:** Appen sender `logged_on` (appens "i dag", da pas blev gemt) med hvert pas. Serveren måler R1 (højst 7 dage tilbage, ikke i fremtiden, backfill) og T1 (havneophold) fra `logged_on`, hvis den ligger højst 14 dage tilbage og ikke i fremtiden; ellers fra i dag. Ugelukningen genberegner en afsluttet tur i 15 dage (før 8). Backfill-vinduet (`backfill_until`) måles altid fra serverens dag, så `logged_on` kun kan redde ægte offline-pas, ikke åbne for backfill.
**Begrundelse:** En familie, der er offline i juleferien, skal ikke miste pas, de loggede til tiden. 14 dage dækker en ferie uden at åbne for pas logget måneder tilbage.
**Alternativer:** Afvis efter 7 dage (det gamle, mister ægte pas). Stol på klientens tidsstempel uden loft (åbner for vilkårlig tilbagedatering). Vi stoler på klienten i 14 dage, fordi appen kun måler, *om* man trænede, og ingen vinder noget.

## ADR-017 – CI kører kun lokalt (14.12.2026)
**Beslutning:** Ingen GitHub Actions. `make ci` (`scripts/ci.sh`) kører spec 16.3's kontroller og alle tests i Docker på udviklerens maskine og køres før push. GitHub er kun kodelager.
**Begrundelse:** Jesper ønsker det. Alt kører alligevel via Docker og `make`, så lokalt og CI er det samme. Ingen runner-opsætning eller hemmeligheder på GitHub.
**Konsekvens:** `make install-hooks` slår en pre-push-hook til (`.githooks/pre-push`), der kører `make ci`. Den skal slås til i hver klon, og `--no-verify` springer den over. PR-skabelonen beder om, at `make ci` er grøn.


## ADR-018 – Hjem som "I dag", "Træn nu" og træningsdage (14.12.2026)
**Beslutning:** Appen går fra logbog til træningsguide. Hjem viser øverst et "I dag"-kort pr. sejler med dagens forslag (A, hvis A mangler i ugen, ellers B; når ugen er 2/2, eller sejleren har trænet i dag, et roligt mikropas eller hviledag), tidschips (3 / 6 / 10 / 15 min) og knappen **Træn nu**. "Har I trænet? Log det" åbner det gamle Log pas-ark (stadig 2 tryk). Træn nu åbner en guidet skærm (`/traen/:kind`) med opvarmning, stationer 20/20 s med nedtællingsring og "Hvorfor i jollen", udstrækning og til sidst "Hvem var med?" + Gem. Timeren regner på tidsstempler, så den tåler baggrundsfaner og låst skærm. Fanen "Øvelser" hedder nu "Træn". Tiden står samme sted fra: `content/pas.json` (`types.*.minutes`, `time_summary`) og vises overalt som "2 pas om ugen · min 3, normalt 10, max 15 min". Langt pas har 90 s opvarmning og udstrækning, så 3 runder giver 15 min. Ny tæller **Træningsdage** (`active_days_total`: forskellige datoer med mindst ét pas på tværs af ture) og ugens dage som prikker (`days_trained`) i `/api/home`. Som afvigelse fra S5 er "Træningsdage" og "Uger i træk" de synlige tal; måleuger i alt og længste streak står som undertekst. Ekstra pas (3. og flere i ugen) fejres som "Ekstra sejlads!" uden point.
**Begrundelse:** Jesper fandt appen uintuitiv: den sagde aldrig, hvad man skulle gøre i dag, hvor lang tid det tager, eller hvordan man laver træningen. Der skal være en grund til at åbne appen hver dag uden pres. Træningsdage kan kun stige (undtagen ved fortrudt fejlregistrering), så fravær koster intet, og § 13 (ingen daglig streak, ingen nedtællinger) holdes. Point, streak, joker, besætning og søkort (afsnit 6-7) er uændrede; træningsdage er kun visning, og der er ingen migration (datamodel-stop 23.12).
**Alternativer:** Daglig streak (afvist, § 13 og tabsrammet). Kun bedre tekster på den gamle Hjem (løser ikke "hvad skal jeg gøre nu?"). Pointbonus for ekstra pas (afvist, skaber pres og ulighed mellem børn).

## ADR-019 – Træn nu runde 2: 20 s arbejde + 15 s skift, animationer til opvarmning og udstrækning, sprogvalg og A/B-fokus (14.12.2026)
**Beslutning:** Et pas er nu opvarmning (60 s, navngivne trin), 6 stationer × (15 s **skift** + 20 s arbejde) pr. runde og udstrækning (60 s, navngivne trin). Det giver præcis 5½ min (1 runde), 9 min (2 runder), 13½ min for langt pas (3 runder, opvarmning og udstrækning × 1,5 = 90 s) og 3 min for mikropas (3 × (15 s skift + 45 s)). `content/pas.json` har `format.switch_s` (erstatter `rest_s`), `types.*.minutes` og `time_summary` = 3 / 9 / 13½, og `warmup`/`cooldown` er pr. pas `{summary, steps:[{id, name, how, seconds, animation}]}`. `web/src/screens/trainSteps.ts` bygger trinene ud fra samme fil, og en test tjekker, at summen passer til minutterne. Tider med halve minutter vises som "5½" (`web/src/time.ts`). Skiftet er et eget trin (`data-step=switch`): gul skærm med stort "SKIFT", nedtælling, "Næste: …" med øvelsens startbillede og én linje "Sådan gør du", vibration ved start og 3-2-1, hvis telefonen kan. Ringens farve viser fasen: arbejde blå, opvarmning grøn, udstrækning lilla, skift gul. "Runde x af y" og en tynd bar for hele passet (ingen "tid tilbage"). Alle stationsklip er nu 20 s og starter forfra ved hver station (rep-øvelser og opvarmning looper, hvis trinnet er længere end klippet, fx mikropas og langt pas; hold – træstammen, planke, sideplanke – og alle udstrækninger looper aldrig og bliver på sidste billede; skiftet viser arbejdsstillingen `still_s`, ikke startstillingen). Tempoet er rettet pr. øvelse (tabellen står i `design/animationer-kilde/anim.py`), og der er 12 nye klip til opvarmning (A: sprællemand, høje knæ, armcirkler; B: sidegalop, hofterotation, skulderrotation) og udstrækning (A: hoftebøjer og forlår, højre/venstre; B: World's Greatest Stretch, højre/venstre). De renderes med `make animations` i Docker. Sprog: kun et klik på DA|EN markerer sproget som valgt (`vp_locale_chosen`); et implicit sprog (Accept-Language) overskriver aldrig familiens sprog ved login. `vp_locale`-cookien vinder over familiens sprog for alle roller; uden cookie bruges familiens sprog, og cookien sættes ved første `/api/me`. `family.locale` opdateres stadig, når en voksen skifter sprog (bruges til mail og push). Pas A og B har en `focus`-linje, og valget mellem A og B (langt pas, mikropas, Log pas "Bygger på") er to kort med fokus og øvelsernes navne.
**Begrundelse:** Jespers test af ADR-018: opvarmning og udstrækning havde ingen visuel guide, pausen mellem øvelserne var ikke tydelig nok, tempoet i flere animationer passede ikke til øvelsen (holdeøvelser gik ud af stillingen hvert 8. s), sprogvalget sprang tilbage efter login/reload, og ingen kunne se forskel på A og B. 15 s er nok til at skifte station derhjemme, og pas bliver kortere uden at arbejdstiden falder. "Skift" bruges i stedet for "pause", fordi "pause" er knappen, der stopper timeren. Scoring (afsnit 6-7) og datamodel er uændrede.
**Alternativer:** Beholde 20/20 og blot farve pausen (afvist af Jesper; for langt). 10 s skift (for kort til at nå at se næste øvelse og stille sig klar). Rigtige videoer af børn (afvist, § 11 og arbejdsmængde). Gemme sproget kun i profilen (virker ikke før login og blev overskrevet af den anden forælders valg).

## ADR-020 – "Lidt hver dag": valgfri daglig påmindelse (14.12.2026)
**Beslutning:** Ny familieindstilling `family.daily_reminders` (migration 003, fra som standard, kun forælder kan ændre den, kun aktiv når `reminders_enabled`). Når den er til, må forældre og unge 15+ også få en påmindelse på ikke-ankerdage (tekst `push.reminder.parent_daily`, unge beholder ungeteksten), med alle de gamle regler: tidsvindue (2 timer efter familiens tid), stilletimer 20:30-08:00, højst 1 pr. dag, ikke hvis modtageren har trænet i dag, ingen når alle sejlere er på 2/2, og ét signal pr. pas. Derudover: aldrig dagen efter en push (`sent_yesterday`, alle push inkl. genstartsinvitationen, kun for ekstra dage) og et ugeloft på `DAILY_WEEK_CAP = 4` pr. modtager (ankerdage medregnet). "Aldrig to dage i træk" gælder også dagen før en ankerdag, så ankerdage tirsdag og lørdag giver fx tirsdag, torsdag og lørdag. En ekstra dag bruger heller aldrig den plads i ugeloftet, som familiens senere ankerdage i samme uge skal bruge (`reserved_for_anchor`). På en ekstra dag bruges `parent_one_more`, hvis en sejler er på 1/2, ellers `parent_daily`. Uden "Lidt hver dag" er loftet stadig `WEEK_CAP = 2` og alt er uændret (`not_anchor_day`). Børneenheder er uændrede: kun ankerdage og højst 2 pr. uge. Nye begrundelser i `decide()`: `not_two_days_running`, `week_cap`. `load_contexts` henter familier med `daily_reminders` uanset ugedag og læser antal, i dag og i går fra `notification_log` i én forespørgsel (`_counts`). Push-tekster siger nu "3 minutter tæller" (det korteste pas); klik åbner `/` (I dag). Genstartsinvitationen bruger loftet 4 for familier med "Lidt hver dag" og ellers 2.
**Begrundelse:** Jesper vil have mere nudging, nu hvor "I dag" giver en grund til at åbne appen hver dag, men fastholdelse må ikke blive pres. Derfor valgfrit, fra som standard (spec 11.7), med pauser dagen efter og stop ved 2/2. Det er en bevidst afvigelse fra spec 8 ("højst 2 push pr. uge"), som er opdateret med en note.
**Alternativer:** Altid daglig påmindelse (for pågående og i strid med "høj beskyttelse som standard"). Højere loft (5-7; mere støj). Også børneenheder (børn skal ikke nudges oftere uden forælderens valg). Hver anden dag som fast regel i stedet for "ikke dagen efter" (mindre fleksibelt over ankerdage).

## ADR-021 – Prøvepas før den første tur (14.12.2026)
**Beslutning:** Når `tours.mode_for_day` er `before_first_tour`, tager `POST /api/sessions` imod pas uden for en tur (dato højst 7 dage tilbage målt fra referencedagen, ADR-016, ikke i fremtiden). Passet gemmes i `session_log` som normalt (samme offline-kø og idempotens), men uden tilmelding til turen, og svaret har `celebration.practice = true` uden mærker. Fordi datoen ligger uden for alle `tour_week`, tæller scoring, ugelukning, søkort og besætning det ikke; `badges_for_session` returnerer tidligt, når passet ikke ligger i en tur, så heller `first_session`, `egen_kurs` og `julefart` ikke gives; `comeback` ser ikke på pas uden for turer. Det tæller i `active_days_total` (Træningsdage). `/api/home` får `practice: {first_day, last_day}` (nuværende mandag-søndag) til dagsprikkerne, og `GET /api/sessions` uden `week_seq` giver ugens prøvepas, så "I dag" kan foreslå A/B og fortryd virker. Web: Træn nu, Log pas og Hjem er åbne før første tur, Hjem viser kortet "Prøveperiode" (ingen nedtælling), I dag-kortet, ugens dage og Træningsdage (ingen bøjer, streak, joker, søkort eller besætning), og fejringen siger "Godt gået – prøvepas gemt". I tur-uge 1 viser Hjem "Ven Rundt er startet – nu tæller det!", hvis sejleren har prøvepas (vises hele uge 1, ikke kun første gang). Havneophold mellem ture og tiden efter sidste tur er uændret lukket (T1). Påmindelser sendes stadig kun inden for en tur (`reminders._current_week`). Pilotstatus' aktivering ("konto → første pas") tæller bevidst også prøvepas. Ingen migration. Der er ikke en nedre dato ud over de 7 dage (fx familiens oprettelsesdato).
**Begrundelse:** Jesper vil have, at familierne kan øve og komme i gang 14.-15.12 uden at passene giver point, før turen er startet. Det giver en grund til at åbne appen, uden at nogen får et forspring på søkort eller besætning.
**Alternativer:** Lade pas tælle i uge 1 (urimelig fordel og i strid med T1). Et særligt `practice`-felt på `session_log` (migration efter datamodel-stop, og unødvendigt, fordi datoen alene afgør det).

## ADR-022 – Responsivt layout: telefon, tablet og computer (14.12.2026)
**Beslutning:** Appen tilpasser sig tre bredder (brudpunkter står i `web/src/style/tokens.css`): **telefon** < 600 px er uændret (én kolonne, topbar, fanebar i bunden, bundark). **Tablet** 600-1023 px: fanebaren erstattes af en navigationsskinne til venstre (`web/src/ui/sidenav.ts`, ikon + tekst, samme fire destinationer og "Mere", som åbner menuen). **Computer** ≥ 1024 px (også tablet på langs, 1180 px): en sidebjælke med logo, de fire destinationer og alle menupunkter (Familie, Indstillinger, Hjælp, Feedback, Admin …) samt "Logget ind som" og Log ud, så menuen aldrig skal åbnes. Begge navigationer ligger i DOM'en, og CSS viser den, der passer (ingen resize-JavaScript); den skjulte er `display: none` og dermed ude af tilgængelighedstræet. Topbaren mister logo og menuknap ved siden af navigationen, og titlen flugter med indholdet. Indholdet centreres i en læsebredde (`--w-read` 720 px, formularer og tekst) eller en bred bredde (`--w-wide` 1200 px) for ruter med `width: 'wide'` i `router.ts` (Hjem, Søkort, Træn, Øvelser, Mærker, Familie, admin tur/pilot, UI-katalog). Skærmene bruger flere kolonner, hvor det hjælper: Hjem (I dag + ugens dage til venstre, bøjer, tal, ugens pas og søkort til højre), Søkort (kort til venstre, sticky; tal og havne til højre), Træn (A og B side om side, hurtige valg tre på række), pas A/B (stationer | opvarmning og udstrækning), en øvelse (animation | tekst), Familie og admin tur (`.split`), Mærker (flere pr. række). Grupperne ligger i samme rækkefølge i DOM'en som på telefonen, så skærmlæsere og telefonvisningen er uændrede. Træn nu-timeren viser animation og ring side om side på liggende tablet og computer (`min-aspect-ratio: 1/1`), og den gule SKIFT-skærm fylder hele bredden. Bundark (`ui/sheet.ts`, fx Log pas og menuen) bliver centrerede dialoger fra 600 px uden greb og swipe; stop-panelet i Træn nu og toasts følger med (toasts centreres over indholdet, ikke over navigationen). Landing, onboarding, invitation og barnets parring (fuld bredde, `chrome: 'bare'`) får en bredere, centreret opsætning. `web/e2e/responsive.spec.ts` (`RESPONSIVE=1`) tager skærmbilleder i 390×844, 820×1180, 1180×820 og 1440×900 til at se på, og `web/e2e/layout.spec.ts` tjekker altid, at sidebjælken vises og fanebaren er skjult ved 1440 px, og at ingen nøgleside kan scrolles vandret ved 390 og 1440 px.
**Begrundelse:** Jesper: "web-versionen er ikke speciel web-agtig – den er mobil-agtig". Før var hele appen en telefonkolonne midt på skærmen. Admins og forældre bruger også computer og iPad, og træningsskærmen skal kunne ses på afstand. Telefonen er stadig den primære enhed og må ikke ændre sig.
**Alternativer:** Fanebaren i bunden også på computer (føles som en mobilapp). En topmenu på computer (plads til få punkter, og menuen ville stadig skulle åbnes). JavaScript, der skifter layout ved resize (mere kode, flimmer). Et CSS-framework (ny infrastruktur, CDN-forbud).
