# KØS Vinterpas

Vinterpas er KØS Sejlsports familieapp til vintertræning: sejlere (børn og unge) logger korte hjemmepas, to pas om ugen er målet,
og klubbens samlede indsats sejler en båd rundt på et søkort. Piloten "Ven Rundt" kører 16.12.2026-05.01.2027, derefter "Sjælland Rundt".
Alle tal, aldersmodel og privatliv er beskrevet i specifikationen `CLAUDE.md` (v9); appen er en PWA med Flask-API, PostgreSQL og en Mailpit-postkasse lokalt.

```bash
git clone <repo> && cd vinterpas
cp .env.example .env          # works unchanged locally; no secrets needed
docker compose up -d          # app + postgres + mailpit
make migrate seed             # database and test data
open http://localhost:8080    # → start page with "Dev-login" (parent, child, admin …)
```

Kun Docker og `make` er nødvendige. Første opstart henter images og kører `npm install` i web-containeren, så vent til `docker compose ps`
viser `healthy` på alle services (typisk 1-2 minutter). Mail går til Mailpit på http://localhost:8025. På Linux uden `open`: brug `xdg-open`.

## Services lokalt

| Service | Hvad | Port (vært) |
|---|---|---|
| `web` | Vite dev-server (hot reload), proxyer `/api`, `/auth` og `/dev/login-as` til API'et | `WEB_PORT`, standard 8080 |
| `api` | Flask med reload, intern port 5001 | ingen (kun internt netværk) |
| `worker` | Baggrundsjobs (ugelukning, påmindelser, mandagsmail, oprydning) | ingen |
| `db` | PostgreSQL 18 (data i volumen `pgdata`) | ingen; brug `make psql` |
| `mailpit` | Fanger al udgående mail | `MAILPIT_PORT`, standard 8025 |

## Kommandoer (`make help` viser dem alle)

| Kommando | Hvad den gør |
|---|---|
| `make up` | `docker compose up -d --build` |
| `make down` | Stopper stakken (data bevares) |
| `make ps` | Containere og deres helbred |
| `make migrate` | Kører nye migrationer fra `api/migrations/` |
| `make seed` | **Erstatter alle data** med seed (2 ture, 6 familier, personaer). Nægter at køre med `APP_ENV=prod` |
| `make reset` | **Tømmer databasen**, migrerer og seeder igen |
| `make logs` | Følg loggen for alle services |
| `make shell` / `make psql` | Shell i api-containeren / psql i databasen |
| `make ci` | Hele CI'en lokalt (der er ingen GitHub Actions): docs-check, check, test-unit og test-e2e. Nulstiller den lokale database til seed |
| `make install-hooks` | Slår pre-push-hooken til: `make ci` kører før hvert push (spring over med `git push --no-verify`) |
| `make check` | `ruff`, TypeScript-typecheck (app + service worker), i18n-nøgletjek, `openapi-check` og `rule-ids` |
| `make openapi-check` | `openapi.yaml` indeholder præcis de ruter, Flask-appen registrerer |
| `make rule-ids` | Hvert regel-id i `docs/scoring.md` nævnes i mindst én test |
| `make docs-check` | markdownlint og tjek af døde (lokale) links i `*.md` og `docs/` |
| `make test-unit` | pytest (enhed + integration) mod en frisk `vinterpas_test`-database |
| `make test-e2e` | Playwright mod den kørende stak. Kræver `make migrate seed`. **Sætter og rydder appens ur** |
| `make test` | begge ovenstående |
| `make docs-screenshots` | Skærmbilleder til guiderne (`docs/img/`) fra seed-data med Playwright. **Seeder databasen før og efter** |
| `make fmt` | `ruff format` |
| `make animations` | Genskaber øvelsesanimationerne (`assets/animations/*.mp4`) fra `design/animationer-kilde/` i Docker. Kun nogle: `make animations KEYS="planke bro"` |

Alle `make`-mål kører i Docker; der skal ikke installeres Python eller Node på maskinen. Mere om tests: [docs/testing.md](docs/testing.md).

## Falsk tid (`FAKE_NOW`)

Al "nu"-logik går gennem `api/vinterpas/clock.py`. To måder at flytte uret på (kun `APP_ENV=local` eller `test`):

```bash
# 1) I .env, og genstart api og worker:
#    FAKE_NOW=2026-12-18T17:00:00+01:00
docker compose up -d api worker

# 2) Uden genstart: log ind som "admin-alice", vælg Mere > Skift til admin > Tid og jobs
#    ("Sæt tid", "Kør ugelukning nu", "Send påmindelser nu").
```

Tid og jobs (adminvisning) gemmer en tilsidesættelse i databasen (`app_setting`), som vinder over `FAKE_NOW`. Tom `FAKE_NOW` + "Brug rigtig tid" = rigtig tid.
`APP_ENV=prod` nægter at starte, hvis `FAKE_NOW` er sat. Sikkerhedsvinduer (login, parringskoder) bruger altid rigtig tid.

## Fejlfinding

