"""Omgeving: de echte bovengrond uit de BGT (PDOK) langs een tracé, en wat het tracé kruist.

De BGT geeft vlakken (weg, water, pand) en lijnen (spoor) in RD. Daaruit volgen twee dingen:
de kruisingen langs het tracé (met de hoek waaronder het tracé de rand snijdt) en de bovengrond
van het 0-zicht op één plek. Hoogten en diepten staan niet in de BGT: dat zijn aannames, en zo
gelabeld. Alles wordt alleen opgehaald voor een strook rond het tracé.
"""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlencode

import numpy as np

from gr0nd.kaart import LOCATIESERVER, VENSTER_U_M, Trace, haal_json, wgs84_naar_rd

BGT = "https://api.pdok.nl/kadaster/bgt/ogc/v1"
RD_CRS = "http://www.opengis.net/def/crs/EPSG/0/28992"
COLLECTIES = {"wegdeel": "weg", "waterdeel": "water", "pand": "pand", "spoor": "spoor"}
STROOK_M = VENSTER_U_M + 5.0  # zo breed halen we data op aan weerszijden van het tracé
DEEL_M = 500.0  # het tracé wordt in stukken van deze lengte opgehaald
MAX_PAGINAS = 5  # per verzoek; daarna is het gebied te druk en melden we dat
PARALLEL = 8
SAMENVOEG_M = 1.0  # delen van dezelfde soort die zo dicht op elkaar liggen zijn één kruising
OPNIEUW_NA_S = 60.0  # na een mislukte poging zo lang niet opnieuw proberen
MAX_MONSTERS = 60  # zoveel plekken langs het tracé vragen we op voor perceel en gemeente
MONSTER_STAP_M = 25.0
AANNAMES = "Hoogte van panden, fundering en diepte van water staan niet in de BGT: aannames."

Punt = tuple[float, float]
Ophaler = Callable[[str], dict]


@dataclass(frozen=True)
class Object:
    """Eén BGT-object in RD: een vlak (gesloten ring) of een lijn."""

    soort: str  # weg, water, pand of spoor
    functie: str
    verharding: str
    niveau: int  # 0 = maaiveld, hoger = brug of viaduct, lager = tunnel
    gesloten: bool
    punten: tuple[Punt, ...]


def bgt_adres(collectie: str, bbox: tuple[float, float, float, float]) -> str:
    vraag = urlencode(
        {
            "bbox": ",".join(f"{c:.1f}" for c in bbox),
            "bbox-crs": RD_CRS,
            "crs": RD_CRS,
            "limit": 1000,
            "f": "json",
        }
    )
    return f"{BGT}/collections/{collectie}/items?{vraag}"


def volgende_pagina(antwoord: dict) -> str | None:
    return next((link["href"] for link in antwoord.get("links", []) if link["rel"] == "next"), None)


def haal_features(adres: str, ophalen: Ophaler) -> list[dict]:
    """Alle features van één verzoek, over de pagina's heen. Gooit OSError bij te veel data."""
    features = []
    for _ in range(MAX_PAGINAS):
        antwoord = ophalen(adres)
        features += antwoord["features"]
        adres = volgende_pagina(antwoord)
        if adres is None:
            return features
    raise OSError("Te veel BGT-objecten in dit gebied.")


def ringen(geometrie: dict) -> list[tuple[bool, list]]:
    """De buitenringen en lijnen van een geometrie als (gesloten, punten)."""
    soort, delen = geometrie["type"], geometrie["coordinates"]
    # shortcut: gaten in vlakken tellen niet mee, upgraden als binnenterreinen ertoe doen
    if soort == "Polygon":
        return [(True, delen[0])]
    if soort == "MultiPolygon":
        return [(True, vlak[0]) for vlak in delen]
    if soort == "LineString":
        return [(False, delen)]
    if soort == "MultiLineString":
        return [(False, lijn) for lijn in delen]
    return []


def maak_objecten(soort: str, feature: dict) -> list[Object]:
    """Zet één BGT-feature om; vervallen objecten (met einddatum) doen niet mee."""
    e = feature.get("properties") or {}
    if e.get("eind_registratie") or not feature.get("geometry"):
        return []
    return [
        Object(
            soort=soort,
            functie=e.get("functie") or e.get("type") or "",
            verharding=e.get("plus_fysiek_voorkomen") or e.get("fysiek_voorkomen") or "",
            niveau=int(e.get("relatieve_hoogteligging") or 0),
            gesloten=gesloten,
            punten=tuple((float(p[0]), float(p[1])) for p in punten),
        )
        for gesloten, punten in ringen(feature["geometry"])
    ]


