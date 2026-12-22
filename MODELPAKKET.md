# Modelpakket – uitwisselingsformaat versie 1

Een **modelpakket** is één ZIP-bestand met de gegevens en foto's van **één** schaalmodel. Je importeert het in de app met **Modelpakket importeren** (naast **+ Model toevoegen**). De app vult dan het gewone formulier "Model toevoegen". Pas **Model opslaan** registreert het model.

Dit document is de afspraak tussen de maker van een pakket (bijvoorbeeld ChatGPT) en de importeur (`modelpakket.py`). Een voorbeeld staat in [`voorbeeld/modelpakket-voorbeeld.zip`](voorbeeld/modelpakket-voorbeeld.zip). Het bevat demonstratiegegevens, geen echte inventaris. [`voorbeeld/maak_voorbeeldpakket.py`](voorbeeld/maak_voorbeeldpakket.py) maakt het opnieuw aan.

---

## 1. Inhoud van de ZIP

```
modelpakket.zip
├── model.json          verplicht, in de hoofdmap, exact deze naam
└── fotos/              aanbevolen map voor de foto's
    ├── 01-overzicht.jpg
    ├── 02-achterzijde.jpg
    └── 03-bodemplaat.jpg
```

- De ZIP bevat de **echte afbeeldingsbestanden**. Geen links, geen externe adressen, geen verwijzingen naar bestanden buiten de ZIP.
- Alleen foto's die in `fotos` van `model.json` staan, worden geïmporteerd. Andere bestanden worden gemeld en genegeerd.
- Compressie: *stored* of *deflate*. Geen versleuteling.

### Grenzen


| Wat                                        | Grens                                              |
| -------------------------------------------- | ---------------------------------------------------- |
| ZIP-bestand                                | hoogstens 80 MB                                    |
| Onderdelen in de ZIP (bestanden en mappen) | hoogstens 50                                       |
| `model.json`                               | hoogstens 1 MB, UTF-8 (een BOM mag)                |
| Foto's in `fotos`                          | hoogstens 20                                       |
| Eén foto (werkelijk uitgepakt)            | hoogstens 15 MB                                    |
| Alle foto's samen (werkelijk uitgepakt)    | hoogstens 75 MB                                    |
| Afmetingen per beeld                       | hoogstens 20 000 pixels per zijde en 100 megapixel |
| Animaties (GIF, WebP, PNG)                 | hoogstens 300 beelden en samen 400 megapixel       |
| Bestandsnaam in de ZIP                     | hoogstens 255 tekens                               |

Fotoformaten: **JPG, PNG, WebP en GIF**. Het type wordt bepaald door de inhoud, niet door de extensie. Elk beeld wordt volledig gedecodeerd, bij animaties elk beeld apart. Beschadigde of afgebroken bestanden worden niet aanvaard. Het originele bestand wordt ongewijzigd bewaard; er wordt niet opnieuw gecomprimeerd.

### Bestandsnamen

Toegestaan zijn alleen relatieve paden met `/` als scheidingsteken, bijvoorbeeld `fotos/01-overzicht.jpg`. **Geweigerd** worden:

- absolute paden (`/…`), stationsletters of `:`, `\`, `..`, `.` en lege padonderdelen;
- symbolische links en andere speciale bestanden;
- twee namen die alleen in hoofd- en kleine letters verschillen.

---

## 2. model.json

```json
{
  "format": "schaalmodellen-modelpakket",
  "schema_version": 1,
  "package_id": "7e84c0d0-cb90-4b79-8ac6-5a3f2a94f143",
  "model": {
    "merk": "Voorbeeldmerk",
    "model_uitvoering": "Voorbeeldmodel",
    "bouwjaar": null,
    "merk_modelauto": null,
    "artikelnummer": null,
    "conditie": null,
    "schaal": "1:18",
    "oplage": null,
    "locatie": null,
    "doos": "onbekend",
    "vraagprijs_zonder_doos": null,
    "vraagprijs_met_doos": null,
    "vraagprijs_met_doos_als_nieuw": null,
    "status_2dehands": null,
    "opmerking": null,
    "chatgpt_url": null,
    "tekst_zoekertje": null
  },
  "fotos": [
    { "bestand": "fotos/01-overzicht.jpg", "omschrijving": "Overzicht" },
    { "bestand": "fotos/02-achterzijde.jpg", "omschrijving": "Achterzijde" },
    { "bestand": "fotos/03-bodemplaat.jpg", "omschrijving": "Bodemplaat" }
  ],
  "waarschuwingen": []
}
```

### Hoofdonderdelen


| Sleutel          | Verplicht | Type            | Regel                                                                                                                                                                         |
| ------------------ | ----------- | ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `format`         | ja        | tekst           | exact `"schaalmodellen-modelpakket"`                                                                                                                                          |
| `schema_version` | ja        | geheel getal    | exact `1`; een andere waarde (ook `"1"` of `1.0`) wordt geweigerd                                                                                                             |
| `package_id`     | ja        | tekst           | UUID in kleine letters met streepjes, bijvoorbeeld `"7e84c0d0-cb90-4b79-8ac6-5a3f2a94f143"`. Elk nieuw pakket krijgt een **nieuwe** UUID. Het is géén inventarisnummer.     |
| `model`          | ja        | object          | de modelgegevens, zie hieronder; mag leeg zijn (`{}`)                                                                                                                         |
| `fotos`          | ja        | lijst           | mag leeg zijn (`[]`), hoogstens 20 items                                                                                                                                      |
| `waarschuwingen` | nee       | lijst met tekst | meldingen van de export, bijvoorbeeld "Foto 4 uit de chat was niet beschikbaar." Hoogstens 100 meldingen van elk hoogstens 2000 tekens. Ontbreekt de sleutel, dan geldt `[]`. |

Strikte JSON:

- Een sleutel die **twee keer** in hetzelfde object staat, weigert het hele pakket.
- `NaN`, `Infinity` en `-Infinity` worden geweigerd.
- Een onbekende hoofdsleutel wordt gemeld en niet overgenomen.

### Modelgegevens (`model`)


| Sleutel                         | Appveld                       | Type      | Toegestane waarden                                                                                                                          |
| --------------------------------- | ------------------------------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `merk`                          | Merk (echte auto)             | tekst     | merk van de echte auto                                                                                                                      |
| `model_uitvoering`              | Model / uitvoering            | tekst     |                                                                                                                                             |
| `bouwjaar`                      | Bouwjaar (echte auto)         | tekst     | `"1967"` of een bevestigde periode zoals `"1960–1965"`. Een periode wordt als tekst bewaard, niet ingekort.                                |
| `merk_modelauto`                | Merk modelauto (fabrikant)    | tekst     |                                                                                                                                             |
| `artikelnummer`                 | Modelnr. / artikelnummer      | **tekst** | altijd tussen aanhalingstekens, zodat voorloopnullen blijven: `"01234"`                                                                     |
| `conditie`                      | Conditie                      | tekst     | `Nieuw`, `Als nieuw`, `Zeer goed`, `Goed`, `Redelijk`, `Beschadigd`, of een waarde die al in de inventaris voorkomt. **Geen** `Nieuwstaat`. |
| `schaal`                        | Schaal                        | tekst     | bijvoorbeeld `"1:18"`. Bij `null` vult de app **geen** standaardschaal in.                                                                  |
| `oplage`                        | Oplage                        | tekst     | alleen indien bevestigd                                                                                                                     |
| `locatie`                       | Locatie                       | tekst     | alleen als de eigenaar ze heeft opgegeven; nooit zelf toekennen                                                                             |
| `doos`                          | Doos (ja/nee/onbekend)        | tekst     | `"ja"`, `"nee"` of `"onbekend"` (hoofdletters maken niet uit). "Nog niet teruggevonden" is **niet** `"nee"`: gebruik `"onbekend"`.          |
| `vraagprijs_zonder_doos`        | Vraagprijs zonder doos        | getal     | bedrag in euro als JSON-getal, ≥ 0, hoogstens 2 decimalen: `75.5`. Geen tekst zoals `"75,50"`.                                             |
| `vraagprijs_met_doos`           | Vraagprijs met doos           | getal     | idem                                                                                                                                        |
| `vraagprijs_met_doos_als_nieuw` | Vraagprijs met doos als nieuw | getal     | idem                                                                                                                                        |
| `status_2dehands`               | 2dehands (status zoekertje)   | tekst     | `Nog te plaatsen`, `Online`, `Gereserveerd` of `Verkocht`                                                                                   |
| `opmerking`                     | Opmerking                     | tekst     | hoogstens 10 000 tekens; ongewijzigd overgenomen                                                                                            |
| `chatgpt_url`                   | ChatGPT URL                   | tekst     | begint met `https://`, zonder spaties, hoogstens 2000 tekens. De app opent of haalt deze link nooit op.                                     |
| `tekst_zoekertje`               | Tekst voor het zoekertje      | tekst     | hoogstens 100 000 tekens; ongewijzigd overgenomen. Alleen meegeven als het zoekertje gevraagd werd.                                         |

