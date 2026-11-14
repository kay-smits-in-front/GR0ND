"""KLIC: lees een KLIC-levering (zip met IMKL-GML) en proefsleuven, en toets ze aan het tracé.

Een KLIC-levering bevat een GML-bestand volgens IMKL: netten (met een thema), lijnen
(UtilityLink, in RD) en kabels of leidingen die naar een net en een lijn verwijzen. Diepte staat
er meestal niet in. Zonder diepte rekent GR0ND met een aanname en zegt dat erbij; een proefsleuf
(gemeten punt met diepte) vervangt de aanname voor de leiding die er het dichtst bij ligt.

De lezer kijkt alleen naar elementnamen, niet naar de versie van het schema.
LET OP: getest met nagemaakte bestanden, nog niet met een echte levering.
"""

import csv
import io
import math
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from gr0nd.kaart import VENSTER_U_M, Trace, rd_naar_wgs84
from gr0nd.omgeving import snijpunten

MAX_BYTES = 80_000_000  # uitgepakt; een levering voor één gebied is veel kleiner
AANNAME_DIEPTE_M = 1.0  # als KLIC en proefsleuf geen diepte geven
SLEUF_BEREIK_M = 2.0  # een proefsleuf hoort bij de dichtstbijzijnde leiding binnen deze afstand
DWARS_BEREIK_M = (
    1.5  # een kruisende leiding is zo ver voor en na de kruising in het 0-zicht te zien
)
AFSTAND_MIN_M = 0.5  # tussen de nieuwe leiding en een bestaande (Netbeheer Nederland)
DIEPTE_SOORTEN = ("DiepteTovMaaiveld", "DiepteNAP")
# Kleuren naar de visualisatie van KLIC, zodat het beeld overeenkomt met wat engineers kennen.
THEMA_KLEUR = {
    "datatransport": "#00ff00",
    "gasLageDruk": "#ffd750",
    "gasHogeDruk": "#ffaf3c",
    "buisleidingGevaarlijkeInhoud": "#ff7f00",
    "landelijkHoogspanningsnet": "#ff0000",
    "hoogspanning": "#ff0000",
    "middenspanning": "#c80000",
    "laagspanning": "#960000",
    "petrochemie": "#b64a00",
    "rioolVrijverval": "#ba38a8",
    "rioolOnderOverOfOnderdruk": "#800080",
    "warmte": "#008080",
    "water": "#0000ff",
    "wees": "#918a6f",
    "overig": "#6f5c10",
}

Json = dict


def naam(element: ET.Element) -> str:
    """De elementnaam zonder namespace."""
    return element.tag.rsplit("}", 1)[-1]


def verwijzing(element: ET.Element, kind: str) -> str:
    """De xlink:href van het kind met deze naam, zonder '#' ('' als die ontbreekt)."""
    for sub in element:
        if naam(sub) == kind:
            href = next((v for k, v in sub.attrib.items() if k.endswith("href")), "")
            return href.lstrip("#")
    return ""


def gml_id(element: ET.Element) -> str:
    return next((v for k, v in element.attrib.items() if k.endswith("}id")), "")


def punten_van(element: ET.Element) -> list[tuple[float, float]]:
    """Alle coördinaten (x, y) onder het element, uit posList of pos."""
    punten = []
    for sub in element.iter():
        if naam(sub) not in ("posList", "pos") or not sub.text:
            continue
        getallen = [float(deel) for deel in sub.text.split()]
        stap = int(sub.get("srsDimension") or 2)
        punten += [(getallen[i], getallen[i + 1]) for i in range(0, len(getallen) - 1, stap)]
    return punten


def tekst_van(element: ET.Element, kind: str) -> str:
    return next((sub.text or "" for sub in element.iter() if naam(sub) == kind), "")


def pak_uit(inhoud: bytes) -> bytes:
    """Het GML-bestand uit een KLIC-zip (of de inhoud zelf als het al XML is)."""
    if not inhoud.startswith(b"PK"):
        return inhoud
    with zipfile.ZipFile(io.BytesIO(inhoud)) as archief:
        xml = [i for i in archief.infolist() if i.filename.lower().endswith(".xml")]
        gekozen = sorted(xml, key=lambda i: (not i.filename.rsplit("/", 1)[-1].startswith("GI_"),
                                              -i.file_size))  # fmt: skip
        if not gekozen:
            raise ValueError("In dit zip-bestand zit geen KLIC-GML (xml).")
        if gekozen[0].file_size > MAX_BYTES:
            raise ValueError("Het KLIC-bestand is te groot.")
        return archief.read(gekozen[0])


