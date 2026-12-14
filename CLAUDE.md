# CLAUDE.md – KØS Vinterpas (familieapp til fastholdelse)

> **Version 9 (13.12.2026):** Login og brugeradministration er konfigurerbar. Produktion skal kunne bruge brugeradministrationen på `test.kossejlsport.dk` (afsnit 0a).
>
> **Version 8 (13.12.2026):** Hver øvelse har "Træner" og "Hvorfor i jollen" i appen og på kortene (afsnit 1d).
>
> **Version 7 (13.12.2026):** Nyt valgfrit "langt pas" på ca. 15 minutter. Det tæller som ét almindeligt pas (afsnit 1c).
>
> **Version 6 (13.12.2026):** Dokumentation er en del af leverancen (afsnit 16): krav, Definition of Done og acceptkriterier.
>
> **Version 5 (13.12.2026):** Ingen nedre aldersgrænse. Alle ungdomsmedlemmer under 15 kan få børnekonto via en forælder. Øvelserne er designet til 8+, og forælderen vurderer yngre børn.
>
> **Version 4 (13.12.2026):** Domæner: `vinterpas.test.kossejlsport.dk` (test) og `vinterpas.kossejlsport.dk` (produktion). Nyt afsnit 15 om lokal test og testmiljø.
>
> **Version 3 (13.12.2026):** To forløb: pilot "Ven Rundt" 16.12.2026-05.01.2027 og hovedforløbet "Sjælland Rundt" 10.01-31.03.2027 (afsnit 1a og 14).
>
> **Version 2 (13.12.2026):** Kontomodel med aldersgrupper. Børn under 15 får en børnekonto via forælderens profil og kan træne alene på egen enhed. Unge 15+ har egen konto. Point, streak og joker regnes nu pr. sejler, og fællespas og solopas tæller ens (afsnit 2, 5, 6, 7, 8 og 11).
>
> Byggespec til Claude Code. Læs hele dokumentet, før du skriver kode. Hvis noget er uklart, så vælg den simpleste løsning, der overholder reglerne i afsnit 7 og 11, og skriv antagelsen i `DECISIONS.md`.

## 0. Kontekst og første opgave

KØS Sejlsport har i forvejen to apps, som er bygget med Claude Code:
- Hovedsitet `www.kossejlsport.dk` (PostgreSQL).
- **Logbog** på `logbog.kossejlsport.dk`, med test på `logbog.test.kossejlsport.dk`. Den hostes på `feva.kossejlsport.dk`.

Hver app har sin egen database. Login og brugere kommer fra klubbens fælles brugeradministration. Hvilken instans Vinterpas bruger, er konfigurerbart (afsnit 0a).

Denne app hedder **KØS Vinterpas**. Den er en **selvstændig app** med egen database og eget PWA-manifest:
- Produktion: `vinterpas.kossejlsport.dk`
- Test: `vinterpas.test.kossejlsport.dk`

## 0a. Login og brugeradministration (konfigurerbar)

**Krav:** Produktionsmiljøet `vinterpas.kossejlsport.dk` skal kunne kobles til brugeradministrationen på **`test.kossejlsport.dk`**, og senere skiftes til `www.kossejlsport.dk` **alene ved at ændre miljøvariabler**, uden kodeændring.

**Hvorfor en delt cookie ikke er nok.** En cookie, som `test.kossejlsport.dk` sætter for sin egen host, kan `vinterpas.kossejlsport.dk` ikke læse. Sætter man den i stedet på `.kossejlsport.dk`, støder test- og produktionscookies sammen. Vinterpas må derfor ikke afhænge af at kunne læse brugeradministrationens cookie direkte.

**Løsning: login via omdirigering og et signeret token.**
1. Bruger trykker "Log ind" i Vinterpas → omdirigeres til `${AUTH_BASE_URL}/login?return_to=https://vinterpas.kossejlsport.dk/auth/callback&state=…`.
2. Brugeren logger ind i brugeradministrationen (eksisterende login, magic link eller adgangskode).
3. Brugeradministrationen sender brugeren tilbage med en **kortlivet, signeret engangskode/token** (fx JWT med `iss`, `aud=vinterpas`, `sub`=bruger-id, e-mail, navn, roller, `exp` ≤ 2 min, `nonce`).
4. Vinterpas verificerer signaturen med brugeradministrationens offentlige nøgle (`${AUTH_JWKS_URL}` eller nøgle i env), tjekker `iss`, `aud`, `exp`, `state`/`nonce`, og opretter **sin egen session** med en host-only cookie på `vinterpas.kossejlsport.dk` (`Secure`, `HttpOnly`, `SameSite=Lax`, 90 dage rullende).
5. Log ud i Vinterpas sletter Vinterpas-sessionen og kan omdirigere til `${AUTH_BASE_URL}/logout`.

Hvis brugeradministrationen allerede kan OpenID Connect, så brug standard OIDC (authorization code + PKCE) i stedet for et eget token-format. Det skal Claude Code afgøre i første opgave.

**Miljøvariabler**

| Variabel | Produktion (nu) | Produktion (senere) | Test | Lokal |
|---|---|---|---|---|
| `AUTH_MODE` | `remote` | `remote` | `remote` | `dev` (dev-login, ingen netværk) |
| `AUTH_BASE_URL` | `https://test.kossejlsport.dk` | `https://www.kossejlsport.dk` | `https://test.kossejlsport.dk` | – |
| `AUTH_ISSUER` | samme som base-URL | samme som base-URL | samme som base-URL | – |
| `AUTH_JWKS_URL` / `AUTH_PUBLIC_KEY` | fra brugeradministrationen | fra brugeradministrationen | fra brugeradministrationen | – |
| `AUTH_AUDIENCE` | `vinterpas` | `vinterpas` | `vinterpas-test` | – |
| `USERS_API_URL` + `USERS_API_TOKEN` | API til opslag af brugere, roller og trænerflag | | | seed |

**Brugere, roller og invitationer**
- Vinterpas gemmer kun brugeradministrationens bruger-id (`user_id`) og fornavn. E-mail hentes ved behov via `USERS_API_URL` og gemmes kun i invitationer (slettes efter 30 dage).
- Roller (`admin`, `trainer`) og trænerflag hentes fra brugeradministrationen ved login og caches højst 1 time.
- Invitationer: Hvis brugeradministrationen kan oprette brugere via API, så opretter Vinterpas forælderen dér og sender magic link. Ellers sender Vinterpas sit eget magic link, og forælderen kobles til en bruger i brugeradministrationen ved første login (matchet på e-mail).
- Børnekonti (under 15) ligger **kun i Vinterpas** og berøres ikke af brugeradministrationen.

**Krav til brugeradministrationen på `test.kossejlsport.dk`.** Hvis den mangler noget af nedenstående, skal Claude Code tilføje det dér som en lille, separat ændring (eget PR i det repo):
- et login-endpoint med `return_to` på en **whitelist** (kun `https://vinterpas.kossejlsport.dk/…` og `https://vinterpas.test.kossejlsport.dk/…`),
- udstedelse af det signerede token (eller OIDC), med nøglepar, hvor den private nøgle kun findes på brugeradministrationens server,
- et skrivebeskyttet bruger-API med service-token til opslag af e-mail, navn og roller.

**Risici ved at produktion bruger et testmiljø** (skal stå i `DECISIONS.md` og `docs/operations.md`):
- Nulstilles eller ændres databasen på `test.kossejlsport.dk`, mister forældre adgangen. Testmiljøets brugerdata må derfor ikke nulstilles, så længe Vinterpas peger derhen, og de skal tages med i backup.
- Er `test.kossejlsport.dk` nede, kan forældre ikke logge ind på ny. Eksisterende Vinterpas-sessioner og børnenes enheder virker videre, fordi Vinterpas har sin egen session.
- Dev-login og `FAKE_NOW` må aldrig være slået til i brugeradministrationen, så længe produktion stoler på den.
- Skift til `www.kossejlsport.dk`: Brugere matches på bruger-id, hvis id'erne er de samme i begge miljøer, ellers på e-mail. Lav et migrationsscript (`make remap-users`) og test det på testmiljøet først.

**Første opgave:** Undersøg Logbogs kodebase **og brugeradministrationen på `test.kossejlsport.dk`** (hvordan login, sessioner og brugere er bygget, og om den kan OIDC eller token-udstedelse). Det gælder stack, auth-middleware, cookie-/SSO-validering, delte brugere, deploy-opsætning, i18n-mønster og CI. **Genbrug de samme mønstre og den samme stack.** Opfind ikke ny infrastruktur. Opsummér det, du fandt, i `DECISIONS.md`, før du bygger.

## 1. Formål

Appen skal hjælpe klubbens ungdomssejlere (primært under 15, øvelserne er designet til 8 år og opefter) og deres familier med at holde fast i en hjemmerutine, både når de træner sammen og når sejleren træner alene. Rutinen er 2 pas om ugen på 5-10 minutter (pas A, pas B, mikropas eller bonusleg). Den kører i to forløb ("ture"), se afsnit 1a.

**Succeskriteriet er fastholdelse.** Det handler ikke om præstation. Appen måler kun, *om* familien trænede, aldrig *hvor godt*.

Appen skal kunne fem ting:
- gøre det let at logge et pas (ét tryk),
- tilgive fravær (joker, ugestreak, ingen skam),
- give let, kollektiv konkurrence (besætninger og klubbens fælles tur på søkortet),
- minde forælderen om passene,
- give klubben tal for fastholdelse.

> **Note (ADR-018, 14.12.2026):** Appen er også en træningsguide. Hjem er "I dag" med dagens forslag og **Træn nu** (guidet pas med timer). Tiden vises som **min 3, normalt 9, max 13½ min** (mikropas / A-B 2 runder / langt pas; rettet ved ADR-019), og "Træningsdage" (dage med mindst ét pas, kan kun stige) giver en grund til at kigge ind hver dag. Ugemålet er stadig 2 pas, og scoringen (afsnit 6-7) er uændret.

Træningsindholdet ligger fast og indsættes som statisk indhold: titler, PDF-links og video-URL'er for pas A og B.

## 1a. Forløb: Ven Rundt (pilot) og Sjælland Rundt

Appen har **ture** i stedet for én sæson. Hver tur har sin egen rute på søkortet, egne datoer, egne besætningsetaper og egne havne-mærker. Konti, familier, børnekonti og enheder overlever fra tur til tur.

| | **Ven Rundt** (pilot) | **Sjælland Rundt** |
|---|---|---|
| Datoer | ons 16.12.2026 – tir 05.01.2027 | søn 10.01.2027 – ons 31.03.2027 |
| Formål | Teste opsætningen med få familier og samle input | Hele ungdomsafdelingen |
| Deltagere | 5-10 inviterede pilotfamilier (gerne trænernes egne + 2-3 "almindelige"). *ADR-024: alle med en konto kan dog oprette sig; invitation er ikke et krav* | Alle familier og unge 15+ med en konto (invitationer er en hjælp, ikke et krav, ADR-024) |
| Måleuger (se regel T2) | uge 51 (ons-søn), 52, 53+1 → **3 måleuger** | uge 2 (inkl. søn 10.1), 3-11, 12+13 → **11 måleuger** |
| Rute | KØS → Ven → rundt om Ven → KØS. `route_total_nm` måles på søkort og indtastes af admin | KØS → nord om Sjælland gennem Øresund, Kattegat, Storebælt, Smålandsfarvandet, Østersøen/Køge Bugt → KØS. Distancen måles på søkort |
| Havne (forslag, admin kan rette) | Tuborg Havn, Kyrkbacken (Ven), Bäckviken (Ven), KØS | Helsingør, Gilleleje, Hundested, Odden, Kalundborg, Korsør, Vordingborg, Rødvig, Køge, KØS |
| Besætningskonkurrence | **Fra**. Kun klubbens fælles tur. For få sejlere til at vise scores (R3) | Til fra uge 3. Etaper: uge 2-6 og uge 7-12 (genstart i uge 7 = vinterferien) |
| Push | Til (det er en del af testen) | Til |
| Feedback i appen | **Til** (afsnit 1b) | Kun slut-spørgeskema |

