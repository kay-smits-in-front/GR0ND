import pytest

from gr0nd import omgeving, ontwerp
from gr0nd.kaart import Trace

TRACE = Trace.recht(0 + 100000, 400000, 100200, 400000)  # 200 m naar het oosten


def vlak(soort, x0, y0, x1, y1, functie="", verharding="", niveau=0):
    ring = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
    return omgeving.Object(soort, functie, verharding, niveau, True, ring)


WEG = vlak("weg", 100050, 399900, 100058, 400100, "rijbaan lokale weg", "gesloten verharding")
STOEP = vlak("weg", 100058, 399900, 100060, 400100, "voetpad", "open verharding")
SLOOT = vlak("water", 100100, 399900, 100104, 400100, "waterloop")
SPOOR = omgeving.Object("spoor", "trein", "", 0, False, ((100150, 399900), (100150, 400100)))
SCHUIN = omgeving.Object("spoor", "trein", "", 0, False, ((100100, 399950), (100200, 400050)))


def feature(geometrie, **eigenschappen):
    return {"id": eigenschappen.pop("id", "a"), "properties": eigenschappen, "geometry": geometrie}


def test_bgt_adres_vraagt_rd_en_bbox():
    adres = omgeving.bgt_adres("wegdeel", (1.0, 2.0, 3.0, 4.0))

    assert adres.startswith("https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/wegdeel/items?")
    assert "bbox=1.0%2C2.0%2C3.0%2C4.0" in adres
    assert adres.count("EPSG%2F0%2F28992") == 2


def test_vervallen_objecten_doen_niet_mee():
    geometrie = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}

    actueel = omgeving.maak_objecten("weg", feature(geometrie, functie="voetpad"))
    vervallen = omgeving.maak_objecten("weg", feature(geometrie, eind_registratie="2017-03-16"))

    assert [o.functie for o in actueel] == ["voetpad"]
    assert vervallen == []


def test_haal_features_volgt_volgende_pagina():
    paginas = {
        "a": {"features": [1], "links": [{"rel": "next", "href": "b"}]},
        "b": {"features": [2], "links": []},
    }

    assert omgeving.haal_features("a", paginas.__getitem__) == [1, 2]


def test_haal_omgeving_ontdubbelt_en_zet_om():
    geometrie = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
    lang = Trace.recht(100000, 400000, 101200, 400000)  # drie stroken, dus elk object drie keer

    def ophalen(adres):
        soort = adres.split("/collections/")[1].split("/")[0]
        return {"features": [feature(geometrie, id=soort)], "links": []}

    objecten = omgeving.haal_omgeving(lang, ophalen)

    assert sorted(o.soort for o in objecten) == ["pand", "spoor", "water", "weg"]


def test_van_trace_geeft_none_als_pdok_niet_bereikbaar_is():
    def kapot(adres):
        raise OSError("geen verbinding")

    assert omgeving.van_trace(Trace.recht(1000, 400000, 1100, 400000), kapot) is None


def test_kruisingen_voegt_rijbaan_en_stoep_samen_tot_een_weg():
    gevonden = omgeving.kruisingen(TRACE, [STOEP, WEG, SLOOT, SPOOR])

    assert [(k["soort"], k["s_van"], k["s_tot"]) for k in gevonden] == [
        ("weg", 50.0, 60.0),
        ("water", 100.0, 104.0),
        ("spoor", 150.0, 150.0),
    ]
    assert gevonden[0]["functies"] == ["rijbaan lokale weg", "voetpad"]
    assert gevonden[0]["hoek_in"] == 90 and gevonden[0]["hoek_uit"] == 90


def test_schuine_kruising_geeft_de_hoek():
    (kruising,) = omgeving.kruisingen(TRACE, [SCHUIN])

    assert kruising["hoek_in"] == 45
    assert kruising["s_van"] == 150.0


def test_trace_dat_in_een_vlak_begint_heeft_geen_intredehoek():
    weg = vlak("weg", 99990, 399900, 100010, 400100, "rijbaan lokale weg")

    (kruising,) = omgeving.kruisingen(TRACE, [weg])

    assert (kruising["s_van"], kruising["s_tot"], kruising["hoek_in"]) == (0.0, 10.0, None)