def stroken(trace: Trace) -> list[tuple[float, float, float, float]]:
    """Omhullenden (RD) van opeenvolgende stukken tracé, elk met een strook eromheen."""
    afstanden = sorted({*trace.afstanden, *np.arange(0.0, trace.lengte, DEEL_M).tolist()})
    plekken = [trace.plek(s)[:2] for s in afstanden]
    return [
        (
            min(a[0], b[0]) - STROOK_M,
            min(a[1], b[1]) - STROOK_M,
            max(a[0], b[0]) + STROOK_M,
            max(a[1], b[1]) + STROOK_M,
        )
        for a, b in zip(plekken, plekken[1:], strict=False)
    ]


def haal_omgeving(trace: Trace, ophalen: Ophaler = haal_json) -> list[Object]:
    """Alle BGT-objecten in de strook rond het tracé. Gooit OSError als PDOK niet bereikbaar is."""
    verzoeken = [(c, bbox) for bbox in stroken(trace) for c in COLLECTIES]

    def haal(verzoek: tuple[str, tuple]) -> list[tuple[str, dict]]:
        collectie, bbox = verzoek
        return [(collectie, f) for f in haal_features(bgt_adres(collectie, bbox), ophalen)]

    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        gevonden = [paar for deel in pool.map(haal, verzoeken) for paar in deel]
    uniek = {(c, f.get("id") or id(f)): f for c, f in gevonden}
    return [obj for (c, _), f in uniek.items() for obj in maak_objecten(COLLECTIES[c], f)]


_cache: dict[tuple, tuple[float, object]] = {}


def uit_cache(sleutel: tuple, maak: Callable[[], object]) -> object | None:
    """Het resultaat van `maak` uit het geheugen; None als PDOK niet bereikbaar is.

    Na een mislukte poging wordt een minuut niet opnieuw geprobeerd, zodat de app snel blijft.
    """
    tijd, waarde = _cache.get(sleutel, (-OPNIEUW_NA_S, None))
    if waarde is not None or time.monotonic() - tijd < OPNIEUW_NA_S:
        return waarde
    try:
        waarde = maak()
    except (OSError, ValueError, KeyError):
        waarde = None
    if len(_cache) > 64:
        _cache.pop(next(iter(_cache)))
    _cache[sleutel] = (time.monotonic(), waarde)
    return waarde


def van_trace(trace: Trace, ophalen: Ophaler = haal_json) -> list[Object] | None:
    """De BGT-objecten rond het tracé; None als PDOK niet bereikbaar is."""
    return uit_cache(("bgt", trace.knikpunten), lambda: haal_omgeving(trace, ophalen))


def plek_adres(x: float, y: float) -> str:
    vraag = urlencode(
        {
            "X": f"{x:.1f}",
            "Y": f"{y:.1f}",
            "type": ["perceel", "gemeente", "waterschap"],
            "distance": 1,
            "rows": 6,
            "fl": "type,weergavenaam,afstand",
        },
        doseq=True,
    )
    return f"{LOCATIESERVER}/reverse?{vraag}"


def lees_plek(antwoord: dict) -> dict[str, str]:
    """Perceel, gemeente en waterschap op één plek (het dichtstbijzijnde per soort)."""
    plek = {"perceel": "", "gemeente": "", "waterschap": ""}
    for doc in sorted(antwoord["response"]["docs"], key=lambda d: -d.get("afstand", 0.0)):
        plek[doc["type"]] = doc["weergavenaam"]
    return plek


def op_openbaar(punt: Punt, objecten: list[Object] | None) -> bool | None:
    """Ligt het punt in een weg of water uit de BGT? None als de BGT er niet is."""
    if objecten is None:
        return None
    return any(
        obj.gesloten and obj.soort in ("weg", "water") and binnen(punt, np.array(obj.punten))
        for obj in objecten
    )


def haal_eigendom(trace: Trace, objecten: list[Object] | None, ophalen: Ophaler) -> list[dict]:
    """Perceel, gemeente en waterschap op vaste afstanden langs het tracé, samengevoegd."""
    stap = max(MONSTER_STAP_M, trace.lengte / MAX_MONSTERS)
    afstanden = np.arange(0.0, trace.lengte, stap).tolist()
    plekken = [trace.plek(s)[:2] for s in afstanden]
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        gevonden = list(pool.map(lambda p: lees_plek(ophalen(plek_adres(*p))), plekken))
    stukken: list[dict] = []
    for s, plek, info in zip(afstanden, plekken, gevonden, strict=True):
        info = info | {"openbaar": op_openbaar(plek, objecten)}
        if stukken and all(stukken[-1][k] == v for k, v in info.items()):
            continue
        if stukken:
            stukken[-1]["s_tot"] = round(s, 1)
        stukken.append({"s_van": round(s, 1), "s_tot": round(trace.lengte, 1), **info})
    return stukken