**T1 – Datoer styrer.** En tur har `start_date` og `end_date`. Pas kan kun logges med en `performed_on` inden for en aktiv tur. Mellem turene (6.-9. januar) er appen i **havneophold**: Hjem viser "Havneophold – Sjælland Rundt starter søndag 10. januar", Log pas er slået fra, og streaks er frosset (de hverken stiger eller falder).

> **Note (ADR-021, 14.12.2026):** Før den **første** tur (før Ven Rundt starter) er Træn nu og Log pas åbne som **prøvepas**: de gemmes som almindelige pas, tæller i "Træningsdage", men giver ingen point, streak, joker, mærker, sømil eller besætningsscore, og Hjem viser kortet "Prøveperiode". Havneophold mellem ture og tiden efter sidste tur er uændret lukket. Påmindelser sendes stadig kun inden for en tur.

**T2 – Korte uger.** En ISO-uge, der har færre end 4 dage inden for turen, lægges sammen med nabougen inden for samme tur, så den ikke bliver urimelig svær:
- Ven Rundt: uge 1/2027 (man-tir 4.-5.1) lægges sammen med uge 53/2026 → én måleuge på 9 dage.
- Sjælland Rundt: søn 10.1 (uge 1) lægges til uge 2; uge 13 (man-ons 29.-31.3) lægges sammen med uge 12 → én måleuge på 10 dage.
- Uge 51/2026 (ons-søn, 5 dage) er sin egen måleuge.
Implementér det som en tabel `tour_week` (se datamodel), som `scoring` altid slår op i. Hardkod ingen ugenumre.

**T3 – Hvad følger med fra Ven til Sjælland.**
- Konti, familier, sejlere, enheder, billedkoder og push-subscriptions.
- Mærker, inkl. et turmærke "Ven Rundt" til alle, der loggede mindst ét pas.
- Personlige tal "ture i alt" og "måleuger i alt" (falder aldrig).
- **Ikke** med: streak (starter på 0 ved ny tur, med teksten "Ny tur – ny streak"), jokere, besætningsetaper og søkortets position.

**T4 – Jul og nytår i piloten.** Uge 52-53 er juleferie. Pilotens mål er stadig 2 pas pr. måleuge, men jokeren gælder pr. tur (1 joker i Ven Rundt, 1 pr. kalendermåned i Sjælland Rundt), så en enkelt juleuge uden pas ikke koster streaken.

## 1b. Pilotfeedback (kun Ven Rundt)

Formålet med Ven Rundt er at finde fejl og friktion, før alle kommer med. Byg derfor:

1. **Ét-tryks-feedback efter hvert loggede pas** (alle roller, også børn): "Hvordan var det?" med tre ikoner (😃 🙂 😕). Valgfrit, kan springes over. Gemmes i `session_log.fun`, så det er samme felt som før.
2. **Ugentligt spørgsmål til voksne og unge 15+** (søndag aften i appen, én gang): "Hvad var det sværeste i denne uge?" med faste valg (fandt ikke tid / glemte det / barnet ville ikke / appen drillede / for nemt / for svært / ingenting) og et **valgfrit** fritekstfelt (maks. 280 tegn) med hjælpeteksten "Skriv om appen og rutinen – ikke om helbred eller skader".
3. **Fejlknap** "Noget virker ikke" i menuen (voksne og unge 15+): fritekst (maks. 500 tegn) plus automatisk teknisk kontekst (app-version, browser, OS, om den kører standalone, sidste skærm). Ingen skærmbilleder.
4. **Slutspørgeskema** 4.-6. januar til voksne: 6 spørgsmål (1-5-skala) om onboarding, Log pas, påmindelser, børnekonto/parring, søkortet og "vil I fortsætte på Sjælland Rundt?" + én fritekst.
5. **Børn under 15 skriver aldrig fritekst.** De har kun ikon-feedbacken.
6. Feedback gemmes i en separat tabel `feedback`, kan eksporteres til CSV af admin, og **slettes automatisk 31.03.2027**.
7. Admin har en enkel side "Pilotstatus": antal pilotfamilier, aktivering (konto → første pas), andel med parret barneenhed, andel med push, fejlrapporter og de seneste feedbacksvar.
8. Feature flags pr. tur i `tour.features` (jsonb), fx `{"crews":false,"feedback":true,"picture_code":true}`, så funktioner kan slås til og fra uden deploy.

## 1c. Pastyper og indhold

| Type | Varighed | Indhold | Tæller som |
|---|---|---|---|
| **A** "Hæng ud og hold kursen" | ca. 5½ min (1 runde) / 9 min (2 runder) | Opvarmning 60 s (3 trin med animation), 6 stationer × (15 s skift + 20 s arbejde), udstrækning 60 s (med animation). Fokus: styrke og udholdenhed til at hænge ud | 1 pas |
| **B** "Slag og bomning" | ca. 5½ / 9 min | Som A, med egen opvarmning og udstrækning. Fokus: hurtige fødder og balance til slag og bomning | 1 pas |
| **Langt pas** (valgfrit) | ca. 13½ min | Enten **3 runder** af A eller B (opvarmning og udstrækning 90 s), eller **2 runder + 5 minutters sejlerleg** (knobløb, port/styrbord, trillebør-stafet) | **1 pas** – samme som A/B |
| **Mikropas** | 3 min: 3 × (15 s skift + 45 s) | 3 valgfrie stationer | 1 pas |
| **Bonus** | valgfri | Leg eller familieudgave | 1 pas |

- *Opdateret ved ADR-019 (14.12.2026):* 20 s arbejde + 15 s skift i stedet for 20/20. Under skiftet er skærmen gul med "SKIFT" og viser næste øvelse. Hver øvelse, også opvarmning og udstrækning, har en animation i det rigtige tempo (`assets/animations/`, `make animations`). Tiderne ligger i `content/pas.json` (`format`, `types.*.minutes`, `time_summary`), og `trainSteps.ts` skal give præcis de samme summer.
- **Standard er 9 minutter** (oprindeligt 10). Det lange pas er et tilbud til dem, der har lyst og tid. Det giver ingen ekstra point, så ingen føler sig presset til at træne længere, og fastholdelsen ikke kommer under pres.
- Det lange pas giver dog mærket `lang_kurs` første gang og `langtur_3` efter 3 lange pas.
- I Ven Rundt anbefales: uge 51 1 runde (lær øvelserne), uge 52 familieudgave eller mikropas, uge 53+1 2 runder. Det lange pas er synligt fra uge 53+1.
- Pasindholdet (titler, stationer, tider, video-links) ligger som data i `content/pas.json` med da/en-tekster, så det kan ændres uden kodeændring.

## 1d. Hvorfor øvelsen er god til sejlads

Hver øvelse vises i appen (Øvelser-skærmen og når man trykker på en station) og på øvelseskortene med to korte linjer:
- **Træner:** hvilke muskler eller evner, med almindelige ord.
- **Hvorfor i jollen:** den sejlersituation, øvelsen hjælper på. Maks. ca. 20 ord, skrevet så en 10-årig forstår det.

Teksterne ligger i `content/pas.json` (felterne `trains_da/en` og `why_da/en`), så trænerne kan rette dem uden kodeændring. Startteksterne er:

| Øvelse | Træner | Hvorfor i jollen |
|---|---|---|
| **Træstammen** (stillesid) | Forlår og baller, at holde ud | Når du hænger ud, er det forlårene, der bærer dig. Jo længere du kan holde, jo længere holder du båden flad. |
| **Planke** | Mave og hele kroppen som én stiv enhed | En stiv krop flytter vægten længere ud over kanten, så du får mere ud af at hænge. |
| **Bro** | Baller og baglår | Modvægt til de stærke forlår fra hængningen. Det beskytter knæene og ryggen, også når du løfter jollen. |
| **Armstrækninger** | Bryst, skuldre og arme | Giver kræfter til at trække skødet hjem og holde det i pustene. |
| **Sidehop over linje** | Hurtige fødder og koordination | Ved slag og rulleslag skal du hurtigt og præcist fra den ene side til den anden uden at miste balancen. |
| **Superman** | Lænd og ryg | En stærk lænd tåler mange minutters hængning og at bære og løfte båden på land. |
| **T-stand** | Balance på ét ben og kontrol i hoften | Båden bevæger sig hele tiden. God balance gør, at du står og bevæger dig sikkert i den. |
| **Baglæns udfald** | Ben, balance og knæstyring | Når du rejser dig og flytter dig i båden, skal benene bære dig stabilt, også i bølger. |
| **Sideplanke** | Siden af maven og hoften | Holder kroppen lige ud over siden, når du hænger, så du ikke "knækker" i hoften. |
| **Bird dog** | Ryg, mave og samarbejde mellem arm og ben | Lærer kroppen at holde ryggen stabil, mens arme og ben arbejder hver for sig, som når du styrer og skøder samtidig. |
| **Bjørnekravl** | Skuldre, mave og koordination | Du skal bevæge dig lavt og hurtigt under bommen ved slag og bomning. |
| **Hurtige sideskridt** | Fodarbejde og at skifte retning | Hurtige, lave skridt fra side til side er præcis, hvad du gør i en vending. |
| **Opvarmning** | Puls og bevægelige led | Varme muskler bevæger sig bedre og bliver sjældnere skadet. |
| **Udstrækning** | Bevægelighed i hofte, forlår og ryg | Hængning gør hofte og forlår stramme. Udstrækning hjælper dig til at sidde og bevæge dig frit i båden. |
| **Partnerøvelser** | Det samme som soloøvelsen + samarbejde | Sejlads er samarbejde med båden, vejret og hinanden. Det er sjovere at træne sammen. |

- Koblingen mellem øvelse og sejlads bygger på de tidligere rapporter (Bojsen-Møller m.fl. om hængning, koordinationstestene hos Optimistsejlere og Dansk Sejlunions materiale). Formuleringerne er afledte og bør læses igennem af en træner før tryk.
- Skærmen for en station viser: navn, tegning (start og slut), "Sådan gør du", **Træner**, **Hvorfor i jollen**, lettere/sværere og evt. video.

## 2. Brugerroller og kontomodel

### 2.1 Princippet: "alene eller sammen – det tæller lige meget"

Hver **sejler** (barn eller ung) har sin egen uge, streak og sine egne mærker. Et pas tæller for alle, der var med:
- **Solopas:** Sejleren træner alene. Det tæller fuldt for sejleren.
- **Fællespas:** To eller flere fra samme familie træner sammen. Det tæller fuldt for *hver* deltager og markerer familiens uge som en "fælles uge".

Der er ingen pointbonus for fællespas og intet minus for solopas. Ellers ville børn, hvis forældre ikke kan være med, blive straffet. Fællesskabet belønnes med mærker og familievisningen, ikke med point.

### 2.2 Roller

