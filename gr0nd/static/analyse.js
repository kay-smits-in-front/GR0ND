/* Analyse van het tracé: wat het kruist, het advies boren of graven en de keuze van de engineer.
   Hoort bij kaart.js (gebruikt $, staat, api, toon, trace, nl, zx, zy, zicht en pil daaruit).
   De engineer beslist: het advies blijft zichtbaar, de keuze gaat voor. */

const METHODES = ["gestuurde boring", "open ontgraving"];
const NIVEAU_KLEUR = { fout: "#ff7a5c", waarschuwing: "#ffb454", info: "#9fb3c8" };

function maak(soort, eigenschappen = {}, ...kinderen) {
  const element = Object.assign(document.createElement(soort), eigenschappen);
  element.append(...kinderen);
  return element;
}

function wisAnalyse() {
  staat.analyse = null;
  staat.keuzes = [];
  toonAnalyse();
}

async function laadAnalyse() {
  const t = trace();
  if (!t) return;
  try {
    staat.analyse = await api("/api/trace-analyse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ punten: t.punten, keuzes: staat.keuzes, project_id: projecten.open?.id ?? null }),
    });
  } catch (fout) {
    staat.analyse = null;
    toon(fout.message);
  }
  toonAnalyse();
  if (staat.weergave === "zicht") tekenZicht();
}

function kiesMethode(kruising, methode) {
  const buiten = (k) => k.s < kruising.s_van - 0.5 || k.s > kruising.s_tot + 0.5;
  staat.keuzes = staat.keuzes.filter(buiten);
  if (methode !== kruising.advies) staat.keuzes.push({ s: (kruising.s_van + kruising.s_tot) / 2, methode });
  laadAnalyse();
}

async function bekijkOp(s) {
  await openZicht();
  zetPositie(s);
}

function afstandTekst(van, tot) {
  return tot - van < 0.5 ? `${nl(van, 0)} m` : `${nl(van, 0)}–${nl(tot, 0)} m`;
}

function kruisingRegel(k) {
  const fout = k.meldingen.some((m) => m.niveau === "fout");
  const kop = maak("button", { type: "button", className: "kruising-kop", title: "Bekijk in het 0-zicht" });
  kop.textContent = `${afstandTekst(k.s_van, k.s_tot)} · ${k.soort} · ${k.soort === "pand" ? "door pand" : k.richting}`;
  kop.addEventListener("click", () => bekijkOp((k.s_van + k.s_tot) / 2));
  const regel = maak("li", { className: fout ? "kruising fout" : "kruising" }, kop);
  const detail = [...k.functies, ...k.verhardingen].join(", ");
  if (detail) regel.append(maak("small", { textContent: detail }));
  if (k.soort !== "pand") {
    const kies = maak("select", { title: `Advies: ${k.advies}` });
    kies.setAttribute("aria-label", `Methode voor ${k.soort} op ${afstandTekst(k.s_van, k.s_tot)}`);
    for (const methode of METHODES) {
      const tekst = methode === k.advies ? `${methode} (advies)` : methode;
      kies.append(maak("option", { value: methode, textContent: tekst, selected: methode === k.methode }));
    }
    kies.addEventListener("change", () => kiesMethode(k, kies.value));
    regel.append(kies);
  }
  for (const m of k.meldingen) {
    const tekst = maak("small", { textContent: m.tekst });
    tekst.style.color = NIVEAU_KLEUR[m.niveau];
    regel.append(tekst);
  }
  return regel;
}

function deelRegel(deel) {
  const kort = deel.te_kort ? " · te weinig ruimte om op diepte te komen" : "";
  const regel = maak("li", { textContent: `${afstandTekst(deel.s_van, deel.s_tot)} · ${deel.methode} · ${nl(deel.diepte, 1)} m diep${kort}` });
  if (deel.te_kort) regel.style.color = NIVEAU_KLEUR.fout;
  return regel;
}

