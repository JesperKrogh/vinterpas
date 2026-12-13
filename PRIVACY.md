# Privatliv: DPIA og fortegnelse for KØS Vinterpas

> Version 1 · 13.12.2026 · Udkast til godkendelse i bestyrelsen. Grundlag: spec afsnit 2, 11 og 1b. Teknik: [docs/data-model.md](docs/data-model.md), [docs/architecture.md](docs/architecture.md).
> Skabeloner fra DIF kan bruges som afsæt, men deres "13 år" er forældet; den digitale samtykkealder i Danmark er 15 år.

## 1. Formål og rammer

- **Dataansvarlig:** KØS Sejlsport (bestyrelsen). Driftsansvarlig: Jesper Krogh. Appen kører på klubbens server `feva`; login leveres af klubbens hovedsite.
- **Formål:** At fastholde børn og unge i vintertræning ved at lade familier logge korte hjemmepas, to pas om ugen, og vise fremdrift for klubben (et fælles søkort) og besætningen. Ingen kommerciel brug, ingen annoncer, ingen tredjeparts-analyse, ingen profilering.
- **Behandlingsgrundlag:** Samtykke (GDPR art. 6, stk. 1, litra a). Forælderen samtykker for børn under 15 og accepterer privatlivsteksten (version og tidspunkt gemmes); unge 15+ samtykker selv. Samtykket kan trækkes tilbage ved at slette familien eller kontoen.
- **Hvem:** Familier i klubben (forældre/værger, børn, unge 15+) og trænere/administratorer. Pilot: "Ven Rundt" 16.12.2026-05.01.2027; derefter "Sjælland Rundt".

## 2. Aldersmodel (databeskyttelsesloven § 6, stk. 2)

| Alder | Konto | Samtykke |
|---|---|---|
| Under 15 | Børnekonto, oprettet og ejet af en forælder. Barnet har **ingen e-mail, ingen SSO-konto og ingen selvoprettelse**. Bruger appen alene på en enhed, forælderen har parret (6-cifret engangskode, 10 minutter), via en langtidscookie bundet til barnet | Forælderen. Logges i `audit_event` (`child_consent`) og på barnets række (`consent_at`) |
| 15 og derover | Egen SSO-konto (hovedsitet) og eget samtykke. Forældre ser kun den unges data, hvis den unge har valgt "Bliv i familien" | Den unge selv |
| Ikke-medlemmer (fx lillebror) | Gæst uden konto og uden point, uanset alder | Forælderen opretter dem som deltagere; kun kaldenavn og evt. alder |

Ingen nedre aldersgrænse for medlemmer; øvelserne er designet til 8+, og forælderen vurderer yngre børn. Fødselsår og -måned bruges **kun** til at beregne 15-års-overgangen og vises kun for familien.
Overgangen til egen konto (valg af "Tag min historik med" og "Bliv i familien") er beskrevet i spec 2.4 og er **ikke bygget i MVP**; i dag kan et barn forblive på børnekontoen, og forælderen kan ikke parre nye enheder efter 16-årsdagen.

## 3. Hvilke data, og hvilke ikke

| Gemmes | Gemmes **ikke** |
|---|---|
| `user_id` (uuid fra hovedsitet) og fornavn for forældre/unge | E-mail (kun i en invitation, til 30 dage efter brug/udløb; slås ellers op hos hovedsitet ved afsendelse og gemmes ikke) |
| Kaldenavn (2-20 tegn) og valgt avatar for sejlere | Fulde navne, fuld fødselsdato, adresse, telefon |
| Fødselsår og -måned (børn, unge) | Vægt, højde, puls, skader, sygdom, smerte, testresultater, fitnessscore (art. 9-data) |
| Pas: dato, type, "sjov" 1-3, hvem der var med, hvem der loggede | GPS, billeder, chat, kommentarer, deling udadtil |
| Familiens hvis-så-sætninger (maks. 120 tegn, eneste fritekst; hjælpeteksten advarer mod helbredsoplysninger) | Tredjeparts-cookies, analyse, CDN, Google Fonts (alt hostes selv) |
| Hash af tokens, enheder og parringskoder (aldrig selve værdien) | Børns adgangskoder (findes ikke) |
| Push-endpoint og nøgler (kun hvis en forælder aktivt slår push til) | Indhold af sendte beskeder (`notification_log` har kun kanal, type og tid) |
| Pilotfeedback: valgte svar, tal, fritekst fra voksne/unge (maks. 500 tegn), teknisk kontekst | Feedback fra børn under 15 (de skriver aldrig fritekst); navn eller e-mail på feedback |

