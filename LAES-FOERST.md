# KØS Vinterpas – startpakke til Claude Code

Pakken indeholder alt, Claude Code skal bruge for at bygge **KØS Vinterpas** (vinterpas.kossejlsport.dk).

## Sådan bruger du den
1. Opret et nyt repo (fx `vinterpas`) og pak zip-filen ud i roden, så `CLAUDE.md` ligger øverst.
2. Start Claude Code i mappen og skriv fx:
   > Læs CLAUDE.md og LAES-FOERST.md. Start med afsnit 0 og 0a (undersøg Logbog og brugeradministrationen på test.kossejlsport.dk) og afsnit 15 (lokal opstart). Skriv DECISIONS.md, før du bygger. Målet er pilot-MVP til Ven Rundt onsdag 16.12 (afsnit 14).
3. Giv Claude Code adgang til Logbogs repo og brugeradministrationens repo, så den kan genbruge mønstre (afsnit 0).

## Indhold
| Sti | Hvad | Bruges til |
|---|---|---|
| `CLAUDE.md` | Byggespecifikationen (version 9) | Claude Codes hovedinstruks |
| `content/pas.json` | Startindhold: pas A/B, øvelser, Sådan gør du, lettere/sværere, **Træner** og **Hvorfor i jollen** (da/en), pastyper inkl. langt pas | Indlæses af appen (afsnit 1c-1d). Rettes af trænere uden kodeændring |
| `assets/animations/*.mp4` | 12 animerede loops (960×720, 30 fps, 8 s, ingen tekst/lyd) | Vises på stationsskærmen: `autoplay muted loop playsinline` |
| `design/skitser.pdf` / `.html` | Øvelseskort, partnerkort, pastyper, søkort (Ven Rundt, Sjælland Rundt), køleskabsskema, app-wireframes | Visuel reference for UI og trykmateriale |
| `design/animationer-oversigt.mp4` | Alle 12 animationer med titler | Gennemsyn |
| `design/skitser-kilde/`, `design/animationer-kilde/` | Python-scripts, der genererer skitser og animationer | Ret figurer eller tekster og generér igen |
| `docs/research/` | De tre research-rapporter (program, familierutine, app og fastholdelse) | Baggrund og begrundelser. Henvis til dem i `docs/` |

## Skal tjekkes af mennesker før produktion
- Distancer på søkortene (måles på rigtigt søkort) → `tour.route_total_nm` og `route_port`.
- Teksterne i `content/pas.json` og sejlerlegene læses igennem af en træner.
- Brugeradministrationen på test.kossejlsport.dk må ikke nulstilles, så længe produktion bruger den (CLAUDE.md afsnit 0a).
- Privatlivstekst og DPIA (`PRIVACY.md`) godkendes af bestyrelsen.

Genskab skitser: `cd design/skitser-kilde && python3 build.py` (kræver Python). Genskab animationer: `pip install cairosvg && python3 design/animationer-kilde/anim.py assets/animations` (kræver ffmpeg).
