# Drift

> Version 1 · 13.12.2026 · Målgruppe: driftsansvarlig (Jesper). Alle kommandoer er til `feva` og kan kopieres.
> Det, der er afprøvet i dette repo (lokal stak), er markeret **afprøvet**. Resten følger `deploy/compose.prod.yml` og er endnu ikke kørt på feva.

## Miljøer

| | Test | Produktion |
|---|---|---|
| URL | https://vinterpas.test.kossejlsport.dk | https://vinterpas.kossejlsport.dk |
| Mappe på feva | `/srv/vinterpas/test` | `/srv/vinterpas/prod` |
| Compose-projekt | `vinterpas-test` | `vinterpas-prod` |
| Web-container (Caddy proxyer hertil) | `vinterpas-test-web` | `vinterpas-prod-web` |
| `APP_ENV` / `DEPLOY_ENV` | `test` | `prod` |
| Login | `www.test.kossejlsport.dk`, cookie `kos_auth_test` | `www.kossejlsport.dk`, cookie `kos_auth` |
| Falsk tid, Tid og jobs i adminvisning | Ja | **Nej** (appen nægter at starte med `FAKE_NOW`) |
| Mail | Kun til `MAIL_ALLOW`; resten droppes og logges | Til alle |
| Dev-login | Bag admin-login: `AUTH_MODE=cookie` + `DEV_LOGIN_BEHIND_ADMIN=true` (se nedenfor) | Findes ikke; nægtes ved opstart |

Services pr. projekt: `db` (PostgreSQL 18), `migrate` (engangs), `api` (gunicorn, 2 workers × 8 tråde), `worker`, `web` (nginx). Kun `web` er på Caddys netværk; intet udgives på værtens porte.

**Dev-login på test (ADR-015).** Brug `AUTH_MODE=cookie` og `DEV_LOGIN_BEHIND_ADMIN=true` på `vinterpas.test`. Så logger man ind som normalt via `www.test.kossejlsport.dk`, og en bruger med rollen `vinterpas:admin` kan bagefter åbne **Mere → Dev-login** og skifte til en seed-person. Alle `/dev`-routes svarer `403` til alle andre. Efter skiftet er man seed-personen; tilbage til admin: log ud og log ind igen.
Sæt **aldrig** `AUTH_MODE=dev` på en offentlig adresse: så kan hvem som helst logge ind som admin. `DEV_LOGIN_BEHIND_ADMIN` virker kun med `APP_ENV=test`, og `APP_ENV=prod` nægter at starte med den.
Seed-personerne har opdigtede bruger-id'er, som ikke findes på hovedsitet, så de kan kun bruges via dev-login.

## Forudsætninger i hovedsitet (ADR-003, gøres af Jesper, ingen kodeændring)

I **både** `/srv/kos/prod/.env` og `/srv/kos/test/.env` på hovedsitet:

1. Tilføj `vinterpas` til `AUTH_AUDIENCE` (fx `www,logbog,vinterpas`) og genstart hovedsitets api. Uden dette afviser Vinterpas alle JWT'er (`aud`).
2. Opret et service-token for app `vinterpas` under `/admin/brugere` i hvert miljø. Det er `USERS_API_TOKEN` (bruges til at slå e-mail op ved afsendelse af mails).
3. Giv rollerne `vinterpas:admin` og `vinterpas:traener` til de rigtige brugere (`admin` virker også som Vinterpas-admin).
4. Tjek, at Caddy på `vinterpas.test.kossejlsport.dk` fjerner `kos_auth` og `kos_refresh` (se Caddy-blokken i `deploy/README.md`), så testappen aldrig får produktionens cookies.
5. Pilotforældrene skal have en konto på hovedsitet. Ukendte e-mails kan ikke logge ind (ADR-005).

Serveren skal kunne nå ud til: hovedsitets JWKS og bruger-API (HTTPS), klubbens SMTP, og push-tjenesterne `*.push.apple.com`, `fcm.googleapis.com` og `updates.push.services.mozilla.com`.

## Første opsætning af et miljø

