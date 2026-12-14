# Scoring – regler og regneeksempler

> Version 1 · 13.12.2026 · gælder spec v9 (`CLAUDE.md` afsnit 1a, 6 og 7)

Dette dokument er **den ene kilde** til reglerne for point, streak, joker, besætninger, søkort og mærker. Andre dokumenter linker hertil.

Koden:

| Fil | Indhold |
|---|---|
| `api/vinterpas/scoring.py` | Reglerne som rene funktioner (ingen database, intet ur). Regel-id'erne står i docstrings. |
| `api/vinterpas/tours.py` | Ture og måleuger (T1, T2). |
| `api/vinterpas/stats.py` | Læser databasen, kalder `scoring` og bygger `/api/home`, `/api/chart` og `/api/badges`. |
| `api/vinterpas/jobs.py` | Ugelukning, søkort, oprydning. |
| `api/vinterpas/badges.py` | Mærkerne (S7). |

Tests: `api/tests/unit/test_scoring_*.py` (rene regler) og `api/tests/integration/test_jobs_*.py` (mod databasen). Hver regel har mindst én test med regel-id'et i navnet, fx `test_R2_cap_two`. Kør dem med `make test-unit`.

Eksemplerne bruger seed-data (`make seed`). Ven Rundt har 3 måleuger og en rute på 30 sm (pladsholder). Sjælland Rundt har 11 måleuger og en rute på 390 sm (pladsholder).

---

## Ture og uger

### T1 – Datoer styrer

En tur gælder fra `start_date` til `end_date`, begge dage med. Et pas kan kun logges med en dato inden for en aktiv tur. Mellem to ture er appen i **havneophold**:
- Log pas er slået fra.
- Der findes ingen måleuger, så streaks hverken stiger eller falder.
- Hjem viser tallene fra den tur, der lige er slut. De er frosset (`streak_note_key = "home.streak.frozen"`).

`tours.mode_for_day` giver `tour`, `harbour_stay`, `before_first_tour` eller `after_last_tour`.

**Eksempel.** 7.1.2027 ligger mellem Ven Rundt (slut 5.1) og Sjælland Rundt (start 10.1). Noah havde streak 3 ved Ven Rundts sidste ugelukning. Hjem viser streak 3 hele havneopholdet og "Sjælland Rundt starter søndag 10. januar".

Test: `test_T1_harbour_stay_frozen` (unit og integration).

**Prøvepas før den første tur (ADR-021).** Kun i `before_first_tour` (før Ven Rundt starter) kan et pas logges, selv om datoen ligger uden for en tur. Datoen skal ligge højst 7 dage tilbage og ikke i fremtiden, målt fra samme referencedag som R1 (ADR-016). Passet gemmes som et almindeligt `session_log`-pas, men ligger uden for alle `tour_week`, så det giver **ingen point, streak, joker, mærker, sømil eller besætningsscore**. Det tæller i **Træningsdage** (`active_days_total`) og i dagsprikkerne for den nuværende uge (mandag-søndag). Familien tilmeldes ikke turen af et prøvepas. Havneophold mellem ture og tiden efter sidste tur er uændret lukket.

Test: `test_T1_practice_*` i `tests/integration/test_practice_sessions.py`.

### T2 – Korte uger lægges sammen

En ISO-uge med færre end 4 dage inden for turen lægges sammen med nabougen i samme tur. Det gælder kun den første og den sidste uge. Ugerne ligger i tabellen `tour_week` og genereres, når turen oprettes (`tours.generate_tour_weeks`). Ingen ugenumre er hardkodet.

En sammenlagt stump på kun 1 dag nævnes ikke i navnet. Søndag 10.1 hører derfor til "Uge 2", ikke "Uge 1 + 2".

| Tur | Måleuger |
|---|---|
| Ven Rundt | 1: Uge 51 (16.-20.12, 5 dage) · 2: Uge 52 · 3: Uge 53 + 1 (28.12-5.1, 9 dage) |
| Sjælland Rundt | 1: Uge 2 (10.-17.1, 8 dage) · 2-10: Uge 3-11 · 11: Uge 12 + 13 (22.-31.3, 10 dage) |

