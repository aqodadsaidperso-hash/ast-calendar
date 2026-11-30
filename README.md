# AST Calendar

Calendrier des dates à risque utilisé par l'indicateur **AST News Guard** (AST — Aqodad Said Trading).

- `ast-calendar.json` : réunions FOMC (et réunions « stratégie » sans décision), BCE, BoJ, refunding du Trésor US, président et gouverneurs de la Fed, présidents votants au FOMC.
- `update_calendar.py` : relit les sources officielles (federalreserve.gov, ecb.europa.eu, boj.or.jp, home.treasury.gov). Une source illisible ne supprime jamais rien.
- Mise à jour automatique deux fois par semaine (GitHub Actions).

Adresse lue par l'indicateur :
`https://raw.githubusercontent.com/aqodadsaidperso-hash/ast-calendar/main/ast-calendar.json`
