# Upstream LMS v16.1.0 met interne Commerce

## Bron en grenzen

- Upstream: `frappe/lms` tag `v16.1.0`, commit
  `bab30db8a91543b9196c2fe76d635279cae3a918`.
- Forkbasis: `d40772671dbc34d5b42ab7696274e4af2f4de268`
  (`helder-v0.1.0-rc.1`, `feature/internal-commerce`).
- Integratiebranch: `chore/sync-upstream-v16.1.0-internal-commerce`.
- Alle 406 ontbrekende upstream-commits zijn via een merge opgenomen. Geen
  onuitgebrachte wijzigingen uit `develop` en geen rebase van bestaande branches.
- Frappe moet nu `>=16.0.0,<17.0.0` zijn. Payments blijft een afzonderlijke app.
  De validatie gebruikt Frappe 16.53.0 op
  `e8d41dd0061a32ee781caefe5d0b0d2bb7c15362` en onze Payments-fork op
  `4937abe551e78b7b4295a61524bca8a1e779d0df`.

## Behouden eigen functionaliteit

De runtimecode in `lms/lms_commerce/`, `frontend/src/commerce/` en
`lms/lms/access_policy.py` is ongewijzigd ten opzichte van RC1. Dit omvat tiers,
`price`/`coming_soon`, aanbod, rechten, eenmalige checkout, orders,
providercallbacks, aankoopgebonden grants, reconciliatie en de native routes.
Payments, branding en de centrale stack-pins zijn niet gewijzigd.

De kleine native aansluitpunten blijven bestaan. Native rechten blijven de
ondergrens: een externe policy kan toegang beperken, niet verruimen. Commerce
uit of een cursus zonder gekoppeld aanbod houdt het native gedrag. De
upstream-implementaties voor toetsbeoordeling, opdrachten en certificaten zijn
niet vervangen door eigen logica.

## Inhoudelijke conflictresolutie

- Het nieuwe `Alert` op de cursuspagina blijft behouden, met onze bestaande
  Commerce-voorwaarde voordat de native inschrijfacties worden getoond.
- De vernieuwde instellingeninterface vervangt de verwijderde oude component.
  Vertaling van keuzelabels en placeholders is overgezet naar
  `Layouts/settings/desktop/SettingsFields.vue`. Opgeslagen waarden blijven
  ongewijzigd. De mobiele kleurmodusvertaling volgt de verplaatste component.
- `after_migrate` behoudt Commerce-synchronisatie; de door upstream verwijderde
  LMS-searchhook is niet teruggeplaatst. Upstream gebruikt de Framework-indexer.
- `api.py` behoudt zowel de nieuwe rate-limiterimport als onze taalresolutie.
- Lesvoortgang behoudt de Commerce-policy naast de nieuwe native afrondingsregels.
- Toetsvervolgvoortgang controleert zowel de Commerce-policy als de nieuwe
  videoafrondingsvoorwaarde. Een zelfstandig toegestane lesgroeptoets wordt niet
  teruggedraaid door een geweigerde cursusvoortgangsschrijfactie.
- De Nederlandse PO-catalogus is met Babel op bericht-ID samengevoegd: alle
  2.850 oude vertalingen behouden, 149 nieuwe toegevoegd, totaal 2.999. Ook
  forkberichten die niet in de upstream-POT staan blijven behouden.
- Regressietests volgen de nieuwe SCORM-package-interface en de gewijzigde
  signatuur van `save_progress_after_quiz`. De permissiesnapshot controleert nu
  expliciet alle drie appmodules; de low-privilege-baseline is ongewijzigd,
  omdat Commerce geen native cursist-/gastrollen rechtstreeks DocPerms geeft.
- De guard tegen publicatie van upstream-Dockerimages vanuit onze fork blijft
  actief.

## Validatie

- 242 frontendtestsuites, 2.596 tests geslaagd, inclusief Commerce, checkout,
  tierkeuze, vertalingen en de nieuwe upstream-interface.
- Frontendproductiebuild inclusief signup-select geslaagd vanuit een export van
  de kandidaatbron in een geïsoleerde Bench-directory. Geen assets van de
  bestaande dev-site vervangen.
- Acht Nederlandse catalogustests, Ruff en Python-compilatie geslaagd.
- Nieuwe installatie en `bench migrate` geslaagd op een aparte testsite.
- Echte RC1 → v16.1.0-migratie op een tweede testsite geslaagd. Voor/na-records van
  cursus, inschrijving, gebruiker, rollen, tier met prijs en `coming_soon`, aanbod
  en handmatig toegangsrecht zijn gelijk. Na de upgrade werken cursusdecoratie
  en Mijn toegang met hetzelfde recht. Checkout bleef uit.
- Alle 101 Commerce-/access-policytests zijn geslaagd.
- De brede servertest heeft 2.048 tests uitgevoerd, maar is niet volledig groen:
  de quiz-concurrencytest faalt met een MariaDB-transactieconflict en één
  certificaattestklasse strandt in de fixtureopbouw op een verwijzing naar een
  verwijderde testbadge. De overige testgroepen slagen, met drie upstream-skips.
- De concurrencyfout is ook met ongewijzigde upstream `v16.1.0` gereproduceerd.
  De badge- en certificaatmodules slagen afzonderlijk op zowel upstream als de
  fork; het cacheprobleem in de gecombineerde suite blijft een aandachtspunt.
  Een first-admin-test faalt bovendien op een schone site bij zowel upstream
  als de fork, maar slaagt in de latere brede run met opgebouwde testfixtures.
  Het integratieverslag van de stack bevat de logs en exacte uitsplitsing.

Dit is een bronintegratie, geen productieacceptatie. Geen browser-E2E of echte
betaling is uitgevoerd. Buildwarnings over componentnamen, chunkgrootte,
Browserslist en de verouderde Vite-optimalisatieoptie zijn geen mergeconflicten,
maar blijven aandachtspunten bij acceptatie.

## Volgende uitrol

Deze branch is niet automatisch gepubliceerd of geïnstalleerd. De bestaande
dev-site, gebruikersdata, providerinstellingen en stackmanifesten blijven intact.
Publiceer/installatie-pin pas na akkoord; ongepubliceerde bron vereist een
expliciete Git-bundle. Maak voor een bestaande site eerst een back-up en draai
migraties, assetbuild, Nederlandse MO-compilatie en browserrooktests op acceptatie.
Een site met het oudere losse Commerce- of subscription-tiers-prototype vereist
nog steeds een afzonderlijk migratieplan.