**Årsskifte.** 2026 har en uge 53. 31.12.2026 og 4.1.2027 ligger i samme måleuge (seq 3 i Ven Rundt).

**Sommertid.** Sommertiden starter søndag 28.3.2027 inde i "Uge 12 + 13". Reglerne regner på datoer (`performed_on`), ikke på klokkeslæt. Derfor tæller døgnet med 23 timer som én almindelig dag. Et pas kl. 00:30 mandag 29.3 (sommertid) hører til 29.3.

Test: `test_T2_ven_53_plus_1`, `test_T2_sjaelland_sunday_10_1_in_week_2_and_12_plus_13`, `test_T2_week_53_of_2026_exists_and_year_change`, `test_T2_dst_week_13_2027`.

### T3 – Hvad følger med til næste tur

| Følger med | Følger ikke med |
|---|---|
| Konti, familier, sejlere, enheder | Streak (starter på 0: "Ny tur – ny streak") |
| Mærker (også turmærket `ven_rundt`) | Jokere |
| **Måleuger i alt** og **ture i alt** (falder aldrig) | Besætningsetaper og søkortets position |

**Eksempel.** Noah sluttede Ven Rundt med streak 3, og han nåede målet i 2 uger. 10.1.2027 viser Hjem streak 0 med `home.streak.new_tour`, måleuger i alt 2, ture i alt 1 og mærket `ven_rundt`.

Test: `test_T3_new_tour_resets_streak_and_jokers`, `test_T3_new_tour_resets_streak_badges_and_totals_carry_over`.

### T4 – Jul og nytår i piloten

Målet er stadig 2 pas pr. måleuge. Ven Rundt har dog `joker_policy = per_tour` (1 joker for hele turen), så én juleuge uden pas ikke koster streaken.

**Eksempel.** Ida: uge 51 2 pas, uge 52 0 pas, uge 53 + 1 2 pas. Det giver streak 1 → 2 (jokeren) → 3.

Test: `test_T4_christmas_week_without_sessions_keeps_streak`, `test_T4_ven_rundt_christmas_joker_and_new_streak`.

---

## Point og besætninger

### R1 – Et pas

- Ét pas er én række i `session_log`, der ikke er slettet (`deleted_at IS NULL`).
- A, B, langt pas, mikropas og bonus tæller hver som **præcis ét** pas.
- Flere pas samme dag tæller hver for sig, men loftet i R2 gælder.
- Et pas hører til den måleuge, som `performed_on` ligger i (`scoring.week_for_day`).
- Reglerne for, hvilke datoer man må logge (højst 7 dage tilbage, backfill), håndhæves i `POST /api/sessions` (core-api).
- **Sen synkronisering (ADR-016).** Et pas, der har ligget i offline-køen, måles fra den dag, det blev gemt i appen (`logged_on`), ikke fra synkroniseringsdagen. Eksempel: gemt offline mandag 4.1. for lørdag 2.1., sendt lørdag 9.1. (havneophold) → godtages og tæller i "Uge 53 + 1". `logged_on` godtages kun, hvis den ligger højst 14 dage tilbage og ikke i fremtiden; ellers måles fra i dag. Den daglige ugelukning genberegner en afsluttet tur i 15 dage, så sene pas kommer med.

Test: `test_R1_long_session_counts_as_exactly_one`, `test_R1_every_kind_counts_once_and_same_day_counts_separately`, `test_R1_year_change_week_53_counts_as_one_week`.

### R2 – Sejlerens point pr. uge

Point regnes kun for sejlere (`participant.kind = 'sailor'`):
- `sessions` = de pas i ugen, hvor sejleren står i `session_participant`. Solopas og fællespas tæller ens.
- `points = min(sessions, 2)` og `goal_met = sessions >= 2`.
- Voksne og gæster får ingen point og ingen `sailor_week`-række.

**Eksempel (familie med 2 søskende, uge 53 + 1, ét fællespas og ét solopas).** Noah, Freja og Far træner sammen. Bagefter laver Noah et mikropas alene.

