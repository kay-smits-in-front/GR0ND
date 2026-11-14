"""Export van een project: KML (WGS84) voor Google Earth, QGIS en ArcGIS, DXF (RD) voor AutoCAD.

Alles wat we tonen heeft een geografische plek; hier schrijven we die weg: het gebied, het tracé
en de projectdata per bron, met de eigenschappen als uitgebreide data. Alleen standaardbibliotheek.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from gr0nd.kaart import wgs84_naar_rd

KML_NS = "http://www.opengis.net/kml/2.2"
Json = dict


def _el(ouder: ET.Element, naam: str, tekst: str | None = None) -> ET.Element:
    kind = ET.SubElement(ouder, naam)
    if tekst is not None:
        kind.text = tekst
    return kind


def _coordinaten(punten: list) -> str:
    return " ".join(
        f"{p[0]:.7f},{p[1]:.7f}" + (f",{p[2]:.2f}" if len(p) > 2 else "") for p in punten
    )


def _polygoon(ouder: ET.Element, ringen: list) -> None:
    polygoon = _el(ouder, "Polygon")
    for nr, ring in enumerate(ringen):
        grens = _el(polygoon, "outerBoundaryIs" if nr == 0 else "innerBoundaryIs")
        _el(_el(grens, "LinearRing"), "coordinates", _coordinaten(ring))


def kml_geometrie(ouder: ET.Element, geometrie: Json) -> None:
    """Zet één GeoJSON-geometrie om naar KML-elementen onder `ouder`."""
    soort, coord = geometrie["type"], geometrie.get("coordinates")
    if soort == "Point":
        _el(_el(ouder, "Point"), "coordinates", _coordinaten([coord]))
    elif soort == "LineString":
        _el(_el(ouder, "LineString"), "coordinates", _coordinaten(coord))
    elif soort == "Polygon":
        _polygoon(ouder, coord)
    elif soort.startswith("Multi"):
        meervoud = _el(ouder, "MultiGeometry")
        for deel in coord:
            kml_geometrie(meervoud, {"type": soort.removeprefix("Multi"), "coordinates": deel})
    elif soort == "GeometryCollection":
        meervoud = _el(ouder, "MultiGeometry")
        for deel in geometrie["geometries"]:
            kml_geometrie(meervoud, deel)


def _placemark(
    ouder: ET.Element, naam: str, geometrie: Json, eigenschappen: Json | None = None
) -> None:
    plek = _el(ouder, "Placemark")
    _el(plek, "name", naam)
    if eigenschappen:
        data = _el(plek, "ExtendedData")
        for sleutel, waarde in eigenschappen.items():
            if isinstance(waarde, str | int | float | bool):
                item = _el(data, "Data")
                item.set("name", str(sleutel))
                _el(item, "value", str(waarde))
    kml_geometrie(plek, geometrie)


def _feature_naam(eigenschappen: Json, bron: str) -> str:
    for sleutel in ("naam", "name", "NAAM", "gebiednaam", "omschrijving"):
        if eigenschappen.get(sleutel):
            return str(eigenschappen[sleutel])
    return bron


def maak_kml(
    naam: str,
    gebied: list[tuple[float, float]],
    trace: list[tuple[float, float]] | None = None,
    projectdata: Json | None = None,
) -> str:
    """KML-tekst van het project: gebied, tracé en (als al geladen) de data per bron."""
    ET.register_namespace("", KML_NS)
    wortel = ET.Element(f"{{{KML_NS}}}kml")
    document = _el(wortel, "Document")
    _el(document, "name", naam)
    _el(document, "description", "Export uit GR0ND. WGS84. Grond en bovengrond zijn voorbeelddata.")
    kaart = _el(document, "Folder")
    _el(kaart, "name", "Gebied")
    _placemark(kaart, f"Gebied {naam}", {"type": "Polygon", "coordinates": [[*gebied, gebied[0]]]})
    if trace:
        map_trace = _el(document, "Folder")
        _el(map_trace, "name", "Tracé")
        _placemark(map_trace, f"Tracé {naam}", {"type": "LineString", "coordinates": trace})
    for bron_id, features in _per_bron(projectdata or {}).items():
        map_bron = _el(document, "Folder")
        _el(map_bron, "name", bron_id)
        for feature in features:
            eig = feature.get("properties") or {}
            _placemark(map_bron, _feature_naam(eig, bron_id), feature["geometry"], eig)
    ET.indent(wortel)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(wortel, encoding="unicode")


def _per_bron(projectdata: Json) -> dict[str, list[Json]]:
    resultaat: dict[str, list[Json]] = {}
    for feature in projectdata.get("features", []):
        resultaat.setdefault(feature["properties"].get("bron", "overig"), []).append(feature)
    return resultaat


def bestandsnaam(naam: str, soort: str = "kml") -> str:
    """Veilige bestandsnaam voor een projectnaam."""
    schoon = re.sub(r"[^A-Za-z0-9._-]+", "-", naam).strip("-") or "project"
    return f"gr0nd-{schoon}.{soort}"


# ---------- DXF (AutoCAD) ----------
# DXF R12 in tekst: elke AutoCAD-variant en de meeste andere CAD- en GIS-pakketten lezen dit.
# Coördinaten zijn RD in meters; z is de diepte onder maaiveld als negatief getal (geen NAP).
# De laagnamen zijn eigen namen van GR0ND, geen NLCS.

ACI = {"rood": 1, "geel": 2, "groen": 3, "cyaan": 4, "blauw": 5, "magenta": 6, "wit": 7,
       "grijs": 8, "oranje": 30}  # fmt: skip
THEMA_ACI = {
    "datatransport": 3, "gasLageDruk": 2, "gasHogeDruk": 30, "buisleidingGevaarlijkeInhoud": 30,
    "landelijkHoogspanningsnet": 1, "hoogspanning": 1, "middenspanning": 1, "laagspanning": 1,
    "petrochemie": 30, "rioolVrijverval": 6, "rioolOnderOverOfOnderdruk": 6, "warmte": 4,
    "water": 5,
}  # fmt: skip
Punt3 = tuple[float, float, float]


@dataclass
class DxfLaag:
    """Eén laag in de tekening: lijnen (gesloten of open), losse punten en teksten."""

    naam: str
    kleur: int = 7
    lijnen: list[tuple[bool, list[Punt3]]] = field(default_factory=list)
    punten: list[Punt3] = field(default_factory=list)
    teksten: list[tuple[float, float, str]] = field(default_factory=list)


def dxf_naam(tekst: str) -> str:
    """Laagnaam die R12 aankan: hoofdletters, cijfers, - en _, maximaal 31 tekens."""
    return re.sub(r"[^A-Z0-9_-]+", "-", dxf_ascii(tekst).upper()).strip("-")[:31] or "LAAG"


def dxf_ascii(tekst: str) -> str:
    """Tekst zonder accenten en regeleinden: R12 kent alleen ASCII veilig."""
    kaal = unicodedata.normalize("NFKD", tekst).encode("ascii", "ignore").decode()
    return " ".join(kaal.split())


def _paren(*paren: tuple[int, object]) -> list[str]:
    return [f"{code}\n{waarde}" for code, waarde in paren]


def _dxf_lijn(laag: str, gesloten: bool, punten: list[Punt3]) -> list[str]:
    regels = _paren((0, "POLYLINE"), (8, laag), (66, 1), (70, 9 if gesloten else 8))
    for x, y, z in punten:
        regels += _paren((0, "VERTEX"), (8, laag), (10, f"{x:.3f}"), (20, f"{y:.3f}"),
                         (30, f"{z:.3f}"), (70, 32))  # fmt: skip
    return regels + _paren((0, "SEQEND"), (8, laag))


def dxf_tekst(lagen: list[DxfLaag], teksthoogte: float = 1.0) -> str:
    """De DXF-tekst van alle lagen."""
    kop = _paren((0, "SECTION"), (2, "TABLES"), (0, "TABLE"), (2, "LTYPE"), (70, 1),
                 (0, "LTYPE"), (2, "CONTINUOUS"), (70, 0), (3, "Solid line"), (72, 65), (73, 0),
                 (40, "0.0"), (0, "ENDTAB"), (0, "TABLE"), (2, "LAYER"),
                 (70, len(lagen)))  # fmt: skip
    for laag in lagen:
        stijl = (62, laag.kleur), (6, "CONTINUOUS")
        kop += _paren((0, "LAYER"), (2, laag.naam), (70, 0), *stijl)
    regels = kop + _paren((0, "ENDTAB"), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES"))
    for laag in lagen:
        for gesloten, punten in laag.lijnen:
            regels += _dxf_lijn(laag.naam, gesloten, punten)
        for x, y, z in laag.punten:
            regels += _paren((0, "POINT"), (8, laag.naam), (10, f"{x:.3f}"), (20, f"{y:.3f}"),
                             (30, f"{z:.3f}"))  # fmt: skip
        for x, y, tekst in laag.teksten:
            regels += _paren((0, "TEXT"), (8, laag.naam), (10, f"{x:.3f}"), (20, f"{y:.3f}"),
                             (30, "0.000"), (40, teksthoogte), (1, dxf_ascii(tekst)))  # fmt: skip
    return "\n".join(regels + _paren((0, "ENDSEC"), (0, "EOF"))) + "\n"


def _rd(punten: list, z: float = 0.0) -> list[Punt3]:
    return [(*wgs84_naar_rd(p[0], p[1]), z) for p in punten]


def _voeg_geometrie_toe(laag: DxfLaag, geometrie: Json, z: float, label: str) -> None:
    """Zet één GeoJSON-geometrie (WGS84) als lijnen of punten in de laag."""
    soort, coord = geometrie["type"], geometrie.get("coordinates")
    if soort == "Point":
        punt = _rd([coord], z)[0]
        laag.punten.append(punt)
        laag.teksten.append((punt[0] + 0.5, punt[1] + 0.5, label))
    elif soort == "LineString":
        laag.lijnen.append((False, _rd(coord, z)))
    elif soort == "Polygon":
        laag.lijnen += [(True, _rd(ring[:-1], z)) for ring in coord]
    elif soort.startswith("Multi"):
        for deel in coord:
            enkel = {"type": soort.removeprefix("Multi"), "coordinates": deel}
            _voeg_geometrie_toe(laag, enkel, z, label)


def _data_lagen(projectdata: Json) -> list[DxfLaag]:
    """Eén laag per bron; KLIC per thema, op de diepte die bekend of aangenomen is."""
    lagen: dict[str, DxfLaag] = {}
    for feature in projectdata.get("features", []):
        e = feature["properties"]
        bron = e.get("bron", "overig")
        thema = e.get("thema", "")
        naam = dxf_naam(f"KLIC-{thema}" if bron == "klic" else f"DATA-{bron}")
        laag = lagen.setdefault(naam, DxfLaag(naam, THEMA_ACI.get(thema, ACI["grijs"])))
        z = -float(e.get("diepte") or 0.0) if bron in ("klic", "proefsleuf") else 0.0
        _voeg_geometrie_toe(laag, feature["geometry"], z, _feature_naam(e, bron))
    return list(lagen.values())


def maak_dxf(
    naam: str,
    gebied: list[tuple[float, float]],
    trace: list[tuple[float, float]] | None = None,
    ontwerp: list[Punt3] | None = None,
    kruisingen: list[tuple[float, float, str]] | None = None,
    projectdata: Json | None = None,
) -> str:
    """DXF van het project in RD: gebied, tracé, de ontworpen leiding in 3D, kruisingen en data.

    `ontwerp` is de leiding als punten (x, y, -diepte); `kruisingen` zijn teksten op een plek.
    """
    lagen = [DxfLaag("GR0ND-GEBIED", ACI["wit"], [(True, _rd(gebied))])]
    if trace:
        lagen.append(DxfLaag("GR0ND-TRACE", ACI["geel"], [(False, _rd(trace))]))
    if ontwerp:
        lagen.append(DxfLaag("GR0ND-LEIDING-ONTWERP", ACI["rood"], [(False, ontwerp)]))
    if kruisingen:
        lagen.append(DxfLaag("GR0ND-KRUISING", ACI["oranje"], teksten=kruisingen,
                             punten=[(x, y, 0.0) for x, y, _ in kruisingen]))  # fmt: skip
    return dxf_tekst(lagen + _data_lagen(projectdata or {}))