def test_bovengrond_op_geeft_weg_water_en_pand_als_u_posities():
    weg = vlak("weg", 99900, 400005, 100300, 400012, "rijbaan lokale weg", "asfalt")
    sloot = vlak("water", 99900, 399990, 100300, 399994)
    pand = vlak("pand", 100090, 400015, 100110, 400025)

    g = omgeving.bovengrond_op(TRACE, 100.0, [weg, sloot, pand])

    assert g["bron"] == "BGT" and g["perceel"] is None
    assert (g["wegen"][0]["teen_l"], g["wegen"][0]["teen_r"]) == (5.0, 12.0)  # u links = noord
    assert g["wegen"][0]["verharding"] == "asfalt"
    assert g["sloten"][0]["u_midden"] == -8.0 and g["sloten"][0]["breedte_boven"] == 4.0
    assert (g["huizen"][0]["u0"], g["huizen"][0]["u1"]) == (15.0, 25.0)
    assert ontwerp.bestaande_leidingen(g) == []


def test_haakse_rijbaan_krijgt_boring_en_schuin_spoor_een_fout():
    weg, spoor = (ontwerp.beoordeel_kruising(k) for k in omgeving.kruisingen(TRACE, [WEG, SCHUIN]))

    assert (weg["richting"], weg["methode"], weg["dekking_min"]) == (
        "haaks",
        "gestuurde boring",
        1.5,
    )
    assert spoor["richting"] == "schuin"
    assert any(m["niveau"] == "fout" and "schuin (45°)" in m["tekst"] for m in spoor["meldingen"])


def test_voetpad_wordt_open_ontgraving_met_verharding():
    (stoep,) = (ontwerp.beoordeel_kruising(k) for k in omgeving.kruisingen(TRACE, [STOEP]))

    assert stoep["methode"] == "open ontgraving"
    assert "Opnemen en herstraten" in stoep["meldingen"][0]["tekst"]


def test_pand_moet_omgelegd():
    pand = vlak("pand", 100020, 399990, 100030, 400010)

    (k,) = (ontwerp.beoordeel_kruising(k) for k in omgeving.kruisingen(TRACE, [pand]))

    assert k["methode"] == "omleggen" and k["meldingen"][0]["niveau"] == "fout"


def test_boordiepte_begint_op_nul_en_is_in_het_midden_op_diepte():
    lengte = ontwerp.boring_minimale_lengte(3.0) + 10

    assert ontwerp.boordiepte(0, lengte, 3.0) == 0
    assert ontwerp.boordiepte(lengte / 2, lengte, 3.0) == 3.0
    assert ontwerp.boordiepte(lengte, lengte, 3.0) == 0
    dieptes = [ontwerp.boordiepte(x, lengte, 3.0) for x in range(int(lengte / 2))]
    assert dieptes == sorted(dieptes)  # daalt zonder sprong tot het vlakke stuk
    assert max(b - a for a, b in zip(dieptes, dieptes[1:], strict=False)) < 0.22  # tan(12°)


def test_tracedelen_graven_boren_graven():
    analyse = ontwerp.analyseer_trace(200.0, omgeving.kruisingen(TRACE, [WEG]), [])

    assert [d["methode"] for d in analyse["delen"]] == [
        "open ontgraving",
        "gestuurde boring",
        "open ontgraving",
    ]
    boring = analyse["delen"][1]
    assert boring["s_van"] < 50 and boring["s_tot"] > 58 and not boring["te_kort"]
    assert ontwerp.diepte_op(54.0, analyse["delen"]) == 1.5
    assert ontwerp.diepte_op(5.0, analyse["delen"]) == ontwerp.GRAAF_DIEPTE_M
    assert analyse["profiel"][0] == (0.0, 1.2)