| | sessions | joint_sessions | points | goal_met |
|---|---|---|---|---|
| Noah | 2 | 1 | 2 | ja |
| Freja | 1 | 1 | 1 | nej |
| Far (voksen) | – | – | 0 | – |

Et tredje pas til Noah i samme uge ændrer intet (point 2).

Test: `test_R2_cap_two`, `test_R2_joint_and_solo_count_the_same`, `test_R2_joint_session_two_siblings_and_parent`, `test_R2_home_updates_immediately_after_logging`.

### R2a – Familiens uge

`family_week` er kun til familievisningen og mærker. Den påvirker hverken besætningsscoren eller søkortet.
- `sailors_active` er antallet af sejlere med mindst 1 pas.
- `sailors_goal_met` er antallet af sejlere med 2 pas.
- `joint_sessions` er antallet af pas med mindst 2 deltagere fra familien (voksne og gæster tæller med).
- `joint_week` er sand, hvis der var mindst ét fællespas.

"Fællesuger i alt" er antallet af lukkede `joint_week`-uger på tværs af ture plus den igangværende uge, hvis den allerede er en fællesuge. Tallet falder aldrig.

Med eksemplet ovenfor bliver familiens uge: aktive 2, mål nået 1, fællespas 1, fællesuge ja.

Test: `test_R2a_family_week_counts_active_and_goal_met`, `test_R2a_family_week_joint`.

### R3 – Besætningsscore pr. uge

**Hvem tæller med** (`counted_in_crew`): sejleren er tilmeldt turen (ugen ligger på eller efter tilmeldingsugen), og hverken sejleren eller familien er på pause i ugen.

**Pause.** Pause og udmeldelse gælder fra den uge, hvor ændringen sker. Ved genaktivering tæller sejleren igen fra ugen **efter**. Databasen gemmer kun den nuværende status og tidspunktet for sidste ændring (`status_changed_at`). Ældre uger, der sluttede før den seneste ændring, bruger derfor det `pause_week`, som ugelukningen gemte (`scoring.is_pause_week`). Det gælder både efter en genaktivering og når sejleren sætter på pause igen: uger fra en tidligere pause forbliver pause-uger, når `close_week` regner uge 1..n igen.

**Tilmelding.** Tilmeldingsdagen er den seneste af to datoer: mandag i sejlerens (eller familiens) `joined_iso_week` og datoen i `tour_enrollment.enrolled_at`. Den måleuge, dagen ligger i, er den første, der tæller.

**Besætning.** Sejleren tæller i sin egen `crew_id`, hvis den hører til turen, og ellers i familiens besætning. Søskende kan altså være i hver sin besætning.

**Score:** `score = points_sum / (2 × sailors_counted)`, et tal fra 0 til 1. Den gemmes med 3 decimaler i `crew_week.score` og vises i hele procent, rundet til nærmeste 5 % (halvt op).

Hvis `sailors_counted < tour.min_crew_sailors` (standard 5), er scoren `NULL`. UI viser så "for få sejlere til at vise score" (`too_few: true`).

Jokeren ændrer aldrig point og påvirker derfor ikke scoren.

**Eksempel.** Feva har 5 sejlere, der tæller med. Tre har 2 pas, én har 1 pas, og én har 0. Det giver points_sum = 7 og score = 7/10 = 0,700, som vises som **70 %**. En score på 0,675 vises som 70 %, og 0,674 som 65 %. Med kun 4 sejlere er scoren `NULL`.

Test: `test_R3_crew_score_share_of_possible_points`, `test_R3_score_null_below_min_crew_sailors`, `test_R3_rounded_to_nearest_5_percent`, `test_R3_counted_in_crew_rules_and_own_crew`, `test_R3_joker_does_not_change_crew_score`, `test_R3_pause_from_the_week_of_the_change_resume_from_next_week`, `test_R3_crew_score_with_enough_sailors`, `test_R3_crew_score_null_with_too_few_sailors`, `test_R3_S2_earlier_pause_keeps_stored_flag_after_pausing_again`, `test_R3_S2_pause_resume_pause_again_keeps_first_pause`.