def eigendom_langs(
    trace: Trace, objecten: list[Object] | None, ophalen: Ophaler = haal_json
) -> list[dict] | None:
    """Door welke percelen en gemeenten het tracé loopt; None als PDOK niet bereikbaar is.

    Bemonsterd op vaste afstanden: een perceel smaller dan de stap kan gemist worden.
    """
    return uit_cache(
        ("eigendom", trace.knikpunten, objecten is None),
        lambda: haal_eigendom(trace, objecten, ophalen),
    )


def gebied_objecten(features: list[dict], bron: str) -> list[Object]:
    """Vlakken van één bron uit de projectdata (WGS84) als objecten in RD, met hun naam."""
    objecten = []
    for feature in features:
        e = feature["properties"]
        if e.get("bron") != bron:
            continue
        naam = next(
            (str(e[k]) for k in ("naam", "naamN2K", "naam_n2k", "NAAM_N2K") if e.get(k)), ""
        )
        for gesloten, punten in ringen(feature["geometry"]):
            if gesloten:
                rd = tuple(wgs84_naar_rd(lon, lat) for lon, lat, *_ in punten)
                objecten.append(Object(bron, naam, "", 0, True, rd))
    return objecten


def natuur_langs(trace: Trace, features: list[dict]) -> list[dict]:
    """De stukken van het tracé in een Natura 2000-gebied uit de projectdata."""
    gevonden = ruwe_kruisingen(trace, gebied_objecten(features, "natura2000"))
    return [
        {"s_van": round(k["s_van"], 1), "s_tot": round(k["s_tot"], 1),
         "naam": ", ".join(k["functies"]) or "Natura 2000-gebied"}
        for k in gevonden
    ]  # fmt: skip


