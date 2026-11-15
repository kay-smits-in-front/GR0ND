"use strict";

/* GR0ND kaartpagina: overzichtskaart (MapLibre met PDOK-lagen) en het 3D-blok van het projectgebied. */

const $ = (id) => document.getElementById(id);

const OVERZICHT_INFO = "Kantelen en draaien: sleep met de rechtermuisknop. Teken een gebied en open het 3D-blok.";

const staat = {
  weergave: "overzicht",
  trace: { ll: [], rd: [], tekenen: false },
};

/* ---------- hulpfuncties ---------- */

const nl = (getal, cijfers = 2) => getal.toFixed(cijfers).replace(".", ",");

function toon(tekst) {
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = tekst;
  $("toasts").append(toast);
  setTimeout(() => toast.remove(), 4500);
}

async function api(pad, opties) {
  const antwoord = await fetch(pad, opties);
  if (antwoord.status === 401) {
    location.href = "/login";
    throw new Error("Niet ingelogd");
  }
  if (!antwoord.ok) {
    let tekst = "Er ging iets mis. Probeer het opnieuw.";
    try {
      const inhoud = await antwoord.json();
      if (typeof inhoud.detail === "string") tekst = inhoud.detail;
    } catch {}
    throw new Error(tekst);
  }
  return antwoord.json();
}

function trace() {
  const t = staat.trace;
  return !t.tekenen && t.rd.length >= 2 ? { punten: t.rd } : null;
}

function traceLengte() {
  const rd = staat.trace.rd;
  return rd.slice(1).reduce((som, p, i) => som + Math.hypot(p[0] - rd[i][0], p[1] - rd[i][1]), 0);
}

/* ---------- overzichtskaart (MapLibre met PDOK-lagen) ---------- */

let kaartObj = null;
const markers = {};
const gebied = { punten: [], tekenen: false, klaar: false };
const leegGeo = () => ({ type: "FeatureCollection", features: [] });

const LEGE_TEGEL = Uint8Array.from(
  atob("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="),
  (c) => c.charCodeAt(0),
).buffer;
const WERELD_M = 40075016.68;

function tegelGrens(adres) {
  const bbox = /bbox=([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)/.exec(adres);
  if (bbox) return bbox.slice(1, 5).map(Number);
  const z = Number(/tilematrix=(\d+)/.exec(adres)[1]);
  const x = Number(/tilecol=(\d+)/.exec(adres)[1]);
  const y = Number(/tilerow=(\d+)/.exec(adres)[1]);
  const maat = WERELD_M / 2 ** z;
  const x0 = -WERELD_M / 2 + x * maat;
  const y1 = WERELD_M / 2 - y * maat;
  return [x0, y1 - maat, x0 + maat, y1];
}

function buitenProject(adres) {
  const g = projecten.grens3857;
  if (!g) return false;
  const [x0, y0, x1, y1] = tegelGrens(adres);
  return x1 < g[0] || x0 > g[2] || y1 < g[1] || y0 > g[3];
}

function registreerTegelprotocol() {
  // Buiten het open project halen we geen tegels op: de kaart is daar toch donker.
  // PDOK-WMTS verwacht soms een tegelmatrix met voorloopnul ("07"); we proberen beide.
  maplibregl.addProtocol("pdok", async (params, afbreken) => {
    const adres = params.url.replace("pdok://", "https://");
    if (buitenProject(adres)) return { data: LEGE_TEGEL };
    const matrix = /tilematrix=(\d+)/.exec(adres)?.[1];
    const versies = matrix ? [matrix.padStart(2, "0"), matrix] : [null];
    for (const waarde of versies) {
      const url = waarde === null ? adres : adres.replace(/tilematrix=\d+/, `tilematrix=${waarde}`);
      const antwoord = await fetch(url, { signal: afbreken.signal });
      if (antwoord.ok && (antwoord.headers.get("content-type") || "").startsWith("image/")) {
        return { data: await antwoord.arrayBuffer() };
      }
    }
    throw new Error("Tegel niet beschikbaar");
  });
}

function maakStijl(lagen) {
  const bronnen = {};
  const kaartlagen = lagen.map((laag) => {
    bronnen[laag.id] = {
      type: "raster",
      tiles: [laag.tegels],
      tileSize: 256,
      maxzoom: laag.max_zoom,
      attribution: laag.bron,
    };
    return {
      id: laag.id,
      type: "raster",
      source: laag.id,
      layout: { visibility: laag.standaard ? "visible" : "none" },
    };
  });
  return {
    version: 8,
    sources: bronnen,
    layers: [{ id: "achtergrondkleur", type: "background", paint: { "background-color": "#0e1216" } }, ...kaartlagen],
  };
}

function voegTekenlagenToe() {
  kaartObj.addSource("gebied", { type: "geojson", data: leegGeo() });
  kaartObj.addSource("trace", { type: "geojson", data: leegGeo() });
  kaartObj.addLayer({
    id: "gebied-vlak", type: "fill", source: "gebied", filter: ["==", "$type", "Polygon"],
    paint: { "fill-color": "#d4a572", "fill-opacity": 0.2 },
  });
  kaartObj.addLayer({
    id: "gebied-lijn", type: "line", source: "gebied", filter: ["!=", "$type", "Point"],
    paint: { "line-color": "#d4a572", "line-width": 2.5 },
  });
  kaartObj.addLayer({
    id: "gebied-punten", type: "circle", source: "gebied", filter: ["==", "$type", "Point"],
    paint: { "circle-radius": 4, "circle-color": "#1a140d", "circle-stroke-color": "#d4a572", "circle-stroke-width": 2 },
  });
  kaartObj.addLayer({
    id: "trace-lijn", type: "line", source: "trace", filter: ["!=", "$type", "Point"],
    paint: { "line-color": "#ffffff", "line-width": 3, "line-dasharray": [2, 1.5] },
  });
  kaartObj.addLayer({
    id: "trace-punten", type: "circle", source: "trace", filter: ["==", "$type", "Point"],
    paint: { "circle-radius": 5, "circle-color": "#ffffff", "circle-stroke-color": "#1a140d", "circle-stroke-width": 2 },
  });
}

function oppervlakM2(punten) {
  const [lon0, lat0] = punten[0];
  const naarM = ([lon, lat]) => [(lon - lon0) * 111320 * Math.cos((lat0 * Math.PI) / 180), (lat - lat0) * 110540];
  const xy = punten.map(naarM);
  let som = 0;
  xy.forEach(([x, y], i) => {
    const [x2, y2] = xy[(i + 1) % xy.length];
    som += x * y2 - x2 * y;
  });
  return Math.abs(som) / 2;
}

function toonOppervlak(m2) {
  return m2 >= 1e6 ? `${nl(m2 / 1e6)} km²` : m2 >= 1e4 ? `${nl(m2 / 1e4, 1)} ha` : `${nl(m2, 0)} m²`;
}

function gebiedBijwerken() {
  const p = gebied.punten;
  const features = p.map((c) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }));
  if (p.length >= 2) {
    const geometrie = gebied.klaar
      ? { type: "Polygon", coordinates: [[...p, p[0]]] }
      : { type: "LineString", coordinates: p };
    features.push({ type: "Feature", properties: {}, geometry: geometrie });
  }
  kaartObj.getSource("gebied").setData({ type: "FeatureCollection", features });
  $("tab-blok").disabled = !gebied.klaar;
  const info = $("gebied-info");
  if (gebied.klaar) info.textContent = `Gebied van ${toonOppervlak(oppervlakM2(p))}, ${p.length} hoekpunten.`;
  else if (gebied.tekenen) info.textContent = `${p.length} punten. Dubbelklik om af te ronden.`;
  else info.textContent = "Klik punten op de kaart. Dubbelklik om af te ronden.";
  $("teken-gebied").setAttribute("aria-pressed", gebied.tekenen);
  $("wis-gebied").disabled = p.length === 0;
  if (typeof bewaarKnopBijwerken === "function") bewaarKnopBijwerken();
  updateCursor();
}

