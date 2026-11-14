"""Ontwerp in het 0-zicht: leidingtypen, bestaande leidingen, controles en checklist.

Een leiding is in het 0-zicht een cirkel op positie (u, diepte): u is de afstand haaks op het
tracé, diepte is de afstand van het maaiveld tot het hart van de leiding (positief naar beneden).
De leiding loopt langs het hele tracé op die positie.

De drempelwaarden komen uit de richtlijn van Stedin (dekking) en de Uniforme aanwijzingen van
Netbeheer Nederland (afstanden); zie docs/stations-en-kabels.md. De leidingen die al in de grond
liggen zijn VOORBEELDDATA.
"""

import math
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, field_validator

from gr0nd.kaart import DIEPTE_M

DEKKING_MIN_M = 0.8  # middenspanning en buizen (laagspanning: 0,6 m, nog geen type)
AFSTAND_MIN_M = 0.5  # tot bestaande kabels en leidingen van een netbeheerder
WEG_AFSTAND_MIN_M = 1.0  # indicatief: van de rand van het wegprofiel; de wegbeheerder bepaalt dit
MEET_BEREIK_M = 8.0  # verder dan dit tonen we geen maatlijn naar de weg
SLOOT_PUNTEN = 16  # aantal punten waarmee de rand van een leiding op de sloot wordt getoetst


@dataclass(frozen=True)
class LeidingType:
    id: str
    soort: str  # "kabel", "buis" of "leiding"
    naam: str
    diameter_m: float
    kleur: str
    kern: str | None  # kleur van de geleider, alleen voor kabels
    plaatsbaar: bool
    bron: str
    opbouw: str = "massief"  # "massief", "ader3" of "ader4": hoe de doorsnede getekend wordt
    mantel: str | None = None  # kleur van het randje op de mantel


KABEL_KERN = "#b9bec2"
BIBLIOTHEEK = (
    LeidingType("ms150", "kabel", "MS-kabel XLPE Al 150 mm²", 0.031, "#1d1d1f", KABEL_KERN, True,
                "datasheet 6/10 kV eenader, indicatief"),
    LeidingType("ms240", "kabel", "MS-kabel XLPE Al 240 mm²", 0.036, "#1d1d1f", KABEL_KERN, True,
                "datasheet 6/10 kV eenader, indicatief"),
    LeidingType("ms400", "kabel", "MS-kabel XLPE Al 400 mm²", 0.041, "#1d1d1f", KABEL_KERN, True,
                "datasheet 6/10 kV eenader, indicatief"),
    LeidingType("ms630", "kabel", "MS-kabel XLPE Al 630 mm²", 0.049, "#1d1d1f", KABEL_KERN, True,
                "datasheet 6/10 kV eenader, indicatief"),
    LeidingType("ls4x150", "kabel", "LS-kabel 4×150 mm² Al XLPE", 0.050, "#1d1d1f", KABEL_KERN,
                True, "datasheet 0,6/1 kV vier aders, indicatief", "ader4"),
    LeidingType("ms3x150", "kabel", "MS-kabel 3×150 mm² Cu-scherm", 0.085, "#1d1d1f", KABEL_KERN,
                True, "datasheet 6/10 kV drie aders, indicatief", "ader3", "#b3262b"),
    LeidingType("gplk300", "kabel", "GPLK 3×300 (papier-lood)", 0.040, "#6b6f73", KABEL_KERN,
                False, "KPN-overzicht, ca. 40 mm"),
    LeidingType("buis110", "buis", "Mantelbuis Ø 110 mm", 0.110, "#7b8591", None, True,
                "buismaten uit KPN-overzicht"),
    LeidingType("buis125", "buis", "Stalen mantelbuis Ø 125 mm", 0.125, "#7b8591", None, True,
                "buismaten uit KPN-overzicht"),
    LeidingType("buis160", "buis", "Mantelbuis Ø 160 mm", 0.160, "#7b8591", None, True,
                "buismaten uit KPN-overzicht"),
    LeidingType("hoofd400", "leiding", "Hoofdleiding (voorbeeld)", 0.400, "#5c7a8c", None, False,
                "voorbeeld, geen echte data"),
)  # fmt: skip
TYPE_PER_ID = {leidingtype.id: leidingtype for leidingtype in BIBLIOTHEEK}


@dataclass(frozen=True)
class ChecklistItem:
    id: str
    tekst: str
    bron: str
    auto: tuple[str, ...] = ()  # meldingscodes die dit punt automatisch toetsen


