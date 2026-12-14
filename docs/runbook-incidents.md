# Driftsopskrifter ved hændelser

> Version 1 · 13.12.2026 · Korte opskrifter. `vp` er genvejen fra [operations.md](operations.md):
> `alias vp='docker compose -f /srv/vinterpas/prod/deploy/compose.prod.yml --env-file /srv/vinterpas/prod/deploy/.env'`.
> Test og produktion: skift `prod` med `test` i stien.

Tommelfingerregel: **skriv ned, hvad du gør og klokkeslæt** (i en fil eller en tråd). Det bruges til efterfølgende læring og, hvis persondata er involveret, til anmeldelsen.

## 1. Appen er nede

Symptom: forsiden loader ikke, eller `https://vinterpas.kossejlsport.dk/api/health` svarer ikke 200.

```bash
curl -si https://vinterpas.kossejlsport.dk/api/health | head -1       # 200? 502 = Caddy kan ikke nå web; 503 = databasen svarer ikke
vp ps                                                                  # hvem er unhealthy eller Exited?
vp logs --since 15m api web db worker | tail -80
df -h /srv                                                             # fuld disk?
```

| Fund | Gør |
|---|---|
| Kun `web` nede, eller Caddy giver 502 | `vp up -d web`. Tjek at containeren `vinterpas-prod-web` er på netværket `caddy`. `docker exec caddy caddy reload --config /etc/caddy/Caddyfile` |
| `api` genstarter i løkke og loggen siger `ConfigError` | Ret `deploy/.env` (fx `FAKE_NOW` sat, `PUBLIC_BASE_URL` uden https, manglende `AUTH_*`) og `vp up -d api worker` |
| `/api/health` giver 503 (`"db":"unavailable"`) | `vp logs db`; `vp restart db`; er disken fuld, ryd Docker (`docker system df`) eller loggene. Data ligger i `/srv/vinterpas/prod/data/postgres` |
| Fejl lige efter en deploy | Rul tilbage, se "Rollback" i operations.md |
| Ingen af delene | `vp restart api worker web`; hjælper det ikke, gendan fra backup (operations.md "Gendannelse") |

Hvad brugerne mærker: Appen cacher skallen og øvelserne, og "Log pas" gemmer i telefonen (`Gemt – sendes når du er online`) og sender igen med samme id, når serveren er tilbage. Der går ikke pas tabt, og dubletter opstår ikke.
Allerede loggede ind bliver ved med at være det (egen session, 90 dage), selv hvis hovedsitet er nede. **Kun nye logins** kræver hovedsitet.

Efter genstart: `vp exec -T api python -m vinterpas.migrate --status`, tjek `worker:last:*`-markørerne (operations.md "Jobs"), og at dagens `close_week` har kørt; ellers kør den manuelt.

## 2. En forælder er låst ude

Find først, hvad forælderen ser:

| Forælderen ser | Årsag | Løsning |
|---|---|---|
| Hovedsitets login siger, at e-mailen er ukendt | Ingen konto på hovedsitet | Opret brugeren på hovedsitet (`/admin/brugere`). Vinterpas kan ikke oprette brugere (ADR-005) |
| Kommer tilbage til forsiden med `?login=failed` | `kos_auth` mangler eller er ugyldig: forkert audience, udløbet nøgle eller cookie blokeret | Tjek at `vinterpas` står i hovedsitets `AUTH_AUDIENCE` (ADR-003); prøv igen i et nyt vindue; `vp logs api \| grep "main-site token rejected"` giver årsagen |
| "Invitationen passer ikke til din e-mail" (`invite_mismatch`) | Loggede ind med en anden e-mail end den inviterede | Log ud på hovedsitet og ind med den inviterede adresse, eller send en ny invitation til den rigtige (admin → Invitationer) |
| Invitationslinket er udløbet eller brugt | Gyldig i 14 dage, kan bruges én gang | Admin sender invitationen igen (nyt link) |
| "Opret familie" igen, selv om de har en | Loggede ind med en anden hovedsite-konto end før | Brug samme konto. Den anden familie-forælder kan også invitere via medforælder-invitationen |
| Admin/træner får `reauth_required`, eller "Skift til admin" sender en forbi hovedsitet | Rollerne stoles på i højst 1 time | Sker af sig selv via `/auth/login`. Er man logget ud af hovedsitet, logger man ind dér igen |
| Forælder fjernet fra familien | En primær forælder fjernede dem | Primær forælder inviterer igen |

Alle forældres sessioner kan tvinges til nyt login: `vp exec -T db psql -U vinterpas -d vinterpas -c "DELETE FROM app_session WHERE user_id = '<uuid>'"` (en enkelt bruger; uden `WHERE` for alle).

## 3. Et barns enhed er mistet eller skal fjernes

Forælderen gør det selv, hurtigst: **Familie → barnet → enheder → fjern enhed** (`DELETE /api/devices/<id>`). Barnets næste kald på den enhed får `401 device_revoked`, push til enheden slettes, og cookien ryddes.
Derefter: nyt barn-login ved at forælderen laver en ny parringskode (gyldig i 10 minutter, én gang).

Kan forælderen ikke selv (fx telefonen er væk, og de er ikke logget ind andre steder), eller er det akut:

```bash
# Find barnets enheder (kun driftsansvarlig; kaldenavne er persondata)
vp exec -T db psql -U vinterpas -d vinterpas -c "SELECT d.id, d.label, d.last_seen_at FROM child_device d JOIN participant p ON p.id = d.participant_id WHERE p.nickname = '<kaldenavn>' AND d.revoked_at IS NULL"
vp exec -T db psql -U vinterpas -d vinterpas -c "UPDATE child_device SET revoked_at = now() WHERE id = '<enhedens-id>'"
vp exec -T db psql -U vinterpas -d vinterpas -c "DELETE FROM push_subscription WHERE child_device_id = '<enhedens-id>'"
```

Enheden holder desuden op med at virke af sig selv efter 180 dage uden brug. Barnet kan ikke selv re-parre uden en ny kode fra en forælder.
Skriv i hændelseslisten, hvem der bad om det og hvornår.

## 4. Brud på persondatasikkerheden (72 timer)

Et brud er enhver hændelse, hvor persondata kan være tabt, ændret, afsløret eller tilgået uden tilladelse: en lækket `.env` eller backup, et stjålet admin-login, en fejl der viser én families data for en anden (privatlivstesten er designet til at fange det), tabt telefon med dumps, forkert afsendt eksport.
Appen indeholder børns kaldenavne, avatarer, fødselsår/-måned og træningsdata; ingen e-mail, intet fuldt navn, ingen helbredsdata (PRIVACY.md). Det afgrænser typisk skaden, men børn er en sårbar gruppe.

**Fristen er 72 timer fra klubben bliver opmærksom på bruddet** (databeskyttelsesforordningens art. 33). Klubben er dataansvarlig; det er **bestyrelsen (formanden)**, der anmelder, ikke den tekniske vedligeholder alene.

| Trin | Hvem | Hvad |
|---|---|---|
| 1. Stop blødningen (timer) | Driftsansvarlig | Fjern adgang: se listen nedenfor. Gem logs og tilstand uden at slette |
| 2. Underret formanden straks | Den, der opdager det | Telefon, ikke kun mail. Notér klokkeslæt for opdagelse = fristens start |
| 3. Vurder | Formand + driftsansvarlig | Hvilke data, hvor mange familier/børn, hvor længe, hvem kan have set dem, kan det ske igen? |
| 4. Anmeld til Datatilsynet | Formanden | Via Datatilsynets/virk.dk's formular "Anmeld brud på persondatasikkerheden" (datatilsynet.dk). Senest 72 timer efter opdagelse. Er alle oplysninger ikke på plads, anmeld alligevel og supplér senere |
| 5. Underret de berørte | Formanden | Skal ske uden unødig forsinkelse, hvis bruddet sandsynligvis medfører høj risiko for dem. For børn: forældrene. Skriv kort og konkret, hvad der skete, hvad det betyder, hvad vi gør |
| 6. Dokumentér | Formanden | Alle brud føres i klubbens interne brudlog, også dem der ikke anmeldes (art. 33, stk. 5): fakta, virkninger, tiltag |
| 7. Ret og lær | Driftsansvarlig | Årsag, rettelse, ny test, evt. ny ADR |

**Tiltag til trin 1** (vælg det relevante):

```bash
# Alle logins ud (forældre, admin) og alle børns enheder spærret
vp exec -T db psql -U vinterpas -d vinterpas -c "DELETE FROM app_session" -c "UPDATE child_device SET revoked_at = now() WHERE revoked_at IS NULL"
# Hovedsitet: bed om at tilbagekalde brugerens refresh-token eller skifte nøgle (egen opskrift hos hovedsitet)
```

- Roter de hemmeligheder, der kan være afsløret: `USERS_API_TOKEN` (ny i `/admin/brugere`), `SMTP_PASSWORD`, VAPID-nøgler (operations.md), databasens adgangskode (`vp exec -T db psql -U vinterpas -d postgres -c "ALTER USER vinterpas PASSWORD '<ny>'"` **og** `POSTGRES_PASSWORD` i `deploy/.env`, så `vp up -d`).
- Mistænkt backup afsløret: backup er krypteret med `age`; er den private nøgle også væk, anse backuppen som afsløret.
- Hold appen nede, hvis der er tvivl (`vp stop web`): ingen skade ved nogle timers nedetid, børn kan stadig bruge øvelserne offline.
- Eksport til en berørt familie eller til tilsynet: `GET /api/family/export` (familien selv) eller målrettet SQL; udlever aldrig en samlet database.

## 5. Andre hændelser, der opstår

| Hændelse | Gør |
|---|---|
| Push virker ikke | operations.md "Når push eller mail fejler" |
| Mail virker ikke | samme afsnit |
| Ugen blev ikke lukket (Home viser gamle tal, båden står stille) | Tjek worker-loggen og `worker:last:close_week`; kør jobbet manuelt (operations.md "Kør et job om"). Jobbet er idempotent |
| En forælder har fortrudt pas, men ugescoren er ikke rettet | Rettes ved næste ugelukning (ADR-009). Kør `close_due_weeks` manuelt, hvis det haster |
| Familie vil have sine data eksporteret eller slettet | Familien gør det selv i appen (Familie → eksport; slet familien, kræver at man skriver familiens navn). Der logges kun, *at* det skete. Sletningen er hård og kan ikke fortrydes (kun backup) |
| Familie vil have et barn fjernet | Forælderen fjerner barnet i appen; rækken bliver stående uden fødselsdata, så andres pas bevares. Fuld sletning = slet familien |
| Fejlagtig invitationsmail sendt | Admin → Invitationer → træk invitationen tilbage (kan kun, hvis den ikke er brugt) |
| Admin har glemt, at en tur skal rettes efter ugelukning | Datoer kan ikke flyttes, når en uge er lukket (`409`); opret/ret kun navne, ruter og tekster, eller aftal en manuel rettelse |