function updateCursor() {
  kaartObj.getCanvas().style.cursor = staat.trace.tekenen || gebied.tekenen ? "crosshair" : "";
}

function startGebied() {
  gebied.punten = [];
  gebied.klaar = false;
  gebied.tekenen = !gebied.tekenen;
  if (gebied.tekenen && staat.trace.tekenen) wisTrace();
  if (gebied.tekenen) kaartObj.doubleClickZoom.disable();
  else kaartObj.doubleClickZoom.enable();
  traceVeranderd();
  gebiedBijwerken();
}

function rondGebiedAf() {
  if (gebied.punten.length > 2) gebied.punten.pop();
  gebied.klaar = gebied.punten.length >= 3;
  gebied.tekenen = false;
  setTimeout(() => kaartObj.doubleClickZoom.enable(), 300);
  gebiedBijwerken();
}

function wisGebied() {
  gebied.punten = [];
  gebied.tekenen = false;
  gebied.klaar = false;
  kaartObj.doubleClickZoom.enable();
  gebiedBijwerken();
}

function maakMarker(letter) {
  const element = document.createElement("div");
  element.className = "marker-punt";
  element.textContent = letter;
  return new maplibregl.Marker({ element });
}

function tekenTrace() {
  const ll = staat.trace.ll;
  const eind = ll.length > 1 ? ll.at(-1) : null;
  for (const [letter, punt] of [["A", ll[0]], ["B", eind]]) {
    markers[letter] ??= maakMarker(letter);
    if (punt) markers[letter].setLngLat(punt).addTo(kaartObj);
    else markers[letter].remove();
  }
  const features = ll.slice(1, -1).map((c) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }));
  if (ll.length >= 2) features.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: ll } });
  kaartObj.getSource("trace").setData({ type: "FeatureCollection", features });
}

function voegTracepunt(lngLat) {
  staat.trace.ll.push([lngLat.lng, lngLat.lat]);
  staat.trace.rd = [];
  traceVeranderd();
}

async function rondTraceAf() {
  const t = staat.trace;
  if (t.ll.length < 2) return toon("Zet minstens twee punten voor een tracé.");
  try {
    const paren = t.ll.map(([lon, lat]) => `${lon},${lat}`).join(";");
    t.rd = (await api(`/api/rd?punten=${encodeURIComponent(paren)}`)).punten;
    t.tekenen = false;
  } catch (fout) {
    return toon(fout.message);
  }
  traceVeranderd();
}

function startTrace() {
  const t = staat.trace;
  t.tekenen = !t.tekenen;
  if (t.tekenen) {
    t.rd = [];
    if (gebied.tekenen) startGebied();
    kaartObj.doubleClickZoom.disable();
  } else {
    kaartObj.doubleClickZoom.enable();
  }
  traceVeranderd();
}

function laatstePuntWeg() {
  const t = staat.trace;
  t.ll.pop();
  t.rd = [];
  t.tekenen = true;
  kaartObj.doubleClickZoom.disable();
  traceVeranderd();
}

function wisTrace() {
  staat.trace = { ll: [], rd: [], tekenen: false };
  kaartObj?.doubleClickZoom.enable();
  traceVeranderd();
}

function traceVeranderd() {
  const t = staat.trace;
  const klaar = Boolean(trace());
  const lengte = traceLengte();
  if (klaar) {
    const tekst = lengte >= 1000 ? `${nl(lengte / 1000)} km` : `${nl(lengte, 0)} m`;
    $("trace-info").textContent = `Tracé van ${tekst} met ${t.rd.length - 2} bochten.`;
  } else if (t.tekenen) {
    $("trace-info").textContent = `${t.ll.length} punten. Klik verder, dubbelklik of kies Klaar.`;
  } else {
    $("trace-info").textContent = "Kies Teken tracé en klik de route op de kaart, ook met bochten.";
  }
  $("teken-trace").setAttribute("aria-pressed", t.tekenen);
  $("klaar-trace").disabled = !(t.tekenen && t.ll.length >= 2);
  $("laatste-punt").disabled = t.ll.length === 0;
  $("wis-trace").disabled = t.ll.length === 0;
  if (kaartObj?.getSource("trace")) {
    tekenTrace();
    updateCursor();
  }
}

function bouwLagenpaneel(catalogus) {
  const maak = (laag, soort) => {
    const label = document.createElement("label");
    const keuze = document.createElement("input");
    keuze.type = soort;
    keuze.name = soort === "radio" ? "achtergrond" : laag.id;
    keuze.checked = laag.standaard;
    keuze.addEventListener("change", () => {
      if (soort === "radio") {
        for (const andere of catalogus.lagen.filter((l) => l.groep === "achtergrond")) {
          kaartObj.setLayoutProperty(andere.id, "visibility", andere.id === laag.id ? "visible" : "none");
        }
      } else {
        kaartObj.setLayoutProperty(laag.id, "visibility", keuze.checked ? "visible" : "none");
      }
    });
    label.append(keuze, laag.naam);
    return label;
  };
  for (const laag of catalogus.lagen) {
    $(laag.groep === "achtergrond" ? "achtergronden" : "lagen").append(maak(laag, laag.groep === "achtergrond" ? "radio" : "checkbox"));
  }
  for (const item of catalogus.volgt) {
    const li = document.createElement("li");
    li.textContent = item.naam;
    li.title = item.reden;
    $("lagen-volgt").append(li);
  }
}

function bindZoeken() {
  const invoer = $("zoek-invoer");
  const lijst = $("zoek-lijst");
  let timer = null;
  let nummer = 0;
  const sluit = () => {
    lijst.hidden = true;
    lijst.replaceChildren();
  };
  const kies = async (resultaat) => {
    sluit();
    try {
      const plek = await api(`/api/zoek/locatie?id=${encodeURIComponent(resultaat.id)}`);
      invoer.value = plek.naam;
      kaartObj.flyTo({
        center: [plek.lon, plek.lat], zoom: plek.zoom, pitch: plek.zoom >= 15 ? 50 : kaartObj.getPitch(), duration: 2500,
      });
    } catch (fout) {
      toon(fout.message);
    }
  };
  invoer.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const volgnummer = ++nummer;
      const tekst = invoer.value.trim();
      if (tekst.length < 2) return sluit();
      try {
        const resultaten = await api(`/api/zoek?q=${encodeURIComponent(tekst)}`);
        if (volgnummer !== nummer) return;
        lijst.replaceChildren();
        for (const r of resultaten) {
          const li = document.createElement("li");
          const knop = document.createElement("button");
          knop.type = "button";
          knop.textContent = r.naam;
          knop.addEventListener("click", () => kies(r));
          li.append(knop);
          lijst.append(li);
        }
        lijst.hidden = resultaten.length === 0;
      } catch (fout) {
        toon(fout.message);
      }
    }, 250);
  });
  $("zoek-form").addEventListener("submit", (e) => {
    e.preventDefault();
    lijst.querySelector("button")?.click();
  });
  invoer.addEventListener("keydown", (e) => e.key === "Escape" && sluit());
  document.addEventListener("click", (e) => !$("zoek-form").contains(e.target) && sluit());
}