function leidingRegel(k) {
  const bron = k.diepte_bron === "aanname" ? "aanname" : k.diepte_bron;
  const kop = maak("button", { type: "button", className: "kruising-kop", title: "Bekijk in het 0-zicht" });
  kop.textContent = `${nl(k.s, 0)} m · ${k.thema} · ${nl(k.diepte, 2)} m (${bron})`;
  kop.addEventListener("click", () => bekijkOp(k.s));
  const regel = maak("li", { className: k.meldingen.some((m) => m.niveau === "fout") ? "kruising fout" : "kruising" }, kop);
  regel.style.borderLeftColor = k.kleur;
  regel.append(maak("small", { textContent: `${k.soort}, hoek ${k.hoek}°, nieuwe leiding hier op ${nl(k.ontwerpdiepte, 1)} m` }));
  for (const m of k.meldingen) {
    const tekst = maak("small", { textContent: m.tekst });
    tekst.style.color = NIVEAU_KLEUR[m.niveau];
    regel.append(tekst);
  }
  return regel;
}

function grondRegels(a) {
  if (!a) return [];
  if (!a.eigendom) return [maak("li", { textContent: "Percelen en gemeente zijn nu niet op te vragen (PDOK niet bereikbaar)." })];
  const gemeenten = [...new Set(a.eigendom.map((e) => e.gemeente).filter(Boolean))];
  const regels = a.eigendom.map((e) => {
    const kop = maak("button", { type: "button", className: "kruising-kop", textContent: `${afstandTekst(e.s_van, e.s_tot)} · ${e.perceel}` });
    kop.addEventListener("click", () => bekijkOp((e.s_van + e.s_tot) / 2));
    return maak("li", { className: "kruising" }, kop, maak("small", { textContent: e.tekst }));
  });
  const plan = gemeenten.map((g) => maak("li", { className: "kruising" }, maak("small", { textContent: `${g}: omgevingsplan en regels nagaan via Regels op de kaart (omgevingswet.overheid.nl/regels-op-de-kaart).` })));
  return [...plan, ...regels];
}

function natuurRegels(a) {
  if (!a) return [];
  const gebieden = a.natuur.map((n) => maak("li", { textContent: `${afstandTekst(n.s_van, n.s_tot)} in Natura 2000: ${n.naam}. Toets en mogelijk vergunning nodig.` }));
  for (const regel of gebieden) regel.style.color = NIVEAU_KLEUR.fout;
  const seizoenen = a.seizoenen.map((s) => {
    const regel = maak("li", { textContent: `${s.naam} (${s.periode})${s.nu ? ", geldt nu" : ""}: ${s.tekst}` });
    if (s.nu) regel.style.color = NIVEAU_KLEUR.waarschuwing;
    return regel;
  });
  return [...gebieden, ...seizoenen];
}

function analyseInfo(a) {
  if (!a) return "Teken eerst een tracé en kies Klaar.";
  if (a.bron !== "BGT") return "De BGT (PDOK) is nu niet bereikbaar: kruisingen zijn onbekend en het 0-zicht toont voorbeelddata.";
  const fouten = a.kruisingen.filter((k) => k.meldingen.some((m) => m.niveau === "fout")).length;
  return `${a.kruisingen.length} kruisingen uit de BGT, ${fouten} met een fout. ${a.voorbeeldwaarden}`;
}

function toonAnalyse() {
  const a = staat.analyse;
  $("analyse-info").textContent = analyseInfo(a);
  $("analyse-lijst").replaceChildren(...(a?.kruisingen ?? []).map(kruisingRegel));
  $("analyse-delen").replaceChildren(...(a?.delen ?? []).map(deelRegel));
  $("analyse-leidingen").replaceChildren(...(a?.leidingen ?? []).map(leidingRegel));
  $("analyse-leidingen-kop").hidden = !a?.leidingen?.length;
  $("analyse-grond").replaceChildren(...grondRegels(a));
  $("analyse-natuur").replaceChildren(...natuurRegels(a));
  const fouten = (a?.kruisingen ?? []).filter((k) => k.meldingen.some((m) => m.niveau === "fout")).length;
  $("analyse-teller").textContent = a?.bron === "BGT" ? `${a.kruisingen.length}${fouten ? ` · ${fouten} fout` : ""}` : "";
}