### R4 – Etape-stilling

- Etaperne deles ved `tour.restart_week_seqs`. I Sjælland Rundt er `{6}` uge 7: etape 1 er seq 1-5 (uge 2-6), og etape 2 er seq 6-11 (uge 7-12 + 13).
- Besætningskonkurrencen starter i `tour.crew_competition_from_week` (Sjælland Rundt: seq 2 = uge 3). Før det, og hvis den er `NULL` (Ven Rundt), er `crew` på Hjem `null`.
- Etapens score er gennemsnittet af besætningens ugescorer i etapen fra startugen. `NULL`-uger springes over. Gennemsnittet regnes af de eksakte ugescorer (`points_sum / (2 × sailors_counted)` fra `crew_week`), ikke af den afrundede `crew_week.score`, og rundes kun én gang til 5 %. Så ændrer etapescoren sig ikke, når en uge lukkes.
- Den igangværende uge tæller med live.
- En ny etape starter fra 0.
- Vinderen af forrige etape vises som en vimpel (`previous_stage_winner`, fx "Etape 1: Feva"). Står to besætninger lige, vælges den første id i sorteret rækkefølge, så resultatet er stabilt.
- UI sorterer besætningerne efter score, men viser **ingen placeringsnumre**.

**Eksempel.** Etape 1 for Feva: seq 2 0,800, seq 3 `NULL`, seq 4 0,600. Gennemsnittet er (0,8 + 0,6) / 2 = 0,70, altså 70 %.

Test: `test_R4_stages_split_at_restart_seqs`, `test_R4_stage_average_skips_null_weeks_and_competition_starts_at_from_week`, `test_R4_restart_starts_a_new_stage_from_zero_and_names_the_winner`, `test_R3_R4_crew_payload_in_sjaelland`, `test_R4_stage_average_from_exact_scores_not_stored_rounding`.

### R5 – Klubbens søkort

`W` er antallet af måleuger i turen, og `N_w` er antallet af sejlere, der tæller med i uge w, på tværs af besætninger:

`nm_added_w = (route_total_nm / W) × (Σ points_w / (2 × N_w)) / participation_target`

- En uge uden sejlere, der tæller med, giver 0.
- Totalen regnes eksakt (brøker) og rundes til 1 decimal til sidst. Derfor rammer båden ruten præcis.
- **Aldrig baglæns.** Hver uges total er mindst lig med den total, der tidligere er gemt i `club_progress`. Den er også mindst lig med ugen før. Bliver et pas fortrudt, efter båden har flyttet sig, bliver båden stående.
- **Ekstratur.** Når totalen passerer `route_total_nm`, fortsætter båden. `extra_lap.nm` = total − rute. UI viser den samlede distance (Ven: en ekstra runde om Ven, Sjælland: ud til Hesselø).
- **Pilot: live.** I Ven Rundt (`is_pilot`, eller `features.chart_live = true`) regnes søkortet live ud fra passene. Det gemmes dagligt af `jobs.update_chart` og straks efter et logget pas. I andre ture flytter båden sig kun ved ugelukningen.
- **Familiens bidrag** ("I har givet 18 sm") er familiens andel af hver uges sømil efter dens sejleres point: `Σ nm_added_w × familiens point_w / alle point_w`. Bidraget vises kun for familien selv.

**Eksempel (Ven Rundt, seed uge 51).** 6 sejlere tæller med (Liva er på pause), og de har 7 point i alt: Ida 1, Noah 2, Freja 1, Ella 1, Magnus 2, Sara 0.

`30 / 3 × (7 / 12) / 0,60 = 9,72` → **9,7 sm**. Tuborg Havn (6 sm) er nået. Næste havn er Kyrkbacken om 3,3 sm. Familien Holm (Ida, 1 af 7 point) har givet 9,7 × 1/7 = **1,4 sm**.

**Eksempel (60 % rammer præcis).** Sjælland Rundt: 390 sm / 11 uger. Med 60 % deltagelse hver uge giver hver uge 35,45 sm, og efter uge 11 er totalen præcis **390,0 sm**.

