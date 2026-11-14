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
      body: JSON.stringify({ punten: t.punten, keuzes: staat.keuzes }),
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