CHECKLIST = (
    ChecklistItem("dekking", "Dekking voldoet (middenspanning en buizen minimaal 80 cm)",
                  "Stedin-richtlijn", ("dekking", "bovengronds", "diepte")),
    ChecklistItem("afstand", "Minimaal 50 cm tot bestaande kabels en leidingen",
                  "Netbeheer Nederland", ("afstand", "buis_vol")),
    ChecklistItem("sloot", "Niet in of door een sloot of waterloop", "Ontwerpregel", ("sloot",)),
    ChecklistItem("wegafstand", "Minimaal 1 m van de rand van de weg (of er loodrecht onder)",
                  "Wegbeheerder, indicatief", ("weg_afstand",)),
    ChecklistItem("terrein", "Openbaar terrein, of toestemming van de eigenaar bij privéterrein",
                  "Eigen lijst", ("terrein",)),
    ChecklistItem("bestaand", "Ligging bestaande leidingen gecontroleerd (proefsleuf of radar)",
                  "Netbeheer Nederland"),
    ChecklistItem("klic", "KLIC-melding gedaan voor het graven", "WIBON"),
    ChecklistItem("kruisen", "Kruisingen lopen onder de bestaande kabel door",
                  "Netbeheer Nederland"),
    ChecklistItem("bomen", "Minimaal 2,5 m tot bomen en 1 m tot struiken", "Stedin-richtlijn"),
    ChecklistItem("kasten", "Minimaal 1 m vrij rond kasten en stations", "Netbeheer Nederland"),
    ChecklistItem("boren", "Heien, boren en sonderen op minimaal 2 m van bestaande kabels",
                  "Netbeheer Nederland"),
    ChecklistItem("aanvullen", "Aanvullen: met de hand binnen 0,2 m naast en 0,4 m boven de kabel",
                  "Netbeheer Nederland"),
    ChecklistItem("toestemming", "Toestemming geregeld (eigenaar, natuur, spoor, gemeente)",
                  "Eigen lijst"),
    ChecklistItem("grond", "Grondsoort en grondwaterstand gecontroleerd", "Eigen lijst"),
)  # fmt: skip


class Leiding(BaseModel):
    id: str
    type_id: str
    u: float
    diepte: float
    nieuw: bool = False
    buis_id: str | None = None

    @field_validator("type_id")
    @classmethod
    def bekend_type(cls, waarde: str) -> str:
        if waarde not in TYPE_PER_ID:
            raise ValueError(f"Onbekend leidingtype: {waarde}")
        return waarde

    @property
    def straal(self) -> float:
        return TYPE_PER_ID[self.type_id].diameter_m / 2


class Melding(BaseModel):
    code: str
    niveau: str  # "fout", "waarschuwing" of "info"
    tekst: str
    leiding_ids: list[str]


def cm(meters: float) -> str:
    return f"{meters * 100:.0f} cm"


def sloot_diepte(bovengrond: dict, u: float) -> float:
    """Diepte van de slootbodem onder maaiveld op positie u (0 buiten alle sloten)."""
    return max((diepte_in_sloot(s, u) for s in bovengrond["sloten"]), default=0.0)


def diepte_in_sloot(sloot: dict, u: float) -> float:
    afstand = abs(u - sloot["u_midden"])
    half_boven, half_bodem = sloot["breedte_boven"] / 2, sloot["breedte_bodem"] / 2
    if afstand >= half_boven:
        return 0.0
    if afstand <= half_bodem:
        return sloot["diepte"]
    return sloot["diepte"] * (half_boven - afstand) / (half_boven - half_bodem)


def oppervlak_hoogte(bovengrond: dict, u: float) -> float:
    """Hoogte van het oppervlak boven het maaiveld (berm positief, sloot negatief)."""
    for weg in bovengrond["wegen"]:
        if weg["teen_l"] <= u < weg["kruin0"]:
            return weg["hoogte"] * (u - weg["teen_l"]) / (weg["kruin0"] - weg["teen_l"])
        if weg["kruin0"] <= u <= weg["kruin1"]:
            return weg["hoogte"]
        if weg["kruin1"] < u <= weg["teen_r"]:
            return weg["hoogte"] * (weg["teen_r"] - u) / (weg["teen_r"] - weg["kruin1"])
    return -sloot_diepte(bovengrond, u)


def terrein_op(bovengrond: dict, u: float) -> str:
    """'prive' links van de perceelgrens, anders 'openbaar'; 'onbekend' zonder perceelgegevens."""
    perceel = bovengrond.get("perceel")
    if perceel is None:
        return "onbekend"
    return "prive" if u < perceel["grens"] else "openbaar"