function bindOverzicht() {
  $("teken-trace").addEventListener("click", startTrace);
  $("klaar-trace").addEventListener("click", rondTraceAf);
  $("laatste-punt").addEventListener("click", laatstePuntWeg);
  $("wis-trace").addEventListener("click", wisTrace);
  $("teken-gebied").addEventListener("click", startGebied);
  $("wis-gebied").addEventListener("click", wisGebied);
  bindZoeken();
}

function bindKaart() {
  kaartObj.on("click", (e) => {
    if (staat.trace.tekenen) voegTracepunt(e.lngLat);
    else if (gebied.tekenen) {
      gebied.punten.push([e.lngLat.lng, e.lngLat.lat]);
      gebiedBijwerken();
    }
  });
  kaartObj.on("dblclick", () => {
    if (staat.trace.tekenen) {
      staat.trace.ll.pop();
      rondTraceAf();
    } else if (gebied.tekenen) rondGebiedAf();
  });
  kaartObj.on("mousemove", (e) => {
    $("status").textContent = `${nl(e.lngLat.lat, 5)} N, ${nl(e.lngLat.lng, 5)} O · kantel ${nl(kaartObj.getPitch(), 0)}°`;
  });
}

async function startKaart() {
  registreerTegelprotocol();
  const catalogus = await api("/api/lagen");
  kaartObj = new maplibregl.Map({
    container: "kaart",
    style: maakStijl(catalogus.lagen),
    center: [5.29, 52.13],
    zoom: 7,
    minZoom: 6,
    maxZoom: 20,
    maxPitch: 80,
    renderWorldCopies: false,
    maxBounds: [[2.0, 50.3], [8.4, 54.0]],
    attributionControl: { compact: true },
  });
  kaartObj.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
  kaartObj.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
  bouwLagenpaneel(catalogus);
  await new Promise((klaar) => kaartObj.on("load", klaar));
  voegTekenlagenToe();
  voegProjectlagenToe();
  bindKaart();
  bindProjecten();
  await laadProjecten();
}

/* ---------- weergave wisselen ---------- */

function zetWeergave(naam) {
  staat.weergave = naam;
  if (naam !== "blok") {
    blokWeergave?.stop();
    blokWeergave?.annuleerKeuze();
  }
  const blokActief = naam === "blok";
  const overzichtActief = naam === "overzicht";
  $("kaart").hidden = !overzichtActief;
  $("zoek-form").hidden = !overzichtActief;
  $("blok").hidden = !blokActief;
  $("blok-gereedschap").hidden = !blokActief;
  if (!blokActief) $("blok-legenda").hidden = true;
  $("aanleg-paneel").hidden = !blokActief;
  if (!blokActief) $("aandacht-paneel").hidden = true;
  $("paneel-overzicht").hidden = !overzichtActief;
  $("tab-overzicht").setAttribute("aria-pressed", overzichtActief);
  $("tab-blok").setAttribute("aria-pressed", blokActief);
  $("status").textContent = "";
  if (overzichtActief) {
    $("balk-info").textContent = OVERZICHT_INFO;
    kaartObj?.resize();
  }
}

let blokWeergave = null;

function wachtOpBlokModule() {
  if (window.BlokWeergave) return Promise.resolve();
  return new Promise((klaar) => window.addEventListener("blok-gereed", klaar, { once: true }));
}

/* Het getekende gebied als ring van RD-punten. */
async function gebiedInRd() {
  const paren = gebied.punten.map(([lon, lat]) => `${lon},${lat}`).join(";");
  return (await api(`/api/rd?punten=${encodeURIComponent(paren)}`)).punten;
}

const blokStaat = { heel: null, kiezen: false };
const MIN_STUK_M = 20;

/* Wereld van het gebied (ring in RD): data van de server, luchtfoto van PDOK en de open netdata, tegelijk. */
async function haalWereld(ring) {
  const xs = ring.map((p) => p[0]);
  const ys = ring.map((p) => p[1]);
  const bbox = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  const vraag = `x0=${bbox[0]}&y0=${bbox[1]}&x1=${bbox[2]}&y1=${bbox[3]}`;
  $("balk-info").textContent = "Wereld wordt opgebouwd: hoogte, luchtfoto, gebouwen, bomen, grond en kabels…";
  const [w, luchtfoto, netten] = await Promise.all([
    api("/api/wereld", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ring }) }),
    window.laadLuchtfoto(bbox).catch((fout) => (toon(`${fout.message} Het maaiveld wordt groen.`), null)),
    api(`/api/netten?${vraag}`).catch((fout) => (toon(fout.message), null)),
  ]);
  const breedte = blokWeergave.toon(w, luchtfoto);
  if (netten) blokWeergave.zetNetten(netten);
  toonBlokLegenda(w, netten);
  const km = (m) => (m >= 1000 ? `${nl(m / 1000, 1)} km` : `${nl(m, 0)} m`);
  $("balk-info").textContent = `${km(bbox[2] - bbox[0])} × ${km(bbox[3] - bbox[1])} · ${w.gebouwen.length} gebouwen · ${w.bomen.length} bomen · ${w.bronnen}`;
  blokTraceToevoegen();
  haalAandacht();
  return breedte;
}

function legendaRegel(kleur, tekst) {
  const regel = document.createElement("li");
  const vak = document.createElement("span");
  vak.className = "legenda-kleur";
  vak.style.background = kleur;
  regel.append(vak, tekst);
  return regel;
}

/* Legenda met alleen wat in beeld is: grondsoorten op de wanden en de soorten netten. */
function toonBlokLegenda(w, netten) {
  $("blok-legenda").replaceChildren();
  const uitklap = document.createElement("details");
  uitklap.append(Object.assign(document.createElement("summary"), { textContent: "Legenda en besturing" }));
  $("blok-legenda").append(uitklap);
  const legenda = uitklap;
  if (w) {
    const codes = new Set(w.rand.flatMap((p) => p.lithok));
    const lijst = document.createElement("ul");
    for (const k of w.klassen) if (codes.has(k.code)) lijst.append(legendaRegel(k.kleur, k.naam));
    legenda.append(Object.assign(document.createElement("h3"), { textContent: "Grond (GeoTOP)" }), lijst);
  }
  if (netten) {
    const aanwezig = new Set(netten.lagen.filter((l) => l.lijnen.length).map((l) => l.soort));
    const lijst = document.createElement("ul");
    for (const s of netten.soorten) {
      if (aanwezig.has(s.id)) lijst.append(legendaRegel(s.kleur, `${s.naam}, ca. ${nl(s.diepte_m, 1)} m diep`));
    }
    if (!aanwezig.size) lijst.append(legendaRegel("transparent", "Geen open netdata in dit gebied"));
    const bronnen = [...new Set(netten.lagen.filter((l) => l.lijnen.length).map((l) => l.beheerder))].join(", ");
    const bron = Object.assign(document.createElement("p"), { className: "zacht", textContent: `${bronnen ? `Bron: ${bronnen}. ` : ""}${netten.let_op}` });
    lijst.append(legendaRegel("#3ddc84", "Kruising met genoeg ruimte"), legendaRegel("#ff3b3b", "Kruising te dicht"));
    legenda.append(Object.assign(document.createElement("h3"), { textContent: "Kabels en leidingen" }), lijst, bron);
  }
  legenda.append(Object.assign(document.createElement("p"), { className: "zacht", textContent: "Links slepen: schuiven. Rechts slepen: draaien. Scrollen: zoomen naar de muis. Dubbelklik: erheen vliegen. WASD/E/Q: bewegen, Shift: sneller." }));
  $("blok-legenda").hidden = false;
}