| Problem | Løsning |
|---|---|
| **Port 8080 er optaget** (eller 8025) | Sæt `WEB_PORT=8180` (og evt. `MAILPIT_PORT`) i `.env` **og** `PUBLIC_BASE_URL=http://localhost:8180`. API'et sammenligner `Origin` med `PUBLIC_BASE_URL`; passer de ikke, svarer alle POST/PATCH/DELETE `403 csrf`. Derefter `docker compose up -d`. Åbn den nye adresse. |
| Forsiden viser ikke Dev-login | `AUTH_MODE=dev` og `APP_ENV=local` i `.env`; `docker compose up -d api web` |
| Dev-login siger at testdata mangler | `make migrate seed` |
| Mærkelige data | `make reset` |
| En service er `unhealthy` / starter ikke | `docker compose ps`, derefter `docker compose logs api` (eller `web`, `db`). Typisk: forkert `.env` (`ConfigError` står i api-loggen) |
| Nyt sprogfil/ny nøgle vises ikke | `docker compose restart web`; kør `make i18n` for at se hvilken nøgle der mangler på da/en |
| Filer ejes af root | Sæt `HOST_UID`/`HOST_GID` i `.env` til `id -u` / `id -g` |
| `make test-e2e` fejler straks | Stakken skal køre og være seedet. Testene sætter uret til 2026-12-16..20 og rydder det bagefter |
| Ingen push lokalt | `PUSH_ENABLED=true` i `.env` (nøgler genereres ved første start), `docker compose up -d api worker`. Push kræver HTTPS eller `localhost` og en service worker (dev-serveren har ingen; brug `make preview` eller testmiljøet) |
| Mails kommer ikke | Åbn http://localhost:8025. Lokalt bruges ingen rigtig SMTP |

### Telefon mod din lokale app (HTTPS-tunnel)

Kamera (QR), service worker og push kræver HTTPS. Brug en tunnel og peg `PUBLIC_BASE_URL` på tunnelens adresse
(ellers afviser CSRF-tjekket alle skrivninger):

```bash
# Tailscale:       tailscale funnel 8080
# Cloudflare:      cloudflared tunnel --url http://localhost:8080 --http-host-header localhost:8080
# .env:            PUBLIC_BASE_URL=https://<tunnelens-navn>
docker compose up -d api web
```

Vites dev-server afviser ukendte værtsnavne. Host i `PUBLIC_BASE_URL` (og evt. flere, kommasepareret, i `VITE_ALLOWED_HOSTS`) lukkes
ind via `server.allowedHosts`, så `--http-host-header` ikke er nødvendigt; `docker compose up -d web` efter ændring af `.env`.
Selve tunnelkommandoerne er ikke afprøvet i repoet (kræver konto hos udbyderen); værtsnavnsafvisningen er afprøvet med et
`Host`-header mod dev-serveren.

**Service worker, offline og push lokalt:** dev-serveren registrerer ingen service worker. `make preview` bygger produktionsbilledet
(Vite + nginx, som i drift) og serverer det på http://localhost:8090 (`PREVIEW_PORT`). Tilføj `EXTRA_ORIGINS=http://localhost:8090`
i `.env` og kør `docker compose up -d api`, ellers afviser CSRF-tjekket skrivninger. På telefonen: peg tunnelen på port 8090 og sæt
`PUBLIC_BASE_URL` til tunnelens adresse. Stop igen med `docker compose --profile preview stop preview`.
iOS-push testes kun på testmiljøet med appen lagt på hjemmeskærmen (spec afsnit 15).

## Dokumentation

| Dokument | Indhold |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Specifikationen (v9). Reglerne i afsnit 6-7 er kun uddybet i `docs/scoring.md` |
| [DECISIONS.md](DECISIONS.md) | Arkitekturbeslutninger (ADR), aldrig slettet |
| [docs/overblik.md](docs/overblik.md) | Kort overblik til bestyrelse, trænere og nye frivillige: formål, brugere, træningen, en typisk uge, privatliv, status |
| [docs/architecture.md](docs/architecture.md) | Overblik, login, hvor data ligger, mappestruktur |
| [docs/domain.md](docs/domain.md) | Ordbog: tur, måleuge, sejler, fællespas, joker ... |
| [docs/scoring.md](docs/scoring.md) | Regler T1-T4, R1-R6, S0-S7 med regnede eksempler |
| [docs/data-model.md](docs/data-model.md) | ER-diagram, formål og opbevaring pr. tabel |
| [docs/api.md](docs/api.md) | Alle endpoints og roller (engelsk) |
| [docs/operations.md](docs/operations.md) | Deploy, rollback, miljøvariabler, jobs, backup/gendannelse, VAPID |
| [docs/runbook-incidents.md](docs/runbook-incidents.md) | Appen er nede, udelåst forælder, mistet enhed, databrud |
| [docs/testing.md](docs/testing.md) | Teststrategi, seed-familier, manuel tjekliste |
| [PRIVACY.md](PRIVACY.md) | DPIA, fortegnelse, opbevaringstider, aldersmodel |
| [docs/build-contract.md](docs/build-contract.md) | Intern kontrakt for bygningen (formater, lag) |
| [deploy/README.md](deploy/README.md) | Kort om feva-opsætningen (Caddy, `deploy/.env`) |
| [CHANGELOG.md](CHANGELOG.md) | Brugervendte ændringer |
| [docs/admin-guide.md](docs/admin-guide.md), [trainer-guide.md](docs/trainer-guide.md), [parent-guide.md](docs/parent-guide.md) ([en](docs/parent-guide.en.md)), [kids-guide.md](docs/kids-guide.md) | Guider til bestyrelse, trænere, forældre og børn |

CI kører lokalt med `make ci` (ADR-017). `make install-hooks` kører den automatisk før hvert push. `openapi.yaml` kontrolleres mod de faktiske routes af `make openapi-check`.
