# Ordbog (domæne)

> Version 1 · 13.12.2026 · Ét begreb = ét navn i kode, UI og docs. Reglerne selv står kun i [scoring.md](scoring.md); her står hvad ordene betyder og hvor de findes i koden.

| Begreb (UI/dansk) | Kode / database | Betydning |
|---|---|---|
| **Tur** | `tour` (`key` = `ven-rundt`, `sjaelland-rundt`) | Et forløb med start- og slutdato, rute og regler. Ture overlapper aldrig (T1). Piloten er "Ven Rundt" 16.12.2026-05.01.2027, derefter "Sjælland Rundt" 10.01-31.03.2027 |
| **Pilot** | `tour.is_pilot` | Tur med feedback og dagligt opdateret søkort. `invite_only` betyder, at kun inviterede kan oprette sig (slået fra for Ven Rundt, ADR-024: alle med en konto er velkomne) |
| **Måleuge** | `tour_week` (`seq` 1, 2, 3 ...) | Turens uge efter T2: korte uger lægges sammen med nabouge, så "Uge 53 + 1" er én måleuge. Et pas hører til den måleuge, dets dato ligger i. Pointtabeller nøgles på `(tour_id, week_seq)`, ikke ISO-uge (ADR-008) |
| **Havneophold** | `tours.mode_for_day` = `harbour_stay` | Dagene mellem to ture (6.-9.1.): Log pas er slået fra, streaks er frosset |
| **Prøvepas** | `tours.mode_for_day` = `before_first_tour` | Et pas logget før den første tur starter (ADR-021). Tæller kun i Træningsdage, aldrig i uge, streak, mærker eller søkort |
| **Sejler** | `participant.kind = 'sailor'` | Klubmedlem (barn under 15 med børnekonto, eller ung 15+), der tæller point. Enheden i score og streak |
| **Voksen** | `participant.kind = 'adult'` | Forælder eller anden voksen. Kan være med i et pas, giver aldrig point |
| **Gæst** | `participant.kind = 'guest'` | Ikke-medlem (fx lillebror), ingen konto, ingen point, uanset alder |
| **Forælder** | `guardian` (`role` = `primary` / `secondary`), principal-type `guardian` | Voksen med SSO-konto, der ejer familien og børnekonti. "Medforælder" er `secondary` |
| **Børnekonto** | `participant.account_type = 'child'` | Sejler under 15, oprettet og ejet af en forælder. Logger ind via parret enhed, aldrig med e-mail |
| **Ung 15+** | `account_type = 'youth'`, principal-type `youth` | Sejler med egen SSO-konto og eget samtykke |
| **Parring** | `pairing_code`, `child_device` | Forælderen viser en 6-cifret kode/QR (10 min, én gang); barnets enhed får en langtidscookie. Enheden kan tilbagekaldes |
| **Familie** | `family` | Husstanden. Alle sejlere i den ser hinanden som prikker, ikke detaljer. En ung, der træner alene, har en familie på én |
| **Pas** | `session_log` | Ét registreret træningspas (A, B, langt, mikro eller bonus). Alle typer tæller som ét pas. Kan fortrydes (soft delete) |
| **Solopas** | `is_joint = false` | Sejleren er alene i passet. Tæller fuldt |
| **Fællespas** | `is_joint = true` | Mindst to fra familien er med. Tæller fuldt for hver sejler; giver ingen ekstra point |
| **Fælles uge** | `family_week.joint_week` | Måleuge med mindst ét fællespas. Kun til familievisning og mærker |
| **Langt pas** | `session_log.kind = 'long'` (+ `long_base` A/B) | Valgfrit pas på ca. 13½ min; tæller som ét almindeligt pas |
| **Træningsdag** | `active_days_total`, `days_trained` i `/api/home` (afledt af `session_log`) | En dato, hvor sejleren var med i mindst ét pas, der ikke er fortrudt. "Træningsdage" på Hjem tæller dem på tværs af ture og kan kun stige (undtagen ved fortrudt fejlregistrering). Kun visning, ingen point og ingen daglig streak (ADR-018) |
| **Træn nu** | `/traen`, `/traen/:kind` (`web/src/screens/train.ts`) | Guidet pas med timer: opvarmning (navngivne trin med animation), stationer med 20 s arbejde og 15 s **skift**, udstrækning (med animation) og "Hvem var med?". Gemmer et almindeligt pas. Tiderne kommer fra `content/pas.json` (min 3, normalt 9, max 13½ min) |
| **Skift** | `format.switch_s`, trin `switch` i `trainSteps.ts` | De 15 s før hver øvelse, hvor man gør sig klar. Skærmen er gul med "SKIFT" og viser næste øvelse. Hedder ikke "pause", for pause er knappen, der stopper timeren |
| **Fokus (pas A/B)** | `pas.A.focus`, `pas.B.focus` i `content/pas.json` | Én linje om, hvad passet træner: A = styrke og udholdenhed til at hænge ud, B = hurtige fødder og balance til slag og bomning. Vises, hvor man vælger mellem A og B |
| **Point** | `sailor_week.points` | `min(pas i ugen, 2)` pr. sejler (R2) |
| **Mål nået (2/2)** | `sailor_week.goal_met` | Mindst 2 pas i måleugen |
| **Streak** | `sailor_week.streak_after` | Antal målte uger i træk (S2). I UI hedder den "Uger i træk" og står ved siden af "Træningsdage"; måleuger i alt står som undertekst (ADR-018) |
| **Måleuger i alt** | afledt af `sailor_week` | Uger med mål nået; jokeruger tæller ikke; falder aldrig; følger med på tværs af ture (ADR-013) |
| **Joker** | `sailor_week.joker_used`, `tour.joker_policy` | Redder streaken efter en misset uge, automatisk. Ven Rundt: 1 pr. tur (`per_tour`). Sjælland Rundt: 1 pr. kalendermåned (`per_month`). Påvirker aldrig besætningsscoren |
| **Pause-uge** | `sailor_week.pause_week` | Uge på pause: hverken bryder eller forlænger streaken (S2) |
| **Besætning** | `crew` (Optimist, Feva, Wayfarer ...) | Hold af sejlere inden for en tur. Sejlere i samme familie kan være i hver sin |
| **Besætningsscore** | `crew_week.score` | `points_sum / (2 × sejlere)`, vises i hele procent rundet til 5 %. `NULL` ("for få sejlere") under `min_crew_sailors` (R3). Ingen placeringsnumre i UI |
| **Etape** | afgrænset af `tour.restart_week_seqs` | Del af turen; besætningsstillingen nulstilles ved genstart (R4) |
| **Genstart** | `restart_week_seqs`, R6 | Ny etape (Sjælland Rundt: uge 7). Stille sejlere inviteres én gang. En ny tur er altid en genstart. Streaks påvirkes ikke |
| **Søkort / klubbåd** | `club_progress`, `route_port` | Klubbens samlede distance i sømil (R5); aldrig baglæns. Havne er pladsholdere, til de er målt |
| **Havn** | `route_port` | Punkt på ruten. Når båden når en havn, får bidragende familier havnemærket |
| **Ekstratur** | R5 | Båden fortsætter forbi målet (Ven: en ekstra runde, Sjælland: ud til Hesselø) |
| **Mærke** | `badge_award`, `badges.py` | Overraskelsesmærke (S7). Kriterier vises ikke i UI. Hos en sejler eller en familie |
| **Ugelukning** | `jobs.close_week` / `close_due_weeks` | Natligt job (03:00), der skriver `sailor_week`, `family_week`, `crew_week`, `club_progress` og mærker. Idempotent |
| **Anker / ankerdag** | `family.anchor1_*`, `anchor2_*` | To faste dage med en hvis-så-sætning ("Onsdag før aftensmaden"). Eneste fritekst i appen (ingen helbredsoplysninger) |
| **Løfte** | `family.pledge_at` | Familiens tilsagn ved oprettelse |
| **Påmindelse** | `reminders.py`, `notification_log` | Push på ankerdagene, højst 2 pr. uge pr. modtager (med valgfri "Lidt hver dag": også andre dage, højst 4 pr. uge, aldrig to dage i træk), aldrig 20:30-08:00 |
| **Mandagsmail** | `reminders.send_monday_email` | Statusmail til familier uden push |
| **Invitation** | `invitation` | Mail med link `/invite/<token>`; pilot (admin importerer e-mails) eller medforælder |
| **Fortryd** | `DELETE /api/sessions/<id>` | Forælder: 7 dage. Den, der loggede: 24 timer (ADR-009) |
| **Falsk tid** | `FAKE_NOW`, `app_setting['fake_now']` | Domæneuret kan flyttes i `local` og `test`; aldrig i produktion |
| **Admin / træner** | roller `admin`, `vinterpas:admin` / `vinterpas:traener` | Fra hovedsitets JWT. Admin styrer ture, invitationer, feedback og jobs. Træner-visningen er endnu ikke bygget |
| **Hovedsitet** | `www.kossejlsport.dk` | Klubbens brugeradministration og login. Vinterpas gemmer kun `user_id` og fornavn |
| **Persona** | `seed.PERSONAS` | En testperson i dev-login (se [testing.md](testing.md)) |

## Roller i koden

| I teksten | `principal.kind` | Bemærkning |
|---|---|---|
| Ikke logget ind | `anon` | |
| Forælder (også admin/træner uden familie) | `guardian` | Uden familie: 409 `needs_onboarding` på familieruter |
| Barn under 15 | `child` | Kun via `vp_device` |
| Ung 15+ | `youth` | |

`is_admin` og `is_trainer` er flag oven på `guardian`/`youth` og gælder højst 1 time efter sidste main-site-login (se [architecture.md](architecture.md)).