/* ---------- aanleg: instellingen, boringen, uitkomst, animatie en export ---------- */

const AANLEG_VELDEN = {
  wijze: "aanleg-wijze", diepte: "aanleg-diepte", intrede_graden: "aanleg-intrede",
  uittrede_graden: "aanleg-uittrede", sleuf_breedte: "aanleg-breedte", snelheid_m_per_uur: "aanleg-snelheid",
  boor_diepte: "aanleg-boordiepte", boor_snelheid_m_per_uur: "aanleg-boorsnelheid",
  kabel: "aanleg-kabel", aantal: "aanleg-aantal",
};
const TEKST_VELDEN = new Set(["wijze", "kabel"]);

function leesAanleg() {
  const velden = Object.entries(AANLEG_VELDEN).map(([sleutel, id]) => [sleutel, TEKST_VELDEN.has(sleutel) ? $(id).value : Number($(id).value)]);
  return { ...Object.fromEntries(velden), boringen: staat.boringen };
}

function zetAanlegVelden(aanleg) {
  for (const [sleutel, id] of Object.entries(AANLEG_VELDEN)) if (aanleg?.[sleutel] != null) $(id).value = aanleg[sleutel];
  staat.boringen = aanleg?.boringen?.map((b) => [...b]) ?? [];
  toonWijzeVelden();
  kiesKabel(false);
}

/* Alleen de velden die bij de gekozen wijze horen. */
function toonWijzeVelden() {
  const wijze = $("aanleg-wijze").value;
  for (const veld of document.querySelectorAll("#aanleg-paneel [data-voor]")) veld.hidden = veld.dataset.voor !== wijze;
}