/* Ontwerpdiepte van de leiding op afstand s (lineair tussen de punten van het profiel). */
function ontwerpdiepteOp(s) {
  const profiel = staat.analyse?.profiel;
  if (!profiel?.length) return null;
  const nr = profiel.findIndex(([afstand]) => afstand >= s);
  if (nr <= 0) return profiel.at(nr)[1];
  const [[s0, d0], [s1, d1]] = [profiel[nr - 1], profiel[nr]];
  return d0 + ((d1 - d0) * (s - s0)) / Math.max(s1 - s0, 1e-6);
}

function tekenOntwerpdiepte(ctx) {
  const diepte = ontwerpdiepteOp(staat.s);
  if (diepte === null) return;
  const deel = staat.analyse.delen.find((d) => d.s_van <= staat.s && staat.s <= d.s_tot);
  const y = zy(diepte);
  ctx.save();
  ctx.setLineDash([6, 5]);
  ctx.strokeStyle = "rgba(255, 90, 60, 0.75)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(zx(-3), y);
  ctx.lineTo(zx(3), y);
  ctx.stroke();
  ctx.restore();
  pil(ctx, `ontwerp: ${deel?.methode ?? "leiding"}, ${nl(diepte, 1)} m`, zx(0), y - 14, "#ff5a3c");
}

/* ---------- eigen data: KLIC-levering en proefsleuven ---------- */

function klicLeidingen() {
  return (projecten.data?.features ?? []).filter((f) => f.properties.bron === "klic");
}

/* Bestaande leidingen uit KLIC in het 0-zicht: stip op (u, diepte) met de vrije ruimte van 0,5 m. */
function tekenKlic(ctx) {
  for (const k of staat.profiel?.klic ?? []) {
    const [x, y] = [zx(k.u), zy(k.diepte)];
    const tekst = `${k.thema} ${nl(k.diepte, 2)} m${k.diepte_bron === "aanname" ? " (aanname)" : ""}`;
    if (k.dwars) {
      ctx.strokeStyle = k.kleur;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(zicht.w, y);
      ctx.stroke();
      pil(ctx, `kruist hier: ${tekst}`, zx(-12), y - 14, k.kleur);
      continue;
    }
    ctx.beginPath();
    ctx.arc(x, y, 0.5 * zicht.pm, 0, Math.PI * 2);
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = k.kleur;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(x, y, Math.max(4, 0.08 * zicht.pm), 0, Math.PI * 2);
    ctx.fillStyle = k.kleur;
    ctx.fill();
    ctx.strokeStyle = "#0e1216";
    ctx.stroke();
    pil(ctx, tekst, x, y + 0.5 * zicht.pm + 12, k.kleur);
  }
}

async function laadBestand(invoer, pad, klaar) {
  const project = projecten.open;
  const bestand = invoer.files[0];
  invoer.value = "";
  if (!project || !bestand) return;
  const formulier = new FormData();
  formulier.append("bestand", bestand);
  try {
    toon(klaar(await api(`/api/projecten/${project.id}/${pad}`, { method: "POST", body: formulier })));
    await laadProjectdata(false);
    await laadAnalyse();
  } catch (fout) {
    toon(fout.message);
  }
}

function toonEigenData() {
  const leidingen = klicLeidingen();
  const aanname = leidingen.filter((f) => f.properties.diepte_bron === "aanname").length;
  $("eigen-info").textContent = leidingen.length
    ? `${leidingen.length} KLIC-leidingen, ${aanname} zonder gemeten diepte (aanname 1,0 m).`
    : "Nog geen KLIC-levering geladen.";
  toonKasten();
}

function bindEigenData() {
  $("laad-klic").addEventListener("change", (e) => laadBestand(e.target, "klic", (r) => `KLIC geladen: ${r.aantal} leidingen (${r.themas.join(", ")}).`));
  $("laad-sleuven").addEventListener("change", (e) => laadBestand(e.target, "proefsleuven", (r) => `${r.aantal} proefsleuven geladen.`));
}

/* ---------- kasten en stations ---------- */

function eigenKasten() {
  return (projecten.data?.features ?? []).filter((f) => f.properties.bron === "kast");
}

async function plaatsKast(lngLat) {
  const project = projecten.open;
  if (!project) return toon("Open of bewaar eerst een project.");
  try {
    await api(`/api/projecten/${project.id}/kasten`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lon: lngLat.lng, lat: lngLat.lat, type_id: $("kast-type").value, status: $("kast-status").value }),
    });
    await laadProjectdata(false);
  } catch (fout) {
    toon(fout.message);
  }
}