def afstand_tot_een_weg(weg: dict, leiding: Leiding) -> float:
    if weg["teen_l"] <= leiding.u <= weg["teen_r"]:
        return 0.0
    naar_links = weg["teen_l"] - leiding.u
    naar_rechts = leiding.u - weg["teen_r"]
    return max(max(naar_links, naar_rechts) - leiding.straal, 0.0)


def dichtste_weg(bovengrond: dict, leiding: Leiding) -> dict | None:
    """De weg met de kleinste horizontale afstand tot de leiding (None zonder wegen)."""
    return min(bovengrond["wegen"], key=lambda w: afstand_tot_een_weg(w, leiding), default=None)


def afstand_tot_weg(bovengrond: dict, leiding: Leiding) -> float:
    """Horizontale ruimte van de rand van de leiding tot het wegprofiel (0 als erin of eronder).

    Zonder wegen in het profiel is er niets om afstand tot te houden: oneindig.
    """
    weg = dichtste_weg(bovengrond, leiding)
    return math.inf if weg is None else afstand_tot_een_weg(weg, leiding)


def raakt_sloot(bovengrond: dict, u: float, diepte: float, straal: float) -> bool:
    """Ligt (een deel van) de leiding in de sloot, tussen oppervlak en slootbodem?"""
    for i in range(SLOOT_PUNTEN + 1):
        hoek = 2 * math.pi * i / SLOOT_PUNTEN
        pu = u + straal * math.cos(hoek) if i < SLOOT_PUNTEN else u
        pd = diepte + straal * math.sin(hoek) if i < SLOOT_PUNTEN else diepte
        if 0 <= pd < sloot_diepte(bovengrond, pu):
            return True
    return False


def raakt_fundering(bovengrond: dict, u: float, diepte: float, straal: float) -> bool:
    """Raakt de leiding de funderingsstroken onder de gevels van het huis?"""
    for huis in bovengrond["huizen"]:
        halve_breedte = huis["fundering_breedte"] / 2
        for gevel in (huis["u0"], huis["u1"]):
            dichtstbij_u = min(max(u, gevel - halve_breedte), gevel + halve_breedte)
            dichtstbij_d = min(max(diepte, 0.0), huis["fundering_diepte"])
            if math.hypot(u - dichtstbij_u, diepte - dichtstbij_d) <= straal:
                return True
    return False


def bundel_posities(buis: Leiding, kabels: list[Leiding]) -> dict[str, tuple[float, float]]:
    """Posities van kabels in een buis: één in het midden, meer op een ring."""
    if len(kabels) == 1:
        return {kabels[0].id: (buis.u, buis.diepte)}
    grootste = max(TYPE_PER_ID[k.type_id].diameter_m for k in kabels)
    ring = (TYPE_PER_ID[buis.type_id].diameter_m - grootste) / 2
    posities = {}
    for i, kabel in enumerate(kabels):
        hoek = 2 * math.pi * i / len(kabels) - math.pi / 2
        posities[kabel.id] = (buis.u + ring * math.cos(hoek), buis.diepte + ring * math.sin(hoek))
    return posities


def bundel_past(buis: Leiding, kabels: list[Leiding]) -> bool:
    """Passen de kabels naast elkaar op een ring in de buis?"""
    diameters = [TYPE_PER_ID[k.type_id].diameter_m for k in kabels]
    buisdiameter = TYPE_PER_ID[buis.type_id].diameter_m
    if len(diameters) <= 1:
        return all(d <= buisdiameter * 0.9 for d in diameters)
    ring = (buisdiameter - max(diameters)) / 2
    if ring <= 0 or any(d / (2 * ring) > 1 for d in diameters):
        return False
    return sum(2 * math.asin(d / (2 * ring)) for d in diameters) <= 2 * math.pi