function postJson(pad, data) {
  return api(pad, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}

function traceVraag() {
  return { punten: staat.trace.rd, aanleg: leesAanleg(), naam: $("project-naam").value.trim() || "tracé" };
}

/* Profiel, duur en kruisingen van het tracé ophalen en in de wereld tekenen. */
async function blokTraceToevoegen() {
  let lengte = 0;
  blokWeergave.wisTrace();
  staat.aanleg = null;
  if (staat.trace.rd.length >= 2) {
    try {
      staat.aanleg = await postJson("/api/aanleg", traceVraag());
      lengte = blokWeergave.zetAanleg(staat.aanleg);
    } catch (fout) {
      toon(fout.message);
    }
  }
  toonAanleg(staat.aanleg);
  toonBoringen();
  toonAandacht();
  toonBoorPionnenOpKaart();
  const heeft = lengte > 0;
  for (const id of ["blok-volg", "blok-loop", "blok-positie", "blok-meter"]) $(id).hidden = !heeft;
  $("blok-positie").max = Math.floor(lengte);
  $("blok-positie").value = 0;
  $("blok-volg").setAttribute("aria-pressed", false);
  $("blok-loop").setAttribute("aria-pressed", false);
  $("blok-meter").textContent = "";
}

function uitkomstRegel(term, waarde) {
  return [Object.assign(document.createElement("dt"), { textContent: term }), Object.assign(document.createElement("dd"), { textContent: waarde })];
}

function toonAanleg(aanleg) {
  for (const id of ["aanleg-start", "aanleg-export", "aanleg-plaats-boring", "aanleg-voeg-boring"]) $(id).disabled = !aanleg;
  if (!aanleg) {
    $("aanleg-uitkomst").replaceChildren(...uitkomstRegel("Tracé", "Teken een tracé in de wereld."));
    return;
  }
  const te_dicht = aanleg.kruisingen.filter((k) => !k.ok).length;
  const dagen = aanleg.duur_uren / 8;
  const geboord = aanleg.boorstukken.reduce((som, [a, b]) => som + b - a, 0);
  $("aanleg-uitkomst").replaceChildren(
    ...uitkomstRegel("Lengte", `${nl(aanleg.lengte, 0)} m, waarvan ${nl(geboord, 0)} m geboord`),
    ...uitkomstRegel("Duur", `${nl(aanleg.duur_uren, 1)} uur (${nl(dagen, 1)} werkdagen van 8 uur)`),
    ...uitkomstRegel("Grondverzet", `${nl(aanleg.grondverzet_m3, 0)} m³`),
    ...uitkomstRegel("Kruisingen", aanleg.kruisingen.length ? `${aanleg.kruisingen.length}, waarvan ${te_dicht} te dicht (< ${nl(aanleg.min_tussenruimte, 1)} m)` : "geen (open netdata)"),
  );
}

/* ---------- boringen: zelf plaatsen of een voorstel overnemen ---------- */

function knop(tekst, actie, titel = "") {
  const el = Object.assign(document.createElement("button"), { type: "button", textContent: tekst, title: titel });
  el.addEventListener("click", actie);
  return el;
}

function boringRegel([a, b], acties) {
  const regel = document.createElement("li");
  regel.append(`${nl(a, 0)}–${nl(b, 0)} m (${nl(b - a, 0)} m) `, ...acties);
  return regel;
}

function toonBoringen() {
  const gekozen = staat.boringen.map((stuk, i) =>
    boringRegel(stuk, [knop("✕", () => { staat.boringen.splice(i, 1); blokTraceToevoegen(); }, "Boring weghalen")]),
  );
  const leeg = Object.assign(document.createElement("li"), { className: "zacht", textContent: "Nog geen boringen: alles wordt gegraven." });
  $("aanleg-boringen").replaceChildren(...(gekozen.length ? gekozen : [leeg]));
  const voorstellen = (staat.aandachtData?.voorstel_boringen ?? []).filter(([a, b]) => !staat.boringen.some(([c, d]) => c <= a && d >= b));
  $("aanleg-voorstellen").replaceChildren(...voorstellen.map((stuk) => boringRegel(stuk, [knop("Neem over", () => neemBoringOver(stuk))])));
  $("aanleg-voorstellen-kop").hidden = !voorstellen.length;
}

/* Boring met de hand: begin (m langs het tracé) en lengte. */
function voegBoringToe() {
  const [begin, lengte] = [Number($("boring-begin").value), Number($("boring-lengte").value)];
  const totaal = staat.aanleg?.lengte ?? 0;
  if (!(begin >= 0 && begin < totaal)) return toon(`Het begin moet tussen 0 en ${nl(totaal, 0)} m liggen.`);
  if (!(lengte >= 2)) return toon("Een boring moet minstens 2 m lang zijn.");
  neemBoringOver([begin, Math.min(begin + lengte, totaal)]);
}

/* Pionnen op de overzichtskaart bij begin en eind van elke boring. */
async function toonBoorPionnenOpKaart() {
  for (const pion of staat.pionnen ?? []) pion.remove();
  staat.pionnen = [];
  if (!staat.aanleg || !kaartObj) return;
  const plekken = staat.aanleg.boorstukken.flatMap(([a, b]) => [[a, "Begin boring", "#ffd23f"], [b, "Eind boring", "#3ddc84"]]);
  const lonlat = await Promise.all(plekken.map(([s]) => {
    const [x, y] = blokWeergave.plekLangs(staat.aanleg.profiel, s);
    return api(`/api/wgs84?x=${x}&y=${y}`);
  }));
  staat.pionnen = plekken.map(([s, naam, kleur], i) => new maplibregl.Marker({ color: kleur })
    .setLngLat([lonlat[i].lon, lonlat[i].lat])
    .setPopup(new maplibregl.Popup({ offset: 24 }).setText(`${naam} op ${nl(s, 0)} m`))
    .addTo(kaartObj));
}

function neemBoringOver(stuk) {
  staat.boringen.push([...stuk]);
  blokTraceToevoegen();
}

/* Twee klikken op of bij het tracé: begin en eind van de boring. */
function plaatsBoring() {
  if (!staat.aanleg) return;
  $("blok-info").textContent = "Klik het intredepunt en daarna het uittredepunt van de boring op het tracé. Esc: stoppen.";
  blokWeergave.tekenTrace(([[x0, y0], [x1, y1]]) => {
    const profiel = staat.aanleg.profiel;
    const s = [blokWeergave.afstandLangs(profiel, x0, y0), blokWeergave.afstandLangs(profiel, x1, y1)].sort((a, b) => a - b);
    if (s[1] - s[0] < 2) return toon("Een boring moet minstens 2 m lang zijn.");
    neemBoringOver(s.map((v) => Math.round(v * 10) / 10));
  }, 2);
}

/* ---------- aandachtspunten: lijst, filters en pop-ups ---------- */

const AANDACHT_SOORTEN = {
  obstakel: "Obstakels", kabels: "Kabels", grond: "Grond", eigendom: "Privéterrein",
  perceel: "Percelen", natuur: "Natuur", regels: "Regels",
};
const STANDAARD_UIT = new Set(["perceel"]); // veel punten: standaard alleen in de lijst

async function haalAandacht() {
  staat.aandachtData = null;
  toonAandacht();
  if (staat.trace.rd.length < 2) return;
  try {
    staat.aandachtData = await postJson("/api/aandacht", traceVraag());
    if (staat.aandachtData.fouten.length) toon(`Niet alle bronnen antwoordden: ${staat.aandachtData.fouten.join("; ")}`);
  } catch (fout) {
    toon(fout.message);
  }
  toonAandacht();
  toonBoringen();
}

function aandachtSleutel(p) {
  return `${p.soort}|${p.titel}|${p.s}`;
}

function aandachtFilter(soort, naam, aantal) {
  const vak = Object.assign(document.createElement("input"), { type: "checkbox", checked: !staat.aandachtUit.has(soort), id: `aandacht-${soort}` });
  vak.addEventListener("change", () => {
    if (vak.checked) staat.aandachtUit.delete(soort);
    else staat.aandachtUit.add(soort);
    toonAandacht();
  });
  const label = Object.assign(document.createElement("label"), { htmlFor: vak.id, className: `soort-${soort}` });
  label.append(vak, ` ${naam} (${aantal})`);
  return label;
}

function aandachtRegel(p) {
  const regel = Object.assign(document.createElement("li"), { className: `soort-${p.soort}` });
  const titel = knop(`${p.algemeen ? "" : `${nl(p.s, 0)} m · `}${p.titel}`, () => !p.algemeen && blokWeergave.vliegNaarRd(p.x, p.y), p.tekst);
  titel.className = "aandacht-titel";
  regel.append(titel, Object.assign(document.createElement("p"), { textContent: `${p.tekst} Bron: ${p.bron}.` }));
  if (staat.weggeklikt.has(aandachtSleutel(p))) regel.classList.add("weggeklikt");
  return regel;
}

/* Pionnen bij begin en eind van elke boring, als vaste labels in de wereld. */
function boorPionnen() {
  if (!staat.aanleg) return [];
  return staat.aanleg.boorstukken.flatMap(([a, b]) => {
    const info = `Boring van ${nl(a, 0)} tot ${nl(b, 0)} m (${nl(b - a, 0)} m)`;
    return [[a, "Begin boring"], [b, "Eind boring"]].map(([s, naam]) => {
      const [x, y] = blokWeergave.plekLangs(staat.aanleg.profiel, s);
      return { soort: "boring", titel: `${naam} · ${nl(s, 0)} m`, tekst: info, bron: "Jouw keuze", x, y, s, vast: true };
    });
  });
}

/* De algemene regels (KLIC, explosieven, bodemonderzoek, broedseizoen…) samen als één melding die
   even boven het tracé hangt: na 20 s verdwijnt hij vanzelf; in de lijst blijven ze staan. */
function algemeneMelding(data) {
  const regels = data.punten.filter((p) => p.algemeen);
  if (!regels.length || staat.weggeklikt.has("algemeen") || !staat.aanleg) return [];
  if (!staat.algemeenTimer) {
    staat.algemeenTimer = setTimeout(() => {
      staat.weggeklikt.add("algemeen");
      toonAandacht();
    }, 20000);
  }
  const [x, y] = blokWeergave.plekLangs(staat.aanleg.profiel, staat.aanleg.lengte / 2);
  const tekst = regels.map((p) => `• ${p.titel}: ${p.tekst}`).join("\n");
  return [{ soort: "regels", titel: "Let op bij dit tracé", tekst, bron: "GR0ND regels", x, y, s: 0, sleutel: "algemeen", open: true }];
}

function toonAandacht() {
  const data = staat.aandachtData;
  $("aandacht-paneel").hidden = !data;
  const sluit = (p) => {
    staat.weggeklikt.add(p.sleutel ?? aandachtSleutel(p));
    toonAandacht();
  };
  if (!data) return blokWeergave?.zetAandacht(boorPionnen(), sluit);
  const aantal = (soort) => data.punten.filter((p) => p.soort === soort).length;
  $("aandacht-filters").replaceChildren(
    ...Object.entries(AANDACHT_SOORTEN).filter(([soort]) => aantal(soort)).map(([soort, naam]) => aandachtFilter(soort, naam, aantal(soort))),
  );
  const zichtbaar = data.punten.filter((p) => !staat.aandachtUit.has(p.soort));
  $("aandacht-lijst").replaceChildren(...zichtbaar.map(aandachtRegel));
  const popups = zichtbaar.filter((p) => !p.algemeen && !staat.weggeklikt.has(aandachtSleutel(p)));
  blokWeergave?.zetAandacht([...boorPionnen(), ...algemeneMelding(data), ...popups], sluit);
}

/* ---------- animatie en export ---------- */

function startAanleg() {
  if (!staat.aanleg) return;
  blokVolgenZetten(false);
  blokWeergave.speelAanleg(staat.aanleg, (fractie, fase) => {
    $("blok-meter").hidden = false;
    $("blok-meter").textContent = `${fase}: uur ${nl(fractie * staat.aanleg.duur_uren, 1)} van ${nl(staat.aanleg.duur_uren, 1)}`;
  });
}

async function exporteerTrace() {
  const antwoord = await fetch("/api/aanleg/geojson", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(traceVraag()) });
  if (!antwoord.ok) return toon("Exporteren is mislukt. Probeer het opnieuw.");
  const naam = antwoord.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1] ?? "trace.geojson";
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await antwoord.blob()), download: naam });
  link.click();
  URL.revokeObjectURL(link.href);
}