def ontleed(xml: bytes) -> ET.Element:
    if len(xml) > MAX_BYTES:
        raise ValueError("Het KLIC-bestand is te groot.")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise ValueError("Dit bestand is geen geldige KLIC-levering.")
    try:
        return ET.fromstring(xml)
    except ET.ParseError as fout:
        raise ValueError("Het KLIC-bestand is niet leesbaar als XML.") from fout


def maak_leiding(element: ET.Element, lijn: list, thema: str) -> Json:
    """Eén kabel of leiding als feature (WGS84), met de RD-punten erbij voor het rekenen."""
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": [rd_naar_wgs84(x, y) for x, y in lijn]},
        "properties": {
            "bron": "klic",
            "categorie": "klic",
            "naam": f"{thema}: {naam(element)}",
            "thema": thema,
            "soort": naam(element),
            "kleur": THEMA_KLEUR.get(thema, THEMA_KLEUR["overig"]),
            "klic_id": gml_id(element),
            "diepte": None,
            "diepte_bron": "aanname",
            "rd": [[round(x, 2), round(y, 2)] for x, y in lijn],
        },
    }


def afstand_tot_lijn(punt: tuple[float, float], lijn: list) -> float:
    """Kortste afstand van een punt tot een lijn door de RD-punten."""
    p, punten = np.array(punt), np.array(lijn)
    a, b = punten[:-1], punten[1:]
    richting = b - a
    lengte2 = np.maximum((richting**2).sum(axis=1), 1e-12)
    t = np.clip(((p - a) * richting).sum(axis=1) / lengte2, 0, 1)
    return float(np.hypot(*(a + richting * t[:, None] - p).T).min())


def zet_diepte(leidingen: list[Json], punt: tuple, diepte: float, bron: str, net: str = "") -> None:
    """Geef de dichtstbijzijnde leiding (binnen bereik) deze diepte."""
    kandidaten = [
        (afstand_tot_lijn(punt, f["properties"]["rd"]), f)
        for f in leidingen
        if len(f["properties"]["rd"]) > 1 and (not net or f["properties"].get("net") == net)
    ]
    afstand, leiding = min(kandidaten, key=lambda paar: paar[0], default=(math.inf, None))
    if afstand <= SLEUF_BEREIK_M:
        leiding["properties"] |= {"diepte": round(diepte, 2), "diepte_bron": bron}


def lees_klic(inhoud: bytes) -> list[Json]:
    """Alle kabels en leidingen uit een KLIC-levering. Gooit ValueError als het niet kan."""
    wortel = ontleed(pak_uit(inhoud))
    themas, lijnen, dragers, dieptes = {}, {}, [], []
    for element in wortel.iter():
        soort = naam(element)
        if soort == "Utiliteitsnet":
            themas[gml_id(element)] = verwijzing(element, "thema").rsplit("/", 1)[-1] or "overig"
        elif soort == "UtilityLink":
            lijnen[gml_id(element)] = punten_van(element)
        elif soort in DIEPTE_SOORTEN:
            dieptes.append(element)
        elif verwijzing(element, "link") and verwijzing(element, "inNetwork"):
            dragers.append(element)
    leidingen = []
    for element in dragers:
        lijn = lijnen.get(verwijzing(element, "link"), [])
        if len(lijn) < 2:
            continue
        net = verwijzing(element, "inNetwork")
        leiding = maak_leiding(element, lijn, themas.get(net, "overig"))
        leiding["properties"]["net"] = net
        leidingen.append(leiding)
    if not leidingen:
        raise ValueError("Geen kabels of leidingen gevonden in dit bestand.")
    for element in dieptes:
        plek, peil = punten_van(element), tekst_van(element, "dieptePeil")
        if naam(element) == "DiepteTovMaaiveld" and plek and peil:
            zet_diepte(leidingen, plek[0], float(peil), "KLIC", verwijzing(element, "inNetwork"))
    return leidingen


def lees_proefsleuven(tekst: str) -> list[Json]:
    """Proefsleuven uit CSV met kolommen x;y;diepte;omschrijving (RD, meters, kopregel mag)."""
    scheiding = ";" if ";" in tekst else ","
    sleuven = []
    for nr, rij in enumerate(csv.reader(io.StringIO(tekst.strip()), delimiter=scheiding), 1):
        try:
            x, y, diepte = (float(cel.strip().replace(",", ".")) for cel in rij[:3])
        except ValueError:
            if nr == 1:
                continue  # kopregel
            raise ValueError(f"Regel {nr}: verwacht x;y;diepte in meters.") from None
        if not 0 <= diepte <= 50:
            raise ValueError(f"Regel {nr}: diepte moet tussen 0 en 50 m liggen.")
        sleuven.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": rd_naar_wgs84(x, y)},
                "properties": {
                    "bron": "proefsleuf",
                    "categorie": "proefsleuf",
                    "naam": (rij[3].strip() if len(rij) > 3 else "")
                    or f"Proefsleuf {len(sleuven) + 1}",
                    "diepte": diepte,
                    "rd": [x, y],
                },
            }
        )
    if not sleuven:
        raise ValueError("Geen proefsleuven gevonden. Verwacht: x;y;diepte;omschrijving.")
    return sleuven