## 4. Risici og tiltag

| Risiko | Tiltag |
|---|---|
| **Social sammenligning** mellem børn/familier | Point er pr. sejler; ingen placeringsnumre i UI; andre familier ser aldrig navne, data eller placering, kun besætningsscore for hold med mindst 5 sejlere og klubbens samlede distance (scoren er `NULL` under grænsen); solo og fællespas vægter ens; ingen "brudt streak"-sprog; joker beskytter streaken |
| **Glidning mod helbredsdata** (vægt, skader, præstation i fritekst) | Ingen felter til det; eneste fritekst er hvis-så-sætningen med advarsel; ingen testresultater eller fitnessscore; feedbacktekster ses kun aggregeret/anonymt |
| **Push-tredjeparter** (Apple, Google, Mozilla leverer push) | Standard Web Push med egne VAPID-nøgler, ingen SDK, ingen konto hos tredjepart. Beskeder er generiske og indeholder aldrig børnenavne; TTL 6 timer; push er **slået fra som standard** og kræver forælderens aktive valg; børns enheder kun efter forælderens tilladelse; højst 2 push pr. uge og aldrig om natten/i skoletiden. Tjenesterne ser endpoint og tidspunkter, ikke indhold |
| **Børns adgang** og enhedstyveri | Børns cookie gælder kun Vinterpas, aldrig hovedsitet eller Logbog; forælderen kan tilbagekalde en enhed, og næste kald giver 401; engangskoder med 10 minutters levetid; rate limit på parring |
| **Uvedkommende ser en families data** | Alle ruter er scopet til principalens familie; privatlivstest (pytest og Playwright) leder efter andre familiers navne og id'er i alle svar; CSRF-beskyttelse; `Secure`/`HttpOnly`/`SameSite=Lax`-cookies; CSP uden eksterne kilder |
| **Brud/lækage** (backup, `.env`, log) | Backups krypteret og højst 30 dage; hemmeligheder kun i `deploy/.env` (root); produktion nægter fake-tid og dev-login; opskrift og 72-timers-proces i [runbook-incidents.md](docs/runbook-incidents.md) |
| **Overvågning/profilering** | Ingen profilering, ingen nudging til at dele data; dashboard og pilotstatus viser kun aggregerede tal (ingen data pr. familie) |
| **Afhængighed af hovedsitet** | Egen session (90 dage), så et nedbrud ikke logger forældre ud; ingen e-mail gemt |

Samlet vurdering: Risikoen for de registrerede er **lav til moderat** (børns data, men få og uskyldige datatyper, ingen art. 9-data, ingen deling, korte opbevaringstider). En høj restrisiko, der kræver forudgående høring af Datatilsynet, er ikke identificeret.

## 5. Hvem ser hvad

| Data | Barnet (<15) | Forælder | Ung 15+ | Trænere | Administratorer | Andre familier |
|---|---|---|---|---|---|---|
| Egne pas, uge, streak, mærker | Ja | Ja (for børnene) | Ja (egne) | Kun status "aktiv / stille 1 uge / stille 2+ uger" (visning **ikke bygget endnu**) | Nej (kun tal uden navne) | Nej |
| Søskendes uge | Som prikker | Ja | Som prikker | Nej | Nej | Nej |
| Familiens indstillinger, børns enheder, fødselsår/-måned | Nej | Ja | Egne | Nej | Nej | Nej |
| Besætningens score, klubbens distance | Ja | Ja | Ja | Ja | Ja | Ja, kun aggregeret og kun for hold ≥ 5 sejlere |
| Familiens visningsnavn | Nej | Ja | Nej | Nej | Ja (til besætningsfordeling) | **Aldrig** |
| Invitationers e-mails | Nej | Nej | Nej | Nej | Ja (de har importeret dem) | Nej |
| Pilotfeedback | Nej | Egen | Egen | Nej | Samlet, uden navn/e-mail/familie | Nej |
| Hele databasen | | | | | | Driftsansvarlig (Jesper) har teknisk adgang til serveren |

