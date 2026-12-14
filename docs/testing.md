# Test

> Version 2 · 14.12.2026 · Spec afsnit 12 (acceptkriterier) og 15 (lokal test og testmiljø).

## Strategi

| Lag | Hvad | Hvor | Kør |
|---|---|---|---|
| Enhedstests | Regler og ren logik uden database: `scoring` (R1-R6, S1-S7), måleuger (T2), mærker, påmindelsesregler (`reminders.decide`), ur, i18n, mail, JWT-verifikation | `api/tests/unit/` | `make test-unit` |
| Integrationstests | Flask-klient mod en rigtig PostgreSQL: login, CSRF, familie, pas (idempotens, fortryd), børneparring, onboarding, admin, jobs (ugelukning, oprydning), notifikationer, feedback, migrationer, **privatliv** | `api/tests/integration/` | `make test-unit` |
| End-to-end | Playwright i en container mod den kørende stak, to browserkontekster på én gang | `web/e2e/` | `make test-e2e` |
| Statiske tjek | `ruff`, TypeScript (app + service worker), i18n-nøgler (da/en, og at alle brugte nøgler findes) | | `make check` |
| Manuel runde | iPhone og Android mod testmiljøet | | tjekliste nedenfor |

Der er ca. 450 pytest-tests. Hver regel i [scoring.md](scoring.md) har mindst én test med regel-id i navnet (`test_R2_cap_two`, `test_R3_score_null_below_min_crew_sailors`, `test_S4_...`); find dem med `grep -rn "test_R3" api/tests`.
Der er endnu ingen CI-workflow i repoet (ingen `.github/`); CI skal som minimum køre `make check test-unit`.

## Kommandoer

```bash
make check                        # ruff + tsc (app og sw) + i18n
make test-unit                    # alle pytest-tests
make test-unit ARGS="-k R2"       # kun tests med "R2" i navnet
make test-unit ARGS="tests/unit"  # kun enhedstests (kræver ingen database)
make test-e2e                     # Playwright (stakken skal køre og være seedet)
make test-e2e ARGS="e2e/offline.spec.ts"
make test                         # pytest + Playwright
make docs-screenshots             # docs/img/*.png fra seed-data (390×844, dansk); seeder før og efter
```

Direkte uden `make`: `docker compose exec -T api pytest -k privacy` og `docker compose exec -T api ruff check .`.

**Hvad man skal vide om kørslerne**

- pytest bruger sin **egen database `vinterpas_test`**, der droppes og oprettes forfra ved hver kørsel (alle migrationer køres, derefter seed pr. test). Den kører i samme Postgres som appen, men rører aldrig `vinterpas`. To pytest-kørsler på samme tid vil derfor ødelægge hinanden.
- `make test-e2e` bruger **den kørende stak og dens database**. Den sætter appens ur til `2026-12-18T17:00:00+01:00` ved start og **rydder uret** (tilbage til `FAKE_NOW`/rigtig tid) til sidst, også hvis du selv havde sat et. Testene rydder efter sig (fortryder deres pas, fjerner testbarnet), men kør ikke e2e, mens nogen tester i appen. `make migrate seed` først.
- E2E kører med en mobil-viewport (390×844), `da-DK` og tidszone Europe/Copenhagen og kører serielt (`workers: 1`), fordi alle deler database og ur.

## Falsk tid i tests

Al "nu"-logik går gennem `vinterpas.clock` (ADR-007). I tests:

- pytest: `make_app(fake_now="2026-12-18T17:00:00+01:00")` (fixture i `conftest.py`) eller `clock`-funktionerne direkte; enhedstests af regler tager `today`/`now` som argumenter.
- E2E: `setClock(...)` i `web/e2e/helpers.ts` kalder `PUT /api/admin/clock` som admin-alice.
- Manuelt lokalt: `FAKE_NOW` i `.env`, eller adminvisning > Tid og jobs (README). Sikkerhedsvinduer (sessioner, koder, rate limits) bruger altid rigtig tid, så falsk tid kan ikke forlænge et login.

Nyttige tidspunkter at spole til: `2026-12-18T17:00:00+01:00` (pilotuge 1, seeddata er "levende"), `2026-12-21T09:00:00+01:00` (mandag, uge 2 starter: ugelukning af uge 1), `2026-12-24T18:00:00+01:00` (jul),
`2027-01-06T12:00:00+01:00` (havneophold), `2027-01-10T08:00:00+01:00` (Sjælland Rundt starter), uge 7 i Sjælland Rundt (genstart). Kør derefter "Kør ugelukning nu" under Tid og jobs.

## Seed: familier og personer

