# Datamodel

> Version 1 · 13.12.2026 · kontrolleret mod `api/migrations/001_initial.sql` (30 tabeller + `schema_migrations`, som migrationskøreren selv opretter).
> Ændres en migration, skal dette dokument ændres i samme commit (spec 16.3).

PostgreSQL 18, database `vinterpas`, ren SQL (ingen ORM). Migrationer er nummererede filer i `api/migrations/NNN_navn.sql`; hver kører i sin egen
transaktion under en advisory lock, og `schema_migrations` husker, hvad der er kørt (`make migrate`, i drift: servicen `migrate`).
Ingen e-mail, intet fuldt navn, ingen fuld fødselsdato og ingen helbredsdata gemmes (PRIVACY.md).

## ER-diagram

Kun nøglekolonner og de kolonner, der forklarer relationerne, er vist; alle kolonner står i migrationen. Alle fremmednøgler er med.
`ON DELETE`-reglen står i teksten under diagrammet.

```mermaid
erDiagram
  tour ||--o{ tour_week : "har måleuger"
  tour ||--o{ route_port : "har havne"
  tour ||--o{ crew : "har besætninger"
  tour ||--o{ tour_enrollment : "tilmelding"
  tour ||--o{ week_text : "ugens knob"
  tour ||--o{ club_progress : "båden pr. uge"
  tour ||--o{ sailor_week : ""
  tour ||--o{ family_week : ""
  tour ||--o{ crew_week : ""
  tour ||--o{ feedback : "pilot"
  tour |o--o{ invitation : "inviterer til"

  crew |o--o{ family : "familiens besætning"
  crew |o--o{ participant : "sejlerens besætning"
  crew ||--o{ crew_week : ""
  crew ||--o{ trainer_crew : "træner ser"

  family ||--o{ guardian : ""
  family ||--o{ participant : ""
  family ||--o{ tour_enrollment : ""
  family ||--o{ session_log : ""
  family ||--o{ family_week : ""
  family ||--o{ badge_award : "familiemærker"
  family ||--o{ notification_log : ""
  family ||--o{ family_flag : ""
  family ||--o{ family_link_invite : ""
  family |o--o{ invitation : "medforælder"

  guardian |o--o{ participant : "samtykke (consent_by_guardian)"
  guardian |o--o{ child_device : "oprettet af"
  guardian |o--o{ pairing_code : "oprettet af"
  guardian ||--o{ push_subscription : ""

  participant ||--o{ tour_enrollment : "ung 15+ alene"
  participant ||--o{ child_device : ""
  participant ||--o{ pairing_code : ""
  participant ||--o| picture_code : ""
  participant ||--o{ session_log : "logget af"
  participant ||--o{ session_participant : "var med"
  participant ||--o{ sailor_week : ""
  participant ||--o{ badge_award : "sejlermærker"
  participant ||--o{ push_subscription : "ung 15+"
  participant ||--o{ feedback : "voksne og unge"

  child_device ||--o{ push_subscription : ""
  session_log ||--o{ session_participant : ""
  invitation |o--o{ app_session : "matchet ved login"

  tour {
    uuid id PK
    text key UK
    date start_date
    date end_date
    bool is_pilot
    smallint_arr restart_week_seqs
  }
  tour_week {
    uuid tour_id PK
    smallint seq PK
    date first_day
    date last_day
  }
  route_port {
    uuid id PK
    uuid tour_id FK
    smallint seq
    numeric cumulative_nm
  }
  crew {
    uuid id PK
    uuid tour_id FK
    text key
  }
  family {
    uuid id PK
    uuid crew_id FK
    text display_name
    text status
    text locale
    boolean daily_reminders
  }
  guardian {
    uuid id PK
    uuid family_id FK
    uuid user_id UK
    text role
  }
  participant {
    uuid id PK
    uuid family_id FK
    uuid crew_id FK
    uuid consent_by_guardian FK
    text kind
    text account_type
    uuid user_id UK
    text nickname
  }
  tour_enrollment {
    uuid id PK
    uuid tour_id FK
    uuid family_id FK
    uuid participant_id FK
  }
  child_device {
    uuid id PK
    uuid participant_id FK
    uuid created_by FK
    text token_hash UK
    bool push_allowed
  }
  pairing_code {
    uuid id PK
    uuid participant_id FK
    uuid created_by FK
    text code_hash
    text qr_token_hash
  }
  picture_code {
    uuid participant_id PK
    text code_hash
  }
  family_link_invite {
    uuid id PK
    uuid family_id FK
    uuid youth_user_id
  }
  session_log {
    uuid id PK
    uuid family_id FK
    uuid logged_by_participant FK
    date performed_on
    text kind
    timestamptz deleted_at
  }
  session_participant {
    uuid session_id PK
    uuid participant_id PK
  }
  sailor_week {
    uuid participant_id PK
    uuid tour_id PK
    smallint week_seq PK
    smallint points
    smallint streak_after
  }
  family_week {
    uuid family_id PK
    uuid tour_id PK
    smallint week_seq PK
  }
  crew_week {
    uuid crew_id PK
    uuid tour_id PK
    smallint week_seq PK
    numeric score
  }
  club_progress {
    uuid tour_id PK
    smallint week_seq PK
    numeric nm_total
  }
  badge_award {
    uuid id PK
    uuid participant_id FK
    uuid family_id FK
    text badge_key
  }
  push_subscription {
    uuid id PK
    uuid guardian_id FK
    uuid child_device_id FK
    uuid youth_participant_id FK
    text endpoint UK
  }
  notification_log {
    bigserial id PK
    uuid family_id FK
    text channel
    text kind
    text recipient_key
  }
  invitation {
    uuid id PK
    uuid family_id FK
    uuid tour_id FK
    text email
    text token_hash UK
  }
  trainer_crew {
    uuid user_id PK
    uuid crew_id PK
  }
  audit_event {
    bigserial id PK
    uuid actor_user_id
    text action
    text target
  }
  feedback {
    uuid id PK
    uuid tour_id FK
    uuid participant_id FK
    text kind
    date delete_after
  }
  app_session {
    uuid id PK
    uuid invitation_id FK
    text token_hash UK
    uuid user_id
    timestamptz expires_at
  }
  app_setting {
    text key PK
    jsonb value
  }
  family_flag {
    uuid family_id PK
    text flag PK
  }
  week_text {
    uuid tour_id PK
    smallint week_seq PK
  }
  login_attempt {
    text key
    timestamptz at
  }
```