```bash
sudo mkdir -p /srv/vinterpas/prod/data/postgres && cd /srv/vinterpas/prod
git clone <repo> .                                   # eller git pull ved opdatering
docker network ls | grep caddy                       # det eksterne netværk "caddy" skal findes (Logbog bruger det)

# Hemmeligheder
openssl rand -hex 24                                 # POSTGRES_PASSWORD
# VAPID-par til miljøet, udskrevet som (public, private). Kør på din egen maskine i den lokale stak (afprøvet):
docker compose exec -T api python -c "from vinterpas import push; print(push.generate_keys())"
```

Opret `deploy/.env` (kun root, aldrig i git; skabelon i [deploy/README.md](../deploy/README.md)), og læg Caddy-blokkene ind (samme fil). Så:

```bash
cd /srv/vinterpas/prod
export APP_VERSION=$(git rev-parse --short HEAD)
docker compose -f deploy/compose.prod.yml --env-file deploy/.env up -d --build
docker compose -f deploy/compose.prod.yml --env-file deploy/.env ps
docker exec caddy caddy reload --config /etc/caddy/Caddyfile
curl -s https://vinterpas.kossejlsport.dk/api/health      # {"ok":true,"db":"ok","version":"<APP_VERSION>"}
```

`migrate` kører først og er idempotent (advisory lock); `api` og `worker` starter først, når den er færdig. Mangler `POSTGRES_PASSWORD` eller `DEPLOY_ENV`,
nægter compose at starte. Er `APP_ENV=prod` sat sammen med `FAKE_NOW`, `AUTH_MODE=dev` eller en `PUBLIC_BASE_URL` uden `https://`, dør `api` og `worker` med `ConfigError` (se `docker compose logs api`).

Genvej, så kommandoerne bliver kortere: `alias vp='docker compose -f /srv/vinterpas/prod/deploy/compose.prod.yml --env-file /srv/vinterpas/prod/deploy/.env'`
(resten af dokumentet skriver `vp` i stedet for hele kommandoen).

Oprettelse af første tur: log ind som admin, åbn `/admin/tur` (ture, måleuger, ruter, besætninger) og `/admin/invitationer` (import af e-mails fra CSV). Seed bruges ikke i produktion (`seed` afviser `APP_ENV=prod`).

## Deploy med `deploy/deploy.sh` (afprøvet på test 14.12.2026)

Som Logbog: images bygges på din egen maskine og sendes til feva med `docker save | docker load`, fordi feva har 1 CPU og ca. 2 GB RAM uden swap. Kræver en ren arbejdskopi og ssh-aliasset `feva` med sudo uden adgangskode.

```bash
deploy/deploy.sh test        # bygger, sender, tager backup, starter, røgtest på /api/health
ssh feva 'sudo bash /srv/vinterpas/test/remote.sh test status'   # eller: logs api | seed
```

- Første deploy på test opretter `/srv/vinterpas/test/deploy/.env` med nye hemmeligheder og kører seed. Produktion kræver, at `deploy/.env` findes i forvejen.
- Før hver senere deploy tages et `pg_dump` i `/srv/vinterpas/<env>/backups/` (de 5 nyeste gemmes, kun root kan læse dem).
- Containerne har hukommelsesgrænser (`mem_limit` i `deploy/compose.prod.yml`), så de ikke kan presse hovedsitet og Logbog ud.
- Mail på test går gennem hovedsitets relay på dets eget netværk: `MAIL_NETWORK=kos-test-mail-clients`, `SMTP_HOST=kos-test-mail`, `SMTP_PORT=587`, afsender `vinterpas@test.kossejlsport.dk`, kun til `MAIL_ALLOW` (`*@krogh.cc`). `remote.sh` tilføjer `deploy/compose.mail.yml`, når `MAIL_NETWORK` er sat. Brug aldrig hovedsitets standardnetværk (`kos-test_default`): der støder navnene `db` og `api` sammen.
- Caddy-blokken for test ligger i `/srv/caddy/Caddyfile` (backup `Caddyfile.bak-20261214-vinterpas-test`).

## Opdatering (deploy), manuelt

```bash
cd /srv/vinterpas/prod
vp exec -T db pg_dump -U vinterpas -d vinterpas -Fc > /srv/vinterpas/backup/pre-$(date +%F-%H%M).dump   # altid først (se Backup)
git fetch && git log --oneline HEAD..origin/main                  # hvad kommer der?
git pull --ff-only
export APP_VERSION=$(git rev-parse --short HEAD)
vp up -d --build
vp ps && curl -s https://vinterpas.kossejlsport.dk/api/health
vp logs --since 5m api worker | tail -50
```

