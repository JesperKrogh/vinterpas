# Ændringslog

Alle brugervendte ændringer pr. version. Formatet følger [Keep a Changelog](https://keepachangelog.com/da/1.1.0/).

## [Ikke udgivet]

### Ændret
- **Admin:** "Skift til admin" forsvinder ikke længere fra menuen, når der er gået mere end en time siden dit login på hovedsitet. Knappen fornyer adminadgangen via hovedsitet og åbner adminvisningen. "Skift testperson" står kun i adminvisningen på testmiljøet.
- **Ingen invitation påkrævet:** Alle med en konto i klubbens brugeradministration kan nu oprette en familie og være med, også i Ven Rundt. Invitationer kan stadig sendes, men er ikke et krav.

### Tilføjet
- **Adminvisning:** Som admin ser du nu appen præcis som en almindelig bruger. Nederst i menuen står "Skift til admin", som viser en violet adminramme med Pilotstatus, Ture, Invitationer og Tid og jobs (tidsmaskinen flyttede hertil fra bjælken øverst). "Tilbage til appen" skifter tilbage.
- **Appen på tablet og computer:** På en iPad eller computer har appen nu en menu i venstre side i stedet for fanerne i bunden, og skærmene bruger pladsen: Hjem, søkortet, Træn, øvelserne, mærkerne og familien vises i flere kolonner, Log pas åbner som et vindue midt på skærmen, og Træn nu viser animationen og uret side om side. På telefonen er alt som før.
- **Prøveperiode før Ven Rundt:** Før den første tur starter kan I allerede bruge **Træn nu** og **Log pas**. Forsiden viser "Prøveperiode", dagens forslag, ugens dage og **Træningsdage**. Prøvepas tæller i Træningsdage, men ikke i ugen, streak, mærker eller på søkortet. Når turen starter, siger forsiden "Ven Rundt er startet – nu tæller det!".

### Ændret
- Påmindelser og genstartsmails siger nu "3 minutter tæller" (det korteste pas).
- **Træn nu:** hver øvelse varer 20 sekunder, og derefter er der 15 sekunders **skift**: skærmen bliver gul med "SKIFT" og viser den næste øvelse. Passene tager nu 5½ / 9 / 13½ minutter (mikropas 3).
- Animationerne af øvelserne kører i det rigtige tempo: holdeøvelser holder hele tiden, og gentagelser har et roligt tempo.
- Sproget, du vælger (DA/EN), huskes på enheden, også efter login og genindlæsning.
- Pas A og B fortæller, hvad de træner. Ved langt pas, mikropas og "Bygger på" i Log pas vælger man mellem to kort med fokus og øvelsernes navne.
- Forsiden starter med **I dag**: dagens forslag til et pas, valg af tid (3 / 5½ / 9 / 13½ min) og knappen **Træn nu**. "Har I trænet? Log det" åbner Log pas som før.
- Tiden står alle steder: 2 pas om ugen, min 3, normalt 9, max 13½ minutter. Log pas viser tiden på hvert pas.
- Fanen Øvelser hedder nu **Træn** og starter med "Start et pas".
- Forsiden viser **Træningsdage** og **Uger i træk**; måleuger i alt og længste streak står under.
- Et 3. pas eller flere i samme uge fejres som "Ekstra sejlads!" (ingen ekstra point).
- Et pas, der blev gemt uden net, tæller nu også, selvom telefonen først kommer online mere end 7 dage senere (op til 14 dage).

### Tilføjet
- **Lidt hver dag:** en valgfri indstilling under Påmindelser (fra som standard). Så får forældre og unge 15+ også en blid påmindelse på andre dage end ankerdagene: højst 4 om ugen, aldrig to dage i træk, og ingen når ugen er hjemme.
- Opvarmning og udstrækning har nu en animation for hvert trin, både i Træn nu og på siden for pas A og B.
- **Træn nu:** et guidet pas med opvarmning, nedtælling på hver øvelse, pause og udstrækning. Bagefter vælger man, hvem der var med, og gemmer passet. Mikropas kan bytte øvelser, og bonus viser forslag til lege.
- Ugens dage på forsiden: en prik for hver dag, sejleren har trænet.
- Testmiljøet: en admin kan logge ind som en testperson via Dev-login.
- Udvikling: `make docs-screenshots` laver skærmbillederne til guiderne fra testdata.

## [0.1.0] – 2026-12-13 (pilot)

### Ændret
- iPhone/iPad: forsiden for forældre og unge viser et kort, der fører til vejledningen om hjemmeskærmen. Barnets parringsside og forældrenes parringsark siger, at appen skal lægges på hjemmeskærmen først.
- Forsiden viser en rolig tekst i stedet for to nuller, før første måleuge er afsluttet.
- Familie: forælderen vises kun under Forældre, og Fjern på enheder hedder Fjern enhed og har en tydelig ramme.
- Lange titler i topbaren ombrydes i stedet for at blive afkortet. Havnemærket hedder kun havnens navn. Fanen på /barn hedder Skriv kode og har en Tilbage-knap.

### Tilføjet
- Udvikling: `make preview` kører den byggede app med service worker på port 8090, og dev-serveren kan nås via en HTTPS-tunnel (`VITE_ALLOWED_HOSTS`).
- Login med KØS-kontoen via invitation, og familie-opsætning med navn, ankerdage og sejlere.
- Log pas (A, B, langt pas, mikropas, bonus) med valg af, hvem der var med, også uden net. Fortryd et pas.
- Ugens bøjer, streak, joker, måleuger og fælles uger på forsiden.
- Klubbens båd på søkortet, mærker og øvelsesbibliotek.
- Børn kan få appen på egen enhed med QR-kode eller 6-cifret kode.
- Påmindelser på ankerdage (fra som standard) og mandagsstatus på mail.
- Pause, udmeldelse, hent data og sletning af familien under Indstillinger.
- Inviter en medforælder.
- Ikonmærket på appen (Badging) forsvinder igen, når alle sejlere har nået ugens mål.
- "Sådan virker appen" for voksne og i børnesprog, dansk og engelsk.
- Adminskærme til pilotstatus, tur og rute, og invitationer (CSV).
- Vejledninger: forældre (dansk/engelsk), børn, trænere og admin.

### Rettet
- Søkortets "Uge for uge" følger nu sproget (Week 51 på engelsk). Ensartede ord: Fællespas, Måleuger, "6-10 minutter pr. pas", og "To tryk og så er det gemt". Slet-knapper i admin er røde, og fejlrapporter viser ikke længere en rå sti.
- En sejler, der sætter på pause, genaktiverer og sætter på pause igen, beholder de første pause-uger som neutrale uger. Før kunne de blive talt med igen ved næste ugelukning, så streaken eller jokeren blev påvirket bagud.
- Havneophold: det er ikke længere muligt at logge pas bagud i den sidste tur eller fortryde pas, mens flåden ligger i havn, så frosne streaks ikke ændrer sig.
- Invitation som medforælder: velkomsten viser nu familiens navn og hvem der har inviteret, og man bliver kun en del af familien efter at have bekræftet (eller kan oprette sin egen familie i stedet). En medforælder-invitation fra en anden familie kan ikke længere overtage eller blokere klubbens pilotinvitation, og man kommer aldrig ind i en anden familie uden selv at have fulgt linket.
- "Hvordan var det?" efter et pas kan kun besvares af nogen, der kan se passet: et barn kun for pas, det selv var med i.
- Parring af børneenheder kan ikke længere slås fra for alle med mange forkerte koder fra få adresser; en familie, der taster den rigtige kode, kommer stadig ind.
- Login er begrænset til 30 forsøg pr. 15 minutter pr. adresse, og et nyt login fra samme browser erstatter den gamle session.
- Sletning af en familie fjerner nu også familiens rækker i login-begrænsningen, så familiens id ikke findes i nogen tabel bagefter.
- Invitationslinks, parringskoder og afmeldingslinks skrives ikke længere i klartekst i serverens access-logs.
- Et pas, der lå i offline-køen og blev afvist (fx for gammelt), forsvinder ikke længere i tavshed: appen viser en besked, så datoen kan rettes og passet logges igen.

### Ikke med endnu
- Besætninger og besætningsscore, billedkode på delt enhed, trænervisning og eksport for admin (fase 3).