def binnen(punt: Punt, ring: np.ndarray) -> bool:
    """Ligt het punt in de ring? (straal naar rechts, tel de snijdingen)"""
    x, y = punt
    x0, y0, x1, y1 = ring[:-1, 0], ring[:-1, 1], ring[1:, 0], ring[1:, 1]
    kruist = (y0 > y) != (y1 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        x_snij = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
    return bool(np.count_nonzero(kruist & (x < x_snij)) % 2)


def snijpunten(a: Punt, b: Punt, punten: np.ndarray) -> list[tuple[float, float]]:
    """Waar a-b de lijn door `punten` snijdt: (t op a-b van 0 tot 1, hoek met de rand in graden)."""
    r = np.array([b[0] - a[0], b[1] - a[1]])
    p, e = punten[:-1], punten[1:] - punten[:-1]
    noemer = r[0] * e[:, 1] - r[1] * e[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        dp = p - np.array(a)
        t = (dp[:, 0] * e[:, 1] - dp[:, 1] * e[:, 0]) / noemer
        w = (dp[:, 0] * r[1] - dp[:, 1] * r[0]) / noemer
    raak = (noemer != 0) & (t >= 0) & (t <= 1) & (w >= 0) & (w < 1)
    lengte = np.hypot(*r) * np.hypot(e[raak, 0], e[raak, 1])
    hoek = np.degrees(np.arcsin(np.clip(np.abs(noemer[raak]) / lengte, 0, 1)))
    return sorted(zip(t[raak].tolist(), hoek.tolist(), strict=True))


def doorsneden(
    a: Punt, b: Punt, obj: Object
) -> list[tuple[float, float | None, float, float | None]]:
    """De stukken van a-b in of op het object: (t_van, hoek_in, t_tot, hoek_uit).

    Een hoek is None als a-b in het object begint of eindigt. Een lijn geeft t_van == t_tot.
    """
    punten = np.array(obj.punten)
    sneden = snijpunten(a, b, punten)
    if not obj.gesloten:
        return [(t, hoek, t, hoek) for t, hoek in sneden]
    grenzen: list[tuple[float, float | None]] = list(sneden)
    if binnen(a, punten):
        grenzen.insert(0, (0.0, None))
    if len(grenzen) % 2:
        grenzen.append((1.0, None))
    return [(*grenzen[i], *grenzen[i + 1]) for i in range(0, len(grenzen), 2)]


def ruwe_kruisingen(trace: Trace, objecten: list[Object]) -> list[dict]:
    """Elke doorsnede van het tracé met elk object, met afstanden langs het tracé."""
    rijen = []
    for begin, (x0, y0, dx, dy, lengte) in zip(trace.afstanden, trace.stukken, strict=False):
        a, b = (x0, y0), (x0 + dx * lengte, y0 + dy * lengte)
        for obj in objecten:
            for t0, hoek_in, t1, hoek_uit in doorsneden(a, b, obj):
                rijen.append(
                    {
                        "soort": obj.soort,
                        "functies": [obj.functie] if obj.functie else [],
                        "verhardingen": [obj.verharding] if obj.verharding else [],
                        "niveau": obj.niveau,
                        "s_van": begin + t0 * lengte,
                        "s_tot": begin + t1 * lengte,
                        "hoek_in": hoek_in,
                        "hoek_uit": hoek_uit,
                    }
                )
    return sorted(rijen, key=lambda rij: rij["s_van"])


def voeg_samen(rijen: list[dict]) -> list[dict]:
    """Voeg aansluitende delen van dezelfde soort samen (rijbaan, fietspad en stoep: één weg)."""
    samen: list[dict] = []
    for rij in rijen:
        vorige = next((k for k in reversed(samen) if k["soort"] == rij["soort"]), None)
        aansluitend = (
            vorige is not None
            and rij["soort"] != "pand"
            and vorige["niveau"] == rij["niveau"]
            and rij["s_van"] <= vorige["s_tot"] + SAMENVOEG_M
        )
        if not aansluitend:
            samen.append({**rij})
            continue
        if rij["s_tot"] > vorige["s_tot"]:
            vorige["s_tot"], vorige["hoek_uit"] = rij["s_tot"], rij["hoek_uit"]
        for veld in ("functies", "verhardingen"):
            vorige[veld] = sorted({*vorige[veld], *rij[veld]})
    return samen


def kruisingen(trace: Trace, objecten: list[Object]) -> list[dict]:
    """Wat het tracé kruist, op volgorde, met afstanden op 0,1 m en hoeken op hele graden."""
    resultaat = voeg_samen(ruwe_kruisingen(trace, objecten))
    for k in resultaat:
        k["s_van"], k["s_tot"] = round(k["s_van"], 1), round(k["s_tot"], 1)
        for veld in ("hoek_in", "hoek_uit"):
            k[veld] = None if k[veld] is None else round(k[veld])
    return sorted(resultaat, key=lambda k: k["s_van"])


def dwars_doorsneden(trace: Trace, s: float, objecten: list[Object], soort: str) -> list[dict]:
    """Doorsneden haaks op het tracé op afstand s, als u-posities, samengevoegd per soort."""
    xs, ys = trace.punten(s, np.array([-VENSTER_U_M, VENSTER_U_M]))
    dwars = Trace.recht(float(xs[0]), float(ys[0]), float(xs[1]), float(ys[1]))
    gevonden = kruisingen(dwars, [obj for obj in objecten if obj.soort == soort and obj.gesloten])
    return [k | {"u0": k["s_van"] - VENSTER_U_M, "u1": k["s_tot"] - VENSTER_U_M} for k in gevonden]


def bovengrond_op(trace: Trace, s: float, objecten: list[Object]) -> dict:
    """De bovengrond van het 0-zicht op afstand s, in dezelfde vorm als de voorbeeldbovengrond."""
    wegen = [
        {"teen_l": k["u0"], "kruin0": k["u0"], "kruin1": k["u1"], "teen_r": k["u1"],
         "hoogte": 0.0, "asfalt": 0.2, "functie": ", ".join(k["functies"]),
         "verharding": ", ".join(k["verhardingen"])}
        for k in dwars_doorsneden(trace, s, objecten, "weg")
        if k["niveau"] == 0
    ]  # fmt: skip
    sloten = [
        {"u_midden": round((k["u0"] + k["u1"]) / 2, 2),
         "breedte_boven": round(k["u1"] - k["u0"], 2),
         "breedte_bodem": round((k["u1"] - k["u0"]) / 3, 2),
         "diepte": round(min(1.5, (k["u1"] - k["u0"]) / 3), 2), "waterpeil": 0.4}
        for k in dwars_doorsneden(trace, s, objecten, "water")
        if k["u1"] - k["u0"] > 0.2
    ]  # fmt: skip
    huizen = [
        {"u0": k["u0"], "u1": k["u1"], "goot": 5.5, "nok": 9.5,
         "fundering_diepte": 0.8, "fundering_breedte": 0.5}
        for k in dwars_doorsneden(trace, s, objecten, "pand")
        if k["u1"] - k["u0"] > 0.5
    ]  # fmt: skip
    return {
        "bron": "BGT",
        "aannames": AANNAMES,
        "huizen": huizen,
        "sloten": sloten,
        "wegen": wegen,
        "lantaarns": [],
        "terreinen": [],
        "perceel": None,
    }