def controleer_leiding(
    bovengrond: dict, leiding: Leiding, bestaand: list[Leiding]
) -> list[Melding]:
    """Alle controles voor één nieuwe leiding die niet in een buis ligt."""
    meldingen = []
    straal = leiding.straal

    def melding(code: str, niveau: str, tekst: str) -> None:
        meldingen.append(Melding(code=code, niveau=niveau, tekst=tekst, leiding_ids=[leiding.id]))

    if leiding.diepte + straal > DIEPTE_M:
        melding("diepte", "fout", f"Dieper dan {DIEPTE_M:.0f} m: buiten het model.")
    if raakt_sloot(bovengrond, leiding.u, leiding.diepte, straal):
        melding("sloot", "fout", "De leiding ligt in de sloot.")
    else:
        dekking = leiding.diepte - straal + oppervlak_hoogte(bovengrond, leiding.u)
        if dekking < 0:
            melding("bovengronds", "fout", "De leiding ligt (deels) boven de grond.")
        elif dekking < DEKKING_MIN_M:
            melding("dekking", "fout",
                    f"Te weinig dekking: {cm(dekking)}, minimaal {cm(DEKKING_MIN_M)}.")  # fmt: skip
    gat = afstand_tot_weg(bovengrond, leiding)
    if bovengrond["wegen"] and gat == 0:
        melding("weg", "waarschuwing", "U gaat onder de weg door.")
    elif 0 < gat < WEG_AFSTAND_MIN_M:
        tekst = f"{cm(gat)} tot de weg, minimaal {cm(WEG_AFSTAND_MIN_M)} (indicatief)."
        melding("weg_afstand", "fout", tekst)
    if terrein_op(bovengrond, leiding.u) == "prive":
        melding("terrein", "waarschuwing", "Privéterrein: toestemming van de eigenaar nodig.")
    if raakt_fundering(bovengrond, leiding.u, leiding.diepte, straal):
        melding("huis", "fout", "De leiding raakt de fundering van een huis.")
    elif any(h["u0"] < leiding.u < h["u1"] for h in bovengrond["huizen"]):
        melding("huis", "waarschuwing", "U gaat onder een huis door.")
    for ander in bestaand:
        tussenruimte = (
            math.hypot(leiding.u - ander.u, leiding.diepte - ander.diepte) - straal - ander.straal
        )
        if tussenruimte < 0:
            melding("afstand", "fout", "De leiding botst met een bestaande leiding.")
        elif tussenruimte < AFSTAND_MIN_M:
            tekst = f"{cm(tussenruimte)} tot een bestaande leiding, min. {cm(AFSTAND_MIN_M)}."
            melding("afstand", "fout", tekst)
    return meldingen


def controleer(
    bovengrond: dict, leidingen: list[Leiding]
) -> tuple[list[Melding], dict[str, tuple[float, float]]]:
    """Geef alle meldingen en de positie van elke leiding (kabels in een buis zijn herberekend)."""
    per_id = {leiding.id: leiding for leiding in leidingen}
    groepen: dict[str, list[Leiding]] = {}
    for leiding in leidingen:
        if not leiding.buis_id:
            continue
        buis = per_id.get(leiding.buis_id)
        if buis is None or TYPE_PER_ID[buis.type_id].soort != "buis":
            raise ValueError(f"Leiding {leiding.id} verwijst naar een buis die niet bestaat.")
        if TYPE_PER_ID[leiding.type_id].soort != "kabel":
            raise ValueError("Alleen kabels kunnen in een buis liggen.")
        groepen.setdefault(leiding.buis_id, []).append(leiding)
    posities = {
        leiding.id: (leiding.u, leiding.diepte) for leiding in leidingen if not leiding.buis_id
    }
    meldingen = []
    for buis_id, kabels in groepen.items():
        posities |= bundel_posities(per_id[buis_id], kabels)
        nieuwe = [k.id for k in kabels if k.nieuw]
        if nieuwe and not bundel_past(per_id[buis_id], kabels):
            tekst = "De kabel past niet in de buis."
            meldingen.append(
                Melding(code="buis_vol", niveau="fout", tekst=tekst, leiding_ids=nieuwe)
            )
    bestaand = [leiding for leiding in leidingen if not leiding.nieuw and not leiding.buis_id]
    for leiding in leidingen:
        if leiding.nieuw and not leiding.buis_id:
            meldingen += controleer_leiding(bovengrond, leiding, bestaand)
    return meldingen, posities


def punt_status(punt: ChecklistItem, meldingen: list[Melding]) -> str:
    """'fout', 'let_op' (alleen waarschuwingen) of 'ok' voor één automatisch getoetst punt."""
    niveaus = {m.niveau for m in meldingen if m.code in punt.auto}
    if "fout" in niveaus:
        return "fout"
    return "let_op" if "waarschuwing" in niveaus else "ok"


def checklist_status(meldingen: list[Melding], heeft_nieuwe_leiding: bool) -> dict[str, str]:
    """Status van de automatisch getoetste punten: 'open', 'ok', 'let_op' of 'fout'."""
    return {
        punt.id: punt_status(punt, meldingen) if heeft_nieuwe_leiding else "open"
        for punt in CHECKLIST
        if punt.auto
    }