Test: `test_R5_hits_route_at_60_percent`, `test_R5_formula_per_week`, `test_R5_never_backwards`, `test_R5_never_backwards_after_undo`, `test_R5_extra_lap_past_route_total`, `test_R5_next_port_and_distance`, `test_R5_family_share_of_distance`, `test_R5_club_progress_week_1`, `test_R5_chart_live_in_pilot`, `test_R5_chart_not_live_outside_pilot`, `test_R5_update_chart_live_and_port_badges`.

### R6 – Genstart

Genstart sker i en uge i `restart_week_seqs` (Sjælland Rundt: uge 7), og en ny tur er altid en genstart.
- Etapen nulstilles (R4).
- Søkortet får en ny etapefarve: `week_progress[].stage` i `/api/chart`.
- Hjem viser `home.notice.new_stage` i genstartsugen.
- Invitationen til sejlere, der har været stille i 2+ uger, sendes af notify (`reminders.py`).
- **Streaks påvirkes ikke.**

Test: `test_R6_restart_does_not_touch_streaks`.

---

## Streak og joker

### S0 – Pr. sejler

Streak, måleuger i alt og joker regnes pr. sejler (`sailor_week`). Hjem viser hver sejlers tal side om side plus familiens fællesuger. Der findes ingen samlet familiestreak.

### S1 – Målt uge

En uge er målt, når `goal_met` eller `joker_used` er sand.

Test: `test_S1_measured_week_is_goal_or_joker`.

### S2 – Streak

`streak_after` er antallet af målte uger i træk, der slutter med den uge, der lige er lukket.
- **Pause-uger er neutrale.** Streaken hverken stiger eller falder, og der bruges ingen joker.
- **Uger før tilmelding tæller ikke.** De nulstiller ikke streaken og bruger ikke jokeren. Er der tastet pas ind fra papir (backfill, user story 14), og er målet nået i sådan en uge, krediteres sejleren alligevel. Ugen tæller dog aldrig i besætningen.
- **Den igangværende uge** (Hjem) kan kun få streaken til at stige: streak indtil nu, plus 1 så snart målet er nået. Jokeren bruges og streaken nulstilles først ved ugelukningen.

**Eksempel (pause og genaktivering).** Uge 1 og 2 er målt. Familien sætter på pause i uge 3 og genaktiverer onsdag i uge 4. Uge 5 er målt. Streaken bliver 1, 2, 2, 2, 3. Uge 3 og 4 tæller ikke i besætningen.

**Eksempel (sen tilmelding).** Familien tilmelder sig Sjælland Rundt tirsdag 2.2.2027 (uge 5 = seq 4). Seq 1-3 findes ikke for sejleren. To pas i seq 4 giver streak 1.

Test: `test_S2_streak_counts_measured_weeks_in_a_row`, `test_S2_pause_weeks_are_neutral`, `test_S2_pause_and_resume_keeps_the_streak`, `test_S2_late_enrollment_weeks_before_do_not_count`, `test_S2_late_enrollment_backfilled_weeks_are_credited_not_counted_in_crew`, `test_S2_open_week_only_goes_up`, `test_S2_pause_resume_from_following_week`, `test_S2_late_enrollment_in_sjaelland_rundt`.

### S3 – Hvor mange jokere

| `joker_policy` | Jokere |
|---|---|
| `per_tour` (Ven Rundt) | 1 for hele turen |
| `per_month` (Sjælland Rundt) | 1 pr. kalendermåned. En måleuge hører til den måned, dens **sidste dag** ligger i (ADR-009) |

Ubrugte jokere overføres ikke.

Sjælland Rundt: januar er seq 1-3, februar seq 4-7 og marts seq 8-11 ("Uge 12 + 13" slutter 31.3).

### S4 – Automatisk brug

Når en uge lukkes, og målet ikke er nået, bruges periodens joker automatisk, hvis den ikke er brugt. Ugen tæller så som målt, og streaken vokser. Hjem viser bagefter `home.notice.joker_took_over`: "Jokeren tog over i sidste uge. Du sejler videre." En forælder ser `…_for` med sejlerens kaldenavn.