| Rolle | Hvem | Login | Må |
|---|---|---|---|
| `guardian` | Forælder eller værge, 18+ | Fælles SSO-konto (magic link) | Oprette familien, oprette og styre børnekonti (under 15), logge solo- og fællespas, se hele familiens data, styre påmindelser, eksportere og slette |
| `child` | Barn under 15 år | **Ingen e-mail og ingen SSO.** Børnekonto oprettet og ejet af en forælder. Logger ind via parring eller billedkode (2.3) | Logge egne pas (solo) og markere familiemedlemmer som med (fællespas), se egen uge og streak, familievisning, besætning, søkort, egne mærker og øvelser |
| `youth` | Ung 15+ | Egen SSO-konto og eget samtykke | Som `child`, plus egne indstillinger, egen eksport og sletning. Vælger selv, om de vil være koblet til en familie (2.4) |
| `adult_participant` | Voksen uden konto, fx "Far" | Ingen | Kan markeres som med i et fællespas. Har ingen egen visning |
| `trainer` | Træner (SSO med trænerflag) | SSO | Se tildelte besætninger: sejlerens kaldenavn og status *aktiv / stille 1 uge / stille 2+ uger*. Kan ikke redigere |
| `admin` | 2-3 i bestyrelsen | SSO | Sæson, besætninger, invitationer, rute, mærker, dashboard, slettejob |

**Ingen nedre aldersgrænse.** Ethvert ungdomsmedlem under 15 kan få en børnekonto. Øvelserne er designet til 8 år og opefter; for yngre børn viser appen ved oprettelsen: "Øvelserne er lavet til 8 år og opefter. Du vurderer selv, hvad dit barn kan være med til." Søskende og andre, der **ikke er medlemmer** af klubben, kan uanset alder kun tilføjes som deltagere uden konto og uden point (kind `guest`).

### 2.3 Børnekonti under 15 år (oprettes via forælderens profil)

Juridisk grundlag: Barnet er under den digitale samtykkealder på 15 år (databeskyttelseslovens § 6, stk. 2). Forælderen giver samtykke og ejer kontoen. Barnet kan bruge appen **alene, på egen enhed**, uden at forælderen er til stede.

**Oprettelse.** Forælderen opretter barnet under Indstillinger → Familie → "Tilføj sejler" med:
- kaldenavn (2-20 tegn, ikke fulde navn),
- avatar fra et fast sæt,
- fødselsår og -måned (bruges kun til at beregne 15-års-overgangen),
- besætning (forudvalgt: familiens).

Forælderen godkender samtykket på barnets vegne (logges i `audit_event`). Barnet ser en børnevenlig velkomst, første gang det logger ind ("Sådan virker appen – din forælder og din træner kan se, om du har trænet").

**To loginmetoder, begge styret af forælderen:**
1. **Parring af egen enhed (standard).** Forælderen trykker "Giv [kaldenavn] appen på sin egen telefon/tablet". Appen viser en QR-kode og en 6-cifret kode, som er gyldige i 10 minutter og kun kan bruges én gang. Barnet åbner `vinterpas.kossejlsport.dk/barn` på sin enhed og scanner eller taster koden. Enheden får et langtidsholdbart device-token (cookie `HttpOnly`, `Secure`, 180 dage rullende), der kun giver adgang til barnets konto. Barnet skal ikke huske noget.
2. **Billedkode på delt enhed (valgfri).** Til familiens fælles iPad: Forælderen vælger en billedkode på 4 billeder (fx bøje, måge, anker, sæl) til barnet. På den delte enhed vælger barnet sin avatar og trykker sin billedkode. Rate-limit: 5 forkerte forsøg giver 15 minutters spærring og besked til forælderen.

**Forælderens kontrol.**
- Se og tilbagekalde barnets enheder (liste med "Ida's iPad, parret 3. jan").
- Slå barnets egne påmindelser til eller fra pr. enhed (standard: fra).
- Sætte barnet på pause, fjerne barnet, eksportere barnets data.
- Se barnets pas og fortryde fejlregistreringer.

**Barnet kan ikke:** ændre sit kaldenavn eller sin avatar uden forælderen, slå push til selv, se eller ændre familiens indstillinger, invitere andre, slette data eller se andre familier.

### 2.4 Unge 15+ (egen konto)

**Ny ung sejler:** Klubben inviterer unge medlemmer på 15+ direkte på deres egen e-mail fra medlemssystemet, eller den unge opretter sig med sin SSO-konto. Den unge accepterer selv privatlivsteksten.

**Overgang fra børnekonto, når barnet fylder 15:**
- Fra den første dag i måneden efter 15-årsmåneden viser appen både barnet og forælderen: "Du kan nu få din egen konto".
- Forælderen (eller klubben) sender en invitation til den e-mail, den unge selv bruger. Den unge logger ind med magic link og bekræfter selv.
- Den unge vælger: **"Tag min historik med"** (streak, måleuger i alt og mærker flyttes til den nye konto) eller "Start forfra".
- Den unge vælger: **"Bliv i familien"** (forældrene ser fortsat, om den unge har trænet, og fællespas virker som før) eller "Træn selvstændigt" (den unge bliver sin egen husstand, og forældrene ser intet).
- Når den unge har bekræftet, mister forælderen retten til at redigere den unges konto, og børnekontoens device-tokens og billedkode slettes.
- Der er ingen tvungen overgang. En 15-16-årig kan fortsætte på børnekontoen, indtil vedkommende selv vælger at skifte. Forælderen kan dog ikke længere tilføje nye enheder efter 16-årsdagen; så skal den unge have egen konto.

**Kobling af en ung 15+ til en familie** kræver accept fra begge: Forælderen inviterer, og den unge accepterer (eller omvendt). Den unge kan til enhver tid forlade familien.

### 2.5 Hvem ser hvad

| Data | Barnet selv | Forælder | Ung 15+ i familien | Træner | Andre familier |
|---|---|---|---|---|---|
| Egne pas, uge, streak, mærker | ✓ | ✓ (børn) | ✓ (egne) | Kun status | – |
| Søskendes uge (prikker, ikke detaljer) | ✓ | ✓ | ✓ | – | – |
| Familiens fællesuger | ✓ | ✓ | ✓ | – | – |
| Besætningens score og søkort | ✓ | ✓ | ✓ | ✓ | ✓ (kun aggregeret) |
| Den unges data, når den unge træner selvstændigt | – | – | ✓ | Kun status | – |

## 3. User stories (MVP)

1. Som forælder modtager jeg en invitationsmail fra klubben (til den e-mail, der står i medlemssystemet). Jeg klikker på et magic link og har derefter en konto. Hvis jeg allerede har en SSO-konto, bliver den genbrugt.
2. Som forælder accepterer jeg privatlivsteksten og afgiver familiens løfte: "Vi tager 2 pas om ugen til standerhejsning". Jeg vælger to ankerdage og skriver to hvis-så-sætninger, fx "Tirsdag, når opvasken er sat over".
3. Som forælder opretter jeg 1-4 børneprofiler med kaldenavn, en avatar fra et fast sæt og fødselsår. Jeg kan tilføje mig selv og andre voksne som deltagere uden konto, fx "Far" eller "Mor".
4. Som forælder kan jeg invitere den anden forælder til samme familie.
5. Som forælder logger jeg et pas med ét tryk: type (A/B/langt/mikro/bonus), deltagere (forudvalgt: alle), dato (forudvalgt: i dag, højst 7 dage tilbage) og en valgfri "sjov-score" (1-3). Det virker også offline.
6. Som familie ser vi "Denne uge 1/2", vores ugestreak, måleuger i alt, om jokeren er tilgængelig, vores besætnings score og klubbens båd på søkortet.
7. Som familie bliver vi fejret, når ugen når 2 pas, og når vi får et overraskelsesmærke.
8. Som forælder får jeg højst én påmindelse på hver af mine ankerdage og ingen, hvis vi allerede har trænet. Familier uden push får en ugentlig e-mail om mandagen.
9. Som forælder på iPhone får jeg en illustreret guide til "Del → Føj til hjemmeskærm". Først derefter tilbydes knappen "Slå påmindelser til".
10. Som forælder kan jeg skifte sprog mellem dansk og engelsk.
11. Som forælder kan jeg sætte familien på pause eller melde den ud, eksportere alle data (JSON og CSV) og slette familien helt.
12. Som træner ser jeg, hvilke af mine familier der har været stille i 2 uger eller mere, så jeg kan tale med dem personligt.
13. Som admin opretter jeg en tur (datoer, måleuger, feature flags), besætninger og rute. Jeg importerer forældre-e-mails fra en CSV, sender invitationer og ser dashboardet over fastholdelse.
14. Familier, der tilmelder sig Sjælland Rundt sent, kan taste pas fra papir ind. Det er en undtagelse fra reglen om højst 7 dage tilbage: Indtil `tour.backfill_until` (standard: turstart + 14 dage) kan man vælge datoer tilbage til turstart.
15. Som forælder opretter jeg en børnekonto til mit barn under 15 år og parrer barnets egen telefon eller tablet med en QR-kode, så barnet kan logge pas alene.
16. Som barn (under 15) åbner jeg appen på min egen enhed uden kode, ser "Min uge 1/2" og logger et solopas med ét tryk. Hvis far var med, trykker jeg på hans avatar, og så bliver det et fællespas.
17. Som barn på familiens delte iPad vælger jeg min avatar og trykker min billedkode.
18. Som forælder ser jeg alle familiens sejlere på Hjem: hvem der har trænet i ugen, alene eller sammen, og familiens fællesuger.
19. Som forælder kan jeg se og tilbagekalde mit barns parrede enheder og slå barnets egne påmindelser til eller fra.
20. Som barn, der er fyldt 15, får jeg tilbudt min egen konto. Jeg vælger selv, om jeg tager min historik med, og om jeg bliver i familien.
21. Som ung på 15+ kan jeg tilmelde mig direkte med min egen e-mail og træne selvstændigt uden at være koblet til en familie.
22. Som pilotforælder giver jeg feedback med ét tryk efter et pas, svarer på ét ugentligt spørgsmål og kan melde en fejl fra menuen.
23. Som sejler ser jeg mellem turene "Havneophold" med datoen for næste tur, og mine mærker og ture i alt følger med til den næste tur.

## 4. Skærmbilleder (beskrevet)

Gælder alle skærme: mobile first, store trykflader på mindst 48 px og høj kontrast. Der er ingen røde kryds, intet ordet "brudt" og ingen nedtællinger.

1. **Velkomst/onboarding** (4 trin med prikker):
   1. Kort forklaring.
   2. Privatlivstekst med en "Læs børneversionen"-fold-ud, og knappen "Accepter".
   3. Løfte og ankerdage med hvis-så-sætninger.
   4. Børn og deltagere.

   Til sidst vises: "I sejler med i besætning **Wayfarer**".
2. **Installationsguide** vises kun på iOS, når appen ikke kører standalone. Den består af tre tegnede trin og knappen "Det har jeg gjort". På Android bruges `beforeinstallprompt`, hvis den findes.
3. **Hjem ("Denne uge")** for forælderen. *Opdateret ved ADR-018:* Øverst står et **"I dag"-kort** for den valgte sejler: dagens pas (A, ellers B; mikropas eller hviledag, når ugen er hjemme), tidschips 3 / 5½ / 9 / 13½ min (ADR-019), knappen **Træn nu** og linket "Har I trænet? Log det" (Log pas-arket). Derunder ugens dage som prikker, mindre bøjer og tre tal: **Træningsdage**, **Uger i træk** (med længste og måleuger i alt som undertekst) og **Joker**. Den oprindelige beskrivelse: Øverst en række med én lille bøje-indikator pr. sejler i familien (0/2, 1/2, 2/2) og familiens antal fællesuger. Derunder, fra top til bund:
   - To store bøjer, der fyldes ("1 af 2 pas").
   - Den store knap **Log pas**.
   - Tre små kort: "Streak: 5 uger", "Sæsonuger: 7", "Joker: klar i december ✓".
   - Et mini-søkort med klubbens båd og "Næste havn: Helsingør om 14 sm".
   - Besætningsbjælken "Wayfarer: 70 % på vandet i denne uge".
   - Linjen "Ugens knob/bonusleg" (statisk tekst pr. uge).