def afstand_kabels(leiding: Leiding, ander: Leiding, ander_plek: tuple[float, float]) -> dict:
    """Maatlijn tussen de randen van twee leidingen, langs de lijn tussen hun middens."""
    du, dd = ander_plek[0] - leiding.u, ander_plek[1] - leiding.diepte
    afstand = math.hypot(du, dd)
    richting = (du / afstand, dd / afstand) if afstand else (1.0, 0.0)
    gat = afstand - leiding.straal - ander.straal
    return {
        "soort": "kabel", "leiding_id": leiding.id,
        "u1": leiding.u + richting[0] * leiding.straal,
        "d1": leiding.diepte + richting[1] * leiding.straal,
        "u2": ander_plek[0] - richting[0] * ander.straal,
        "d2": ander_plek[1] - richting[1] * ander.straal,
        "afstand": round(max(gat, 0.0), 3), "minimum": AFSTAND_MIN_M, "ok": gat >= AFSTAND_MIN_M,
    }  # fmt: skip


def afstand_weg(bovengrond: dict, leiding: Leiding) -> dict | None:
    """Horizontale maatlijn naar de rand van het wegprofiel (None als erin of ver weg)."""
    gat = afstand_tot_weg(bovengrond, leiding)
    if gat <= 0 or gat > MEET_BEREIK_M:
        return None
    weg = dichtste_weg(bovengrond, leiding)
    links = leiding.u < weg["teen_l"]
    kant = 1 if links else -1
    return {
        "soort": "weg", "leiding_id": leiding.id,
        "u1": leiding.u + kant * leiding.straal, "d1": leiding.diepte,
        "u2": weg["teen_l"] if links else weg["teen_r"], "d2": leiding.diepte,
        "afstand": round(gat, 3), "minimum": WEG_AFSTAND_MIN_M, "ok": gat >= WEG_AFSTAND_MIN_M,
    }  # fmt: skip


def meetlijnen(
    bovengrond: dict, leidingen: list[Leiding], posities: dict[str, tuple[float, float]]
) -> list[dict]:
    """Voor elke nieuwe leiding: maatlijn naar de dichtstbijzijnde bestaande leiding en de weg."""
    bestaand = [k for k in leidingen if not k.nieuw]
    lijnen = []
    for leiding in leidingen:
        if not leiding.nieuw:
            continue
        u, diepte = posities[leiding.id]
        mijn = leiding.model_copy(update={"u": u, "diepte": diepte})
        if bestaand:
            dichtst = min(
                bestaand,
                key=lambda k: math.dist(posities[k.id], (mijn.u, mijn.diepte)) - k.straal,
            )
            lijnen.append(afstand_kabels(mijn, dichtst, posities[dichtst.id]))
        if (weg := afstand_weg(bovengrond, mijn)) is not None:
            lijnen.append(weg)
    return lijnen


def bestaande_leidingen(bovengrond: dict) -> list[Leiding]:
    """Voorbeeldleidingen die al in de grond liggen, passend bij de bovengrond.

    Bij echte omgevingsdata (BGT) zijn er geen voorbeeldleidingen: die komen uit KLIC.
    """
    if bovengrond["bron"] != "voorbeelddata":
        return []
    sloot, weg, huis = bovengrond["sloten"][0], bovengrond["wegen"][0], bovengrond["huizen"][0]
    u_kabel = round((sloot["u_midden"] + sloot["breedte_boven"] / 2 + weg["teen_l"]) / 2, 2)
    u_buis = round((weg["kruin0"] + weg["kruin1"]) / 2, 2)
    u_hoofd = round(huis["u1"] + 5.0, 2)
    leidingen = [
        Leiding(id="bestaand-ms", type_id="ms240", u=u_kabel, diepte=0.95),
        Leiding(id="bestaand-buis", type_id="buis125", u=u_buis, diepte=1.4),
        Leiding(id="bestaand-hoofd", type_id="hoofd400", u=u_hoofd, diepte=2.2),
    ]
    leidingen += [
        Leiding(id=f"bestaand-gplk{i}", type_id="gplk300", u=u_buis, diepte=1.4,
                buis_id="bestaand-buis")
        for i in range(1, 4)
    ]  # fmt: skip
    return leidingen


# --- Kruisingen en tracédelen -------------------------------------------------------------
# Alle waarden hieronder zijn VOORBEELDWAARDEN. De beheerder (wegbeheerder, waterschap, ProRail)
# stelt de echte eis; de engineer kan methode en diepte per kruising zelf kiezen.
HAAKS_MIN_GRADEN = 75.0  # een kruising telt als haaks vanaf deze hoek met de rand
GRAAF_DIEPTE_M = 1.2  # hart van de leiding bij open ontgraving
BOOR_HOEK_GRADEN = 12.0  # intrede- en uittredehoek van een gestuurde boring
BOOR_STRAAL_M = 60.0  # boogstraal; hangt in het echt af van de buis
BOOR_UITLOOP_M = 5.0  # zo ver voor en na de kruising is de boring al op diepte
WATER_DIEPTE_M = 1.5  # aanname voor de waterbodem: de BGT geeft geen diepte
BORING, GRAVEN, OMLEGGEN = "gestuurde boring", "open ontgraving", "omleggen"
# soort: (methode, dekking in m onder weg, waterbodem of spoor, wie de eis stelt)
KRUISING_REGELS = {
    "weg": (BORING, 1.5, "wegbeheerder"),
    "water": (BORING, 2.0, "waterschap"),
    "spoor": (BORING, 3.0, "ProRail"),
}