**Fortolkning (foreslås som ADR):** Jokeren bruges kun, når der er en streak at beskytte (streak ≥ 1 før ugen). Er streaken 0, gemmes jokeren til senere. Ellers ville en sejler, der starter med 1 pas i første uge, miste sin joker uden at få noget for det.

**Eksempel (`per_month`).** Pas pr. uge i Sjælland Rundt: 2, 0, 0, 2, 1, 0, 2, 2, 0, 2, 0.

| Måned | Hvad sker der |
|---|---|
| Januar | Uge 2 bruger januars joker. I uge 3 er der ingen tilbage → ny streak. |
| Februar | Uge 5 bruger februars joker. Uge 6 → ny streak. |
| Marts | Uge 9 bruger marts' joker. Uge 11 → ny streak. |

Streaken bliver 1, 2, 0, 1, 2, 0, 1, 2, 3, 4, 0.

Test: `test_S3_joker_period_is_month_of_last_day`, `test_S4_joker_once_per_month`, `test_S4_joker_once_per_tour_in_ven_rundt`, `test_S4_joker_only_protects_an_existing_streak`, `test_S4_unused_jokers_do_not_carry_over`, `test_S4_state_from_rows_rebuilds_used_jokers`, `test_S4_joker_notice_after_the_close`.

### S5 – Ny streak og de varige tal

Er en uge ikke målt, og er der ingen joker tilbage, starter streaken forfra (0). UI skriver aldrig "brudt", "tabt" eller lignende. Hjem viser `home.streak.restart` ("Ny streak starter nu").

To tal falder aldrig:
- **Måleuger i alt** (`weeks_total`): uger med `goal_met` på tværs af ture. Jokeruger tæller ikke med, fordi de ikke er trænede uger.
- **Længste streak** (`longest_streak`): den højeste streak, sejleren har haft, på tværs af ture.

Måleuger i alt er det primære tal i UI. *Ændret ved ADR-018:* Hjem viser nu "Træningsdage" og "Uger i træk" som de store tal og måleuger i alt som undertekst. Træningsdage (`active_days_total`) er kun visning, ikke en regel: de påvirker hverken point, streak, joker, besætning eller søkort.

**Eksempel.** Pas pr. uge 2, 0, 0, 2, 2, 2, 0, 2 (`per_month`) giver streak 1, 2, 0, 1, 2, 3, 4, 5. Måleuger i alt er 5, og længste streak er 5.

Test: `test_S5_new_streak_after_missed_week_without_joker`, `test_S5_weeks_total_and_longest_streak`, `test_S5_weeks_total_never_decreases_across_tours`.

### S6 – Spring aldrig to uger over

Mandagsbeskeden efter en uge med 0 pas, uanset joker, er ekstra venlig ("Et mikropas på 3 minutter tæller. Prøv i aften?"). Den sendes af notify (`reminders.py`). Scoring leverer `sailor_week.sessions = 0` for ugen.

### S7 – Overraskelsesmærker

Mærkerne gives lige efter et logget pas (`jobs.award_badges_after_session`, som kalder `badges.badges_for_session`) og ved ugelukningen (`badges.badges_for_week`, som også er et sikkerhedsnet).
- Et mærke gives kun én gang og tages aldrig tilbage, heller ikke når et pas fortrydes.
- Kriterierne sendes aldrig til UI. `/api/badges` giver kun de optjente mærker plus `locked_count`.

