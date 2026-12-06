# Tierabonnementen – lokale acceptatiekandidaat

Deze featurebranches van LMS én Payments horen bij elkaar. Bouw en migreer ze eerst op een afzonderlijke testsite. De nieuwe abonnementsroute weigert live sleutels, ook als eenmalige checkout live mag betalen. Upgraden activeert niets. Geen losse Commerce-app en geen wijziging aan bestaande cursusaankopen of handmatige rechten.

## Inrichten en doorlopen

1. Configureer een bereikbaar HTTPS-`host_name`, een Mollie-testgateway, achtergrondworkers en gepubliceerde, versiegebonden **abonnementsvoorwaarden**. Schakel Commerce in en kies de gateway in Commerce Settings. Laat live betalingen uit. De aparte optie **Enable tier subscriptions (test gateway only)** is niet de schakelaar voor losse cursussen.
2. Zet **Sell as monthly or annual subscription** bewust aan per te verkopen tier. `Price` is het totale maandbedrag in EUR; **Annual prepayment discount (%)** geldt uitsluitend bij jaarbetaling. Voorbeeld, niet de standaardprijs: €20 per maand en 15% korting geeft €204 per jaar in één betaling (besparing €36). De server rekent één keer af op eurocenten. Een uitgeschakelde of als *Coming soon* gemarkeerde tier is niet te koop.
3. Koppel gepubliceerde zelfstudiecursussen via een ingeschakeld Commerce Offering met `Tier` of `Tier or Purchase` aan het juiste niveau. `Purchase` blijft een losse aankoop. Een abonnement omzeilt geen inschrijving of publicatieregel.
4. Bij de eerste login krijgt een nieuwe websitegebruiker de optionele tierkeuze (bestaande doorverwijzingen gaan voor). Overslaan kan; de ingang blijft bereikbaar via Mijn toegang, de studentstartpagina, de catalogus en een geblokkeerde tiercursus.
5. Kies maand of jaar. Je ziet het bedrag van vandaag, de verlengfrequentie, voorwaarden en de eerste verlengdatum bij betaling vandaag. Er zijn twee aparte, niet vooraf aangevinkte bevestigingen. Een keuze, browserretour of actief providerabonnement is geen betaalbewijs. De eerste Mollie-betaling gebruikt `sequenceType=first` en `method=ideal`; geen apart Wero-pad is geverifieerd. Mollie moet een geldig, passend SEPA-mandaat bevestigen voordat de betaalde periode automatisch wordt verlengd. De volgende termijn heeft hetzelfde afgesproken totaal en begint niet direct bij afrekenen.
6. Na opzegging stopt de verlenging; betaalde perioden blijven toegankelijk tot hun einde. Geen tussentijdse verrekening, dubbele overeenkomsten of stilzwijgende upgrades. Een volledige terugboeking trekt alleen het recht van de betreffende betaling in.

## Vier seed-accounts met één gedeeld wachtwoord

De seeder is **geen** migratie, HTTP-endpoint of automatische deploy-stap. Hij maakt vier normale websitegebruikers met alleen de studentrol, twee gepubliceerde QA-cursussen met besloten oefenlessen en echte lokale testrecords voor abonnement/aankoop/inschrijving. De synthetische gateway heeft geen controller of credentials en wordt nooit als standaardgateway geselecteerd. Er worden geen incasso’s, providerverzoeken of welkomstmails verstuurd. De bestaande, ingeschakelde tier `Brightmind` wordt gebruikt, niet gewijzigd; de testabonnees krijgen dus ook toegang volgens de gewone regels voor die tier.

| Gebruiker | QA – Alleen met abonnement | QA – Alleen na cursusaankoop |
|---|---|---|
| `qa-nieuw@example.invalid` | nee | nee |
| `qa-abonnee@example.invalid` | ja | nee |
| `qa-koper@example.invalid` | nee | ja |
| `qa-beide@example.invalid` | ja | ja |

Een kaart of beschrijving mag zichtbaar zijn: verifieer de **lesinhoud**. De toegestane cursussen zijn al ingeschreven. Het synthetische abonnement geeft één maand toegang vanaf het seeden, zonder automatische verlenging. Gebruik `qa-nieuw` of een nieuw eigen testaccount voor een echte Mollie-testcheckout; die verandert de beginsituatie.

Vanaf een interactieve Bench-terminal, **pas na installatie van de featurebranch**, met `host_name` op de acceptatie-origin of een lokale `*.test`/`*.localhost`-site, Commerce aan, live betalingen uit en Brightmind ingeschakeld:

```bash
bench --site <testsite> set-config --parse allow_commerce_qa_seed 1
bench --site <testsite> execute lms.lms_commerce.seed_acceptance.run
bench --site <testsite> set-config --parse allow_commerce_qa_seed 0
```

Voer het gedeelde testwachtwoord twee keer in de verborgen prompt in (minimaal 16 tekens). Deel het via je wachtwoordmanager, niet via Git, `.env`, commandoregel of chat. De seed weigert bij naamconflicten vóór hij iets wijzigt en reset nooit bestaande wachtwoorden. Voer de laatste regel ook na een fout uit. Uitzetten van de seed-optie blokkeert **niet** de aangemaakte accounts: schakel ze na de test uit in **Desk → User** en depubliceer de twee QA-cursussen. Gebruik deze accounts niet op productie. Maak een snapshot vóór het seeden als je de matrix later exact wilt herstellen.

## Grenzen vóór vrijgave

Dit is een **testkandidaat**, niet vrijgegeven voor verkoop. Test op de echte acceptatiesite beide termijnen, iDEAL/mandaat en openbare webhook, retour, annulering, herhaalde/vertraagde callbacks, mislukte incasso en refund/stornering. Controleer ook de definitieve prijs, voorwaarden, btw en opzegregels. Er is geen factuur- of dunning-engine. Bij accountrotatie, onzekere providerstatus of een ontbrekende callback: controleer Commerce Subscription, Commerce Subscription Payment en Payments Integration Request naast het Mollie-dashboard. Niet nogmaals belasten, handmatig een andere machtiging kiezen of een open overeenkomst verwijderen. Een onzekere start/activering wordt na 12 uur niet blind opnieuw verstuurd. Voor productie zijn aanvullende operationele reconciliatie, provideracceptatie en een expliciet vrijgavebesluit vereist.