async function verwijderKast(id) {
  try {
    await api(`/api/projecten/${projecten.open.id}/kasten/${id}`, { method: "DELETE" });
    await laadProjectdata(false);
  } catch (fout) {
    toon(fout.message);
  }
}

function toonKasten() {
  $("kast-lijst").replaceChildren(
    ...eigenKasten().map((f) => {
      const weg = maak("button", { type: "button", textContent: "Verwijder" });
      weg.addEventListener("click", () => verwijderKast(f.properties.id));
      const maat = `${nl(f.properties.lengte_m, 1)} × ${nl(f.properties.breedte_m, 2)} × ${nl(f.properties.hoogte_m, 1)} m`;
      return maak("li", { className: "kruising" }, maak("span", { textContent: f.properties.naam }), maak("small", { textContent: maat }), weg);
    }),
  );
}

function zetKastPlaatsen(aan) {
  staat.kastPlaatsen = aan;
  $("kast-plaats").setAttribute("aria-pressed", aan);
  $("kast-info").textContent = aan ? "Klik op de kaart waar de kast staat of komt." : "Kies type en status en dan Plaats op kaart.";
  kaartObj.getCanvas().style.cursor = aan ? "crosshair" : "";
}

async function bindKasten() {
  $("kast-plaats").addEventListener("click", () => zetKastPlaatsen(!staat.kastPlaatsen));
  try {
    const typen = await api("/api/kasttypen");
    $("kast-type").replaceChildren(
      ...typen.map((k) => maak("option", { value: k.id, textContent: `${k.naam} · ${nl(k.lengte_m, 1)} × ${nl(k.breedte_m, 2)} × ${nl(k.hoogte_m, 1)} m`, title: `Maten: ${k.bron}` })),
    );
  } catch (fout) {
    toon(fout.message);
  }
}

/* Kasten en stations in het 3D-blok: eigen kasten, kasten uit de BGT en stations uit OpenStreetMap. */
async function blokKastenTonen() {
  const punten = (projecten.data?.features ?? []).filter((f) => ["kast", "station"].includes(f.properties.categorie) && f.geometry.type === "Point");
  if (!punten.length) return blokWeergave.zetKasten([]);
  const paren = punten.map((f) => f.geometry.coordinates.join(",")).join(";");
  try {
    const rd = (await api(`/api/rd?punten=${encodeURIComponent(paren)}`)).punten;
    blokWeergave.zetKasten(punten.map((f, i) => ({ properties: f.properties, rd: rd[i] })));
  } catch (fout) {
    toon(fout.message);
  }
}

/* ---------- tracé tekenen in het 3D-blok ---------- */

const blokTekening = { punten: [] };

async function blokTekenKlaar() {
  blokWeergave.zetKlik(null);
  const rd = blokTekening.punten;
  if (rd.length < 2) return blokTraceToevoegen();
  try {
    const ll = await Promise.all(rd.map(([x, y]) => api(`/api/wgs84?x=${x}&y=${y}`)));
    staat.trace = { ll: ll.map((p) => [p.lon, p.lat]), rd, tekenen: false };
    wisAnalyse();
    traceVeranderd();
    await laadAnalyse();
  } catch (fout) {
    toon(fout.message);
  }
  blokTraceToevoegen();
}

function blokTekenen() {
  const knop = $("blok-teken");
  const aan = knop.getAttribute("aria-pressed") !== "true";
  knop.setAttribute("aria-pressed", aan);
  knop.textContent = aan ? "Klaar met tekenen" : "Teken tracé";
  if (!aan) return blokTekenKlaar();
  blokTekening.punten = [];
  blokWeergave.wisTrace();
  $("blok-info").textContent = "Klik de punten van het tracé op het maaiveld. Draaien kan tussendoor.";
  blokWeergave.zetKlik((punt) => {
    blokTekening.punten.push(punt.map((c) => Math.round(c * 10) / 10));
    blokWeergave.zetTrace(blokTekening.punten, LEIDING_DIEPTE_M);
  });
}