Andere tekstvelden mogen hoogstens 10 000 tekens bevatten. Tekst wordt alleen aan begin en einde van witruimte ontdaan. Opmaak en HTML worden als gewone tekst getoond en nooit uitgevoerd.

**Geen nummer meegeven.** Het modelnummer (`W-…`) kent de app zelf toe. Een sleutel zoals `nr` wordt gemeld en genegeerd.

### Standaardstatus bij het maken van een pakket

Bij het maken van een modelpakket voor een nieuwe registratie vult de pakketmaker `status_2dehands` standaard in als `"Nog te plaatsen"`, tenzij de gebruiker een andere status opgeeft of een andere status al bevestigd is.

Een uitdrukkelijk verzoek om de status onbekend te laten, heeft voorrang; gebruik in dat geval `null`.

Dit is een afspraak voor de pakketmaker, geen automatische omzetting door de importeur. Een ontbrekende status of `null` blijft bij import onbekend.

### Onbekende waarden

Correctheid gaat boven volledigheid. Voor alle velden in `model` geldt:


| In het pakket                              | Betekenis |
| -------------------------------------------- | ----------- |
| sleutel ontbreekt                          | onbekend  |
| `null`                                     | onbekend  |
| `""` of alleen spaties                     | onbekend  |
| `"Onbekend"` (hoofdletters maken niet uit) | onbekend  |

Een onbekende prijs wordt **nooit** 0 euro. Gebruik `0` alleen voor een werkelijk bedrag van nul. Een onbekende conditie wordt nooit "Nieuw", een onbekende status nooit een bevestigde status.

### Foto's (`fotos`)

Elk item is een object:


| Sleutel        | Verplicht | Type            | Regel                                                                                                                                                    |
| ---------------- | ----------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bestand`      | ja        | tekst           | pad in de ZIP, relatief ten opzichte van de hoofdmap, bijvoorbeeld `"fotos/01-overzicht.jpg"`                                                            |
| `omschrijving` | nee       | tekst of `null` | hoogstens 2000 tekens. Wordt **alleen in de voorvertoning** getoond en **niet opgeslagen**. Zet modelinformatie dus in de modelvelden of in `opmerking`. |

- De volgorde in `fotos` is de fotovolgorde in de app. De **eerste foto is de hoofdfoto** (overzichtsfoto).
- Hetzelfde bestand mag maar één keer voorkomen.
- Laat de extensie bij het type passen (`.jpg`/`.jpeg`, `.png`, `.webp`, `.gif`). Een afwijkende extensie geeft alleen een waarschuwing.

---

## 3. Meldingen bij importeren

De importeur kent vier soorten meldingen.


| Soort                                                   | Voorbeelden                                                                                                                                                                                                                                                      | Gevolg                                                                                                                                                                                                                                                           |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Pakket geweigerd** (structureel ongeldig of onveilig) | geen geldige ZIP; `model.json ontbreekt.`; ongeldige JSON; dubbele JSON-sleutel; `Deze pakketversie wordt niet ondersteund.`; ongeldige `package_id`; onveilig pad; symbolische link; meer dan 20 foto's; foto's samen groter dan 75 MB; pakket al geïmporteerd | het formulier opent niet; er wordt niets opgeslagen                                                                                                                                                                                                              |
| **Herstelbare veldfout**                                | `De opgegeven conditie komt niet voor in de keuzelijst.`; een prijs als tekst; een artikelnummer als getal; een ongeldige URL; een te lange tekst                                                                                                                | het veld, de oorspronkelijke inhoud en de reden worden getoond. Een ongeldige waarde wordt **niet** ingevuld: corrigeer ze of vink "Laat dit veld onbekend" aan. Een te lange tekst wordt volledig ingevuld, niet afgekapt; pas ze zelf aan tot binnen de grens. |
| **Ontbrekende of onleesbare foto**                      | `De foto fotos/03-bodemplaat.jpg ontbreekt in het pakket.`; groter dan 15 MB; geen leesbare afbeelding                                                                                                                                                           | opslaan is geblokkeerd tot je per foto "Bewust overslaan" aanvinkt                                                                                                                                                                                               |
| **Waarschuwing**                                        | onbekende sleutel; bestand dat niet in `fotos` staat; extensie past niet bij het type; merk of model ontbreekt; meldingen uit `waarschuwingen`                                                                                                                   | alleen getoond                                                                                                                                                                                                                                                   |

Elke bevestiging geldt alleen voor de eigen melding. "Bewust overslaan" van een foto heft geen andere blokkerende fout op.

De importeur kan **niet** vaststellen of alle foto's uit de chat in het pakket zitten. Hij controleert alleen de inhoud van het pakket. Meld ontbrekende chatfoto's daarom in `waarschuwingen`.

### Opslaan

- Bij **Model opslaan** controleert de server alle velden en foto's opnieuw. Een eerdere geslaagde voorvertoning telt niet als controle.
- Een pakket waarvan de `package_id` al bij een opgeslagen model hoort, ook in de prullenbak, wordt geweigerd met een verwijzing naar dat model.
- Twee fysieke exemplaren van hetzelfde schaalmodel hebben elk een eigen pakket en dus een eigen `package_id`. Daarvoor geldt de gewone waarschuwing voor mogelijke dubbele modellen. Er wordt nooit iets samengevoegd of overschreven.
- **Status `Verkocht`**: de verkoopdatum moet je zelf invullen en de verkoop moet je bevestigen. De verkoopprijs blijft onbekend als je ze leeg laat; er wordt geen vraagprijs overgenomen. Bij opslaan wordt de locatie gewist, zoals bij elke verkoop in de app.
- **Locatie** en **ChatGPT URL** zijn in de app verplicht. In het pakket mogen ze `null` zijn; vul ze dan zelf in het formulier in vóór opslaan. Alleen bij status `Verkocht` mag de locatie leeg blijven.
- De `package_id` wordt bij het model bewaard (`packageId` in `lokale_modellen.json`). Ze blijft behouden bij bewerken, verwijderen en herstellen.

---

## 4. Wat het pakket niet doet

- Geen verbinding met ChatGPT of een andere dienst; links worden niet geopend.
- Geen identificatie, schadebeoordeling of prijsberekening; de importeur neemt alleen over wat in het pakket staat.
- Een pakket wijzigt nooit een bestaande registratie en bevat telkens één model.