def test_keuze_van_de_engineer_gaat_voor_het_advies():
    keuze = ontwerp.Keuze(s=54.0, methode="open ontgraving")

    analyse = ontwerp.analyseer_trace(200.0, omgeving.kruisingen(TRACE, [WEG]), [keuze])

    assert analyse["kruisingen"][0]["advies"] == "gestuurde boring"
    assert analyse["kruisingen"][0]["gekozen"] is True
    assert [d["methode"] for d in analyse["delen"]] == ["open ontgraving"]


def test_boring_te_dicht_bij_het_begin_is_te_kort():
    weg = vlak("weg", 100002, 399900, 100010, 400100, "rijbaan lokale weg")

    analyse = ontwerp.analyseer_trace(200.0, omgeving.kruisingen(TRACE, [weg]), [])

    assert analyse["delen"][0]["te_kort"] is True


@pytest.mark.parametrize("diepte", [0.5, 1.5, 3.0, 8.0])
def test_minimale_lengte_groeit_met_de_diepte(diepte):
    assert ontwerp.boring_minimale_lengte(diepte) < ontwerp.boring_minimale_lengte(diepte + 1)


def test_lees_plek_kiest_het_dichtstbijzijnde_per_soort():
    antwoord = {"response": {"docs": [
        {"type": "gemeente", "weergavenaam": "Gemeente Amsterdam", "afstand": 0.0},
        {"type": "perceel", "weergavenaam": "Perceel Amsterdam (ASD04) F 6956", "afstand": 0.8},
        {"type": "perceel", "weergavenaam": "Perceel Amsterdam (ASD03) E 9100", "afstand": 0.0},
    ]}}  # fmt: skip

    plek = omgeving.lees_plek(antwoord)

    assert plek == {"perceel": "Perceel Amsterdam (ASD03) E 9100",
                    "gemeente": "Gemeente Amsterdam", "waterschap": ""}  # fmt: skip


def test_eigendom_voegt_gelijke_plekken_samen_en_kent_openbaar():
    def ophalen(adres):
        x = float(adres.split("X=")[1].split("&")[0])
        perceel = "A 1" if x < 100100 else "B 2"
        return {"response": {"docs": [{"type": "perceel", "weergavenaam": perceel, "afstand": 0}]}}

    stukken = omgeving.haal_eigendom(TRACE, [WEG], ophalen)

    assert [(s["s_van"], s["s_tot"], s["perceel"], s["openbaar"]) for s in stukken] == [
        (0.0, 50.0, "A 1", False),
        (50.0, 75.0, "A 1", True),  # monster op 50 m ligt in de rijbaan (50 tot 58 m)
        (75.0, 100.0, "A 1", False),
        (100.0, 200.0, "B 2", False),
    ]
    assert "beheerder" in ontwerp.beoordeel_eigendom(stukken[1])["tekst"]
    assert "Kadaster" in ontwerp.beoordeel_eigendom(stukken[0])["tekst"]


def test_natuur_langs_geeft_het_stuk_in_natura2000():
    from gr0nd.kaart import rd_naar_wgs84

    ring = [rd_naar_wgs84(x, y) for x, y in vlak("", 100120, 399900, 100160, 400100).punten]
    feature = {"properties": {"bron": "natura2000", "naamN2K": "Veluwe"},
               "geometry": {"type": "Polygon", "coordinates": [ring]}}  # fmt: skip

    (stuk,) = omgeving.natuur_langs(TRACE, [feature])

    assert stuk["naam"] == "Veluwe"
    assert abs(stuk["s_van"] - 120) < 0.2 and abs(stuk["s_tot"] - 160) < 0.2


def test_seizoenen_weten_of_het_nu_geldt():
    from datetime import date

    mei = {s["naam"]: s["nu"] for s in ontwerp.seizoenen(date(2026, 5, 20))}
    januari = {s["naam"]: s["nu"] for s in ontwerp.seizoenen(date(2026, 1, 10))}

    assert mei == {"Broedseizoen": True, "Kraamtijd vleermuizen": True,
                   "Winterrust vleermuizen en amfibieën": False}  # fmt: skip
    assert januari["Winterrust vleermuizen en amfibieën"] is True and not januari["Broedseizoen"]