function bindAanleg() {
  staat.boringen = [];
  staat.aandachtUit = new Set(STANDAARD_UIT);
  staat.weggeklikt = new Set();
  $("aanleg-wijze").addEventListener("change", () => {
    const boring = $("aanleg-wijze").value === "boring";
    if (boring && Number($("aanleg-diepte").value) < 3) $("aanleg-diepte").value = 4;
    if (!boring && Number($("aanleg-diepte").value) > 3) $("aanleg-diepte").value = 1.2;
    toonWijzeVelden();
    blokTraceToevoegen();
  });
  for (const id of Object.values(AANLEG_VELDEN).slice(1)) $(id).addEventListener("change", blokTraceToevoegen);
  $("aanleg-diepte").addEventListener("change", haalAandacht); // grondsoort op leidingdiepte
  $("aanleg-start").addEventListener("click", startAanleg);
  $("aanleg-export").addEventListener("click", exporteerTrace);
  $("aanleg-plaats-boring").addEventListener("click", plaatsBoring);
  $("aanleg-voeg-boring").addEventListener("click", voegBoringToe);
  $("aanleg-kabel").addEventListener("change", () => kiesKabel(true));
  toonWijzeVelden();
  laadKabels();
}

/* De kabelcatalogus in de keuzelijst, per groep. */
async function laadKabels() {
  try {
    staat.kabels = await api("/api/kabels");
  } catch (fout) {
    return toon(fout.message);
  }
  const groepen = Map.groupBy(staat.kabels, (k) => k.groep);
  $("aanleg-kabel").replaceChildren(...[...groepen].map(([groep, kabels]) => {
    const optgroup = Object.assign(document.createElement("optgroup"), { label: groep });
    optgroup.append(...kabels.map((k) => new Option(`${k.naam} (Ø ${nl(k.diameter_mm, 1)} mm)`, k.id)));
    return optgroup;
  }));
  $("aanleg-kabel").value = "ms20_240";
  kiesKabel(false);
}

/* Bij een andere kabel: standaarddiepte en gebruikelijk aantal overnemen, en tonen wat het is. */
function kiesKabel(bijwerken) {
  const kabel = staat.kabels?.find((k) => k.id === $("aanleg-kabel").value);
  if (!kabel) return;
  if (bijwerken) {
    if ($("aanleg-wijze").value === "ontgraven") $("aanleg-diepte").value = kabel.diepte;
    $("aanleg-aantal").value = kabel.aantal;
  }
  $("aanleg-kabel-info").textContent = `${kabel.groep}. Ø ${nl(kabel.diameter_mm, 1)} mm, standaarddekking ${nl(kabel.dekking_m * 100, 0)} cm (hart op ${nl(kabel.diepte, 2)} m). Bron: ${kabel.bron}.`;
  if (bijwerken) blokTraceToevoegen();
}

/* Tracé getekend in het blok: bewaar het als het tracé van het project (RD en lengte/breedte). */
async function blokTraceGetekend(rd) {
  $("blok-teken").setAttribute("aria-pressed", false);
  try {
    const ll = await Promise.all(rd.map(([x, y]) => api(`/api/wgs84?x=${x}&y=${y}`)));
    staat.trace = { ll: ll.map((p) => [p.lon, p.lat]), rd, tekenen: false };
    staat.boringen = [];
    staat.weggeklikt = new Set();
    clearTimeout(staat.algemeenTimer);
    staat.algemeenTimer = null;
    traceVeranderd();
    await Promise.all([blokTraceToevoegen(), haalAandacht()]);
  } catch (fout) {
    toon(fout.message);
  }
}

function blokPositieTonen(afstand) {
  $("blok-positie").value = afstand;
  $("blok-meter").textContent = `${nl(afstand, 0)} m`;
}

function blokVolgenZetten(aan) {
  blokWeergave.zetVolgen(aan);
  $("blok-volg").setAttribute("aria-pressed", aan);
  if (aan) blokWeergave.ga(Number($("blok-positie").value));
  if (!aan) {
    blokWeergave.speel(false);
    $("blok-loop").setAttribute("aria-pressed", false);
  }
}

function bindBlokTrace() {
  $("blok-lopen").addEventListener("click", () => {
    const aan = $("blok-lopen").getAttribute("aria-pressed") !== "true";
    blokWeergave.zetLopen(aan);
    $("blok-lopen").setAttribute("aria-pressed", aan);
    $("blok-info").textContent = aan ? "Lopen: WASD, slepen om rond te kijken, Shift: sneller." : "";
  });
  $("blok-overzicht").addEventListener("click", () => {
    blokWeergave.overzicht();
    $("blok-lopen").setAttribute("aria-pressed", false);
  });
  $("blok-teken").addEventListener("click", () => {
    const aan = $("blok-teken").getAttribute("aria-pressed") !== "true";
    $("blok-teken").setAttribute("aria-pressed", aan);
    if (aan) {
      blokKiezenZetten(false);
      blokWeergave.tekenTrace(blokTraceGetekend);
      $("blok-info").textContent = "Klik punten op het maaiveld. Dubbelklik of Enter: klaar. Esc: stoppen.";
    } else blokWeergave.stopTekenen();
  });
  addEventListener("keydown", (e) => e.key === "Escape" && $("blok-teken").setAttribute("aria-pressed", false));
  $("blok-volg").addEventListener("click", () => blokVolgenZetten($("blok-volg").getAttribute("aria-pressed") !== "true"));
  $("blok-positie").addEventListener("input", () => {
    blokVolgenZetten(true);
    blokWeergave.ga(Number($("blok-positie").value));
    blokPositieTonen(Number($("blok-positie").value));
  });
  $("blok-loop").addEventListener("click", () => {
    const aan = $("blok-loop").getAttribute("aria-pressed") !== "true";
    if (aan) blokVolgenZetten(true);
    $("blok-loop").setAttribute("aria-pressed", aan);
    blokWeergave.speel(aan, 10, blokPositieTonen);
  });
}

function blokKiezenZetten(aan) {
  blokStaat.kiezen = aan;
  $("blok-snijd").setAttribute("aria-pressed", aan);
  $("blok-info").textContent = aan ? "Sleep een rechthoek op het maaiveld." : "Links slepen: schuiven · rechts slepen: draaien · scrollen: zoomen · dubbelklik: erheen.";
}

async function snijStukUit(bbox) {
  blokKiezenZetten(false);
  const [x0, y0, x1, y1] = bbox;
  if (x1 - x0 < MIN_STUK_M || y1 - y0 < MIN_STUK_M) return toon(`Kies een stuk van minstens ${MIN_STUK_M} m.`);
  const ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
  try {
    await haalWereld(ring);
    $("blok-heel").disabled = false;
  } catch (fout) {
    toon(fout.message);
  }
}