Bemærk:

- `guardian.user_id`, `participant.user_id`, `invitation.created_by`, `app_session.user_id`, `trainer_crew.user_id`, `audit_event.actor_user_id` og `family_link_invite.youth_user_id` peger på hovedsitets brugere. Der er **ingen** fremmednøgle på tværs af databaser.
- `sailor_week`, `family_week`, `crew_week`, `club_progress` og `week_text` nøgles på `(tour_id, week_seq)` (ADR-008). `week_seq` har bevidst ingen fremmednøgle til `tour_week`, så en regenerering af måleuger aldrig kaskaderer lukkede uger væk (admin kan kun regenerere, før en uge er lukket).
- Eksklusionsbetingelser (btree_gist): to ture må ikke overlappe (`tour_no_overlap`), og måleuger i samme tur må ikke overlappe.
- `badge_award`: præcis én af `participant_id` og `family_id`. `tour_enrollment`: præcis én af `family_id` og `participant_id`. `push_subscription`: præcis én ejer.
- `ON DELETE CASCADE` fra `family` rydder alt, der hører til familien (`guardian`, `participant` og alt under dem, `session_log`, ugetabeller, `badge_award`, `notification_log`, `tour_enrollment`, `invitation` for medforældre).
  `ON DELETE SET NULL`: `family.crew_id`, `participant.crew_id`, `participant.consent_by_guardian`, `child_device.created_by`, `invitation.tour_id`, `app_session.invitation_id`.
  Hård sletning af en familie er derfor ét `DELETE FROM family`. `audit_event` har ingen fremmednøgle (bevidst: den skal overleve sletningen, uden indhold).

## Tabeller: formål og opbevaring

"Opbevaring" er, hvad koden faktisk gør i dag (`jobs.run_cleanup`, kørt dagligt 04:00; se [operations.md](operations.md)). Spec 11.10 er kilden til kravene.

### Ture og aggregater (ingen persondata)

| Tabel | Formål | Opbevaring |
|---|---|---|
| `tour` | En tur (Ven Rundt, Sjælland Rundt): datoer, regler (joker, etaper, min. besætningsstørrelse), feature flags | Indtil admin sletter den. Sletning kaskaderer til alle tabeller med `tour_id` |
| `tour_week` | Turens måleuger (regel T2), genereres ved oprettelse | Som `tour` |
| `route_port` | Havne med kumulativ distance og koordinater på søkortet | Som `tour` |
| `crew` | Besætninger pr. tur | Som `tour` |
| `week_text` | "Ugens knob"-teksten pr. måleuge | Som `tour` |
| `club_progress` | Klubbens båd: sømil pr. uge, aldrig baglæns (R5) | Som `tour` |
| `crew_week` | Besætningens pointsum, antal sejlere og score pr. uge (`score` er NULL under `min_crew_sailors`) | Som `tour` |

### Familier og personer