Brugere med en åben PWA får den nye version ved næste åbning: service workeren cacher efter et hash af filnavnene og sletter den gamle cache ved aktivering; `sw.js` og manifestet caches aldrig af nginx.

## Rollback

Koden kan rulles tilbage; databasen kun fremad (migrationer har ingen "down").

1. **Ingen ny migration i den slettede version** (tjek `ls api/migrations` mellem de to commits):
   ```bash
   cd /srv/vinterpas/prod
   git checkout <forrige-commit>          # eller: git revert <commit> og pull
   export APP_VERSION=$(git rev-parse --short HEAD)
   vp up -d --build
   curl -s https://vinterpas.kossejlsport.dk/api/health
   ```
2. **Den nye version kørte en migration**: kør ikke den gamle kode mod det nye skema uden at have læst migrationen. Enten er den bagudkompatibel (additive kolonner, så gå frem som i 1), eller gendan dumpet fra før deploy (afsnittet "Gendannelse"). Data, der er skrevet siden dumpet, går tabt. Skriv hændelsen ned.
3. Efter rollback: `git checkout main` igen, når fejlen er rettet, så næste `git pull --ff-only` virker.

## Miljøvariabler

Alle læses ét sted, `api/vinterpas/config.py`; intet andet modul læser `os.environ`. I drift ligger de i `deploy/.env` (læses af compose og sendes til `api`, `migrate` og `worker`).
Hemmeligheder (markeret **H**) kender kun driftsansvarlig. Resten må bestyrelsen kende.