function bindBlok() {
  bindBlokTrace();
  bindAanleg();
  $("tab-blok").addEventListener("click", openBlok);
  $("blok-doorzicht").addEventListener("input", () => blokWeergave?.zetDoorzicht(Number($("blok-doorzicht").value) / 100));
  $("blok-snijd").addEventListener("click", () => {
    if (blokStaat.kiezen) {
      blokWeergave.annuleerKeuze();
      return blokKiezenZetten(false);
    }
    blokKiezenZetten(true);
    blokWeergave.kiesStuk(snijStukUit);
  });
  $("blok-heel").addEventListener("click", async () => {
    $("blok-heel").disabled = true;
    await haalWereld(blokStaat.heel);
  });
}

async function openBlok() {
  if (!gebied.klaar) return toon("Teken eerst een gebied.");
  try {
    await wachtOpBlokModule();
    blokStaat.heel = await gebiedInRd();
    zetWeergave("blok");
    blokWeergave ??= new window.BlokWeergave($("blok"));
    blokKiezenZetten(false);
    $("blok-heel").disabled = true;
    await haalWereld(blokStaat.heel);
  } catch (fout) {
    toon(fout.message);
  }
}

async function start() {
  bindOverzicht();
  bindMenus();
  $("tab-overzicht").addEventListener("click", () => zetWeergave("overzicht"));
  bindBlok();
  new ResizeObserver(() => kaartObj?.resize()).observe($("vlak"));
  $("balk-info").textContent = OVERZICHT_INFO;
  try {
    await startKaart();
  } catch (fout) {
    toon(fout.message);
  }
}

start();

/* ---------- menubalk: uitklappende panelen ---------- */

function sluitMenus(behalve = null) {
  for (const menu of document.querySelectorAll(".menu")) {
    if (menu === behalve) continue;
    menu.querySelector(".uitklap").hidden = true;
    menu.querySelector("button").setAttribute("aria-expanded", "false");
  }
}

function bindMenus() {
  for (const menu of document.querySelectorAll(".menu")) {
    const knop = menu.querySelector("button");
    const paneel = menu.querySelector(".uitklap");
    knop.addEventListener("click", () => {
      sluitMenus(menu);
      paneel.hidden = !paneel.hidden;
      knop.setAttribute("aria-expanded", String(!paneel.hidden));
    });
  }
  document.addEventListener("pointerdown", (e) => {
    if (!e.target.closest(".menu")) sluitMenus();
  });
  document.addEventListener("keydown", (e) => e.key === "Escape" && sluitMenus());
}

/* ---------- projecten ---------- */

const NEDERLAND_GRENS = [[2.0, 50.3], [8.4, 54.0]];
const projecten = { lijst: [], open: null, grens3857: null, data: null };
const DATA_KLEUREN = { natuur: "#7fb069", erfgoed: "#b07fd0", grondwater: "#4aa3df" };

function middenVan(ring) {
  const lon = ring.reduce((som, p) => som + p[0], 0) / ring.length;
  const lat = ring.reduce((som, p) => som + p[1], 0) / ring.length;
  return [lon, lat];
}

function grensVan(ring) {
  const lons = ring.map((p) => p[0]);
  const lats = ring.map((p) => p[1]);
  return [[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]];
}

function projectFeatures(lijst) {
  return lijst.flatMap((p) => {
    const eigenschappen = { id: p.id, naam: p.naam };
    return [
      { type: "Feature", properties: eigenschappen, geometry: { type: "Polygon", coordinates: [[...p.gebied, p.gebied[0]]] } },
      { type: "Feature", properties: eigenschappen, geometry: { type: "Point", coordinates: middenVan(p.gebied) } },
    ];
  });
}

function voegProjectlagenToe() {
  kaartObj.addSource("projecten", { type: "geojson", data: leegGeo() });
  kaartObj.addSource("masker", { type: "geojson", data: leegGeo() });
  kaartObj.addSource("projectdata", { type: "geojson", data: leegGeo() });
  const onder = "gebied-vlak";
  kaartObj.addLayer({
    id: "masker", type: "fill", source: "masker",
    paint: { "fill-color": "#0e1216", "fill-opacity": 0.94 },
  }, onder);
  kaartObj.addLayer({
    id: "projecten-vlak", type: "fill", source: "projecten", minzoom: 9, filter: ["==", "$type", "Polygon"],
    paint: { "fill-color": "#e5ddc7", "fill-opacity": 0.18 },
  }, onder);
  kaartObj.addLayer({
    id: "projecten-rand", type: "line", source: "projecten", minzoom: 9, filter: ["==", "$type", "Polygon"],
    paint: { "line-color": "#e5ddc7", "line-width": 2 },
  }, onder);
  const kleur = ["match", ["get", "categorie"], ...Object.entries(DATA_KLEUREN).flat(), "#e5ddc7"];
  kaartObj.addLayer({
    id: "data-vlak", type: "fill", source: "projectdata", filter: ["==", "$type", "Polygon"],
    paint: { "fill-color": kleur, "fill-opacity": 0.3 },
  }, onder);
  kaartObj.addLayer({
    id: "data-lijn", type: "line", source: "projectdata", filter: ["!=", "$type", "Point"],
    paint: { "line-color": kleur, "line-width": 1.5 },
  }, onder);
  kaartObj.addLayer({
    id: "data-punt", type: "circle", source: "projectdata", filter: ["==", "$type", "Point"],
    paint: { "circle-radius": 4, "circle-color": kleur, "circle-stroke-color": "#0e1216", "circle-stroke-width": 1 },
  }, onder);
  kaartObj.addLayer({
    id: "projecten-punt", type: "circle", source: "projecten", maxzoom: 9, filter: ["==", "$type", "Point"],
    paint: { "circle-radius": 7, "circle-color": "#d4a572", "circle-stroke-color": "#1a140d", "circle-stroke-width": 2 },
  }, onder);
}

async function laadProjecten() {
  try {
    projecten.lijst = await api("/api/projecten");
  } catch (fout) {
    return toon(fout.message);
  }
  toonProjecten();
}

function toonProjecten() {
  kmlKnopBijwerken();
  const zichtbaar = projecten.open ? [] : projecten.lijst;
  kaartObj.getSource("projecten").setData({ type: "FeatureCollection", features: projectFeatures(zichtbaar) });
  const lijst = $("project-lijst");
  lijst.replaceChildren();
  for (const p of projecten.lijst) {
    const rij = document.createElement("li");
    const open = document.createElement("button");
    open.type = "button";
    open.textContent = p.naam;
    open.classList.toggle("actief-project", projecten.open?.id === p.id);
    open.addEventListener("click", () => openProject(p));
    const weg = document.createElement("button");
    weg.type = "button";
    weg.textContent = "Verwijder";
    weg.addEventListener("click", () => verwijderProject(p));
    rij.append(open, weg);
    lijst.append(rij);
  }
  $("sluit-project").disabled = !projecten.open;
  bewaarKnopBijwerken();
}

