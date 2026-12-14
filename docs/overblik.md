# KØS Vinterpas – overblik

> Version 1 · 14.12.2026 · til bestyrelse, trænere og nye frivillige. De præcise regler står i [scoring.md](scoring.md), beslutningerne i [DECISIONS.md](../DECISIONS.md) og hele specifikationen i [CLAUDE.md](../CLAUDE.md).

## Hvad og hvorfor

Vinterpas er klubbens app til **vintertræning derhjemme**. Den skal holde fast i en lille, fast rutine, så sejlerne er stærke og smidige, når sæsonen starter.

- **Målet er 2 korte pas om ugen.** Det handler om, *om* man træner, aldrig om *hvor godt*. Der er ingen tider, gentagelser eller testresultater.
- **Alene eller sammen tæller lige meget.** Et barn kan træne alene på sin egen telefon, eller hele familien kan være med.
- **Ingen skam.** Har man misset en uge, tager jokeren over. Ingen skærm skriver "brudt" eller "mistet".
- **Fællesskab frem for konkurrence.** Klubbens samlede indsats sejler en båd rundt på et søkort. Der er ingen ranglister over børn eller familier.

Appen er en web-app (PWA), som man lægger på hjemmeskærmen. Den virker også uden net og findes på dansk og engelsk.

## Hvem bruger den

| Hvem | Hvordan | Ser |
|---|---|---|
| **Forælder** | Logger ind med sin KØS-konto | Hele familien: hver sejlers uge, pas og mærker |
| **Barn under 15** | Ingen e-mail eller adgangskode. Forælderen parrer barnets telefon/tablet med en QR-kode | Sin egen uge, familiens prikker, søkortet og mærker |
| **Ung 15+** | Egen KØS-konto | Som barnet, og kan selv vælge at træne uafhængigt af familien |
| **Træner** | KØS-konto med trænerrolle | Om sejlerne har været aktive eller stille. Ingen detaljer |
| **Admin** (2-3 i bestyrelsen) | KØS-konto med adminrolle | Ture, invitationer, pilotstatus og samlede tal |

## Træningen

Tre korte pas, der skiftes mellem, plus to valgfrie former:

| Pas | Træner | Tid |
|---|---|---|
| **Pas A** "Hæng ud og hold kursen" | Styrke og udholdenhed til at hænge ud og holde båden flad (træstammen, planke, bro, armstrækninger, sidehop, superman) | 5½ min (1 runde) eller **9 min** (2 runder) |
| **Pas B** "Slag og bomning" | Hurtige fødder, balance og skift (T-stand, udfald, sideplanke, bird dog, bjørnekravl, sideskridt) | 5½ eller 9 min |
| **Mikropas** | 3 øvelser à 45 s | 3 min |
| **Langt pas** (valgfrit) | 3 runder af A eller B | 13½ min |
| **Bonus** | Leg eller familieudgave | 5-15 min |

**Træn nu** guider gennem passet med timer: opvarmning, 6 øvelser med 20 s arbejde og et tydeligt gult **SKIFT** på 15 s imellem, og til sidst udstrækning. Hver øvelse har en animation og en linje om, hvorfor den er god i jollen. Bagefter vælger man, hvem der var med, og passet er logget.

Har man trænet uden appen (fx efter øvelseskortene på papir), logger man passet med to tryk.

## En typisk uge for en familie

1. **Hjem** viser "I dag": dagens forslag (fx "Pas B"), et valg af tid (3 / 5½ / 9 / 13½ min) og den store knap **Træn nu**.
2. Under forslaget ses ugens dage. Dage med træning fyldes ud, og ingen dag bliver rød.
3. Når en sejler har 2 pas, er **ugen hjemme**, og det fejres. Ekstra pas er velkomne og tæller som træningsdage, men giver ikke flere point.
4. Påmindelser kommer som standard højst på familiens to valgte ankerdage. Familien kan selv slå "Lidt hver dag" til: så også andre dage, højst 4 om ugen og aldrig to dage i træk. Aldrig om natten og ikke hvis man allerede har trænet. Familier uden push får en kort mail mandag.

Tallene på Hjem:

- **Træningsdage**: alle dage, man har trænet. Tallet kan kun stige.
- **Uger i træk**: uger med 2 pas. Jokeren redder én uge pr. tur (piloten) eller pr. måned (Sjælland Rundt).
- **Joker**: om den er klar eller brugt.

## Ture

| | Ven Rundt (pilot) | Sjælland Rundt |
|---|---|---|
| Datoer | 16.12.2026 – 05.01.2027 | 10.01 – 31.03.2027 |
| Deltagere | 5-10 inviterede familier, men alle med en konto kan være med | Hele ungdomsafdelingen |
| Ekstra | Feedback i appen, fejlknap, pilotstatus for admin | Besætninger (holdbjælker uden navne), genstart i vinterferien |

Mellem turene (6.-9. januar) ligger skibet i **havn**: man kan ikke logge pas, og streaken venter. Mærker og træningsdage følger med til næste tur.

## Hvad klubben kan se, og hvad den ikke kan

- **Andre familier ser aldrig** en anden families navn eller data, kun klubbens samlede distance og besætningernes procent, når der er mindst 5 sejlere.
- **Trænere** ser kun "aktiv / stille 1 uge / stille 2+ uger" pr. sejler, så de kan tage en venlig snak.
- **Admin** ser samlede tal for fastholdelse, ikke pr. familie.
- Børn under 15 har kun kaldenavn, avatar og fødselsår/-måned. Der er ingen fritekst om børn og ingen helbredsdata.

Detaljer: [PRIVACY.md](../PRIVACY.md).

## Status og næste skridt

- **Klar til pilot:** onboarding, børnekonti med QR-parring, Træn nu, Log pas (også offline), Hjem, søkort, mærker, påmindelser, mandagsmail, feedback og pilotstatus.
- **Kommer før Sjælland Rundt** (havneopholdet 6.-9.1.): besætninger og holdscore, billedkode på fælles iPad, unge 15+ og overgangen ved 15 år, push til børnenes enheder, trænervisning, dashboard og eksport.
- **Bør gøres af mennesker:** en træner læser øvelsesteksterne og animationerne igennem, ruten måles på søkort, og bestyrelsen godkender PRIVACY.md.

## Videre læsning

| Til | Læs |
|---|---|
| Forældre og børn | [parent-guide.md](parent-guide.md) ([en](parent-guide.en.md)), [kids-guide.md](kids-guide.md) |
| Trænere | [trainer-guide.md](trainer-guide.md) |
| Admin | [admin-guide.md](admin-guide.md) |
| Begreber | [domain.md](domain.md) |
| Udviklere og drift | [README.md](../README.md), [architecture.md](architecture.md), [operations.md](operations.md) |