def pas_sleuven_toe(features: list[Json]) -> list[Json]:
    """Zet de gemeten diepte van elke proefsleuf op de dichtstbijzijnde KLIC-leiding."""
    leidingen = [f for f in features if f["properties"]["bron"] == "klic"]
    for f in leidingen:
        if f["properties"]["diepte_bron"] == "proefsleuf":
            f["properties"] |= {"diepte": None, "diepte_bron": "aanname"}
    for sleuf in (f for f in features if f["properties"]["bron"] == "proefsleuf"):
        e = sleuf["properties"]
        zet_diepte(leidingen, tuple(e["rd"]), e["diepte"], "proefsleuf")
    return features


def vervang(features: list[Json], bron: str, nieuw: list[Json]) -> list[Json]:
    """De eigen projectdata met alle features van één bron vervangen, proefsleuven toegepast."""
    return pas_sleuven_toe([f for f in features if f["properties"]["bron"] != bron] + nieuw)


def diepte_van(feature: Json) -> float:
    return feature["properties"]["diepte"] or AANNAME_DIEPTE_M


def kruisingen(trace: Trace, features: list[Json]) -> list[Json]:
    """Waar het tracé een KLIC-leiding kruist: afstand, thema, diepte en hoek."""
    gevonden = []
    for begin, (x0, y0, dx, dy, lengte) in zip(trace.afstanden, trace.stukken, strict=False):
        a, b = (x0, y0), (x0 + dx * lengte, y0 + dy * lengte)
        for f in (f for f in features if f["properties"]["bron"] == "klic"):
            e = f["properties"]
            for t, hoek in snijpunten(a, b, np.array(e["rd"])):
                gevonden.append(
                    {
                        "s": round(begin + t * lengte, 1),
                        "thema": e["thema"],
                        "soort": e["soort"],
                        "kleur": e["kleur"],
                        "diepte": diepte_van(f),
                        "diepte_bron": e["diepte_bron"],
                        "hoek": round(hoek),
                    }
                )
    return sorted(gevonden, key=lambda k: k["s"])


def beoordeel(kruising: Json, ontwerpdiepte: float) -> Json:
    """Toets de nieuwe leiding (op ontwerpdiepte) aan één bestaande leiding."""
    tussen = abs(ontwerpdiepte - kruising["diepte"])
    meldingen = []
    if kruising["diepte_bron"] == "aanname":
        tekst = f"Diepte onbekend (aanname {AANNAME_DIEPTE_M:.1f} m): maak een proefsleuf."
        meldingen.append({"niveau": "waarschuwing", "tekst": tekst})
    if tussen < AFSTAND_MIN_M:
        tekst = f"Te dicht bij {kruising['thema']}: {tussen * 100:.0f} cm, minimaal 50 cm."
        meldingen.append({"niveau": "fout", "tekst": tekst})
    elif ontwerpdiepte < kruising["diepte"]:
        tekst = "Kruist boven de bestaande leiding: kruis er bij voorkeur onderdoor."
        meldingen.append({"niveau": "waarschuwing", "tekst": tekst})
    return kruising | {"ontwerpdiepte": round(ontwerpdiepte, 2), "meldingen": meldingen}


def in_profiel(trace: Trace, s: float, features: list[Json]) -> list[Json]:
    """De KLIC-leidingen in het 0-zicht op afstand s.

    Een leiding die het zicht snijdt is een punt op (u, diepte). Een leiding die het tracé
    hier kruist ligt in het vlak van het zicht: die heeft `dwars` en is een lijn op zijn diepte.
    """
    velden = ("thema", "kleur", "diepte", "diepte_bron")
    xs, ys = trace.punten(s, np.array([-VENSTER_U_M, VENSTER_U_M]))
    dwars = Trace.recht(float(xs[0]), float(ys[0]), float(xs[1]), float(ys[1]))
    punten = [
        {"u": round(k["s"] - VENSTER_U_M, 2), "dwars": False} | {v: k[v] for v in velden}
        for k in kruisingen(dwars, features)
    ]
    lijnen = [
        {"u": 0.0, "dwars": True} | {v: k[v] for v in velden}
        for k in kruisingen(trace, features)
        if abs(k["s"] - s) <= DWARS_BEREIK_M
    ]
    return punten + lijnen
