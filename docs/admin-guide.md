# Adminguide til KØS Vinterpas

Version 0.1.0 (pilot) · 13. december 2026

Log ind med din KØS-konto (admin-rolle). Du er som standard i brugervisning og ser appen som en almindelig bruger. Åbn **Mere > Skift til admin** (nederst i menuen; i sidebjælken på tablet og computer) for at komme til adminvisningen: en violet ramme med ADMIN-stribe og punkterne Pilotstatus, Ture, Invitationer og Tid og jobs. **Tilbage til appen** (stribe eller menu) skifter tilbage. Åbner du en `/admin`-adresse direkte, skifter appen selv til adminvisning. Skærmbillederne er fra testdata.

<img src="img/admin-menu.png" width="240" alt="Admin-menu">

## 1. Opret en tur
1. Admin > **Tur og rute** > vælg **Ny tur**.
2. Udfyld **Nøgle** (små bogstaver, tal og bindestreg, kan ikke ændres), dansk og engelsk navn, og tryk **Opret tur**.
3. Under **Datoer og regler**: første og sidste dag, rutens længde i sømil, efterregistrering til og med, mindste antal sejlere pr. besætning, deltagelsesmål, joker (én pr. tur eller pr. måned).
4. Under **Til og fra**: marker **Pilottur** og **Kun med invitation**. Slå besætninger, billedkode og feedback fra/til efter behov (besætninger er ikke slået til i Ven Rundt).

<img src="img/admin-tour.png" width="240" alt="Tur og rute">

## 2. Måleuger, rute og ugetekster
- **Måleuger:** tryk **Gendan uger fra datoerne**, når datoerne er sat. Det kan ikke gøres, når der er lukkede uger.
- **Havne:** **Tilføj havn** med rækkefølge, sømil fra start (højst rutens længde) og placering på kortet (x 0-1000, y 0-700).
- **Ugetekster:** en lille tekst pr. uge på dansk og engelsk, fx ugens knob.

## 3. Invitationer (CSV)
1. Admin > **Invitationer** > **Tilføj invitationer**.
2. Indsæt én e-mailadresse pr. linje, eller vælg en CSV-fil med kolonnen `email`.
3. Sæt kryds i **Send invitationerne med det samme**, eller send senere med **Send** pr. række. Brug **Send igen** ved behov.
4. Resultatet viser nye, dubletter, allerede brugte og ugyldige linjer. Filtrér listen på status (ikke sendt, sendt, brugt, udløbet).

Invitationers e-mails slettes automatisk 30 dage efter, at de er brugt eller udløbet.

<img src="img/admin-invites.png" width="240" alt="Invitationer">

## 4. Pilotstatus
Admin > **Pilotstatus** viser: pilotfamilier, aktivering (hvor mange der har logget et pas, og medianen af timer til første pas), parrede barneenheder, push slået til, invitationsstatus, ugens sværeste og "Hvordan var det?", fejlrapporter og seneste feedback. **Hent feedback som CSV** henter alt til evaluering.

<img src="img/admin-pilot.png" width="240" alt="Pilotstatus">

## 5. Afslut en tur
Der er ingen "afslut"-knap. En tur slutter af sig selv efter **Sidste dag**: ugerne lukkes af det daglige job kl. 03, og forsiden viser "Tak for turen". Mærker og måleuger gemmes til næste tur. Vil du forlænge eller forkorte en tur, ret **Første/Sidste dag** (kun muligt, så længe der ikke er lukkede uger). Vil du lukke en uge med det samme, brug **Kør ugelukning nu** (se punkt 7).

## 6. Slettejob
Et dagligt job (kl. 04) sletter automatisk:
- invitationer 30 dage efter brug eller udløb,
- notifikationslog efter 6 måneder,
- feedback ved dens slettedato (31. marts 2027),
- **familier uden aktivitet i 12 måneder** (hård sletning, kun en indholdsløs auditlinje bliver tilbage),
- udløbne sessioner, parringskoder og login-forsøg.

Jobbet er sikkert at køre igen. Forældre kan også selv slette deres familie under Indstillinger.

## 7. Falsk tid på test
Kun på lokal/test (ikke produktion). Skift til admin og åbn **Tid og jobs** (den falske tid gælder også, når du er tilbage i brugervisning):
- **Sæt tid** til en dato og et klokkeslæt, eller **Lad tiden løbe videre derfra**.
- **Brug rigtig tid** nulstiller.
- Knapperne **Kør ugelukning nu**, **Send påmindelser nu** og **Opdatér søkortet nu** kører jobbene med det samme.

Alternativt sætter du `FAKE_NOW` i `.env` (se README). Husk at slå falsk tid fra igen bagefter.
