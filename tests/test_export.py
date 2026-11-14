from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from gr0nd.app import Settings, maak_app
from gr0nd.export import bestandsnaam, maak_kml

NS = {"k": "http://www.opengis.net/kml/2.2"}
GEBIED = [(4.88, 52.36), (4.93, 52.36), (4.93, 52.39)]
RING = [[4.9, 52.37], [4.91, 52.37], [4.91, 52.38], [4.9, 52.37]]
EIGENSCHAPPEN = {"bron": "natura2000", "naam": "Waterleidingduinen", "categorie": "natuur"}
DATA = {
    "features": [
        {
            "geometry": {"type": "MultiPolygon", "coordinates": [[RING]]},
            "properties": EIGENSCHAPPEN,
        }
    ]
}


def test_kml_bevat_gebied_trace_en_data_per_bron() -> None:
    wortel = ET.fromstring(maak_kml("Test", GEBIED, [(4.89, 52.37), (4.9, 52.375)], DATA))

    mappen = [m.findtext("k:name", namespaces=NS) for m in wortel.findall(".//k:Folder", NS)]
    assert mappen == ["Gebied", "Tracé", "natura2000"]
    assert (
        wortel.find(".//k:LineString/k:coordinates", NS).text
        == "4.8900000,52.3700000 4.9000000,52.3750000"
    )
    assert (
        wortel.findtext(".//k:Placemark/k:name[.='Waterleidingduinen']", namespaces=NS)
        == "Waterleidingduinen"
    )
    assert wortel.find(".//k:MultiGeometry/k:Polygon", NS) is not None


def test_kml_gebiedsring_is_gesloten() -> None:
    wortel = ET.fromstring(maak_kml("Test", GEBIED))
    ring = wortel.find(".//k:Polygon//k:coordinates", NS).text.split()

    assert ring[0] == ring[-1]


def test_bestandsnaam_is_veilig() -> None:
    assert bestandsnaam('Ring A/10 "nieuw"') == "gr0nd-Ring-A-10-nieuw.kml"
    assert bestandsnaam("///") == "gr0nd-project.kml"


def test_kml_endpoint_levert_bestand_en_404_voor_onbekend_project(tmp_path) -> None:
    client = TestClient(maak_app(Settings(data_map=str(tmp_path))))
    project = client.post("/api/projecten", json={"naam": "Mijn project", "gebied": GEBIED}).json()

    antwoord = client.get(f"/api/projecten/{project['id']}/kml")

    assert antwoord.status_code == 200
    assert "attachment" in antwoord.headers["content-disposition"]
    assert client.get("/api/projecten/bestaatniet/kml").status_code == 404


def dxf_paren(tekst: str) -> list[tuple[str, str]]:
    regels = tekst.strip().split("\n")
    return list(zip(regels[::2], regels[1::2], strict=True))


def test_dxf_heeft_lagen_en_3d_lijnen_in_rd() -> None:
    from gr0nd.export import maak_dxf

    lijn = {"type": "LineString", "coordinates": [[4.89, 52.37], [4.9, 52.37]]}
    punt = {"type": "Point", "coordinates": [4.89, 52.37]}
    eig_klic = {"bron": "klic", "thema": "water", "diepte": 1.4, "naam": "water"}
    eig_sleuf = {"bron": "proefsleuf", "diepte": 0.9, "naam": "Sleuf één"}
    klic = {"type": "Feature", "geometry": lijn, "properties": eig_klic}
    sleuf = {"type": "Feature", "geometry": punt, "properties": eig_sleuf}
    ontwerp = [(121000.0, 487000.0, -1.2), (121050.0, 487000.0, -3.0)]

    paren = dxf_paren(maak_dxf("Test", GEBIED, [(4.89, 52.37), (4.9, 52.375)], ontwerp,
                               [(121010.0, 487000.0, "weg: gestuurde boring (haaks)")],
                               {"features": [klic, sleuf]}))  # fmt: skip

    lagen = [
        w for (c, w), (c0, w0) in zip(paren[1:], paren, strict=False) if c == "2" and w0 == "LAYER"
    ]
    assert lagen == ["GR0ND-GEBIED", "GR0ND-TRACE", "GR0ND-LEIDING-ONTWERP", "GR0ND-KRUISING",
                     "KLIC-WATER", "DATA-PROEFSLEUF"]  # fmt: skip
    assert paren[-1] == ("0", "EOF")
    assert ("30", "-3.000") in paren and ("30", "-1.400") in paren and ("30", "-0.900") in paren
    assert ("1", "Sleuf een") in paren  # zonder accent
    x = [float(w) for c, w in paren if c == "10"]
    assert all(100000 < waarde < 140000 for waarde in x)  # RD, geen graden
    assert sum(1 for c, w in paren if (c, w) == ("0", "POLYLINE")) == 4


def test_dxf_naam_is_veilig_voor_r12() -> None:
    from gr0nd.export import dxf_naam

    assert (
        dxf_naam("KLIC-rioolOnderOverOfOnderdruk extra lang") == "KLIC-RIOOLONDEROVEROFONDERDRUK-"
    )
    assert dxf_naam("é/!") == "E"