class Keuze(BaseModel):
    """Keuze van de engineer voor de kruising op afstand s: methode en eventueel de diepte."""

    s: float
    methode: str
    diepte: float | None = None


def kruisingsrichting(kruising: dict) -> str:
    """'haaks' als het tracé de rand haaks genoeg snijdt, anders 'schuin'."""
    hoeken = [h for h in (kruising["hoek_in"], kruising["hoek_uit"]) if h is not None]
    return "haaks" if all(h >= HAAKS_MIN_GRADEN for h in hoeken) else "schuin"


def is_rijbaan(kruising: dict) -> bool:
    return any(functie.startswith("rijbaan") for functie in kruising["functies"])


def verharding_tekst(kruising: dict) -> str:
    """Wat de verharding betekent voor het graven."""
    soorten = ", ".join(kruising["verhardingen"]) or "onbekend"
    if any("gesloten" in v or "asfalt" in v or "beton" in v for v in kruising["verhardingen"]):
        return f"Verharding: {soorten}. Gesloten verharding: zagen en herstellen."
    return f"Verharding: {soorten}. Opnemen en herstraten."


def beoordeel_kruising(kruising: dict) -> dict:
    """Vul een kruising aan met richting, geadviseerde methode, dekking en meldingen."""
    soort = kruising["soort"]
    meldingen: list[dict] = []

    def melding(niveau: str, tekst: str) -> None:
        meldingen.append({"niveau": niveau, "tekst": tekst})

    methode, dekking, beheerder = KRUISING_REGELS.get(soort, (GRAVEN, 0.0, ""))
    if soort == "pand":
        methode = OMLEGGEN
        melding("fout", "Het tracé loopt door een pand: leg het tracé om.")
    elif kruising["niveau"] > 0:
        methode = GRAVEN
        melding("info", f"De {soort} ligt hier op een brug of viaduct: het tracé gaat eronderdoor.")
    elif soort == "weg" and not is_rijbaan(kruising):
        methode = GRAVEN
        melding("info", verharding_tekst(kruising))
    richting = kruisingsrichting(kruising)
    if soort != "pand" and richting == "schuin":
        hoek = min(h for h in (kruising["hoek_in"], kruising["hoek_uit"]) if h is not None)
        melding("fout", f"Kruist {soort} schuin ({hoek:.0f}°): kruis haaks of leg parallel.")
    if methode == BORING:
        melding("waarschuwing", f"Toestemming en eisen van de {beheerder} nodig.")
    return kruising | {
        "richting": richting,
        "methode": methode,
        "dekking_min": dekking if methode == BORING else None,
        "beheerder": beheerder,
        "meldingen": meldingen,
    }


def pas_keuze_toe(kruising: dict, keuzes: list[Keuze]) -> dict:
    """De keuze van de engineer gaat voor het advies; het advies blijft zichtbaar."""
    keuze = next(
        (k for k in keuzes if kruising["s_van"] - 0.5 <= k.s <= kruising["s_tot"] + 0.5), None
    )
    if keuze is None or keuze.methode not in (BORING, GRAVEN):
        return kruising | {"advies": kruising["methode"], "gekozen": False, "diepte": None}
    return kruising | {
        "advies": kruising["methode"],
        "methode": keuze.methode,
        "gekozen": True,
        "diepte": keuze.diepte,
    }


def boring_inloop(diepte: float, hoek_graden: float, straal: float) -> tuple[float, float]:
    """Horizontale lengte van het rechte stuk en van de hele inloop tot de boring op diepte is."""
    hoek = math.radians(hoek_graden)
    boog_diepte = straal * (1 - math.cos(hoek))
    if diepte <= boog_diepte:
        return 0.0, math.sqrt(max(2 * straal * diepte - diepte**2, 0.0))
    recht = (diepte - boog_diepte) / math.tan(hoek)
    return recht, recht + straal * math.sin(hoek)


def boring_minimale_lengte(
    diepte: float, hoek_graden: float = BOOR_HOEK_GRADEN, straal: float = BOOR_STRAAL_M
) -> float:
    return 2 * boring_inloop(diepte, hoek_graden, straal)[1]