4. **Log pas** er et bottom sheet med:
   - Fem store typeknapper (A, B, langt pas, mikro, bonus). "Langt pas" er mindre fremhævet end A og B.
   - Deltagernes avatarer som toggles.
   - En datovælger.
   - Tre smileys (valgfrit).
   - Knappen "Gem".

   Når man gemmer, kommer en fejringsanimation: en båd, der skyder fart. Ved 2/2 kommer en ekstra fejring.
5. **Søkort** viser den aktive turs rute (Ven Rundt eller Sjælland Rundt) som SVG med havne-milepæle og klubbens samlede distance. Familiens eget bidrag vises kun for familien ("I har givet 18 sm"). Andre familier vises ikke.
6. **Besætninger** viser én bjælke pr. besætning for den aktuelle uge og et gennemsnit for etapen. Der vises ingen familienavne og ingen nummererede placeringer. Familiens egen besætning er fremhævet.
7. **Mærker** viser familiens mærker. Mærker, man ikke har fået endnu, vises som "?" uden kriterier.
8. **Øvelser** viser pas A og B med links til PDF'en med øvelseskort og til videoer. QR-koderne på papiret peger hertil (`/pas/a`, `/pas/b`). *Note (ADR-019):* A og B viser hver en fokuslinje, og hvor man vælger mellem dem (langt pas, mikropas, Log pas "Bygger på"), vises to kort med fokus og øvelsernes navne. Pas-siden viser opvarmningens og udstrækningens trin med animation. **Træn nu** tæller ned i hvert trin; det er en timer til øvelsen, ikke en nedtælling til en deadline, så reglen ovenfor om "ingen nedtællinger" gælder stadig. Sprogvalget huskes på enheden (`vp_locale`-cookie), også efter login og reload.
9. **Indstillinger**:
   - Sprog.
   - Påmindelser: til/fra, ankerdage og tidspunkt.
   - Inviter medforælder.
   - Deltagere.
   - Pause/udmeld.
   - Eksport.
   - Slet familie, med en bekræftelse, hvor man skal skrive familiens navn.
   - Privatlivstekst.
10. **Træner** viser en liste over tildelte familier med status (aktiv / stille 1 uge / stille 2+ uger) og ugens andel aktive pr. besætning. Træneren ser ingen pas-detaljer ud over antallet pr. uge.
11. **Admin**:
    - Sæson (datoer, genstartsuger, mål for deltagelse).
    - Besætninger og tildeling (automatisk fordeling, så besætningerne er lige store, plus manuel flytning).
    - CSV-import af invitationer og status på invitationerne.
    - Rute (havne og sømil).
    - Mærker.
    - Ugens tekst.
    - Dashboard (afsnit 10).
    - Slettejob.
12. **Barnets Hjem ("Min uge")** – samme stil som familiens Hjem, men med barnets egne to bøjer, egen streak og måleuger i alt, store "Log pas"-knap, en række med familiens avatarer (prik = har trænet i ugen) og besætningsbjælken. Ingen indstillinger ud over sprog.
13. **Barnets Log pas** – fem typeknapper (som forælderens). Barnet er forvalgt. Familiens andre medlemmer vises som avatarer, der kan slås til ("Var nogen med?"). Gem med én knap.
14. **Barne-login** (`/barn`) – to faner: "Scan kode" (kamera/QR eller 6 cifre) og "Delt enhed" (avatar → billedkode).
15. **Familie → Sejlere** (forælder) – liste over sejlere med kaldenavn, alder, enheder, påmindelser og knappen "Giv appen på egen enhed". Ved 15+ vises "Tilbyd egen konto".
16. **Overgang til egen konto** (ung) – to valg i store kort: "Tag min historik med / Start forfra" og "Bliv i familien / Træn selvstændigt", med en kort forklaring af, hvad forældrene så kan se.

## 5. Datamodel (PostgreSQL, egen database `vinterpas`)

Generelle regler:
- Alle id'er er `uuid`.
- Tider er `timestamptz`.
- Pas gemmes med `performed_on` (dato) og ISO-uge til visning. **Al scoring sker på turens måleuger** (`tour_week`, regel T2), ikke direkte på ISO-uger. Uge 53 findes i 2026.
- `user_id` refererer til den fælles SSO-brugers id. Der er ingen FK på tværs af databaser.