| badge_key | Til | Kriterium i koden |
|---|---|---|
| `first_session` | sejler | Første pas |
| `julefart` | sejler | Pas 24.-26.12 |
| `nytaarsfart` | sejler | Pas 31.12 eller 1.1 |
| `ven_rundt`, `sjaelland_rundt` (turens `key` med `_`) | sejler | Mindst ét pas i turen |
| `pilot` | sejler | Familien gav feedback i en pilottur: et ugesvar, en fejlrapport, et slutsvar eller en sjov-score efter et pas. Gives til familiens sejlere, der trænede i turen (ugelukning). |
| `stormvejr` | sejler | Pas i en genstartsuge (Sjælland Rundt: uge 7 = vinterferien) |
| `lang_kurs` / `langtur_3` | sejler | Første lange pas / 3 lange pas i samme tur |
| `comeback` | sejler | Pas efter en måleuge i samme tur med 0 pas, når sejleren har trænet før |
| `med_far_mor` | sejler | Første fællespas med en voksen |
| `solosejler` | sejler | 3 måleuger (på tværs af ture) med mindst ét solopas |
| `egen_kurs` | sejler | Første pas, sejleren selv loggede fra egen enhed: parret barneenhed, eller en ung 15+ på egen konto. Billedkode på delt enhed tæller ikke. |
| `hele_besaetningen` | familie | Alle familiens aktive medlemmer (mindst 2) er med i samme pas |
| `faelles_3` | familie | 3 fællesuger i samme tur |
| `havn_<havn>` | familie | Klubbåden når havnen. Gives til alle familier, der har logget et sejlerpas i etapen (R4) til og med den uge, havnen blev nået. Nøglen er det danske navn uden accenter: `havn_helsingor`, `havn_tuborg_havn`, `havn_kos`. |

**Eksempel.** Ida, Anna og Far træner sammen 24.12, og Ida logger fra sin egen iPad. Ida får `julefart`, `ven_rundt`, `med_far_mor` og `egen_kurs`. Familien Holm får `hele_besaetningen`. `first_session` havde Ida allerede.

Bemærk: `havn_kos` findes i begge ture, men gives kun én gang pr. familie.

Test: `test_S7_*` i `test_scoring_badges.py` og `test_jobs_stats.py`, samt `test_R5_update_chart_live_and_port_badges`.

---

## Job og hvornår de kører

| Job | Hvornår | Hvad |
|---|---|---|
| `jobs.close_due_weeks(c, today)` | **Dagligt** kl. 03:00 | Lukker den seneste afsluttede uge i hver tur, der kører eller lige er slut (8 dages margen). Den kører dagligt, fordi sammenlagte uger ikke altid slutter om søndagen: "Uge 53 + 1" slutter tirsdag 5.1, og Sjælland Rundt slutter onsdag 31.3. |
| `jobs.close_week(c, tour_id, seq)` | Fra ovenstående og knappen "Kør ugelukning nu" | Genberegner uge 1..seq fra passene og skriver `sailor_week`, `family_week`, `crew_week` og `club_progress`, og deler mærker ud. Den er idempotent: `closed_at` fra første kørsel bevares, og søkortet går aldrig baglæns. |
| `jobs.update_chart(c, tour_id, today)` | Dagligt i piloten, og efter hvert pas i en live-tur | R5 inkl. den igangværende uge, plus havnemærker |
| `jobs.run_cleanup(c, today)` | Dagligt | Se næste afsnit |

Hjem læser de lukkede uger fra `sailor_week`. Den igangværende uge regnes live fra `session_log`. Mangler en lukning (fx mandag kl. 02), regnes ugen som lukket efter de samme regler. Derfor viser Hjem altid det samme, som ugelukningen vil gemme.

## Sletning (spec 11.10)

`jobs.run_cleanup` følger domæneuret (`today`), så falsk tid også kan afprøve sletning. Sikkerhedstabellerne følger det rigtige ur (`clock.wall_now`).

| Data | Slettes |
|---|---|
| `feedback` | Når `delete_after` (31.03.2027) er nået |
| `invitation` | 30 dage efter brug eller udløb |
| `notification_log` | Efter 6 måneder |
| Familier uden aktivitet i 12 måneder | Hele familien slettes med cascade. Aktivitet er pas, statusændring, forælder-login eller en barneenhed i brug. `audit_event` får `family_deleted_inactive` uden indhold, så familiens id ikke findes i nogen tabel bagefter. |
| `app_session` | Når den er udløbet |
| `pairing_code` | 1 dag efter udløb |
| `login_attempt` | Efter 1 dag |

Test: `test_jobs_cleanup.py`.