En ung, der træner selvstændigt, er usynlig for forældre. Forældrene til en ung 15+, der er "i familien", ser, om den unge har trænet.

## 6. Opbevaring

| Data | Slettes |
|---|---|
| Familie, børn, pas, point, mærker | Når familien sletter sig (hård sletning, kaskade; familiens id findes bagefter ikke i nogen tabel), eller automatisk efter **12 måneder uden aktivitet** (dagligt job) |
| Invitationer (med e-mail) | 30 dage efter brug eller udløb |
| `notification_log` | 6 måneder |
| Pilotfeedback | Automatisk 31.03.2027 (`delete_after`) |
| Push-abonnementer | Straks ved svar 404/410, ved fravalg, eller når enheden tilbagekaldes |
| Sessioner, parringskoder, login-forsøg | Ved udløb (sessioner), efter 1 døgn (koder, forsøg) |
| Backups | Krypterede, højst 30 dage |
| `audit_event` (samtykke, eksport, sletning, adminhandlinger; ingen indhold) | Ingen automatisk sletning endnu; **beslut en frist** (se punkt 8) |

Eksport (JSON og CSV) og hård sletning kan familien selv gøre i appen; begge logges uden indhold.

## 7. Linje til klubbens fortegnelse (art. 30)

| Felt | Indhold |
|---|---|
| Behandling | Vinterpas: familieapp til registrering af hjemmetræning (KØS Sejlsport) |
| Dataansvarlig | KØS Sejlsport, [adresse og kontakt udfyldes af bestyrelsen] |
| Formål | Fastholdelse af børn og unge i vintertræning; klubbens fælles fremdrift og besætningsstilling; pilotevaluering |
| Registrerede | Børn og unge medlemmer, forældre/værger, trænere, administratorer |
| Kategorier af oplysninger | Bruger-id og fornavn; kaldenavn, avatar, fødselsår og -måned; træningspas og point; samtykke (version, tid); valgfrit push-abonnement; pilotfeedback. Ingen følsomme oplysninger |
| Modtagere | Ingen udenfor klubben. Underleverandører: hosting på klubbens server; klubbens SMTP-udbyder (mail); push-formidlere (Apple, Google, Mozilla) efter brugerens eget valg, uden personindhold |
| Overførsel til tredjelande | Kun push-endpoints, hvis brugeren slår push til (formidlere kan ligge uden for EU) |
| Sletning | Se punkt 6 |
| Sikkerhed | Adgangsstyring pr. familie, hashede tokens og koder, TLS, CSP, krypterede backups, rate limits, logning uden indhold; se punkt 4 |

## 8. Åbne punkter (kendte huller i dag)

1. `audit_event` har ingen opbevaringsfrist i koden. Foreslået: 24 måneder, i så fald tilføjes den til `run_cleanup`.
2. Trænervisningen ("stille i 2+ uger") og administratorens dashboard efter spec 10 er ikke bygget; når de er, skal tabellen i punkt 5 gennemgås.
3. Overgangen fra børnekonto til egen konto og koblingen af unge til en familie (spec 2.4) er ikke bygget.
4. Webserverens og API'ets access-logfiler indeholder engangs-URL'er (invitations- og afmeldingstokens, parrings-QR). De roterer efter 3 × 10 MB; behandl dem som fortrolige.
5. Backup er beskrevet, men ikke automatiseret i repoet ([docs/operations.md](docs/operations.md)).
6. Databehandleraftaler med SMTP-udbyder og hosting skal bekræftes af bestyrelsen.
7. Privatlivsteksten og børneversionen ("Sådan virker appen") skal kontrolleres på dansk og engelsk før lancering.