```sql
CREATE TABLE tour (                         -- et forløb: 'ven-rundt', 'sjaelland-rundt'
  id uuid PRIMARY KEY,
  key text NOT NULL UNIQUE,
  name_da text NOT NULL, name_en text NOT NULL,   -- "Ven Rundt", "Around Ven"
  start_date date NOT NULL, end_date date NOT NULL,   -- inkl. begge dage, Europe/Copenhagen
  is_pilot boolean NOT NULL DEFAULT false,
  invite_only boolean NOT NULL DEFAULT false,     -- pilot: kun inviterede familier
  features jsonb NOT NULL DEFAULT '{}',           -- feature flags (afsnit 1b)
  crew_competition_from_week smallint,            -- tour_week.seq; NULL = ingen besætningskonkurrence
  restart_week_seqs smallint[] NOT NULL DEFAULT '{}',  -- fx {6} for genstart i uge 7
  joker_policy text NOT NULL CHECK (joker_policy IN ('per_tour','per_month')),
  participation_target numeric(3,2) NOT NULL DEFAULT 0.60,
  route_total_nm numeric(6,1) NOT NULL,           -- måles på søkort; admin-indtastet
  min_crew_sailors smallint NOT NULL DEFAULT 5,
  backfill_until date,
  CHECK (end_date >= start_date)
);
-- Ingen overlap mellem ture (exclusion constraint på daterange eller tjek i app).

CREATE TABLE tour_week (                    -- måleuger efter regel T2; genereres når turen oprettes
  tour_id uuid REFERENCES tour ON DELETE CASCADE,
  seq smallint NOT NULL,                    -- 1..W
  first_day date NOT NULL, last_day date NOT NULL,
  label_da text NOT NULL, label_en text NOT NULL,   -- "Uge 53 + 1", "Uge 2"
  PRIMARY KEY (tour_id, seq)
);

CREATE TABLE tour_enrollment (              -- hvem er med på hvilken tur
  tour_id uuid REFERENCES tour ON DELETE CASCADE,
  family_id uuid REFERENCES family ON DELETE CASCADE,
  enrolled_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tour_id, family_id)
);

CREATE TABLE feedback (                     -- kun pilot; slettes automatisk ved delete_after
  id uuid PRIMARY KEY,
  tour_id uuid REFERENCES tour ON DELETE CASCADE,
  participant_id uuid REFERENCES participant ON DELETE CASCADE,  -- kun voksne/unge 15+
  kind text NOT NULL CHECK (kind IN ('weekly','bug','final')),
  choice text, scores jsonb,
  free_text text CHECK (length(free_text) <= 500),
  tech_context jsonb,                        -- kun ved 'bug'
  created_at timestamptz NOT NULL DEFAULT now(),
  delete_after date NOT NULL DEFAULT '2027-03-31'
);

CREATE TABLE route_port (
  id uuid PRIMARY KEY, tour_id uuid REFERENCES tour ON DELETE CASCADE,
  seq smallint NOT NULL, name_da text NOT NULL, name_en text NOT NULL,
  cumulative_nm numeric(6,1) NOT NULL, x real NOT NULL, y real NOT NULL  -- SVG-koordinater
);

CREATE TABLE crew (
  id uuid PRIMARY KEY, tour_id uuid REFERENCES tour ON DELETE CASCADE,
  key text NOT NULL,                        -- 'optimist','feva','ilca','wayfarer','yngling'
  name_da text NOT NULL, name_en text NOT NULL, color text NOT NULL
);

CREATE TABLE family (
  id uuid PRIMARY KEY,
  crew_id uuid REFERENCES crew,
  display_name text NOT NULL,               -- kun synligt for familien selv og trænere
  pledge_at timestamptz,
  anchor1_dow smallint, anchor1_text text CHECK (length(anchor1_text) <= 120),
  anchor2_dow smallint, anchor2_text text CHECK (length(anchor2_text) <= 120),
  reminder_time_weekday time DEFAULT '17:30', reminder_time_weekend time DEFAULT '12:30',
  reminders_enabled boolean NOT NULL DEFAULT false,
  weekly_email_enabled boolean NOT NULL DEFAULT true,
  locale text NOT NULL DEFAULT 'da' CHECK (locale IN ('da','en')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','left')),
  status_changed_at timestamptz,
  joined_iso_year smallint NOT NULL, joined_iso_week smallint NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
-- anchorN_text er den ENESTE fritekst (hvis-så-sætning). UI viser skabeloner;
-- hjælpetekst: "Skriv ikke helbredsoplysninger".

CREATE TABLE guardian (
  id uuid PRIMARY KEY,
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  user_id uuid NOT NULL UNIQUE,             -- SSO-bruger
  first_name text NOT NULL,
  role text NOT NULL CHECK (role IN ('primary','secondary')),
  privacy_version text NOT NULL, privacy_accepted_at timestamptz NOT NULL,
  push_opt_in_at timestamptz
);

CREATE TABLE participant (                  -- alle, der kan være med i et pas
  id uuid PRIMARY KEY,
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  -- 'sailor' = klubmedlem: barn under 15 med børnekonto eller ung 15+; tæller i besætningsscore
  -- 'adult'  = voksen deltager (også forældre med konto); tæller IKKE i besætningsscore
  -- 'guest'  = ikke-medlem (fx yngre søskende) uden konto, uanset alder; tæller ikke
  kind text NOT NULL CHECK (kind IN ('sailor','adult','guest')),
  account_type text NOT NULL DEFAULT 'none'
    CHECK (account_type IN ('none','child','youth','guardian')),
  user_id uuid UNIQUE,                      -- kun youth/guardian: SSO-bruger
  nickname text NOT NULL CHECK (length(nickname) BETWEEN 2 AND 20),
  avatar_key text NOT NULL,                 -- fast sæt, fx 'opti-blue','seal','gull'
  birth_year smallint CHECK (birth_year BETWEEN 2005 AND 2024),
  birth_month smallint CHECK (birth_month BETWEEN 1 AND 12),  -- kun til 15-års-overgang
  crew_id uuid REFERENCES crew,             -- standard: familiens besætning
  consent_by_guardian uuid REFERENCES guardian,  -- child: hvilken forælder gav samtykke
  consent_at timestamptz,
  own_privacy_accepted_at timestamptz,      -- youth: eget samtykke
  shares_with_family boolean NOT NULL DEFAULT true,  -- youth kan slå fra ("træn selvstændigt")
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','left')),
  joined_iso_year smallint, joined_iso_week smallint,
  CHECK (account_type <> 'child' OR (kind='sailor' AND consent_by_guardian IS NOT NULL)),
  CHECK (account_type <> 'youth' OR (user_id IS NOT NULL AND own_privacy_accepted_at IS NOT NULL))
);
-- En ung, der træner selvstændigt, får sin egen family-række (husstand af 1).
-- Forældre med konto har også en participant-række (kind='adult', account_type='guardian').

CREATE TABLE child_device (                 -- parrede enheder for børnekonti (under 15)
  id uuid PRIMARY KEY,
  participant_id uuid NOT NULL REFERENCES participant ON DELETE CASCADE,
  token_hash text NOT NULL UNIQUE,          -- device-token gemmes kun hashet
  label text NOT NULL CHECK (length(label) <= 40),   -- "Idas iPad"
  push_allowed boolean NOT NULL DEFAULT false,       -- styres af forælder
  created_by uuid NOT NULL REFERENCES guardian,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz, revoked_at timestamptz
);

CREATE TABLE pairing_code (                 -- engangskode til parring, 10 min
  id uuid PRIMARY KEY,
  participant_id uuid NOT NULL REFERENCES participant ON DELETE CASCADE,
  code_hash text NOT NULL, expires_at timestamptz NOT NULL, used_at timestamptz,
  created_by uuid NOT NULL REFERENCES guardian
);

CREATE TABLE picture_code (                 -- valgfri billedkode til delt enhed
  participant_id uuid PRIMARY KEY REFERENCES participant ON DELETE CASCADE,
  code_hash text NOT NULL,                  -- hash af 4 billed-nøgler i rækkefølge
  failed_attempts smallint NOT NULL DEFAULT 0, locked_until timestamptz
);

CREATE TABLE family_link_invite (           -- kobling ung 15+ <-> familie (begge skal acceptere)
  id uuid PRIMARY KEY, family_id uuid REFERENCES family ON DELETE CASCADE,
  youth_user_id uuid, initiated_by text CHECK (initiated_by IN ('guardian','youth')),
  expires_at timestamptz NOT NULL, accepted_at timestamptz
);

CREATE TABLE session_log (
  id uuid PRIMARY KEY,                      -- klientgenereret (idempotent sync)
  family_id uuid NOT NULL REFERENCES family ON DELETE CASCADE,
  performed_on date NOT NULL,
  iso_year smallint NOT NULL, iso_week smallint NOT NULL,  -- beregnes server-side
  kind text NOT NULL CHECK (kind IN ('A','B','long','micro','bonus')),
  long_base text CHECK (long_base IN ('A','B')),   -- kun ved 'long': hvilket pas det bygger på
  fun smallint CHECK (fun BETWEEN 1 AND 3),
  logged_by_participant uuid NOT NULL REFERENCES participant,  -- forælder, barn eller ung
  logged_via text NOT NULL CHECK (logged_via IN ('sso','child_device','picture_code')),
  is_joint boolean NOT NULL,                -- beregnes: >= 2 deltagere fra familien
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz                    -- fortryd inden for 24 t
);
CREATE INDEX ON session_log (family_id, iso_year, iso_week) WHERE deleted_at IS NULL;

CREATE TABLE session_participant (
  session_id uuid REFERENCES session_log ON DELETE CASCADE,
  participant_id uuid REFERENCES participant ON DELETE CASCADE,
  PRIMARY KEY (session_id, participant_id)
);

-- NB: sailor_week, family_week og crew_week nøgles på (tour_id, week_seq) i stedet for (iso_year, iso_week),
-- så sammenlagte korte uger (T2) håndteres ét sted. Erstat iso_year/iso_week-kolonnerne nedenfor tilsvarende.
CREATE TABLE sailor_week (                  -- materialiseres af ugelukningsjobbet; én række pr. sejler
  participant_id uuid REFERENCES participant ON DELETE CASCADE,
  iso_year smallint, iso_week smallint,
  sessions smallint NOT NULL,               -- pas, sejleren var med i (solo + fælles)
  joint_sessions smallint NOT NULL,         -- heraf fællespas
  points smallint NOT NULL,                 -- min(sessions,2)
  goal_met boolean NOT NULL,                -- sessions >= 2
  joker_used boolean NOT NULL DEFAULT false,
  streak_after smallint NOT NULL,
  counted_in_crew boolean NOT NULL,         -- kind='sailor', status=active, tilmeldt i ugen
  closed_at timestamptz NOT NULL,
  PRIMARY KEY (participant_id, iso_year, iso_week)
);

CREATE TABLE family_week (                  -- familiens fællesskab; tæller ikke i scoren
  family_id uuid REFERENCES family ON DELETE CASCADE,
  iso_year smallint, iso_week smallint,
  sailors_active smallint NOT NULL,         -- sejlere med >= 1 pas
  sailors_goal_met smallint NOT NULL,
  joint_sessions smallint NOT NULL,
  joint_week boolean NOT NULL,              -- >= 1 fællespas i ugen
  closed_at timestamptz NOT NULL,
  PRIMARY KEY (family_id, iso_year, iso_week)
);

CREATE TABLE crew_week (
  crew_id uuid REFERENCES crew ON DELETE CASCADE, iso_year smallint, iso_week smallint,
  sailors_counted smallint NOT NULL, points_sum smallint NOT NULL,
  score numeric(4,3),                       -- NULL hvis sailors_counted < min_crew_sailors
  PRIMARY KEY (crew_id, iso_year, iso_week)
);

CREATE TABLE club_progress (
  tour_id uuid REFERENCES tour ON DELETE CASCADE, week_seq smallint,
  nm_added numeric(6,1) NOT NULL, nm_total numeric(7,1) NOT NULL,
  PRIMARY KEY (tour_id, week_seq)
);

CREATE TABLE badge_award (                  -- mærker gives til en sejler ELLER til familien
  id uuid PRIMARY KEY,
  participant_id uuid REFERENCES participant ON DELETE CASCADE,
  family_id uuid REFERENCES family ON DELETE CASCADE,
  badge_key text NOT NULL, awarded_at timestamptz NOT NULL DEFAULT now(),
  seen_at timestamptz,
  CHECK ((participant_id IS NULL) <> (family_id IS NULL)),
  UNIQUE (participant_id, badge_key), UNIQUE (family_id, badge_key)
);

CREATE TABLE push_subscription (
  id uuid PRIMARY KEY,
  guardian_id uuid REFERENCES guardian ON DELETE CASCADE,
  child_device_id uuid REFERENCES child_device ON DELETE CASCADE,
  youth_participant_id uuid REFERENCES participant ON DELETE CASCADE,
  CHECK (num_nonnulls(guardian_id, child_device_id, youth_participant_id) = 1),
  endpoint text NOT NULL UNIQUE, p256dh text NOT NULL, auth text NOT NULL,
  user_agent text, created_at timestamptz NOT NULL DEFAULT now(), last_success_at timestamptz
);

CREATE TABLE notification_log (             -- til loft og måling; ingen indhold
  id bigserial PRIMARY KEY, family_id uuid REFERENCES family ON DELETE CASCADE,
  channel text CHECK (channel IN ('push','email')), kind text, sent_at timestamptz NOT NULL
);

CREATE TABLE invitation (
  id uuid PRIMARY KEY, email text NOT NULL, token_hash text NOT NULL UNIQUE,
  family_id uuid REFERENCES family ON DELETE CASCADE,   -- sat ved medforælder-invitation
  expires_at timestamptz NOT NULL, used_at timestamptz, created_by uuid
);

CREATE TABLE trainer_crew (user_id uuid, crew_id uuid REFERENCES crew ON DELETE CASCADE,
  PRIMARY KEY (user_id, crew_id));

CREATE TABLE audit_event (                  -- samtykke, sletning, eksport, rolleændring
  id bigserial PRIMARY KEY, actor_user_id uuid, action text NOT NULL,
  target text, at timestamptz NOT NULL DEFAULT now()
);
```

Invitationers e-mails slettes 30 dage efter, at de er brugt eller udløbet.

## 6. Konkurrencelogik (præcise regler)

Alle beregninger ligger i **ét modul** (`scoring`) med rene funktioner og enhedstests. Ugelukningsjobbet kører **mandag kl. 03:00 Europe/Copenhagen** for ugen før. Jobbet er idempotent og må gerne køres igen.

**R1 – Pas.** Et pas er én `session_log`-række. Langt pas, mikropas og bonus tæller hver som ét pas (aldrig mere). Flere pas på samme dag tæller hver for sig, men loftet i R2 gælder. Et pas tilhører den måleuge (`tour_week`), som `performed_on` ligger i. Et pas kan registreres med en dato højst 7 dage tilbage, ikke i fremtiden og kun inden for en aktiv tur (T1). Undtagelsen er backfill til `tour.backfill_until`.

**R2 – Sejlerpoint pr. uge.** Point regnes pr. sejler (`participant.kind='sailor'`), ikke pr. familie. `sessions` = antal pas i ugen, hvor sejleren er med i `session_participant`, uanset om det er et solopas eller et fællespas. `points = min(sessions, 2)`, og `goal_met = sessions >= 2`. Voksne og små børn får ingen point. Et fællespas med to søskende giver altså hver af dem et pas. **Fællespas og solopas vægter ens.**

**R2a – Familiens uge.** `family_week` er kun til familievisningen og mærker: hvor mange af familiens sejlere der var aktive, og om der var mindst ét fællespas (`joint_week`). Den påvirker ikke besætningsscoren eller søkortet.

**R2b – Hvem kan logge hvad.** En forælder kan logge pas for enhver i familien. Et barn (børnekonto) kan logge pas, hvor barnet selv er med, og markere andre familiemedlemmer som med. Barnet kan ikke logge et pas, som barnet ikke selv var med i. En ung med egen konto kan logge egne pas og, hvis den unge er koblet til en familie, markere familiemedlemmer. Alle i familien ser, hvem der loggede (`logged_by_participant`), og en forælder kan fortryde inden for 7 dage.

**R3 – Besætningsscore pr. uge.** Enheden er **sejleren**. Først gælder det, hvilke sejlere der tælles med (`counted_in_crew`): Sejleren har `kind='sailor'`, sejleren og familien har `status='active'` hele ugen, og `joined_week ≤ ugen`. En sejler (eller familie), der melder pause eller udmeldelse, tælles ikke med fra den uge, hvor ændringen sker. Ved genaktivering tælles sejleren med igen fra den følgende uge. Sejleren tæller i sin egen `crew_id`, så søskende kan være i forskellige besætninger.

Scoren beregnes sådan:
`score = points_sum / (2 × sailors_counted)`, altså et tal fra 0 til 1, som vises i hele procent, rundet til nærmeste 5 %.

Hvis `sailors_counted < tour.min_crew_sailors` (standard 5), er `score = NULL`, og UI viser "for få sejlere til at vise score". Det beskytter mod, at man kan regne en enkelt sejlers tal ud.

**Jokeren påvirker ikke besætningsscoren.** Den beskytter kun sejlerens streak.

**R4 – Etape-stilling.** Etaperne er afgrænset af `tour.restart_week_seqs`. I Sjælland Rundt: uge 2-6 og uge 7-12(+13). Besætningskonkurrencen starter i `tour.crew_competition_from_week` (Sjælland Rundt: uge 3). I Ven Rundt er den slået fra. Etapens score er gennemsnittet af besætningens ugescorer i etapen, hvor NULL-uger springes over. Ved genstart vises en ny etape fra 0. Den forrige etapes vinder vises med et lille vimpel-ikon ("Etape 1: Feva"). UI sorterer besætningerne efter score, men viser **ingen placeringsnumre**.

**R5 – Klubbens søkort.** Lad `W` være antallet af måleuger i turen (3 i Ven Rundt, 11 i Sjælland Rundt) og `N_w` antallet af sejlere, der tælles med i uge w, på tværs af besætninger. Så er:
`nm_added_w = (route_total_nm / W) × (Σ points_w / (2 × N_w)) / participation_target`
Med `participation_target = 0.60` når båden præcis hjem til KØS i turens sidste måleuge, hvis sejlerne i gennemsnit er 60 % aktive. Båden kan aldrig sejle baglæns. Når den passerer `route_total_nm`, fortsætter den på en "ekstratur" (Ven: en ekstra runde om Ven; Sjælland: ud til Hesselø), og den samlede distance vises. I Ven Rundt beregnes søkortet også dagligt (ikke kun ved ugelukning), så pilotfamilierne kan se båden bevæge sig.