def boordiepte(
    x: float,
    lengte: float,
    diepte: float,
    hoek_graden: float = BOOR_HOEK_GRADEN,
    straal: float = BOOR_STRAAL_M,
) -> float:
    """Diepte van de boorlijn op afstand x vanaf het intredepunt (recht, boog, vlak, gespiegeld)."""
    recht, inloop = boring_inloop(diepte, hoek_graden, straal)
    x = min(x, lengte - x)
    if x >= inloop:
        return diepte
    if x <= recht:
        return x * math.tan(math.radians(hoek_graden))
    tot_vlak = inloop - x
    return diepte - (straal - math.sqrt(straal**2 - tot_vlak**2))


def boring_van(kruising: dict, lengte_trace: float) -> dict:
    """Het boordeel voor één kruising: lang genoeg om op diepte te komen, binnen het tracé."""
    diepte = kruising.get("diepte") or (
        (kruising["dekking_min"] or KRUISING_REGELS.get(kruising["soort"], (0, 1.5, ""))[1])
        + (WATER_DIEPTE_M if kruising["soort"] == "water" else 0.0)
    )
    midden = (kruising["s_van"] + kruising["s_tot"]) / 2
    nodig = boring_minimale_lengte(diepte) + kruising["s_tot"] - kruising["s_van"]
    nodig += 2 * BOOR_UITLOOP_M
    return {
        "methode": BORING,
        "s_van": max(0.0, midden - nodig / 2),
        "s_tot": min(lengte_trace, midden + nodig / 2),
        "diepte": diepte,
        "nodig": nodig,
    }


def tracedelen(lengte_trace: float, kruisingen: list[dict]) -> list[dict]:
    """Verdeel het tracé in delen met één methode: boringen rond de kruisingen, de rest graven."""
    boringen: list[dict] = []
    for kruising in kruisingen:
        if kruising["methode"] != BORING:
            continue
        boring = boring_van(kruising, lengte_trace)
        if boringen and boring["s_van"] <= boringen[-1]["s_tot"]:
            vorige = boringen[-1]
            vorige["s_tot"] = max(vorige["s_tot"], boring["s_tot"])
            vorige["diepte"] = max(vorige["diepte"], boring["diepte"])
            vorige["nodig"] = max(vorige["nodig"], boring["nodig"])
        else:
            boringen.append(boring)
    delen, plek = [], 0.0
    for boring in boringen:
        if boring["s_van"] > plek:
            delen.append({"methode": GRAVEN, "s_van": plek, "s_tot": boring["s_van"],
                          "diepte": GRAAF_DIEPTE_M})  # fmt: skip
        te_kort = boring["s_tot"] - boring["s_van"] < boring.pop("nodig") - 0.01
        delen.append(boring | {"te_kort": te_kort})
        plek = boring["s_tot"]
    if plek < lengte_trace:
        delen.append({"methode": GRAVEN, "s_van": plek, "s_tot": lengte_trace,
                      "diepte": GRAAF_DIEPTE_M})  # fmt: skip
    return [d | {"s_van": round(d["s_van"], 1), "s_tot": round(d["s_tot"], 1)} for d in delen]


def diepte_op(s: float, delen: list[dict]) -> float:
    """Diepte van het hart van de leiding op afstand s langs het tracé."""
    for deel in delen:
        if deel["s_van"] <= s <= deel["s_tot"]:
            if deel["methode"] != BORING:
                return deel["diepte"]
            lengte = deel["s_tot"] - deel["s_van"]
            return max(boordiepte(s - deel["s_van"], lengte, deel["diepte"]), GRAAF_DIEPTE_M)
    return GRAAF_DIEPTE_M


def diepteprofiel(lengte_trace: float, delen: list[dict]) -> list[tuple[float, float]]:
    """De leidingdiepte langs het tracé als punten (s, diepte), fijn genoeg om te tekenen."""
    stap = max(2.0, lengte_trace / 2000)
    afstanden = {round(i * stap, 1) for i in range(int(lengte_trace / stap) + 1)} | {lengte_trace}
    afstanden |= {grens for deel in delen for grens in (deel["s_van"], deel["s_tot"])}
    return [(s, round(diepte_op(s, delen), 2)) for s in sorted(afstanden)]