`make seed` (afviser `APP_ENV=prod`) **tømmer alle tabeller** og lægger fast data ind, så id'er, personer og bogmærker overlever `make reset`.
Indhold: Ven Rundt (pilot, 16.12.2026-05.01.2027, 3 måleuger, 4 havne, invite-only, ingen besætningskonkurrence) og Sjælland Rundt (10.01-31.03.2027, 11 måleuger, 10 havne, 390 sm placeholder, 1 joker pr. måned, genstart i uge 7), hver med besætningerne Optimist, Feva og Wayfarer, ugens knob-tekster og seks familier.
Alle seed-familier er tilmeldt begge ture. Seed har pas i pilotuge 1 (16.-18.12.), så Home lever ved `FAKE_NOW=2026-12-18T17:00`.

| Dev-login (persona) | Familie / rolle | Hvad den tester |
|---|---|---|
| `parent-anna`, `child-ida` | **Familien Holm**: én forælder, ét barn (Ida, 11), en voksen uden konto ("Far"). Et fællespas A (Ida + Anna) 16.12. | Den enkleste vej: onboarding færdig, fællespas, ulæst mærke (`first_session`), børnekonto med parret enhed |
| `parent-bo`, `child-noah` | **Familien Berg**: to søskende i **forskellige besætninger** (Noah: Optimist, Freja: Feva), en gæst (Alma, ingen point). Fællespas for tre 16.12., Noahs solopas fra egen enhed 17.12. | Besætningsregler pr. sejler (R3), gæst uden point, solopas = fællespas i point, mærket `egen_kurs`, `pwa_seen`-flag, anker-dage onsdag og søndag, en fejlrapport i feedback. Freja har ingen persona (log ind som Bo for at se hende) |
| `parent-solo`, `child-solo-ella` | **Familien Lund**: barnet træner **kun solo** (Ella, 12) | At et barn uden forælder i passet scorer fuldt; at forælderen ser pas, hun ikke var med i |
| `youth-in-family` | **Familien Dahl** (engelsk): Magnus, ung 15+ med egen konto, bliver i familien; forælder Karen (ingen persona). Et soloPas og et langt fællespas | Ung 15+: egen visning, `shares_with_family`, sproget `en` i UI og mails, langt pas |
| `youth-alone` | **"Sara"**: ung 15+ der træner selvstændigt, en husstand på én, ingen forælder, ingen pas | Ung uden familie: onboarding-fri start, ingen forældre der kan se noget, tom Home |
| `parent-paused` | **Familien Krag**: familien er på **pause** (Peter, barnet Liva uden persona) | R3: tælles ikke med; `409 family_not_active` ved logning; genaktivering |
| `parent-new` | **Nina**: forælder **uden familie**. Invitationen `/invite/velkommen-nina` er klar (matcher hendes e-mail) | Invitation → onboarding → opret familie; `invite_required` uden invitation (pilotturen er invite-only) |
| `trainer-tom` | Træner for Optimist og Wayfarer (`trainer_crew`) | Rolle `vinterpas:traener`. Træner-visningen er **ikke bygget endnu** (ingen route); kun adgangskontrol testes |
| `admin-alice` | Admin (`vinterpas:admin`) | Tidsbjælken, tur-/rute-/besætningsredigering, invitationer, pilotstatus, feedback-eksport, jobs |

Seed lægger desuden tre invitationer (en åben til Nina, en åben til `ny.familie@example.com`, en brugt af Anna) og 7 mærker. Seed-e-mails er `*@example.com`; lokalt bliver mails fanget af Mailpit.
Dev-login for børn opretter en rigtig enhed (`child_device`), så samme kodevej som i produktion testes.

## Automatiske tests, der svarer til spec 15 og 12

| Krav | Test |
|---|---|
| Forælder opretter barn og viser parringskode | `web/e2e/family-flow.spec.ts` trin 1 |
| Barnet parrer i anden kontekst og logger solopas | trin 2; `api/tests/integration/test_child_pairing.py` |
| Barnet logger fællespas med forælderen | trin 3 |
| Forælderen ser begge pas og fortryder ét | trin 4; `test_sessions.py` (undo: 7 dage for forælder, 24 timer for den, der loggede) |
| Tilbagekald enhed → barnets næste kald giver 401 | trin 5; `test_child_pairing.py` |
| Privatliv: familie X ser intet om familie Y i API-svar | `web/e2e/privacy.spec.ts`; `api/tests/integration/test_privacy.py` |
| Offline: samme uuid tre gange giver én række | `web/e2e/offline.spec.ts`; `test_sessions.py::test_concurrent_resends_of_one_uuid_give_one_row` |
| Scoring, streak, joker, besætninger, søkort | `api/tests/unit/test_scoring_*.py`, `integration/test_jobs_close_week.py` |
| Ugelukning er idempotent | `test_jobs_close_week.py` |
| Sletning og opbevaring | `test_jobs_cleanup.py`, `test_family.py::test_delete_family_removes_every_trace` |
| Påmindelsesloft og tidsvinduer | `unit/test_reminder_rules.py`, `integration/test_notify.py` |
| CSRF og rate limits | `test_csrf.py`, `test_auth.py::test_rate_limit`, `test_child_pairing.py` |
| Prod nægter `FAKE_NOW` og dev-login | `unit/test_clock.py` (config-validering og ur), `test_auth.py::test_dev_login_absent_in_cookie_mode` |
| Migrationer: alle tabeller findes, kørsel to gange er harmløs, uger nøgles på måleuge, ture overlapper ikke | `test_migrations.py` |