| Variabel | Standard | Test / prod | Betydning |
|---|---|---|---|
| `DEPLOY_ENV` | (krævet) | `test` / `prod` | Navngiver compose-projekt, image og web-container. Kun compose |
| `APP_ENV` | `local` | `test` / `prod` | `prod` nægter `FAKE_NOW`, `AUTH_MODE=dev` og ikke-HTTPS `PUBLIC_BASE_URL`. `local` og `test` tillader falsk tid |
| `AUTH_MODE` | `dev` | `cookie` | `cookie` = hovedsitets JWT; `dev` = dev-login. Cookie kræver `AUTH_ISSUER`, `AUTH_JWKS_URL`, `AUTH_LOGIN_URL` |
| `FAKE_NOW` | tom | test: tom eller dato; prod: **skal være tom** | Falsk domænetid (ISO 8601) |
| `PUBLIC_BASE_URL` | `http://localhost:8080` | `https://vinterpas[.test].kossejlsport.dk` | Bruges til CSRF-origin, links i mails, `Secure`-cookies |
| `EXTRA_ORIGINS` | tom | ikke brugt | Ekstra CSRF-origins; ignoreres i prod |
| `PROXY_HOPS` | `1` (compose prod: `2`) | `2` | Antal proxyer (Caddy + nginx), der sætter `X-Forwarded-For`; styrer klient-IP til rate limits |
| `APP_VERSION` | `dev` | git-hash | Bygges ind i image; vises i `/api/health` og `/api/me` |
| `POSTGRES_DB` / `POSTGRES_USER` | `vinterpas` | samme | Database og bruger |
| `POSTGRES_PASSWORD` | – | **H** | Krævet i prod. Sættes kun ved første opstart af en tom database |
| `DATABASE_URL` | afledt af `PG*` | ikke brugt | Alternativ til `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` (compose sætter dem) |
| `DB_POOL_MAX` | `10` | | Max forbindelser pr. proces |
| `DATA_DIR` | `./data` | `/srv/vinterpas/<env>/data` | Hvor databasen ligger på værten (`<DATA_DIR>/postgres`). Kun compose |
| `AUTH_ISSUER` | – | `https://www.kossejlsport.dk` (test: `https://www.test.kossejlsport.dk`) | Forventet `iss` |
| `AUTH_JWKS_URL` | – | `<hovedsite>/.well-known/jwks.json` | Nøgler til at verificere JWT |
| `AUTH_AUDIENCE` | `vinterpas` | `vinterpas` | Skal stå i hovedsitets `AUTH_AUDIENCE` (ADR-003) |
| `AUTH_COOKIE_NAME` | `kos_auth` | prod `kos_auth`, test `kos_auth_test` | Hovedsitets access-cookie |
| `AUTH_LOGIN_URL` | – | `<hovedsite>/auth/refresh` | Hvor ikke-loggede sendes hen (`return_to` og `prefer=code` tilføjes) |
| `AUTH_LOGOUT_URL` | tom | `<hovedsite>/auth/logout` | Hvor "log ud" ender |
| `AUTH_LEEWAY_S` | `60` | | Tolerance på `exp` |
| `USERS_API_URL` | tom | `<hovedsite>/api/v1` | Bruges til at slå e-mail op ved mailafsendelse. Uden den sendes ingen påmindelsesmail |
| `USERS_API_TOKEN` | tom | **H** | Servicetoken fra `/admin/brugere` |
| `SMTP_HOST` / `SMTP_PORT` | `mailpit` / `1025` | klubbens SMTP / 587 | |
| `SMTP_SECURITY` | tom | `starttls` (eller `ssl`) | |
| `SMTP_USER` / `SMTP_PASSWORD` | tom | **H** (password) | |
| `MAIL_FROM` | `KØS Vinterpas <vinterpas@kossejlsport.dk>` | | Afsender |
| `MAIL_REPLY_TO` | tom | | Valgfri |
| `MAIL_ALLOW` | tom | test: fx `admin@kossejlsport.dk,*@example.com` | **Kun `APP_ENV=test`:** tom liste = ingen mails sendes. Ignoreres ellers |
| `PUSH_ENABLED` | `false` | `true` | Slår web push til |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | tom | **H** (private), separate nøgler pr. miljø | I prod uden nøgler slås push fra og fejlen logges. Lokalt genereres de og gemmes i databasen |
| `VAPID_SUBJECT` | `mailto:vinterpas@kossejlsport.dk` | | Kontakt til push-tjenesterne |
| `WORKER_INTERVAL_S` | `60` | | Hvor ofte workeren vågner |
| `LOCALES_DIR`, `CONTENT_DIR`, `MIGRATIONS_DIR` | sat i image | | Sti til tekster, øvelser, migrationer |
| `ENV_FILE`, `CADDY_NETWORK` | `.env`, `caddy` | | Kun compose |
| `HOST_UID`, `HOST_GID`, `WEB_PORT`, `MAILPIT_PORT`, `WEB_POLLING` | | kun lokalt | Se README |

## Jobs (worker)

`worker` er en simpel løkke (`python -m vinterpas.worker`): hvert `WORKER_INTERVAL_S` (60 s) kører den det, der er forfaldent, efter **domæneuret** (Europe/Copenhagen).
Hvert dagligt job markeres atomisk i `app_setting` (`worker:last:<job>`) før det kører, så genstart eller to workers aldrig kører det to gange samme dag.
Fejler et job, slettes markøren, og det prøves igen efter 10 minutter. Et forsinket job indhenter ved næste tick (mandagsmailen dog kun til kl. 18:00).

| Job | Hvornår | Hvad |
|---|---|---|
| `update_chart` | dagligt 00:15, kun kørende pilot-tur | Flytter klubbåden og giver havnemærker |
| `close_week` (`jobs.close_due_weeks`) | dagligt 03:00 | Lukker den seneste afsluttede måleuge for kørende og lige afsluttede ture (op til 8 dage efter turens slutning): `sailor_week`, `family_week`, `crew_week`, `club_progress`, mærker. Idempotent. Dagligt, ikke kun mandag, fordi sammenlagte uger slutter på andre dage |
| `cleanup` (`jobs.run_cleanup`) | dagligt 04:00 | Opbevaring: feedback efter `delete_after`, invitationer 30 dage efter brug/udløb, `notification_log` efter 6 mdr., familier uden aktivitet i 12 mdr. (hård sletning), udløbne sessioner, koder og login-forsøg |
| `monday_email` | mandag 07:00-18:00 | Statusmail til familier uden push og med mailen slået til. Højst én pr. modtager pr. dag |
| `reminders` | hvert tick | Push-påmindelser (loft, tidsvinduer) og genstartsinvitationen (R6). En try-lock forhindrer dobbelt afsendelse. Ankerdage: højst 2 pr. uge. Med "Lidt hver dag" (`family.daily_reminders`, ADR-020) også andre dage for forældre og unge 15+: højst 4 pr. uge, aldrig to dage i træk, stop ved 2/2. Børneenheder er uændrede. Forklaring af en udeblevet push: `decide()` giver en begrundelse (fx `not_two_days_running`, `week_cap`) |