function bewaarKnopBijwerken() {
  $("bewaar-project").disabled = !(gebied.klaar && $("project-naam").value.trim());
  $("bewaar-project").textContent = projecten.open ? "Werk project bij" : "Bewaar project";
  $("project-info").textContent = projecten.open
    ? `Project "${projecten.open.naam}" is open. Alleen dit gebied wordt getoond.`
    : gebied.klaar ? "Geef een naam en bewaar het gebied." : "Teken eerst een gebied (maximaal 10 × 10 km).";
}

function projectInvoer() {
  return {
    naam: $("project-naam").value.trim(),
    gebied: gebied.punten.filter((c, i, alle) => i === 0 || c.join() !== alle[i - 1].join()),
    trace: staat.trace.ll,
    aanleg: { ...leesAanleg() },
  };
}

async function bewaarProject() {
  const open = projecten.open;
  try {
    const opgeslagen = await api(open ? `/api/projecten/${open.id}` : "/api/projecten", {
      method: open ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(projectInvoer()),
    });
    projecten.lijst = open
      ? projecten.lijst.map((p) => (p.id === opgeslagen.id ? opgeslagen : p))
      : [...projecten.lijst, opgeslagen];
    toon(`Project "${opgeslagen.naam}" bewaard.`);
    openProject(opgeslagen);
  } catch (fout) {
    toon(fout.message);
  }
}

async function verwijderProject(p) {
  try {
    await api(`/api/projecten/${p.id}`, { method: "DELETE" });
  } catch (fout) {
    return toon(fout.message);
  }
  projecten.lijst = projecten.lijst.filter((x) => x.id !== p.id);
  if (projecten.open?.id === p.id) sluitProject();
  else toonProjecten();
}

function maskerRond(ring) {
  const wereld = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
  return {
    type: "FeatureCollection",
    features: [{ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [wereld, [...ring, ring[0]].reverse()] } }],
  };
}

async function herstelTrace(ll) {
  staat.trace.ll = ll.map((p) => [...p]);
  staat.trace.tekenen = false;
  if (ll.length >= 2) await rondTraceAf();
  else {
    staat.trace.rd = [];
    traceVeranderd();
  }
}

async function openProject(p) {
  projecten.open = p;
  $("project-naam").value = p.naam;
  gebied.punten = p.gebied.map((c) => [...c]);
  gebied.klaar = true;
  gebied.tekenen = false;
  gebiedBijwerken();
  kaartObj.getSource("masker").setData(maskerRond(p.gebied));
  const grens = grensVan(p.gebied);
  const ruimte = Math.max(grens[1][0] - grens[0][0], grens[1][1] - grens[0][1]) * 0.15;
  projecten.grens3857 = [...naarMercator(grens[0][0] - ruimte, grens[0][1] - ruimte), ...naarMercator(grens[1][0] + ruimte, grens[1][1] + ruimte)];
  kaartObj.setMaxBounds([[grens[0][0] - ruimte, grens[0][1] - ruimte], [grens[1][0] + ruimte, grens[1][1] + ruimte]]);
  kaartObj.fitBounds(grens, { padding: 60, duration: 800 });
  zetAanlegVelden(p.aanleg);
  await herstelTrace(p.trace);
  toonProjecten();
  laadProjectdata(false);
}

function kmlKnopBijwerken() {
  const knop = $("exporteer-kml");
  knop.hidden = !projecten.open;
  if (projecten.open) knop.href = `/api/projecten/${projecten.open.id}/kml`;
}

function sluitProject() {
  projecten.open = null;
  projecten.grens3857 = null;
  wisProjectdata();
  kaartObj.getSource("masker").setData(leegGeo());
  kaartObj.setMaxBounds(NEDERLAND_GRENS);
  kaartObj.fitBounds(NEDERLAND_GRENS, { padding: 20, duration: 800 });
  wisGebied();
  wisTrace();
  $("project-naam").value = "";
  toonProjecten();
}

function bindProjecten() {
  $("bewaar-project").addEventListener("click", bewaarProject);
  $("sluit-project").addEventListener("click", sluitProject);
  $("project-naam").addEventListener("input", bewaarKnopBijwerken);
  $("ververs-data").addEventListener("click", () => laadProjectdata(true));
  for (const laag of ["projecten-vlak", "projecten-punt"]) {
    kaartObj.on("click", laag, (e) => {
      if (staat.trace.tekenen || gebied.tekenen) return;
      const p = projecten.lijst.find((x) => x.id === e.features[0].properties.id);
      if (p) openProject(p);
    });
    kaartObj.on("mouseenter", laag, () => (kaartObj.getCanvas().style.cursor = "pointer"));
    kaartObj.on("mouseleave", laag, updateCursor);
  }
}

function naarMercator(lon, lat) {
  const x = (lon * WERELD_M) / 360;
  const y = (Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / Math.PI) * (WERELD_M / 2);
  return [x, y];
}

/* ---------- projectdata: alleen voor het open projectgebied ---------- */

function wisProjectdata() {
  projecten.data = null;
  kaartObj.getSource("projectdata").setData(leegGeo());
  $("projectdata").hidden = true;
}

function lijstVullen(lijst, regels) {
  lijst.replaceChildren(
    ...regels.map((tekst) => Object.assign(document.createElement("li"), { textContent: tekst })),
  );
}

function bronFilter() {
  const aan = [...document.querySelectorAll("#data-bronnen input:checked")].map((i) => i.value);
  for (const laag of ["data-vlak", "data-lijn", "data-punt"]) {
    const soort = laag === "data-vlak" ? "Polygon" : laag === "data-punt" ? "Point" : null;
    const basis = soort ? ["==", ["geometry-type"], soort] : ["!=", ["geometry-type"], "Point"];
    kaartObj.setFilter(laag, ["all", basis, ["in", ["get", "bron"], ["literal", aan]]]);
  }
}

function toonBronnen(data) {
  const doos = $("data-bronnen");
  doos.replaceChildren();
  for (const bron of data.bronnen) {
    const label = document.createElement("label");
    const vinkje = Object.assign(document.createElement("input"), { type: "checkbox", value: bron.id });
    vinkje.checked = bron.aantal > 0;
    vinkje.disabled = bron.aantal === 0;
    vinkje.addEventListener("change", bronFilter);
    const stip = Object.assign(document.createElement("i"), { className: "bron-stip" });
    stip.style.background = DATA_KLEUREN[bron.categorie] || "#e5ddc7";
    const tekst = bron.status === "fout" ? `${bron.naam}: niet bereikbaar` : `${bron.naam} (${bron.aantal})`;
    label.append(vinkje, stip, tekst);
    label.title = bron.fout || "";
    doos.append(label);
  }
}

async function laadProjectdata(vernieuw) {
  const project = projecten.open;
  if (!project) return;
  $("projectdata").hidden = false;
  $("data-bronnen").textContent = "Data ophalen…";
  try {
    const data = await api(`/api/projecten/${project.id}/data${vernieuw ? "?vernieuw=true" : ""}`);
    if (projecten.open?.id !== project.id) return;
    projecten.data = data;
    kaartObj.getSource("projectdata").setData({ type: "FeatureCollection", features: data.features });
    toonBronnen(data);
    bronFilter();
    lijstVullen($("data-punten"), data.aandachtspunten.map((p) => `${p.titel}: ${p.tekst}`));
    lijstVullen($("data-volgt"), data.nog_te_koppelen);
  } catch (fout) {
    $("data-bronnen").textContent = "";
    toon(fout.message);
  }
}