**R6 – Genstart (Sjælland Rundt: uge 7; ny tur = altid genstart).**
- Besætningsetapen nulstilles (R4).
- Søkortet får en ny etapefarve.
- Sejlere, der har været stille i 2 uger eller mere, får én invitation. Den sendes til forælderen for børn under 15 og til den unge selv for 15+: "Ny etape – kom med fra mandag". Den sendes som push, hvis de har push, og ellers som e-mail.
- Streaks påvirkes ikke.

## 7. Streak og joker (præcise regler)

**S0.** Streak, måleuger i alt og joker regnes **pr. sejler** (`sailor_week`). Familievisningen viser hver sejlers tal side om side plus familiens antal fællesuger (som aldrig falder). Der er ingen samlet familiestreak, der kan "falde" på grund af én person.

**S1.** En *målt uge* er en uge, hvor `goal_met = true` eller `joker_used = true`.

**S2.** `streak_after` = antallet af målte uger i træk, der slutter med den uge, der lige er lukket. Ugerne før sejleren blev tilmeldt tæller ikke. Pause-uger er neutrale: De hverken bryder eller forlænger streaken.

**S3.** Jokere følger `tour.joker_policy`: Ven Rundt har **1 joker for hele turen**. Sjælland Rundt har **1 joker pr. kalendermåned**, hvor en måleuge hører til den måned, dens sidste dag ligger i. Ubrugte jokere overføres ikke.

**S4. Automatisk brug.** Ved ugelukning gælder: Hvis `goal_met = false` for ugen, og sejleren ikke har brugt månedens joker, bruges jokeren automatisk (`joker_used = true`), og streaken bevares. Det følger reglen om, at jokeren bruges *efter* en misset uge. Sejleren får besked: "Jokeren tog over i sidste uge. Du sejler videre."

**S5.** Hvis en uge ikke er målt og der ikke er nogen joker tilbage, starter streaken forfra. UI må aldrig skrive "brudt", "tabt" eller noget lignende. Hjem viser i stedet "Ny streak starter nu", sammen med sejlerens **måleuger i alt** (på tværs af ture; falder aldrig) og **længste streak**. Måleuger i alt er det primære tal i UI, og streaken er sekundær.

**S6. Regel om at springe over.** Appen formidler reglen "spring aldrig to uger over i træk". Mandagsbeskeden efter en uge uden pas (0 pas, uanset joker) er derfor ekstra venlig og konkret: "Et mikropas på 3 minutter tæller. Prøv i aften?". Der sendes ingen yderligere beskeder.

**S7. Overraskelsesmærker.** Mærkerne tildeles i ugelukningen eller lige efter et logget pas. Kriterierne vises ikke i UI. Startsættet:

| badge_key | Kriterium |
|---|---|
| `first_session` | Første pas |
| `julefart` | Et pas 24.-26. december |
| `nytaarsfart` | Et pas 31.12.-1.1. |
| `ven_rundt` / `sjaelland_rundt` | Mindst ét pas i turen (turmærke) |
| `pilot` | Var med i Ven Rundt og gav feedback mindst én gang |
| `stormvejr` | Et pas i vinterferien, uge 7 |
| `lang_kurs` | Første lange pas |
| `langtur_3` | 3 lange pas i samme tur |
| `comeback` | Et pas efter mindst 1 uge med 0 pas |
| `hele_besaetningen` (familie) | Alle familiens deltagere er med i samme pas |
| `faelles_3` (familie) | 3 fællesuger i samme tur |
| `med_far_mor` (sejler) | Første fællespas med en voksen |
| `solosejler` (sejler) | 3 uger med mindst ét solopas |
| `egen_kurs` (sejler) | Første pas logget fra egen enhed |
| `havn_helsingor` osv. | Klubbåden når en havn. Gives til alle familier, der har bidraget i den etape |

## 8. Push, e-mail og PWA

**Web push.**
- Brug standard Web Push med **VAPID**: npm `web-push` eller `pywebpush`, afhængigt af stacken.
- Der bruges ingen Firebase-konto og ingen tredjeparts-SDK.
- VAPID-nøglerne ligger i en env-variabel og må ikke ligge i repoet.
- Serverens udgående firewall skal tillade `*.push.apple.com` og FCM/Mozilla-endpoints.

**iOS** (WebKit: push kun for web-apps på hjemmeskærmen, iOS 16.4+):
- Find ud af, om appen kører standalone, med `matchMedia('(display-mode: standalone)')` eller `navigator.standalone`.
- Uden for standalone vises installationsguiden, ikke push-knappen.
- `Notification.requestPermission()` må **kun** kaldes fra et klik.
- Manifestet skal have `display: "standalone"` og et fast `id`.
- iOS-PWA'en kan have et cookie-lager adskilt fra Safari. Derfor skal login i standalone virke med magic link, og sessionen skal være langtidsholdbar (mindst 90 dage, rullende).

**Loft og timing.**
- Højst 1 push på hver af familiens 2 ankerdage, og højst **2 push pr. uge i alt**. Genstartsinvitationen tæller med i loftet.
- **Valgfri udvidelse "Lidt hver dag" (ADR-020, fra som standard):** forældre og unge 15+ kan også få en påmindelse på andre dage, højst 4 push pr. uge (ankerdage medregnet), aldrig to dage i træk og ingen når alle er på 2/2. Børneenheder er uændrede (ankerdage, højst 2 pr. uge). Afviger bevidst fra "højst 2 pr. uge" ovenfor.
- Tidspunktet er det, familien har valgt. Standard er hverdage kl. 17:30 og weekend kl. 12:30.
- Der sendes ikke push, hvis modtageren (forælderen for sine børn, barnet eller den unge selv) allerede har logget et pas samme dag, eller hvis alle de sejlere, påmindelsen gælder, allerede er på 2/2.
- Der sendes ingen push mellem kl. 20:30 og 08:00.

**Push til børn og unge.**
- Børnekonti (under 15): Push til barnets enhed kun hvis forælderen har slået `child_device.push_allowed` til. Barnet kan ikke selv slå det til. Loft: højst 2 pr. uge pr. barn, aldrig efter kl. 19:30 og aldrig i skoletiden 08:00-14:30 på hverdage. Tilladelsen i browseren bedes der om ved barnets klik, efter forælderen har givet lov.
- Hvis barnet har push, sendes forælderens påmindelse om det samme pas ikke også (ét signal pr. pas, ikke to).
- Unge 15+ styrer selv deres push med samme loft som forældre.
- Teksten til børn er altid neutral og positiv ("Klar til et pas? 3 minutter tæller"), aldrig "din streak er i fare".

**Indhold.**
- Generisk tekst uden børnenavne, fx "Pas B i dag? 8 minutter – så er ugen hjemme".
- `TTL` er 6 timer.
- Badging API: `setAppBadge(1)`, når ugen ikke er nået, og `clearAppBadge()` ved 2/2.

**Vedligehold.** Ved svar med 404 eller 410 slettes subscription'en straks.

**E-mail.**
- Mandagsstatus kl. 07:00 sendes til familier, der ikke har en aktiv push-subscription, og hvor `weekly_email_enabled` er slået til.
- Indholdet er: sidste uge x/2, søkort-distance og besætningsprocent.
- Mailen har et afmeldingslink.
- Den sendes via klubbens eksisterende SMTP.

**PWA og offline.**
- Manifest med `name`, `short_name`, ikoner i 192 og 512 px plus maskable, `start_url: "/?source=pwa"` og `display: "standalone"`.
- En service worker (fx Workbox) cacher app-skallen, øvelsessiden og PDF'erne.
- "Log pas" skriver først til IndexedDB med et UUID, der genereres i klienten, og synkroniserer ved `online`/Background Sync. Hvis Background Sync ikke findes, synkroniseres ved næste app-åbning.
- Serveren behandler gentagne indsendelser med samme UUID som upsert, så sync er idempotent.
- UI viser "Gemt – sendes når du er online".

**Hosting.**
- Feva, bag den eksisterende reverse proxy, med Let's Encrypt.
- Alle fonte og assets hostes selv. Der bruges ingen CDN, ingen Google Fonts og ingen analytics fra tredjepart.

## 9. i18n (da/en)

- Alle tekster ligger i `locales/da.json` og `locales/en.json`, efter Logbogs mønster.
- Der må ikke være hardkodede strenge i UI. CI fejler, hvis der mangler nøgler.
- Sproget vælges i denne rækkefølge: familiens `locale`, så `Accept-Language`, og ellers `da`.
- Datoer og ugenumre formateres efter locale ("Uge 7" / "Week 7").
- Havne- og besætningsnavne har et felt for hvert sprog.
- Privatlivsteksten og børneversionen findes på begge sprog.
- Push- og e-mailtekster sendes på familiens sprog.

## 10. Måling af fastholdelse (adminens dashboard)

Alle tal er aggregerede på klubniveau og opgøres **både pr. sejler og pr. familie**, så man kan se, om fastholdelsen bæres af fællespas eller af børn, der træner alene. Pr. uge vises:
- andelen af pas, der er fællespas, og andelen logget fra barnets egen enhed,
- andelen af sejlere under 15 med parret egen enhed,
- antal tilmeldte familier, der tælles med,
- **andel aktive (≥1 pas)**,
- **andel med nået mål (≥2 pas)**,
- antal jokere brugt,
- antal genaktiveringer (familier med 0 pas i de 2 foregående uger, som nu har ≥1 pas),
- andelen af familier med installeret PWA (målt ud fra `?source=pwa`-sessioner, kun som et flag pr. familie),
- andelen af familier med push.

**Usage half-life t50** er den første uge, hvor andelen aktive er under 50 % af de tilmeldte familier. Kurven er normaliseret pr. tilmeldingsuge, så sene tilmeldinger ikke forvrænger den.

Der vises også en overlevelseskurve for streaks. Alt kan eksporteres til CSV. Dashboardet viser ingen data pr. familie.

## 11. Privatlivskrav (skal overholdes)

1. **Aldersmodel.** Den digitale samtykkealder i Danmark er 15 år (databeskyttelseslovens § 6, stk. 2, siden 1.1.2024).
   - **Under 15 år:** Børnekontoen oprettes og ejes af en forælder, som giver samtykket. Barnet har ingen e-mail, ingen SSO-konto og ingen selvoprettelse, men kan bruge appen alene via en parret enhed eller billedkode (afsnit 2.3). Samtykket logges med forælderens id og tidspunkt.
   - **15+ år:** Den unge har egen SSO-konto og giver selv samtykke. Forældre ser kun den unges data, hvis den unge har valgt "Bliv i familien", og den unge kan til enhver tid slå det fra.
   - Fødselsår og -måned bruges kun til at beregne 15-års-overgangen og vises aldrig for andre end familien.
   - Ingen nedre aldersgrænse for klubmedlemmer. Ikke-medlemmer (fx yngre søskende) kan kun være gæster i fællespas, uden konto og uden point.