Reglerne bag: [scoring.md](scoring.md) (afsnit "Job og hvornår de kører").

**Se status:**

```bash
vp ps worker                                   # kører den?
vp logs --since 24h worker | grep -E "job |reminders|started"
vp exec -T db psql -U vinterpas -d vinterpas -c "SELECT key, value->>'day' AS day FROM app_setting WHERE key LIKE 'worker:last:%' ORDER BY key"
```

**Kør et job om** (idempotente; vælg det, der passer). **Afprøvet** mod en testdatabase lokalt (`-e PGDATABASE=vinterpas_test`); i drift udelades `-e`:

```bash
# Luk ugerne nu (som 03:00-jobbet)
vp exec -T api python -c "
from vinterpas import db, jobs, clock
from vinterpas.config import Settings
s=Settings.from_env(); db.init(s.database_url,max_size=2); clock.configure(s)
with db.conn() as c: print(jobs.close_due_weeks(c, clock.today()))"

# Oprydning nu
#   ... samme, men:  print(jobs.run_cleanup(c, clock.today()))
# Flyt båden nu (kræver tur-id):  jobs.update_chart(c, '<tour-id>', clock.today())

# Få workeren til selv at køre et dagligt job igen: slet markøren (job = close_week, cleanup, update_chart, monday_email)
vp exec -T db psql -U vinterpas -d vinterpas -c "DELETE FROM app_setting WHERE key = 'worker:last:close_week'"
```

Admin-endpoints til de samme jobs findes (`/api/admin/jobs/close-week`, `send-reminders`, `update-chart`), men knapperne ("Kør ugelukning nu" osv.) sidder kun i tidsbjælken, som kun vises i `local` og `test`.

## Backup

Backup er **ikke automatiseret i repoet**. Opsæt den på feva som et cron-job under root. Krav (spec 11.10): krypteret, højst 30 dages opbevaring.

```bash
#!/bin/sh
# Kræver age (apt install age). /usr/local/bin/vinterpas-backup  (chmod 700) – kør dagligt fra root's crontab: 15 2 * * * /usr/local/bin/vinterpas-backup prod
set -eu
ENV="$1"; DIR=/srv/vinterpas/backup/$ENV; mkdir -p "$DIR"
cd /srv/vinterpas/$ENV
docker compose -f deploy/compose.prod.yml --env-file deploy/.env exec -T db \
  pg_dump -U vinterpas -d vinterpas -Fc \
  | age -r "$(cat /root/vinterpas-backup.pub)" > "$DIR/vinterpas-$(date +%F).dump.age"
find "$DIR" -name '*.dump.age' -mtime +30 -delete
```

- Privat nøgle til `age` ligger **ikke** på feva (i klubbens kodeboks/password manager). Uden den kan en backup ikke læses.
- Kopier gerne dumpet væk fra feva (fx `rsync` til anden maskine) med samme 30-dages grænse.
- Før hver deploy: tag et ekstra dump (se "Opdatering").
- `app_setting` er med i dumpet (VAPID-nøgler lokalt, signeringsnøgle til afmeldingslink, jobmarkører).

## Gendannelse (afprøvet)

**Afprøvet 13.12.2026 lokalt** (samme `pg_dump`/`pg_restore`, samme Postgres 18-image): dump af `vinterpas` → ny database `restore_check` → `pg_restore` → samme antal familier, pas og migrationer som originalen → `restore_check` droppet. Gentag testen hver måned, og efter hver ændring af backup-opsætningen:

```bash
# Prøvegendannelse (rører ikke den kørende database)
vp exec -T db pg_dump -U vinterpas -d vinterpas -Fc > /tmp/t.dump
vp exec -T db psql -U vinterpas -d postgres -c 'CREATE DATABASE restore_check'
vp exec -T db pg_restore -U vinterpas -d restore_check --no-owner < /tmp/t.dump
for d in vinterpas restore_check; do
  vp exec -T db psql -U vinterpas -d $d -tAc "select (select count(*) from family), (select count(*) from session_log), (select count(*) from schema_migrations)"
done                                           # de to linjer skal være ens
vp exec -T db psql -U vinterpas -d postgres -c 'DROP DATABASE restore_check'; rm /tmp/t.dump
# Fra krypteret backup: age -d -i <privat-nøgle> vinterpas-ÅÅÅÅ-MM-DD.dump.age > /tmp/t.dump
```

**Rigtig gendannelse** (efter datatab eller mislykket migration). Følg i rækkefølge; hold appen nede, mens databasen skiftes:

```bash
vp stop web api worker
vp exec -T db psql -U vinterpas -d postgres -c "DROP DATABASE vinterpas WITH (FORCE)" -c "CREATE DATABASE vinterpas"
age -d -i /sti/til/privat-nøgle vinterpas-ÅÅÅÅ-MM-DD.dump.age | vp exec -T db pg_restore -U vinterpas -d vinterpas --no-owner
vp start api worker web
curl -s https://vinterpas.kossejlsport.dk/api/health
vp exec -T api python -m vinterpas.migrate --status     # skal vise alle migrationer som "applied", ellers: vp up -d (kører migrate)
```

Selve DROP/CREATE-trinnet på den kørende database er **ikke** afprøvet; prøv det først på test. Efter gendannelse: sessioner, enheder og pas er som på dumpets tidspunkt;
forældre kan blive bedt om at logge ind igen, og pas logget efter dumpet skal logges igen (offline-køen på telefoner sender dem, hvis de endnu ligger der).

## VAPID-nøgler: rotation

Push bruger ét nøglepar pr. miljø (`VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY`). Roter dem kun hvis den private nøgle er afsløret; en rotation afbryder alle eksisterende abonnementer,
for et browserabonnement er bundet til den offentlige nøgle, det blev oprettet med.

```bash
# 1. Nyt par (afprøvet; udskriver (public, private))
vp exec -T api python -c "from vinterpas import push; print(push.generate_keys())"
# 2. Skriv begge i deploy/.env (VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY), og genstart:
vp up -d api worker
# 3. Slet de gamle abonnementer (de ville ellers give push-fejl 403 og ligge i databasen):
vp exec -T db psql -U vinterpas -d vinterpas -c "DELETE FROM push_subscription"
```

Konsekvens: Ingen push, før hver bruger har slået påmindelser fra og til igen i Indstillinger (appen genbruger ellers browserens gamle abonnement). Mandagsmailen sendes, mens en familie ikke har et abonnement.
Meddel brugerne. Rotér ikke i pilotugen, medmindre det er nødvendigt. Brug **ikke** samme nøgler i test og produktion.

## Øvelsesanimationer

Klippene i `assets/animations/` (960×720, 30 fps, H.264, ingen lyd) genereres af `design/animationer-kilde/anim.py` og ligger i git, så deploy kræver intet ekstra. Ret figur eller tempo i `anim.py` (tempotabellen står øverst i filen), og kør `make animations` (eller `make animations KEYS="planke"`). Det bygger et lille låst Docker-image (Python, cairosvg, ffmpeg) og skriver MP4-filerne. Kontrollér resultatet med et kontaktark: `docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/repo -w /repo vinterpas-anim:1 python3 -I design/animationer-kilde/anim.py --sheet /repo/tmp planke` (billeder ved 0, 3, 8, 13 og 18 s; `tmp/` er i `.gitignore`). Stationer og opvarmning varer 20 s, hoftebøjer- og forlårsstræk 15 s pr. side, World's Greatest Stretch 30 s pr. side. Skifteskærmen viser arbejdsstillingen ved `still_s` i `content/pas.json` (standard 2,5 s). Appen looper kun rep-øvelser og opvarmning, hvis trinnet er længere end klippet (langt pas, mikropas). Hold (træstammen, planke, sideplanke) og udstrækninger bliver på sidste billede. T-stand skifter ben efter 10 s, og sideplanke skifter side efter 10 s (`switch_at_s` giver en vibration og teksten "Skift side").