def analyseer_trace(lengte_trace: float, kruisingen: list[dict], keuzes: list[Keuze]) -> dict:
    """Beoordeel alle kruisingen, pas de keuzes toe en verdeel het tracé in delen."""
    beoordeeld = [pas_keuze_toe(beoordeel_kruising(k), keuzes) for k in kruisingen]
    delen = tracedelen(lengte_trace, beoordeeld)
    return {
        "kruisingen": beoordeeld,
        "delen": delen,
        "profiel": diepteprofiel(lengte_trace, delen),
        "voorbeeldwaarden": "Dekking, boorhoek en boogstraal zijn voorbeeldwaarden.",
    }


# Seizoenen: vuistregels, geen wettelijke data. Een ecoloog bepaalt wat er op de plek geldt.
SEIZOENEN = (  # (naam, begin (maand, dag), eind (maand, dag), wat het betekent)
    ("Broedseizoen", (3, 15), (7, 15),
     "Geen werk aan bomen, struiken, riet of ruigte zonder controle op nesten."),
    ("Kraamtijd vleermuizen", (5, 15), (7, 15),
     "Gebouwen en oude bomen: verblijfplaatsen niet verstoren."),
    ("Winterrust vleermuizen en amfibieën", (11, 1), (3, 1),
     "Kelders, bomen, sloten en oevers: winterverblijven niet verstoren."),
)  # fmt: skip


def in_seizoen(dag: date, begin: tuple[int, int], eind: tuple[int, int]) -> bool:
    """Valt de dag in de periode? De periode mag over de jaarwisseling lopen."""
    nu = (dag.month, dag.day)
    return begin <= nu <= eind if begin <= eind else nu >= begin or nu <= eind


def seizoenen(dag: date) -> list[dict]:
    """Alle seizoensregels, met of ze op deze dag gelden."""
    return [
        {
            "naam": naam,
            "periode": f"{begin[1]}-{begin[0]} tot {eind[1]}-{eind[0]}",
            "nu": in_seizoen(dag, begin, eind),
            "tekst": tekst,
        }
        for naam, begin, eind, tekst in SEIZOENEN
    ]


def beoordeel_eigendom(stuk: dict) -> dict:
    """Wat er voor dit stuk tracé te regelen is aan toestemming."""
    perceel = stuk["perceel"] or "perceel onbekend"
    if stuk["openbaar"]:
        tekst = "Weg of water volgens de BGT: vergunning of instemming van de beheerder nodig."
    elif stuk["openbaar"] is None:
        tekst = "Eigenaar nagaan bij het Kadaster; toestemming of zakelijk recht nodig."
    else:
        tekst = (
            "Geen weg of water: waarschijnlijk particulier of terrein. Eigenaar nagaan (Kadaster)."
        )
    return stuk | {"perceel": perceel, "tekst": tekst}


# --- Kasten en stations -------------------------------------------------------------------
@dataclass(frozen=True)
class KastType:
    id: str
    naam: str
    lengte_m: float
    breedte_m: float
    hoogte_m: float
    bron: str


KASTTYPEN = (
    KastType("compact250", "Compactstation 250 kVA", 3.0, 1.65, 2.4, "offertetekening ZPUE"),
    KastType("compactklein", "Klein compactstation", 2.0, 1.8, 1.7, "toelichting gemeente Schagen"),
    KastType("verdeelkast", "Verdeelkast (voorbeeldmaat)", 1.0, 0.4, 1.2, "voorbeeld, geen bron"),
)
KAST_PER_ID = {kast.id: kast for kast in KASTTYPEN}
KAST_STATUSSEN = ("bestaand", "nieuw")


class KastIn(BaseModel):
    """Een kast die de gebruiker plaatst: plek (lon, lat), type en of hij er al staat."""

    lon: float
    lat: float
    type_id: str
    status: str = "nieuw"

    @field_validator("type_id")
    @classmethod
    def bekend_kasttype(cls, waarde: str) -> str:
        if waarde not in KAST_PER_ID:
            raise ValueError(f"Onbekend kasttype: {waarde}")
        return waarde

    @field_validator("status")
    @classmethod
    def bekende_status(cls, waarde: str) -> str:
        if waarde not in KAST_STATUSSEN:
            raise ValueError("Status is bestaand of nieuw.")
        return waarde


def kast_feature(kast: KastIn, kast_id: str) -> dict:
    """De geplaatste kast als feature, met de maten van het type erbij."""
    soort = KAST_PER_ID[kast.type_id]
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [kast.lon, kast.lat]},
        "properties": {
            "bron": "kast",
            "categorie": "kast",
            "id": kast_id,
            "naam": f"{soort.naam} ({kast.status})",
            "type_id": soort.id,
            "status": kast.status,
            "lengte_m": soort.lengte_m,
            "breedte_m": soort.breedte_m,
            "hoogte_m": soort.hoogte_m,
        },
    }