2. Invitationer sendes kun til e-mails, som klubben har importeret fra medlemssystemet. Det er klubbens "rimelige indsats" for at sikre, at det er forælderen.
3. **Ingen art. 9-data.** Felter for vægt, højde, puls, skader, sygdom, smerte, testresultater, fitnessscore eller fritekst om børn er forbudt. Den eneste fritekst er familiens hvis-så-sætninger, som har en advarsel i hjælpeteksten.
4. Ingen upload af billeder, ingen chat, ingen kommentarer, ingen GPS og ingen deling udadtil.
5. Børneprofiler indeholder kaldenavn, avatar, fødselsår og -måned. Der gemmes ikke fulde navne eller fuld fødselsdato. Device-tokens, parringskoder og billedkoder gemmes kun hashet. Parringskoder er engangskoder med 10 minutters levetid. Billedkoder har rate-limit (5 forsøg, 15 minutters spærring, besked til forælderen).
5a. Børns sessioner er adskilt fra forælderens SSO: En børnekonto-cookie gælder kun `vinterpas.kossejlsport.dk` og giver aldrig adgang til hovedsitet eller Logbog.
6. Andre familier ser **aldrig** en anden families navn, data eller placering. De ser kun scorer for besætninger med mindst `min_crew_sailors` sejlere og klubbens samlede distance.
7. Høj beskyttelse som standard: Push er slået fra, indtil forælderen aktivt slår det til, og der er ingen profilering og ingen nudging til at dele data.
8. Der er en "Sådan virker appen"-side, som også findes i børnesprog. Her står det tydeligt, at forælderen og trænerne kan se familiens aktivitet.
9. Eksport (JSON og CSV) og **hård sletning** af familien med cascade. Begge handlinger logges i `audit_event` uden indhold.
10. **Sletning:**
    - Et årligt job sletter familier uden aktivitet i 12 måneder.
    - Push-subscriptions slettes ved 404/410.
    - Invitationer slettes efter 30 dage.
    - `notification_log` slettes efter 6 måneder.
    - Backups er krypterede og gemmes i højst 30 dage.
11. Login-endpoints er rate-limited, CSRF-beskyttelse genbruges fra SSO, og cookies er `Secure`, `HttpOnly` og `SameSite=Lax`.
12. Lav `PRIVACY.md` med en DPIA på én side: formål, data, risici (social sammenligning, risikoen for at data glider over i helbredsdata, push-tredjeparter) og tiltag. Lav også et udkast til en linje i klubbens fortegnelse. DIF's skabeloner kan bruges som udgangspunkt, men deres angivelse af "13 år" er forældet.

## 12. Acceptkriterier

- [ ] En forælder kan gå fra invitationsmail til første loggede pas på under 3 minutter på en iPhone.
- [ ] Log pas tager højst 2 tryk fra Hjem, med standardvalgene "i dag" og "alle deltagere".
- [ ] Et pas, der logges offline, synkroniseres uden dubletter. Det er testet ved at sende samme UUID 3 gange.
- [ ] Enhedstests for `scoring` dækker:
  - [ ] loftet på 2,
  - [ ] et langt pas tæller som præcis ét pas,
  - [ ] uge 53/2026 og årsskiftet,
  - [ ] sammenlagte korte uger efter T2 (Ven: 53+1; Sjælland: søn 10.1 i uge 2, uge 12+13),
  - [ ] havneophold 6.-9.1.: Log pas er slået fra, og streaks er frosset,
  - [ ] ny tur: streak nulstilles, mærker og "ture i alt" følger med,
  - [ ] skift til og fra sommertid (uge 13/2027),
  - [ ] sen tilmelding,
  - [ ] pause og genaktivering,
  - [ ] at jokeren bruges automatisk én gang pr. måned efter torsdagsreglen,
  - [ ] at jokeren ikke påvirker besætningsscoren,
  - [ ] score = NULL, når besætningen har for få familier,
  - [ ] at R5 rammer `route_total_nm` præcis ved 60 % deltagelse,
  - [ ] at søkortet aldrig går baglæns.
- [ ] Ugelukningsjobbet er idempotent: To kørsler giver identiske tabeller.
- [ ] Ingen skærm viser en anden families navn eller data. Det er verificeret med en test, der logger ind som familie X og søger efter familie Y's navn i alle API-svar.
- [ ] Push på iOS virker i en installeret PWA. Knappen vises ikke uden for standalone, og tilladelsen bedes der kun om ved et klik.
- [ ] Loftet for push (højst 2 pr. uge, intet efter 2/2, intet om natten) er testet med falsk tid.
- [ ] En forælder kan oprette en børnekonto og parre barnets enhed med QR på under 1 minut. Barnet kan derefter logge et solopas uden forælderen, med højst 2 tryk.
- [ ] Et fællespas med to søskende og en forælder giver hver søskende 1 pas, giver forælderen 0 point og markerer familiens uge som fællesuge.
- [ ] Et barn kan ikke logge et pas uden selv at være med, kan ikke se andre familier og kan ikke ændre indstillinger. Testet via API med et børne-token.
- [ ] En tilbagekaldt enhed mister adgang straks (næste request giver 401).
- [ ] Billedkoden spærres efter 5 forkerte forsøg, og forælderen får besked.
- [ ] 15-års-overgangen: Tilbuddet vises tidligst den 1. i måneden efter 15-årsmåneden. Historik flyttes kun efter den unges eget valg. Efter overgangen kan forælderen ikke redigere den unges konto, og "Træn selvstændigt" fjerner al forældreindsigt.
- [ ] Besætningsscore = NULL, når der er færre end `min_crew_sailors` sejlere.
- [ ] Push til et barns enhed sendes kun, når forælderen har tilladt det, og aldrig i skoletid eller efter kl. 19:30.
- [ ] Alle UI-strenge findes på da og en. CI-tjekket for manglende nøgler er grønt.
- [ ] Eksport og sletning virker. Efter sletning findes familiens id ikke i nogen tabel.
- [ ] Lighthouse PWA-installérbarhed er OK, og tilgængelighed scorer mindst 90.
- [ ] Dokumentationen i afsnit 16 findes og er opdateret: en person, der ikke har været med til at bygge appen, kan med `docs/` alene (a) starte appen lokalt, (b) oprette Sjælland Rundt som admin, (c) deploye en ny version og (d) gendanne databasen fra backup.
- [ ] Produktion kører med `AUTH_BASE_URL=https://test.kossejlsport.dk`: en forælder kan logge ind via brugeradministrationen og komme tilbage til Vinterpas med en gyldig session. En `return_to` uden for whitelisten afvises. Et token med forkert `aud`, udløbet `exp` eller genbrugt `nonce` afvises.
- [ ] Skift af `AUTH_BASE_URL` til en anden instans kræver kun ændring af miljøvariabler (testet på testmiljøet).
- [ ] En ny maskine med kun Docker kan gå fra `git clone` til en kørende app med dev-login og seed-data på under 10 minutter ved at følge `README.md`, uden netværksadgang til SSO, SMTP eller `feva`.
- [ ] Pilot-MVP er i produktion ons 16.12.2026 kl. 15:00 med mindst 5 pilotfamilier inviteret.
- [ ] Feedback, fejlknap og pilotstatus virker i Ven Rundt; feedback slettes automatisk 31.03.2027.
- [ ] Sjælland Rundt er sat op (måleuger, rute, besætninger) og invitationer sendt senest fre 8.1.2027.

## 13. Hvad der IKKE skal bygges

- Individuelle ranglister, placering af børn, sammenligning af familier og "månedens familie".
- Registrering af gentagelser, tider, testresultater, puls eller anden form for præstation. Testpassene foregår kun på papir.
- E-mail- eller SSO-login for børn under 15, og at børn under 15 selv kan oprette en konto.
- Fri tekst, chat eller beskeder mellem børn.
- Pointbonus for fællespas eller straf for solopas.
- Billeder, video-upload, chat, kommentarer, reaktioner fra andre familier og deling på sociale medier.
- GPS, skridttælling, Apple Health/Google Fit og wearables.
- Native apps, App Store, Firebase og tredjeparts-analytics.
- Integration med Logbogs database. Appen deler kun login. Et link fra Logbog til trænervisningen er nok.
- Daglige streaks, nedtællinger, "din streak er i fare"-beskeder og tabsrammede tekster til børn.
- Betalinger og præmier i appen. Præmien er en fysisk vimpel ved afslutningen.
- Funktioner til v2, som ikke skal bygges nu: familieniveauer i BE FIT-stil, der kan gå op og ned, duel mellem forælder og barn, SMS og et redigeringsværktøj til nye udfordringer.

## 14. Leveranceplan

**Fase 1 – Pilot-MVP til Ven Rundt (søn 13.12 → ons 16.12.2026).** Kun det, der skal til for at teste kernen:
1. **Søn-man:** Undersøg Logbog og skriv `DECISIONS.md`. **Lokal opstart først** (afsnit 15: Docker Compose, dev-login, seed, `FAKE_NOW`), så alt videre kan testes lokalt. Derefter skelet, login via `AUTH_BASE_URL` (afsnit 0a), migrationer (hele datamodellen, også det der først bruges senere), i18n.
2. **Man-tir:** Onboarding for forældre, familie og sejlere, børnekonto med **parring via QR/kode**, Log pas (solo/fælles, offline), Hjem for forælder og barn, `tour`/`tour_week` med T1-T2, streak/joker (S-regler), simpelt søkort for Ven, feedback (1b), fejlknap, pilotstatus.
3. **Tir aften:** Push for forældre (VAPID, iOS-guide). Hvis det ikke når at blive stabilt, så send mandags-e-mail og tilføj push 21.12.
4. **Ons 16.12:** Deploy til produktion, inviter 5-10 pilotfamilier. Træneren/admin tester selv én familie med to børn hele flowet igennem først.

**Dokumentation i pilot-MVP:** `README.md`, `DECISIONS.md`, `docs/scoring.md`, `docs/operations.md` (deploy og backup), `PRIVACY.md` og forældreguiden til Ven Rundt. Resten af afsnit 16 skrives i havneopholdet.

**Ikke i pilot-MVP:** besætninger og besætningsscore, billedkode på delt enhed, unge 15+ og overgangen ved 15 år, trænervisning, dashboard, eksport (kan gøres manuelt af admin i piloten, men sletning skal virke).

**Fase 2 – Under Ven Rundt (17.12 → 5.1).** Ret fejl løbende ud fra feedback. Mindre ændringer kan deployes dagligt, men ingen datamodelændringer, der kræver migrering af pilotdata, efter 23.12.

**Fase 3 – Før Sjælland Rundt (6.1 → 9.1.2027, havneophold).**
1. Læs slutspørgeskemaet og pilotstatus, og skriv en kort `PILOT-LEARNINGS.md` med beslutninger. Opdatér `DECISIONS.md` og guiderne med det, der er ændret.
2. Byg resten: besætninger og score (R3-R4), billedkode, unge 15+ og 15-års-overgang, push til børneenheder, trænervisning, dashboard (afsnit 10), eksport.
3. Opret Sjælland Rundt (rute, havne, måleuger, 3-5 besætninger), importer alle familier og send invitationer senest fre 8.1.
4. Søn 10.1: Sjælland Rundt starter. Pilotfamilier fortsætter automatisk.

**Fase 4 – Under Sjælland Rundt.** Genstart i uge 7 (vinterferien). Afslutning med vimpel ved standerhejsningen eller en fælles afslutning i klubben i starten af april.

## 15. Lokal test og testmiljø

Byg følgende fra dag 1. Det er en forudsætning for, at piloten kan nå at blive klar 16.12.

**Krav: Jesper skal selv kunne starte og teste appen lokalt** på sin egen maskine (Linux/macOS) uden adgang til SSO, `feva` eller produktionsdata:

```bash
git clone <repo> && cd vinterpas
cp .env.example .env          # virker uændret lokalt; ingen hemmeligheder kræves
docker compose up -d          # app + postgres + mailpit
make migrate seed             # database og testdata
open http://localhost:8080    # → forside med "Dev-login" (vælg forælder, barn, admin …)
```