## Overvågning og logs

- **Logs:** alle services bruger Dockers `json-file` med 3 filer à 10 MB pr. container. `vp logs -f api`, `vp logs --since 1h worker`. API'et logger access (gunicorn, stdout) og fejl med stack trace. Mailadresser skrives ikke til loggen, og tokens og koder i URL'er heller ikke: access-loggene (gunicorn via `vinterpas.logredact.GunicornLogger`, Flasks dev-server og web-containerens nginx via `log_format vinterpas`) skriver `/invite/[redacted]`, `/api/invite/[redacted]`, `/barn?[redacted]` og `/api/email/unsubscribe?[redacted]`, og nginx logger ikke `Referer`. Undtagelse: nginx' fejllog (fx `connect() failed` når api'et er nede) viser den fulde request-linje. Behandl derfor stadig logfiler som fortrolige, og slå ikke access-log til i Caddy uden samme redigering.
- **Helbred:** `GET /api/health` giver `200 {"ok":true,"db":"ok","version":…}` eller `503`, hvis databasen ikke svarer. `api`, `db` og `web` har Docker-healthchecks (`vp ps`); `worker` har ingen, så tjek `vp ps worker` og at `worker:last:*`-markørerne har dagens dato (se ovenfor).
- Der er **ingen ekstern overvågning** sat op. Sæt en gratis oppetidstjeneste på `https://vinterpas.kossejlsport.dk/api/health` og en daglig kontrol af, at `close_week`-markøren er dagens dato.
- Logbeskeder at kende: `worker started`, `job close_week done: …`, `job … failed; retrying`, `cleanup …`, `push failed (status …)`, `sending mail failed`, `user lookup failed for …`.

## Når push eller mail fejler

**Push virker ikke for nogen**
1. `vp logs --since 1h api worker | grep -i push`. `PUSH_ENABLED but VAPID_* are not set; push is off` = nøgler mangler i `deploy/.env`.
2. Slår Indstillinger i appen "påmindelser er slået fra på serveren" til, er `PUSH_ENABLED=false` (eller nøgler mangler) i `deploy/.env`.
3. `push failed (status 403)` på mange abonnementer = nøglerne er skiftet (se rotation). `push failed: network error` = udgående firewall til push-tjenesterne.
4. Abonnementer, der svarer 404/410, slettes automatisk; andre fejl beholder dem, og næste kørsel prøver igen inden for loftet (2 pr. uge).
5. iOS: push virker kun for appen på hjemmeskærmen (iOS 16.4+). Er det kun iOS, der fejler, kører piloten på mandagsmailen (ADR-010).

**Mail virker ikke**
1. `vp logs --since 1h api worker | grep -i mail` → `sending mail failed` (SMTP: tjek `SMTP_*`, port, `SMTP_SECURITY`) eller `mail to a non-whitelisted address dropped` (test: ret `MAIL_ALLOW`).
2. `user lookup failed for <id>` betyder, at hovedsitets bruger-API ikke svarede (tjek `USERS_API_URL`, `USERS_API_TOKEN`, at tokenet er oprettet i samme miljø). Så sendes mandagsmailen ikke til den bruger.
3. Mailfejl vælter aldrig en anmodning eller workeren. Invitationer fra admin viser `sent`/`pending`; en ikke-sendt kan sendes igen fra invitationslisten i admin (det laver et nyt link; det gamle holder op med at virke).
4. Mandagsmailen sendes højst én gang pr. modtager pr. dag; slet ikke rækker i `notification_log` for at "sende igen" uden at tænke over, at modtagerne så får to.

## Sikkerhedsopsætning at kende

Produktionsimaget kører som ikke-rod, med skrivebeskyttet filsystem (`/tmp` er tmpfs), uden Linux-capabilities og med `no-new-privileges`. nginx sætter CSP (`default-src 'self'`), `X-Frame-Options: DENY` og cacher aldrig `sw.js`.
TLS og HSTS sættes af Caddy. Alle skrivende API-kald kræver `X-Requested-With: vinterpas` og en `Origin`, der svarer til `PUBLIC_BASE_URL`.