Ikke dækket automatisk: faktiske push-leverancer til Apple/FCM, kamera/QR-scanning, installation på hjemmeskærm, iOS-guide. Dem tester den manuelle runde.

## Manuel testrunde på testmiljøet (spec 15, tirsdag 15.12)

Mindst én iPhone og én Android mod `https://vinterpas.test.kossejlsport.dk`. Log ind med rigtige testbrugere på hovedsitets testmiljø (se [operations.md](operations.md): dev-login bruges ikke på test).
Brug adminvisning > Tid og jobs til tidsspring (en admin er ellers i brugervisning, ADR-023; `web/e2e/admin-mode.spec.ts` tester skiftet).

- [ ] Invitationsmail → magic link → onboarding på under 3 minutter.
- [ ] Læg på hjemmeskærm (iOS-guide vises, kun uden for standalone).
- [ ] Slå påmindelser til → modtag test-push via "Send påmindelser nu".
- [ ] Parr barnets enhed med QR og med 6-cifret kode.
- [ ] Solopas og fællespas; ugens bøjer og søkortet opdateres.
- [ ] Offline-pas synkroniseres uden dublet.
- [ ] Feedback efter pas, ugespørgsmål og fejlknap gemmes og kan ses på pilotstatus.
- [ ] Spol til 6.1.2027: "Havneophold" vises, Log pas er slået fra.
- [ ] Spol til 10.1.2027: Sjælland Rundt er aktiv, streak er 0, Ven-mærket er der stadig.

**Go/no-go onsdag 16.12 kl. 12:00:** Alle punkter er grønne undtagen push på iOS. Fejler kun iOS-push, går piloten i luften med mandagsmailen, og push slås til senest 21.12 (ADR-010).

Ved testen: skriv enhed, OS-version og browser ved hver fejl, og brug appens fejlknap (den gemmer app-version, browser, OS, standalone og sidste skærm).

## CI (lokalt)

CI kører kun lokalt, ikke på GitHub (ADR-017). Kør `make ci` før push. Det kører `scripts/ci.sh` med de samme Docker- og make-kommandoer som resten af repoet og stopper ved første fejl:

1. `make docs-check`: markdownlint (`.markdownlint.jsonc`, støjende stilregler er slået fra med vilje) og tjek af døde lokale links (lychee, `--offline`, inkl. overskriftsankre).
2. Advarsel, hvis `api/migrations/` er ændret i forhold til `origin/main` uden `docs/data-model.md`.
3. `docker compose up -d --build --wait`, `make migrate seed` (**nulstiller den lokale database til seed-data**). Familiernes sprog bliver dermed dansk igen, men det sprog, du har valgt i browseren, huskes i `vp_locale`-cookien (ADR-019).
4. `make check` (ruff, tsc, i18n, `openapi-check`, `rule-ids`), `make test-unit` og `make test-e2e`.

**Automatisk før push:** `make install-hooks` (én gang pr. klon) sætter `core.hooksPath` til `.githooks/`, hvor `pre-push` kører `make ci` og afbryder pushet ved fejl. Spring over én gang med `git push --no-verify`.

Hele kørslen tager et par minutter. Ved fejl: `make logs`, og Playwright-resultater ligger i `web/e2e/results`.

Kontrollerne fra spec 16.3, der kan køres lokalt:

- `make openapi-check`: `openapi.yaml` og Flask-rutetabellen har præcis de samme metode+sti-par (Flask-parametre som `<uuid:id>` normaliseres til `{id}`; `static` ignoreres). Kræver at stakken kører. Nye ruter skal altså tilføjes i `openapi.yaml` (og `docs/api.md`) i samme ændring.
- `make rule-ids`: hvert regel-id (T1-T4, R1-R6 inkl. R2a, S0-S7), der er en overskrift i `docs/scoring.md`, skal stå i mindst én test under `api/tests` (testnavn, docstring eller kommentar, fx `test_R2a_...`).
- `make docs-check`: trin 1 ovenfor.

PR-skabelonen (`.github/pull_request_template.md`) har afkrydsningen "Dokumentation opdateret (eller ikke relevant, fordi …)".
