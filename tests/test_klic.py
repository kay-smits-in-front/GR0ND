import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from gr0nd import klic
from gr0nd.app import Settings, maak_app
from gr0nd.kaart import Trace

GML = b"""<?xml version="1.0" encoding="UTF-8"?>
<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2"
  xmlns:imkl="http://www.geostandaarden.nl/imkl/wibon" xmlns:xlink="http://www.w3.org/1999/xlink"
  xmlns:net="http://inspire.ec.europa.eu/schemas/net/4.0"
  xmlns:us="http://inspire.ec.europa.eu/schemas/us-net-common/4.0">
 <gml:featureMember><imkl:Utiliteitsnet gml:id="net1">
  <imkl:thema xlink:href="http://definities.geostandaarden.nl/imkl2015/id/waarde/Thema/laagspanning"/>
 </imkl:Utiliteitsnet></gml:featureMember>
 <gml:featureMember><imkl:Utiliteitsnet gml:id="net2">
  <imkl:thema xlink:href="http://definities.geostandaarden.nl/imkl2015/id/waarde/Thema/water"/>
 </imkl:Utiliteitsnet></gml:featureMember>
 <gml:featureMember><us:UtilityLink gml:id="lijn1"><net:centrelineGeometry>
  <gml:LineString srsName="urn:ogc:def:crs:EPSG::28992" srsDimension="2">
   <gml:posList>121050 487000 121050 487500</gml:posList></gml:LineString>
 </net:centrelineGeometry></us:UtilityLink></gml:featureMember>
 <gml:featureMember><us:UtilityLink gml:id="lijn2"><net:centrelineGeometry>
  <gml:LineString srsName="urn:ogc:def:crs:EPSG::28992" srsDimension="2">
   <gml:posList>121120 487000 121120 487500</gml:posList></gml:LineString>
 </net:centrelineGeometry></us:UtilityLink></gml:featureMember>
 <gml:featureMember><imkl:Elektriciteitskabel gml:id="kabel1">
  <net:inNetwork xlink:href="net1"/><net:link xlink:href="lijn1"/>
 </imkl:Elektriciteitskabel></gml:featureMember>
 <gml:featureMember><imkl:Waterleiding gml:id="water1">
  <net:inNetwork xlink:href="net2"/><net:link xlink:href="lijn2"/>
 </imkl:Waterleiding></gml:featureMember>
 <gml:featureMember><imkl:DiepteTovMaaiveld gml:id="d1">
  <imkl:dieptePeil uom="m">1.40</imkl:dieptePeil><imkl:inNetwork xlink:href="net2"/>
  <imkl:ligging><gml:Point><gml:pos>121120 487200</gml:pos></gml:Point></imkl:ligging>
 </imkl:DiepteTovMaaiveld></gml:featureMember>
</gml:FeatureCollection>"""
TRACE = Trace.recht(121000, 487100, 121200, 487100)  # kruist beide leidingen haaks


