# Eisen van de opdrachtgever (14 november 2026)

Bron: gesprek met de opdrachtgever, doorgegeven door Kay. Dit document legt de eisen vast en zet ze
naast wat GR0ND nu kan. Status: **er** = werkt, **deels** = begin aanwezig, **niet** = nog niet gebouwd.

## Uitgangspunt

De engineer houdt de controle en het inzicht. GR0ND beslist niet, maar laat zien waar je rekening mee
moet houden, op elk punt waar je boort, graaft of iets kruist. Nu is dat inzicht "lijntjes op een
kaart"; het moet de echte situatie worden waarin je lijnen trekt. Liever nu te veel informatie dan te
weinig; ordenen komt later.

## Eisen en status (bijgewerkt na de bouw van stap 1 tot en met 6)

| # | Eis | Status | Wat er is / wat ontbreekt |
|---|-----|--------|---------------------------|
| 1 | 3D-gebied kiezen zonder tracé | er | Blok opent zodra een gebied is gekozen. |
| 2 | In het 3D-gebied tekenen of erdoorheen lopen | er | "Teken tracé" in het blok (klik punten op het maaiveld) en lopen langs het tracé. |
| 3 | Gestuurde boring ontwerpen | deels | Boorprofiel (intredehoek, boogstraal, diepte) per kruising, zichtbaar in 0-zicht, blok en DXF. Hoek en straal zijn vaste voorbeeldwaarden; alleen methode per kruising is te kiezen. |
| 4 | Open ontgraving | er | Elk tracédeel is boren of graven; de engineer kiest per kruising. |
| 5 | Door beton/verharding snijden | deels | Verharding uit de BGT bepaalt de melding (zagen of herstraten). Geen kostenberekening. |
| 6 | Onder water, spoor en weg door | er | Kruisingen uit de BGT met advies en dekking (voorbeeldwaarden). Spoor is in het 0-zicht nog niet getekend. |
| 7 | Weg nooit schuin kruisen | er | Hoek met de rand per kruising; onder 75° een fout. Geldt ook voor water en spoor. |
| 8 | Per punt: wat kruis ik | er | Menu Analyse: kruisingen, tracédelen, leidingen, grond, natuur. |
| 9 | Privégrond, vergunning | deels | Perceel, gemeente en waterschap langs het tracé (PDOK, elke 25 m) en of het weg/water is. Eigenaarsnamen zijn niet openbaar. |
| 10 | KLIC-levering inladen en meewegen | deels | Zip of GML inladen; kruisingen met het tracé getoetst op 50 cm. Alleen getest met nagemaakte bestanden. |
| 11 | KLIC in 3D | er | Buizen in het blok ("Kijk in de grond"), per thema in de KLIC-kleur. Zonder diepte: aanname 1,0 m, zo gelabeld. |
| 12 | Proefsleuf inladen | er | CSV x;y;diepte;omschrijving (RD); corrigeert de dichtstbijzijnde leiding binnen 2 m. Eigen formaat. |
| 13 | Omgevingsplan | deels | Per gemeente een verwijzing naar Regels op de kaart. Geen kaartlaag. |
| 14 | Algemene gemeentedata | niet | Eerst bepalen welke data. |
| 15 | Natuur | deels | Natura 2000 langs het tracé en seizoensregels (vuistregels) met "geldt nu". Geen soorten per locatie (NDFF is betaald). |
| 16 | Kennisbank met een bron per onderwerp | deels | Elke bron is één regel in `projectdata.BRONNEN` (WFS, OGC API of Overpass). |
| 17 | Export naar AutoCAD en ArcGIS | er | KML (WGS84) en DXF R12 (RD, diepte als negatieve z), gecontroleerd met ezdxf. Niet in AutoCAD zelf geopend. |
| 18 | Zelfde symbolen als AutoCAD | niet | KLIC-kleuren zijn overgenomen; symbolen wachten op de symbolenset van de engineers. |
| 19 | 3D-kabels tekenen | deels | Het tracé met de leiding op ontwerpdiepte. Meerdere kabels naast elkaar alleen in het 0-zicht. |
| 20 | 3D-kasten | deels | Drie kasttypen plaatsen (bestaand of nieuw) op de kaart, als blok in 3D; kasten uit de BGT. Plaatsen kan nog niet in het blok zelf. |
| 21 | TenneT-stations | deels | Stations uit OpenStreetMap per projectgebied (alle beheerders). TenneT zelf publiceert via ArcGIS; die bron is niet gekoppeld. |

## Wat niet getest kon worden

De bouwomgeving kan PDOK en OpenStreetMap niet bereiken. De koppelingen zijn getest met
nagemaakte antwoorden in het echte formaat (BGT en Locatieserver zijn wel met een echt antwoord
vergeleken). Eerste controle op een eigen machine: teken een tracé en kijk in het menu Analyse.

## Open vragen aan de opdrachtgever

- Welke symbolenset en welke AutoCAD-variant (gewoon, Civil 3D, Map 3D) gebruiken de engineers?
- Welke regels gelden voor een gestuurde boring (minimale boogstraal, dekking onder weg, water, spoor)?
  Zonder die waarden worden de controles voorbeeldwaarden en zo gelabeld.
- Kunnen we een echte (geanonimiseerde) KLIC-levering en een proefsleufrapport krijgen om mee te testen?
- Wat hoort bij "algemene gemeentedata"?