- Kun Docker (og `make`) er forudsætninger. Ingen lokal Node/Python-installation må være nødvendig for at køre appen.
- Lokal opstart må ikke kræve internet ud over at hente Docker-images første gang: Ingen kald til SSO, SMTP eller push-tjenester. Mails går til Mailpit (`http://localhost:8025`). Push kan slås fra med `PUSH_ENABLED=false`; slået til lokalt genereres VAPID-nøgler automatisk ved første opstart.
- `.env.example` indeholder `APP_ENV=local`, `FAKE_NOW=` (tom = rigtig tid) og sikre lokale standardværdier.
- `README.md` starter med netop ovenstående 5 linjer og en fejlfindingsliste (porte optaget, nulstil med `make reset`, se logs med `make logs`).
- `make test` kører enheds- og Playwright-tests lokalt i Docker.
- Lokal kode og testmiljøet bygges fra samme image, så det, der virker lokalt, også virker på `vinterpas.test.kossejlsport.dk`.

**Miljøer**

| Miljø | Adresse | Data | `FAKE_NOW` | Dev-login |
|---|---|---|---|---|
| Lokal | `http://localhost:<port>` (+ HTTPS-tunnel til telefoner) | Seed | Ja | Ja |
| Test | `https://vinterpas.test.kossejlsport.dk` | Seed + testfamilier | Ja | Ja, bag admin-login |
| Produktion | `https://vinterpas.kossejlsport.dk` | Rigtige | **Nej** – skal fejle ved opstart, hvis sat | **Nej** – route findes ikke |

Testmiljøet hostes som Logbogs testmiljø på `feva.kossejlsport.dk` med egen database (`vinterpas_test`). Push bruger separate VAPID-nøgler pr. miljø. Testmiljøets mails sendes kun til en whitelist (admin og testfamilier); alt andet stoppes og logges.

**Lokalt (`docker compose up`)**
- Services: `app`, `postgres`, `mailpit` (fanger alle mails; UI på `localhost:8025`).
- `make seed` opretter 2 ture (Ven Rundt og Sjælland Rundt med måleuger), 3 besætninger og 6 testfamilier: én med 1 barn, én med 2 søskende i forskellige besætninger, én hvor barnet kun træner solo, én med en ung 15+ i familien, én ung 15+ uden familie, og én familie der er sat på pause.
- `make reset` nulstiller databasen og kører seed igen.

**Dev-login** (`/dev/login-as`, kun når `APP_ENV` er `local` eller `test`): Vælg en seed-person (forælder, barn, ung, træner, admin) og bliv logget ind uden SSO. Børn logges ind med et rigtigt device-token, så samme kodevej testes som i produktion.

**Falsk tid**
- `FAKE_NOW` (fx `2026-12-24T18:00:00+01:00`) styrer al "nu"-logik via ét `clock`-modul. Ingen kode må kalde systemtiden direkte.
- I testmiljøet kan admin ændre den falske tid i en bjælke øverst på siden ("Tid: 24.12.2026 18:00 – Skift") og trykke **"Kør ugelukning nu"** og **"Send påmindelser nu"**.
- Det skal kunne bruges til at gennemspille på én aften: Ven Rundt (3 måleuger, juleuger, jokeren), havneopholdet 6.-9.1., skiftet til Sjælland Rundt (streak nulstilles, mærker følger med), genstart i uge 7 og de sammenlagte uger 12+13.

**Telefoner på lokal udvikling**
- Kamera (QR), service worker og push kræver HTTPS. Brug Tailscale Funnel eller Cloudflare Tunnel til at give den lokale app en HTTPS-adresse. Dokumentér kommandoen i `README.md`.
- iOS-push testes kun på testmiljøet med appen lagt på hjemmeskærmen.

**Automatiske tests (CI og `make test`)**
- Enhedstests af `scoring` (afsnit 12).
- Playwright end-to-end med to browserkontekster samtidig:
  1. Forælder logger ind, opretter barn, viser parringskode.
  2. Barnet parrer i den anden kontekst og logger et solopas.
  3. Barnet logger et fællespas med forælderen.
  4. Forælderen ser begge pas og fortryder ét.
  5. Forælderen tilbagekalder barnets enhed → barnets næste request giver 401.
- Privatlivstest: log ind som familie X og søg efter familie Y's navne og id'er i alle API-svar.
- Offline-test: log et pas uden netværk, send samme UUID 3 gange, kontrollér én række.

**Manuel testrunde på `vinterpas.test.kossejlsport.dk` (tirsdag 15.12)**
Mindst én iPhone og én Android. Tjekliste:
- [ ] Invitationsmail → magic link → onboarding på under 3 minutter.
- [ ] Læg på hjemmeskærm (iOS-guide vises, kun uden for standalone).
- [ ] Slå påmindelser til → modtag test-push via "Send påmindelser nu".
- [ ] Parr barnets enhed med QR og med 6-cifret kode.
- [ ] Solopas og fællespas; ugens bøjer og søkortet opdateres.
- [ ] Offline-pas synkroniseres uden dublet.
- [ ] Feedback efter pas, ugespørgsmål og fejlknap gemmes og kan ses på pilotstatus.
- [ ] Spol til 6.1.2027: "Havneophold" vises, Log pas er slået fra.
- [ ] Spol til 10.1.2027: Sjælland Rundt er aktiv, streak er 0, Ven-mærket er der stadig.

**Go/no-go onsdag 16.12 kl. 12:00:** Alle punkter ovenfor er grønne undtagen push på iOS. Hvis kun iOS-push fejler, går piloten i luften med mandags-e-mail, og push slås til senest 21.12.

## 16. Dokumentation (en del af leverancen)

Appen drives af frivillige, og den, der vedligeholder den om et år, er måske ikke den, der byggede den. **Dokumentation er derfor en del af "færdig", ikke noget, der kommer bagefter.** En ændring er først færdig, når koden, testene og den berørte dokumentation er opdateret i samme commit/PR.

### 16.1 Dokumenter, der skal findes

| Fil | Målgruppe | Sprog | Indhold |
|---|---|---|---|
| `README.md` | Udvikler | da | Formål i 3 linjer, lokal opstart (afsnit 15), `make`-kommandoer, fejlfinding, links til resten af `docs/` |
| `docs/architecture.md` | Udvikler | da | Oversigtsdiagram (Mermaid) over app, database, SSO, reverse proxy, push, mail og cron-jobs; hvordan appen deler login med hovedsitet og Logbog; hvilke data der ligger hvor; mappestruktur i repoet |
| `DECISIONS.md` | Udvikler | da | Arkitekturbeslutninger i kort ADR-form (dato, beslutning, begrundelse, alternativer), nummereret, aldrig slettet, kun erstattet ("ADR-007 erstatter ADR-003") |
| `docs/domain.md` | Udvikler, bestyrelse | da | Ordbog: tur, måleuge, sejler, gæst, fællespas, solopas, joker, streak, måleuger i alt, besætning, etape, havneophold. Ét begreb = ét navn i kode, UI og docs |
| `docs/scoring.md` | Udvikler, admin | da | Reglerne T1-T4, R1-R6 og S0-S7 med regel-id og **regnede eksempler** (fx "familie med 2 søskende, uge 53+1, ét fællespas og ét solopas → …"). Kodens `scoring`-modul henviser til regel-id'erne i kommentarer, og hver regel har mindst én test med regel-id i testnavnet |
| `docs/data-model.md` | Udvikler | da | ER-diagram (Mermaid) genereret eller kontrolleret mod migrationerne, med formål og opbevaringstid pr. tabel |
| `docs/api.md` + `openapi.yaml` | Udvikler | en | Alle endpoints med roller, der må kalde dem. CI fejler, hvis `openapi.yaml` og koden ikke stemmer overens |
| `docs/operations.md` | Driftsansvarlig | da | Deploy til test og produktion, rollback, miljøvariabler (hvad, hvor, hvem kender dem), cron-jobs og hvad de gør, backup og **afprøvet gendannelse**, rotation af VAPID-nøgler, overvågning og logs, hvad man gør hvis push eller mail fejler |
| `docs/runbook-incidents.md` | Driftsansvarlig, bestyrelse | da | Korte opskrifter: appen er nede, en forælder er låst ude, et barns enhed er mistet, et brud på persondatasikkerheden (72-timers-reglen, hvem kontakter Datatilsynet) |
| `docs/admin-guide.md` | Bestyrelse/admin | da | Skridt for skridt med skærmbilleder: opret en tur, måleuger og rute, importér familier, send invitationer, læs pilotstatus og dashboard, afslut en tur, slettejob |
| `docs/trainer-guide.md` | Trænere | da | 1 side: hvad trænere ser, hvordan man bruger "stille i 2+ uger" til en personlig snak, hvad man ikke skal sige |
| `docs/parent-guide.md` (+ `parent-guide.en.md`) | Forældre | da/en | 1-2 sider med skærmbilleder: kom i gang, læg på hjemmeskærm, opret barn og parr enhed, log pas, påmindelser, pause og sletning. Linkes fra appens menu og invitationsmailen |
| `docs/kids-guide.md` | Børn | da | Børnesprog, store billeder, maks. 1 side: "Sådan logger du et pas", "Hvad er en joker?", "Hvem kan se, hvad jeg gør?" |
| `PRIVACY.md` | Bestyrelse, Datatilsynet | da | DPIA på én side, linje til klubbens fortegnelse, opbevaringstider, aldersmodel (§ 6, stk. 2), hvem har adgang til hvad |
| `docs/testing.md` | Udvikler | da | Teststrategi, hvordan man kører tests, `FAKE_NOW`, seed-familierne og hvad de hver især tester, den manuelle tjekliste fra afsnit 15 |
| `CHANGELOG.md` | Alle | da | Brugervendte ændringer pr. version i "Keep a Changelog"-format. Vises også i appens menu under "Nyt i appen" |

### 16.2 Regler for dokumentationen

- **Kort og konkret.** Skriv til den, der skal handle: kommandoer, der kan kopieres, og skærmbilleder frem for lange forklaringer.
- **Én kilde til sandheden.** Regler står i `docs/scoring.md`, ikke gentaget i andre dokumenter. Andre dokumenter linker dertil.
- **Diagrammer som kode** (Mermaid i Markdown), så de kan versionsstyres og opdateres sammen med koden.
- **Skærmbilleder genereres automatisk** af en Playwright-script (`make docs-screenshots`) fra seed-data, så guiderne kan opdateres med ét kommando, når UI ændres. Ingen rigtige børns data på billeder.
- **Kodekommentarer forklarer hvorfor, ikke hvad.** Alle offentlige funktioner i `scoring`, `clock`, auth og sync har en docstring.
- **Dato og version** øverst i hver guide. Guider til forældre og børn må ikke henvise til funktioner, der er slået fra med feature flags i den aktive tur.

### 16.3 Kontrol i CI

- Markdown-lint og tjek af døde links i `docs/`.
- `openapi.yaml` valideres mod de faktiske routes.
- Hver regel-id i `docs/scoring.md` har mindst én test, der nævner id'et (simpelt grep-tjek).
- Ændringer i `migrations/` uden ændring i `docs/data-model.md` giver en advarsel i PR'en.
- PR-skabelonen har afkrydsningen "Dokumentation opdateret (eller ikke relevant, fordi …)".

### 16.4 Definition of Done (gælder alle opgaver)

En opgave er færdig, når:
1. koden virker lokalt og på testmiljøet,
2. tests er skrevet og grønne,
3. de berørte dokumenter i 16.1 er opdateret,
4. `CHANGELOG.md` er opdateret, hvis ændringen kan ses af brugere,
5. nye beslutninger er skrevet ind i `DECISIONS.md`.