def als_zip(inhoud: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archief:
        archief.writestr("Levering/bijlage.pdf", b"x")
        archief.writestr("Levering/GI_gebiedsinformatielevering_26G0001.xml", inhoud)
    return buffer.getvalue()


def test_lees_klic_geeft_leidingen_met_thema_kleur_en_diepte():
    kabel, water = klic.lees_klic(als_zip(GML))

    assert kabel["properties"]["thema"] == "laagspanning"
    assert kabel["properties"]["kleur"] == klic.THEMA_KLEUR["laagspanning"]
    assert (kabel["properties"]["diepte"], kabel["properties"]["diepte_bron"]) == (None, "aanname")
    assert kabel["properties"]["rd"] == [[121050.0, 487000.0], [121050.0, 487500.0]]
    assert 4.8 < kabel["geometry"]["coordinates"][0][0] < 4.9  # lon, lat
    assert (water["properties"]["diepte"], water["properties"]["diepte_bron"]) == (1.4, "KLIC")


def test_lees_klic_weigert_onleesbare_en_lege_bestanden():
    for inhoud in (b"geen xml", b"<a/>", b'<!DOCTYPE a [<!ENTITY b "c">]><a/>'):
        with pytest.raises(ValueError):
            klic.lees_klic(inhoud)


def test_proefsleuf_vervangt_de_aanname_op_de_dichtstbijzijnde_leiding():
    sleuven = klic.lees_proefsleuven("x;y;diepte;omschrijving\n121050,5;487300;0,85;sleuf A\n")

    kabel, water, _ = klic.vervang(klic.lees_klic(GML), "proefsleuf", sleuven)

    assert sleuven[0]["properties"]["naam"] == "sleuf A"
    assert (kabel["properties"]["diepte"], kabel["properties"]["diepte_bron"]) == (
        0.85,
        "proefsleuf",
    )
    assert water["properties"]["diepte_bron"] == "KLIC"


def test_proefsleuven_met_fout_geven_het_regelnummer():
    with pytest.raises(ValueError, match="Regel 2"):
        klic.lees_proefsleuven("x;y;diepte\n1;2;diep\n")


def test_kruisingen_en_beoordeling():
    kabel, water = klic.kruisingen(TRACE, klic.lees_klic(GML))

    assert (kabel["s"], kabel["hoek"], kabel["diepte"]) == (50.0, 90, klic.AANNAME_DIEPTE_M)
    assert (water["s"], water["diepte"]) == (120.0, 1.4)
    botst = klic.beoordeel(water, 1.2)
    onderdoor = klic.beoordeel(water, 3.0)
    assert [m["niveau"] for m in klic.beoordeel(kabel, 3.0)["meldingen"]] == ["waarschuwing"]
    assert botst["meldingen"][0]["niveau"] == "fout" and "20 cm" in botst["meldingen"][0]["tekst"]
    assert onderdoor["meldingen"] == []


def test_in_profiel_geeft_u_en_diepte():
    (water,) = klic.in_profiel(
        Trace.recht(121100, 487000, 121100, 487400), 100.0, klic.lees_klic(GML)
    )

    assert (water["u"], water["diepte"], water["thema"]) == (-20.0, 1.4, "water")
    assert water["dwars"] is False


def test_in_profiel_toont_een_kruisende_leiding_als_lijn():
    bij_kruising = klic.in_profiel(TRACE, 50.5, klic.lees_klic(GML))
    verderop = klic.in_profiel(TRACE, 80.0, klic.lees_klic(GML))

    assert [(k["thema"], k["dwars"]) for k in bij_kruising] == [("laagspanning", True)]
    assert verderop == []


def test_api_klic_en_proefsleuf_in_project(tmp_path):
    client = TestClient(maak_app(Settings(omgeving="lokaal", data_map=str(tmp_path))))
    gebied = [[4.88, 52.36], [4.89, 52.36], [4.89, 52.37], [4.88, 52.37]]
    project = client.post("/api/projecten", json={"naam": "Test", "gebied": gebied}).json()
    basis = f"/api/projecten/{project['id']}"

    geladen = client.post(f"{basis}/klic", files={"bestand": ("klic.zip", als_zip(GML))})
    fout = client.post(f"{basis}/klic", files={"bestand": ("klic.zip", b"PK kapot")})
    sleuf = client.post(f"{basis}/proefsleuven", files={"bestand": ("s.csv", b"121050;487300;0.9")})
    punten = [[121000, 487100], [121200, 487100]]
    analyse = client.post(
        "/api/trace-analyse", json={"punten": punten, "project_id": project["id"]}
    ).json()
    kml = client.get(f"{basis}/kml").text

    assert geladen.json() == {"aantal": 2, "themas": ["laagspanning", "water"]}
    assert fout.status_code == 422
    assert sleuf.json() == {"aantal": 1}
    assert [(k["thema"], k["diepte"], k["diepte_bron"]) for k in analyse["leidingen"]] == [
        ("laagspanning", 0.9, "proefsleuf"),
        ("water", 1.4, "KLIC"),
    ]
    assert "laagspanning: Elektriciteitskabel" in kml and "Proefsleuf 1" in kml
    assert (
        client.post("/api/projecten/bestaatniet/klic", files={"bestand": ("k", GML)}).status_code
        == 404
    )