| Tabel | Formål | Opbevaring |
|---|---|---|
| `family` | Husstanden: visningsnavn, indstillinger (anker, påmindelser, "Lidt hver dag" `daily_reminders`, sprog), status | Til familien sletter sig, eller 12 måneder uden aktivitet (ingen pas, intet login, ingen enhed set) → hård sletning |
| `guardian` | Forælder: `user_id` fra hovedsitet, fornavn, rolle, samtykke til privatlivstekst med version og tid | Med familien |
| `participant` | Alle der kan være med i et pas: sejler, voksen, gæst. Kaldenavn, avatar, fødselsår + -måned, børnekontoens samtykke | Med familien. Fjernes en person, bliver rækken stående som `status='left'` uden fødselsdata (pas, andre har delt, skal bevares) |
| `tour_enrollment` | Hvem er med på hvilken tur (familie, eller ung 15+ alene) | Med familien/personen og med turen |
| `child_device` | Barnets parrede enhed: hash af token, etiket, `push_allowed`, sidst set, tilbagekaldt | Med barnet. Tilbagekaldte rækker bliver stående til familien slettes |
| `pairing_code` | 6-cifret engangskode, 10 min, kun hash | Udløbne/brugte koder slettes dagligt, når de er mere end 1 døgn gamle. Fjernes også, når en person fjernes |
| `picture_code` | Billedkode på delt enhed (hash, fejlforsøg, spærring) | **Ikke i brug i MVP** (ingen route). Slettes med personen |
| `family_link_invite` | Kobling af ung 15+ til familie (begge skal acceptere) | **Ikke i brug i MVP** (ingen route). Med familien |
| `trainer_crew` | Hvilke besætninger en træner ser | **Kun seed i MVP** (ingen route, ingen træner-visning endnu). Med besætningen |
| `family_flag` | Små flag pr. familie (`pwa_seen`, `ios_guide_done`) til måling | **Kun seed i MVP.** Med familien |

### Pas og point

| Tabel | Formål | Opbevaring |
|---|---|---|
| `session_log` | Ét pas. Id genereres af klienten (idempotent sync). Dato, type, "sjov" 1-3, hvem loggede, via hvad. Fortryd = `deleted_at` (soft delete) | Med familien (12 mdr. uden aktivitet eller sletning). Soft-slettede rækker bliver stående, men tæller ikke |
| `session_participant` | Hvem var med i passet | Med passet/personen |
| `sailor_week` | Sejlerens uge efter ugelukning: pas, point, mål nået, joker, pause, streak (S1-S5) | Med personen |
| `family_week` | Familiens uge: aktive sejlere, fælles uge. Kun til familievisning og mærker, aldrig i scoren (R2a) | Med familien |
| `badge_award` | Optjent mærke, hos en sejler eller en familie, med "set"-tidspunkt | Med personen/familien |

### Notifikationer, invitationer, feedback

| Tabel | Formål | Opbevaring |
|---|---|---|
| `push_subscription` | Browserens push-endpoint og nøgler for en forælder, et barns enhed eller en ung | Slettes straks ved svar 404/410, når brugeren slår fra, eller enheden tilbagekaldes/push forbydes. Ingen aldersgrænse (se runbook, "push virker ikke") |
| `notification_log` | Hvad der er sendt hvornår og til hvem (`recipient_key`), til loft og måling. Intet indhold | 6 måneder |
| `invitation` | Invitation (pilot eller medforælder): e-mail, hash af token, udløb, brugt | E-mailen slettes (hele rækken) 30 dage efter brug eller udløb. Invitationen udløber efter 14 dage |
| `feedback` | Pilotfeedback: ugespørgsmål, fejlrapport, slutskema; ingen e-mail eller navn | Slettes automatisk, når `delete_after` nås (standard 2027-03-31) |

### Login og drift

| Tabel | Formål | Opbevaring |
|---|---|---|
| `app_session` | Vinterpas' egen session: hash af token, hovedsite-`user_id`, fornavn, roller, udløb (90 dage rullende) | Slettes ved log ud og dagligt, når `expires_at` er passeret |
| `login_attempt` | Rate limits (nøgle + tid) | Rækker ældre end 1 døgn slettes |
| `audit_event` | Samtykke, eksport, sletning, fjernelse af person, administratorhandlinger. Intet indhold, kun handling, uigennemsigtigt mål-id og aktør | **Ingen automatisk sletning i dag.** Ved sletning af en familie fjernes de hændelser, der peger på dens personer. Opbevaringstid bør besluttes (ny ADR) |
| `app_setting` | Nøgle/værdi: falsk tid, jobmarkører (`worker:last:<job>`), lokale VAPID-nøgler, signeringsnøgle til afmeldingslink | Permanent (driftsdata, ingen persondata) |
| `schema_migrations` | Hvilke migrationer der er kørt (oprettes af `migrate.py`, ikke af SQL-filen) | Permanent |

## Kontrol mod migrationen

Diagrammet og denne tekst er kontrolleret ved at læse alle `CREATE TABLE`- og `REFERENCES`-linjer i `001_initial.sql`: alle 30 tabeller og alle 42 fremmednøgler (som relationer) er med.
For at gentage kontrollen:

```bash
grep -c '^CREATE TABLE' api/migrations/001_initial.sql        # 30
grep -o 'REFERENCES [a-z_]*' api/migrations/001_initial.sql | wc -l   # fremmednøgler (42)
```
