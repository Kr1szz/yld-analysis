// RVCE project presentation: Spotting Yellow Leaf Disease from Space (four taluks, 2018-2026).
//
//   node docs/presentation/build_deck.js
//   (needs pptxgenjs, sharp, react, react-dom and react-icons; set NODE_PATH if they live elsewhere)
//
// Writes docs/presentation/YLD_Presentation_RVCE.pptx (OUT_FILE overrides). System-design diagrams are the
// consolidated report's TikZ figures (docs/paper/figures/design_*.pdf, from make_design_figures.py), rendered
// to assets/*.png with pdftoppm; the closing-slide QR (assets/qr_outputs.png) is made with qrencode. Both are
// regenerated when missing. Numbers match docs/paper/YLD_Report_RRSC_CPCRI.tex and the output CSVs.
const path = require("path");
const fs = require("fs");
const { execFileSync } = require("child_process");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const fa = require("react-icons/fa");
const gi = require("react-icons/gi");

const HERE = __dirname;
const FIG = process.env.FIG_DIR || path.join(HERE, "../report/figures");
const DESIGN = path.join(HERE, "../paper/figures");
const ASSETS = path.join(HERE, "assets");
const OUT = process.env.OUT_FILE || path.join(HERE, "YLD_Presentation_RVCE.pptx");
// The RV College of Engineering logo and "Go, change the world" wordmark from the RVCE Phase 2 review template
// (Minor-project-Phase-2-Review.pptx, trimmed), used as supplied (black on transparent) and only ever on white.
const LOGO = path.join(HERE, "assets", "rvce_logo.png");
const GO_CHANGE = path.join(HERE, "assets", "go_change.png");
const LOGO_AR = 2048 / 880, GO_AR = 1700 / 221; // width / height
const OUTPUTS_URL = "https://github.com/Kr1szz/yld-analysis/tree/main/outputs";

const THEME = {
  name: "RVCE Arecanut YLD",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "17251E", lt1: "FFFFFF", dk2: "1F4E3D", lt2: "EEF3EF",
    accent1: "2E7D4F", accent2: "C9A227", accent3: "8B1E2D",
    accent4: "2B6CB0", accent5: "B4541A", accent6: "6B7280",
    hlink: "2B6CB0", folHlink: "6B7280",
  },
};
const HEX = THEME.colors;
// pptxgenjs cannot write theme colours, so write the colour scheme into ppt/theme/theme1.xml afterwards;
// until then the scheme colours used on every slide would resolve to the stock Office palette.
async function applyTheme(file, theme) {
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  const part = "ppt/theme/theme1.xml";
  const slots = ["dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"];
  const scheme = `<a:clrScheme name="${theme.name}">` +
    slots.map((k) => `<a:${k}><a:srgbClr val="${theme.colors[k]}"/></a:${k}>`).join("") + "</a:clrScheme>";
  let xml = await zip.file(part).async("string");
  if (!/<a:clrScheme[\s\S]*?<\/a:clrScheme>/.test(xml)) throw new Error("no colour scheme in " + part);
  xml = xml.replace(/<a:clrScheme[\s\S]*?<\/a:clrScheme>/, scheme).replace(/(<a:theme [^>]*name=")[^"]*"/, `$1${theme.name}"`);
  zip.file(part, xml);
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

const RULE = "C9D3CC"; // hex-only uses (grid lines, table borders)

// ------------------------------------------------------------------ assets
function ensureAssets() {
  fs.mkdirSync(ASSETS, { recursive: true });
  for (const f of ["design_stages", "design_dfd0", "design_dfd1", "design_s2_layers", "design_modules",
                   "design_usecase", "design_activity"]) {
    const png = path.join(ASSETS, f + ".png");
    if (!fs.existsSync(png)) execFileSync("pdftoppm", ["-q", "-r", "300", "-singlefile", "-png",
      path.join(DESIGN, f + ".pdf"), path.join(ASSETS, f)]);
  }
  const qr = path.join(ASSETS, "qr_outputs.png");
  if (!fs.existsSync(qr)) execFileSync("qrencode", ["-t", "PNG", "-s", "20", "-m", "2", "-l", "M",
    "--foreground=" + HEX.dk2, "-o", qr, OUTPUTS_URL]);
}

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Spotting Yellow Leaf Disease from Space";
pres.author = "Akash Gurusiddappa Bhagoji, Anmol Jain P, Gopal Krishna J S, Hemanth S";
pres.subject = "MCA project, RV College of Engineering";
const C = pres.SchemeColor;
const W = 13.333, H = 7.5, MX = 0.6, CW = W - 2 * MX;
const TOP = 2.05, BOTTOM = 6.8; // content band on content slides

// ------------------------------------------------------------------ layouts
// As in the Phase 2 template: college logo at the top left, wordmark at the top right.
const logoRow = (y, logoH, goH) => [
  { image: { x: MX, y, w: logoH * LOGO_AR, h: logoH, path: LOGO, altText: "RV College of Engineering logo" } },
  { image: { x: W - MX - goH * GO_AR, y: y + (logoH - goH) / 2, w: goH * GO_AR, h: goH, path: GO_CHANGE, altText: "Go, change the world" } },
];
// dark slides: the logos sit on a white band across the top, with the department between them
const darkHeader = [
  { rect: { x: 0, y: 0, w: W, h: 1.3, fill: { color: "FFFFFF" }, line: { color: "FFFFFF" } } },
  ...logoRow(0.2, 0.9, 0.36),
  { line: { x: MX + 0.9 * LOGO_AR + 0.3, y: 0.35, w: 0, h: 0.6, line: { color: HEX.accent6, width: 0.75 } } },
  { text: { text: "Department of Master of Computer Applications", options: { x: MX + 0.9 * LOGO_AR + 0.5, y: 0.35, w: 4.2, h: 0.6,
    fontSize: 14, color: C.text2, valign: "middle", margin: 0 } } },
];

pres.defineSlideMaster({
  title: "RVCE_TITLE",
  background: { color: HEX.dk2 },
  objects: [
    ...darkHeader,
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 1.75, w: 8.9, h: 1.45, fontSize: 40, bold: true,
      color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MX, y: 3.32, w: 8.9, h: 0.85, fontSize: 18,
      color: C.accent2, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "RVCE_CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    ...logoRow(0.2, 0.68, 0.27),
    { text: { text: "Spotting Yellow Leaf Disease from Space", options: { x: MX, y: H - 0.5, w: 6, h: 0.3, fontSize: 11, italic: true, color: C.accent6, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 1.28, w: CW, h: 0.62, fontSize: 30, bold: true,
      color: C.text2, align: "left", valign: "middle", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: W - MX - 0.6, y: H - 0.5, w: 0.6, h: 0.3, fontSize: 11, color: C.accent6, align: "right" },
});

pres.defineSlideMaster({
  title: "RVCE_CLOSING",
  background: { color: HEX.dk2 },
  objects: [
    ...darkHeader,
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 2.1, w: 7.6, h: 1.2, fontSize: 48, bold: true,
      color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MX, y: 3.4, w: 7.6, h: 0.6, fontSize: 22,
      color: C.accent2, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});

// ------------------------------------------------------------------ helpers
const T = (o = {}) => ({ fontSize: 15, color: C.text1, valign: "top", margin: 0, isTextBox: true, ...o });
const bullets = (items, o = {}) => items.map((t, i) => ({
  text: t, options: { bullet: { indent: 16 }, breakLine: i < items.length - 1, paraSpaceAfter: 7, ...o } }));

async function icon(Comp, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: String(size) }));
  return "image/png;base64," + (await sharp(Buffer.from(svg)).png().toBuffer()).toString("base64");
}

function kicker(s, text) {
  s.addText(text.toUpperCase(), T({ x: MX, y: 1.02, w: 8, h: 0.26, fontSize: 12, bold: true, color: C.accent1,
    charSpacing: 2, objectName: "Section label" }));
}

function card(s, x, y, w, h, name, fill = C.background2) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill },
    line: { color: fill }, objectName: name });
}

function dot(s, x, y, d, fill, img, name) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name + " circle" });
  if (img) s.addImage({ data: img, x: x + d * 0.24, y: y + d * 0.24, w: d * 0.52, h: d * 0.52, altText: name, objectName: name });
}

async function fitImage(s, file, box, name) {
  const m = await sharp(file).metadata();
  const r = Math.min(box.w / m.width, box.h / m.height);
  const w = m.width * r, h = m.height * r;
  s.addImage({ path: file, x: box.x + (box.w - w) / 2, y: box.y + (box.h - h) / 2, w, h, altText: name, objectName: name });
}

// a diagram or map on a white card with a thin border; optional caption underneath
async function framed(s, file, box, name, caption) {
  const capH = caption ? 0.32 : 0;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: box.x, y: box.y, w: box.w, h: box.h - capH, rectRadius: 0.06,
    fill: { color: C.background1 }, line: { color: C.accent6, width: 0.75, transparency: 55 }, objectName: name + " frame" });
  await fitImage(s, file, { x: box.x + 0.12, y: box.y + 0.12, w: box.w - 0.24, h: box.h - capH - 0.24 }, name);
  if (caption) s.addText(caption, T({ x: box.x, y: box.y + box.h - capH + 0.06, w: box.w, h: capH - 0.06,
    fontSize: 12, italic: true, color: C.accent6, align: "center", objectName: name + " caption" }));
}

function stat(s, x, y, w, h, big, label, color, name, bigSize = 40) {
  card(s, x, y, w, h, name + " card");
  s.addText(big, T({ x: x + 0.25, y: y + 0.18, w: w - 0.5, h: h * 0.45, fontSize: bigSize, bold: true, color,
    valign: "middle", objectName: name + " value" }));
  s.addText(label, T({ x: x + 0.25, y: y + 0.2 + h * 0.45, w: w - 0.5, h: h * 0.55 - 0.35, fontSize: 14,
    objectName: name + " label" }));
}

function chartStyle(extra = {}) {
  return {
    catAxisLabelColor: "374151", valAxisLabelColor: "374151", catAxisLabelFontFace: "+mn-lt",
    valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 12, valAxisLabelFontSize: 11,
    dataLabelFontFace: "+mn-lt", dataLabelFontSize: 11, dataLabelColor: "17251E",
    valGridLine: { color: "E5E7EB", size: 0.75 }, catGridLine: { style: "none" },
    catAxisLineShow: false, valAxisLineShow: false,
    titleFontFace: "+mn-lt", titleFontSize: 14, titleColor: "17251E", legendFontFace: "+mn-lt",
    legendFontSize: 12, legendColor: "17251E", ...extra,
  };
}

// fixed taluk colours, used by every chart
const TALUK = ["Sringeri", "Sulya", "Koppa", "Tirthahalli"];
const TALUK_HEX = [HEX.accent1, HEX.accent4, HEX.accent5, HEX.accent3];

function table(s, rows, o) {
  const head = rows[0].map((t, j) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 },
    align: j ? "right" : "left" } }));
  const body = rows.slice(1).map((r, i) => r.map((t, j) => ({ text: t, options: {
    align: j ? "right" : "left", bold: o.boldLast && i === rows.length - 2,
    fill: { color: i % 2 ? C.background2 : C.background1 } } })));
  const { boldLast, ...opts } = o;
  s.addTable([head, ...body], { fontSize: 13, color: C.text1, valign: "middle",
    border: { type: "solid", pt: 0.75, color: RULE }, ...opts });
}

(async () => {
  ensureAssets();
  const A = (f) => path.join(ASSETS, f), F = (f) => path.join(FIG, f);
  const w = "FFFFFF";
  const I = {
    sat: await icon(fa.FaSatellite, w), leaf: await icon(fa.FaLeaf, w), rain: await icon(fa.FaCloudRain, w),
    pin: await icon(fa.FaMapMarkerAlt, w), map: await icon(fa.FaMapMarkedAlt, w), layers: await icon(fa.FaLayerGroup, w),
    mountain: await icon(fa.FaMountain, w), road: await icon(fa.FaRoad, w), tree: await icon(gi.GiPalmTree, w),
    chart: await icon(fa.FaChartLine, w), check: await icon(fa.FaCheckCircle, w), dish: await icon(fa.FaSatelliteDish, w),
    db: await icon(fa.FaDatabase, w), therm: await icon(fa.FaThermometerHalf, w), list: await icon(fa.FaClipboardList, w),
    big: await icon(fa.FaSatellite, HEX.accent2, 512),
  };

  // ================================================================ 1. Title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "RVCE_TITLE", sectionTitle: "Introduction" });
  s.addText([{ text: "Spotting Yellow Leaf Disease", options: { breakLine: true } }, { text: "from Space" }], { placeholder: "title" });
  s.addText("Arecanut mapping, monthly YLD monitoring and rainfall analytics for four Western Ghats taluks, 2018–2026", { placeholder: "body" });
  s.addShape(pres.shapes.OVAL, { x: 9.85, y: 1.75, w: 2.75, h: 2.75, fill: { color: C.background1, transparency: 88 },
    line: { color: C.accent2, width: 1.5 }, objectName: "Satellite emblem circle" });
  s.addImage({ data: I.big, x: 10.55, y: 2.45, w: 1.35, h: 1.35, altText: "Satellite icon", objectName: "Satellite emblem" });
  s.addText([
    { text: "Presented by", options: { bold: true, color: C.accent2, fontSize: 13, breakLine: true } },
    { text: "Akash Gurusiddappa Bhagoji (1RV25MC006)   ·   Anmol Jain P (1RV25MC015)", options: { breakLine: true } },
    { text: "Gopal Krishna J S (1RV25MC033)   ·   Hemanth S (1RV25MC040)" },
  ], T({ x: MX, y: 4.5, w: 11, h: 0.95, fontSize: 15, color: C.background1, paraSpaceAfter: 3, objectName: "Team" }));
  s.addText([
    { text: "Under the guidance of", options: { bold: true, color: C.accent2, fontSize: 13, breakLine: true } },
    { text: "Dr. Andhe Dharani, Professor, Department of MCA, RVCE", options: { breakLine: true } },
    { text: "Dr. Vijayalakshmi M N, Associate Professor, Department of AI & ML, CoE RVCE-BOSTON" },
  ], T({ x: MX, y: 5.5, w: 11, h: 0.95, fontSize: 15, color: C.background1, paraSpaceAfter: 3, objectName: "Guides" }));
  s.addNotes("Introduce the team and the project: free satellite data used to map arecanut, follow Yellow Leaf Disease-like decline month by month, and test whether rainfall explains it, over Sringeri, Sulya, Koppa and Tirthahalli from 2018 to 2026. The work was done with input from ICAR-CPCRI and RRSC-South.");

  // ================================================================ 2. Outline
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Introduction" });
  kicker(s, "Outline");
  s.addText("What this talk covers", { placeholder: "title" });
  const outline = [["01", "Problem and objectives", "Why YLD needs wide-area monitoring"],
    ["02", "Study area and data", "Four taluks; free satellite and rainfall data"],
    ["03", "System design", "Architecture, data flow, modules, use cases"],
    ["04", "Methodology", "Plantation mapping, decline, rainfall tests"],
    ["05", "Results", "Acreage, decline trend, monitor, rainfall, sensors"],
    ["06", "Conclusion", "Findings, field verification, next steps"]];
  outline.forEach(([n, t, sub], i) => {
    const col = i % 3, row = Math.floor(i / 3);
    const x = MX + col * 4.1, y = TOP + 0.1 + row * 2.25;
    card(s, x, y, 3.83, 1.95, "Outline card " + n);
    dot(s, x + 0.25, y + 0.3, 0.7, C.accent1, null, "Outline number " + n);
    s.addText(n, T({ x: x + 0.25, y: y + 0.3, w: 0.7, h: 0.7, fontSize: 18, bold: true, color: C.background1, align: "center",
      valign: "middle", objectName: "Outline number text " + n }));
    s.addText(t, T({ x: x + 1.15, y: y + 0.3, w: 2.5, h: 0.7, fontSize: 18, bold: true, color: C.text2, valign: "middle",
      objectName: "Outline title " + n }));
    s.addText(sub, T({ x: x + 0.25, y: y + 1.15, w: 3.35, h: 0.65, fontSize: 14, objectName: "Outline text " + n }));
  });
  s.addNotes("Six parts: the problem, the study area and data, the system design, the methodology, the results and the conclusion.");

  // ================================================================ 3. Problem
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Introduction" });
  kicker(s, "01 · Problem");
  s.addText("YLD is spreading faster than surveys can track", { placeholder: "title" });
  [["87–96%", "YLD incidence recorded in Sringeri and Koppa villages (2018 survey)", C.accent3],
   ["~50%", "Yield loss within three years of infection", C.accent5],
   ["Few", "Gardens checked per village by ground scouting, usually after visible damage", C.accent6]]
    .forEach(([big, lab, col], i) => stat(s, MX + i * 4.1, TOP + 0.1, 3.83, 2.55, big, lab, col, "Problem stat " + (i + 1), 48));
  card(s, MX, 5.0, CW, 1.6, "Problem statement card");
  dot(s, MX + 0.3, 5.42, 0.75, C.accent3, I.leaf, "Problem icon");
  s.addText([
    { text: "Problem statement. ", options: { bold: true, color: C.accent3 } },
    { text: "Build a reproducible system on free data that maps arecanut gardens, follows YLD-like canopy decline month by month, separates disease from weather stress, and tells field staff which gardens to visit first." },
  ], T({ x: MX + 1.35, y: 5.2, w: CW - 1.6, h: 1.2, fontSize: 16, valign: "middle", objectName: "Problem statement" }));
  s.addNotes("YLD is caused by a phytoplasma. Incidence in Sringeri and Koppa villages reached 87 to 96 percent, and yields fall by about half within three years. Ground scouting covers few gardens and finds the disease late, so wide-area, repeatable monitoring is needed.");

  // ================================================================ 4. Objectives
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Introduction" });
  kicker(s, "01 · Objectives");
  s.addText("Six objectives", { placeholder: "title" });
  [[I.tree, C.accent1, "Map arecanut", "Confidence-graded plantation maps and acreage for four taluks"],
   [I.chart, C.accent5, "Follow decline", "Monthly red-edge decline layer, January 2018 to November 2026"],
   [I.pin, C.accent3, "Rank gardens", "Monthly monitor with georeferenced visit lists for field staff"],
   [I.rain, C.accent4, "Test rainfall", "Forecasts, a fusion experiment and 170 association tests"],
   [I.dish, C.text2, "Compare sensors", "Sentinel-1 radar and Sentinel-3 against Sentinel-2 alone"],
   [I.check, C.accent1, "Validate honestly", "Tested on held-out areas; 305 automated tests"]]
    .forEach(([ic, col, head, txt], i) => {
      const x = MX + (i % 3) * 4.1, y = TOP + 0.1 + Math.floor(i / 3) * 2.3;
      card(s, x, y, 3.83, 2.05, "Objective card " + (i + 1));
      dot(s, x + 0.25, y + 0.25, 0.7, col, ic, "Objective icon " + (i + 1));
      s.addText(head, T({ x: x + 1.15, y: y + 0.25, w: 2.5, h: 0.7, fontSize: 18, bold: true, color: C.text2, valign: "middle",
        objectName: "Objective title " + (i + 1) }));
      s.addText(txt, T({ x: x + 0.25, y: y + 1.12, w: 3.35, h: 0.8, fontSize: 14, objectName: "Objective text " + (i + 1) }));
    });
  s.addNotes("The objectives grew from the initial two-taluk build: the system now covers four taluks every month since 2018, ranks gardens for field visits, tests rainfall properly and compares extra sensors.");

  // ================================================================ 5. Study area
  pres.addSection({ title: "Study area and data" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Study area and data" });
  kicker(s, "02 · Study area");
  s.addText("Four arecanut taluks of the Western Ghats", { placeholder: "title" });
  [["Sringeri", "Chikkamagaluru", "44,397"], ["Koppa", "Chikkamagaluru", "56,720"],
   ["Sulya", "Dakshina Kannada", "72,510"], ["Tirthahalli", "Shivamogga", "125,510"]]
    .forEach(([n, d, a], i) => {
      const x = MX + i * 3.08, y = TOP + 0.1;
      const col = TALUK_HEX[TALUK.indexOf(n)];
      card(s, x, y, 2.85, 2.35, "Taluk card " + n);
      dot(s, x + 0.25, y + 0.25, 0.62, col, I.pin, "Taluk icon " + n);
      s.addText(n, T({ x: x + 1.0, y: y + 0.25, w: 1.75, h: 0.62, fontSize: 20, bold: true, color: C.text2, valign: "middle",
        objectName: "Taluk name " + n }));
      s.addText(d + " district", T({ x: x + 0.25, y: y + 1.05, w: 2.4, h: 0.35, fontSize: 14, color: C.accent6, objectName: "Taluk district " + n }));
      s.addText([{ text: a, options: { bold: true, fontSize: 26, color: col } }, { text: " ha", options: { fontSize: 14 } }],
        T({ x: x + 0.25, y: y + 1.45, w: 2.4, h: 0.6, valign: "bottom", objectName: "Taluk area " + n }));
    });
  [["299,137 ha", "Total area across four taluks in three districts"],
   ["107 months", "Monthly composites, January 2018 to November 2026"],
   ["63,535", "Arecanut garden units followed by the monitor"]]
    .forEach(([big, lab], i) => stat(s, MX + i * 4.1, 4.75, 3.83, 1.95, big, lab, C.accent1, "Study stat " + (i + 1), 30));
  s.addNotes("All four taluks are high-incidence YLD areas. Sringeri, Koppa and Tirthahalli are Malnad taluks; Sulya is a coastal-belt taluk at lower elevation. Koppa and Tirthahalli were added after the initial build through a taluk configuration file.");

  // ================================================================ 6. Data
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Study area and data" });
  kicker(s, "02 · Data");
  s.addText("All inputs are free and open", { placeholder: "title" });
  [[I.sat, C.accent1, "Sentinel-2 L2A", "10–20 m, every 5 days, 2018–2026; composites and 15 indices"],
   [I.dish, C.text2, "Sentinel-1 RTC radar", "VV and VH at 20 m; sees through monsoon cloud"],
   [I.therm, C.accent5, "Sentinel-3 SYN, OLCI, LST", "300 m to 1 km; coarse covariates and comparison"],
   [I.mountain, C.accent6, "Copernicus DEM, ESA WorldCover", "Terrain and land cover for weak labels"],
   [I.db, C.accent3, "GEE point export", "100 points, 2,624 point-months; calibration and labels"],
   [I.rain, C.accent4, "WRD-SMS rain gauges", "Karnataka monthly gauge totals, 2021–2026"],
   [I.rain, C.accent4, "CHIRPS v3 and ERA5", "Rainfall since 1991 (normal 1991–2017); daily weather"],
   [I.road, C.accent6, "geoBoundaries, OpenStreetMap", "Taluk polygons, roads, places and waterways"]]
    .forEach(([ic, col, head, txt], i) => {
      const x = MX + (i % 2) * 6.15, y = TOP + 0.05 + Math.floor(i / 2) * 1.18;
      dot(s, x, y + 0.05, 0.78, col, ic, "Source icon " + (i + 1));
      s.addText(head, T({ x: x + 1.0, y, w: 4.9, h: 0.4, fontSize: 17, bold: true, color: C.text2, objectName: "Source title " + (i + 1) }));
      s.addText(txt, T({ x: x + 1.0, y: y + 0.42, w: 4.9, h: 0.55, fontSize: 14, objectName: "Source text " + (i + 1) }));
    });
  s.addNotes("Everything is free. Sentinel data come from Microsoft Planetary Computer; rainfall from the Karnataka Water Resources Department gauges, CHIRPS and ERA5; boundaries from geoBoundaries and OpenStreetMap. The GEE export gives 100 sample points used for calibration and for the YLD proxy labels.");

  // ================================================================ 7. Architecture
  pres.addSection({ title: "System design" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "System design" });
  kicker(s, "03 · System design");
  s.addText("Three stages, joined by narrow hand-overs", { placeholder: "title" });
  await framed(s, A("design_stages.png"), { x: MX, y: TOP, w: 8.1, h: BOTTOM - TOP }, "Three-stage architecture diagram",
    "Solid arrows: steps inside a stage. Dashed arrows: the only hand-overs between stages.");
  [[C.accent4, "Rainfall", "WRD-SMS gauges are cleaned and audited; RF and RBF-SVR forecast monthly totals with a chronological hold-out."],
   [C.accent1, "Sentinel-2", "Composites and 15 indices feed the plantation map, YLD labels, risk maps and next-month NDRE."],
   [C.accent5, "Fusion", "Rolling forecasts become rain_cov features; satellite-only and fused models are compared on identical folds."]]
    .forEach(([col, head, txt], i) => {
      const y = TOP + i * 1.6;
      card(s, 8.95, y, 3.78, 1.45, "Stage card " + head);
      s.addShape(pres.shapes.OVAL, { x: 9.17, y: y + 0.24, w: 0.26, h: 0.26, fill: { color: col }, line: { color: col }, objectName: "Stage dot " + head });
      s.addText(head, T({ x: 9.55, y: y + 0.17, w: 3.0, h: 0.4, fontSize: 17, bold: true, color: C.text2, objectName: "Stage title " + head }));
      s.addText(txt, T({ x: 9.17, y: y + 0.6, w: 3.4, h: 0.8, fontSize: 13, objectName: "Stage text " + head }));
    });
  s.addNotes("The system has three stages. Rainfall and Sentinel-2 run independently; the fusion stage only receives forecasts and index histories through the dashed hand-overs, so each stage can be tested and rerun on its own. Everything ends in the outputs folder, which the QGIS plugin reads.");

  // ================================================================ 8. Data flow
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "System design" });
  kicker(s, "03 · System design");
  s.addText("Data flow: from imagery to field visit lists", { placeholder: "title" });
  await framed(s, A("design_dfd0.png"), { x: MX, y: TOP, w: 7.0, h: BOTTOM - TOP }, "Level-0 data flow diagram",
    "Level 0: the system and its external entities");
  await framed(s, A("design_dfd1.png"), { x: 7.85, y: TOP, w: 4.88, h: BOTTOM - TOP }, "Level-1 data flow diagram",
    "Level 1: six processes, six data stores");
  s.addNotes("At level 0 the system exchanges data with satellite and weather services, boundary services, the researcher and the field surveyor, who returns labels. Level 1 shows the six processes, from extraction and compositing to cartography, and the six data stores between them.");

  // ================================================================ 9. Software architecture
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "System design" });
  kicker(s, "03 · System design");
  s.addText("A layered Python package with one command", { placeholder: "title" });
  await framed(s, A("design_s2_layers.png"), { x: MX, y: TOP, w: 5.75, h: BOTTOM - TOP }, "Layered architecture diagram",
    "Layers: sources, acquisition, processing, modelling, presentation");
  await framed(s, A("design_modules.png"), { x: 6.6, y: TOP, w: 6.13, h: 2.6 }, "Module diagram", "Main modules and their key functions");
  s.addText(bullets([
    "One command per taluk or for all: run_all.py --aoi all --step all",
    "New taluks are added through a configuration file (aois.yaml)",
    "Cached, resumable downloads; fixed seeds; model bundles carry data fingerprints",
    "QGIS plugin loads every product as styled layers, including monthly animations",
  ]), T({ x: 6.6, y: 4.85, w: 6.13, h: 1.95, fontSize: 14, objectName: "Architecture notes" }));
  s.addNotes("The Sentinel-2 package is layered: acquisition modules fetch and cache data, processing builds indices, features and labels, modelling trains and evaluates, and presentation writes maps and reports. One command regenerates every output.");

  // ================================================================ 10. Use cases and activity
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "System design" });
  kicker(s, "03 · System design");
  s.addText("Who uses the system, and how a run proceeds", { placeholder: "title" });
  await framed(s, A("design_usecase.png"), { x: MX, y: TOP, w: 7.4, h: BOTTOM - TOP }, "Use case diagram",
    "Use cases: researcher, extension officer, field surveyor");
  await framed(s, A("design_activity.png"), { x: 8.25, y: TOP, w: 4.48, h: BOTTOM - TOP }, "Activity diagram",
    "Activity: one pipeline run per taluk");
  s.addNotes("The researcher runs the pipeline and reads maps and reports; the extension officer plans field visits from the monitor; the field surveyor supplies reference points and YLD labels. A run goes boundaries, imagery, ancillary data, plantation mapping, then YLD labels and models where sample points exist, and finally maps and reports.");

  // ================================================================ 11. Methodology (native flowchart)
  pres.addSection({ title: "Methodology" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Methodology" });
  kicker(s, "04 · Methodology");
  s.addText("Three analysis tracks on shared pre-processing", { placeholder: "title" });
  {
    const cw = 3.8, gap = 0.37, x0 = MX + (CW - 3 * cw - 2 * gap) / 2;
    const X = [0, 1, 2].map((c) => x0 + c * (cw + gap));
    const y0 = 2.45, rh = 0.52, pitch = 0.69;
    const Y = (r) => y0 + r * pitch;
    const track = [C.accent1, C.accent5, C.accent4];
    ["Plantation mapping", "YLD risk and decline", "Rainfall and fusion"].forEach((t, c) =>
      s.addText(t.toUpperCase(), T({ x: X[c], y: 2.05, w: cw, h: 0.3, fontSize: 12, bold: true, color: track[c], align: "center",
        charSpacing: 1.5, objectName: "Track title " + (c + 1) })));
    const box = (r, c0, c1, text, kind, col, name) => {
      const x = X[c0], wd = X[c1] + cw - X[c0], y = Y(r);
      const o = { x, y, w: wd, h: rh, objectName: name + " box" };
      if (kind === "input") s.addShape(pres.shapes.PARALLELOGRAM, { ...o, fill: { color: C.background2 }, line: { color: C.accent6, width: 1 } });
      else s.addShape(pres.shapes.ROUNDED_RECTANGLE, { ...o, rectRadius: 0.06,
        fill: { color: kind === "product" ? C.background2 : C.background1 },
        line: { color: col, width: kind === "product" ? 2.25 : 1.25, dashType: kind === "check" ? "dash" : "solid" } });
      s.addText(text, T({ x: x + 0.15, y, w: wd - 0.3, h: rh, fontSize: 12, align: "center", valign: "middle", objectName: name }));
    };
    const down = (c, r, col, xo) => s.addShape(pres.shapes.LINE, { x: xo ?? X[c] + cw / 2, y: Y(r) + rh, w: 0, h: pitch - rh,
      line: { color: col, width: 1.25, endArrowType: "triangle" }, objectName: `Arrow c${c} r${r}` });
    const across = (r, c, col) => s.addShape(pres.shapes.LINE, { x: X[c] + cw, y: Y(r) + rh / 2, w: gap, h: 0,
      line: { color: col, width: 1.25, endArrowType: "triangle" }, objectName: `Arrow r${r} c${c}` });
    box(0, 0, 0, "Sentinel-2 L2A 2018–2026, S1, S3, DEM", "input", null, "Input imagery");
    box(0, 1, 1, "100 GEE sample points, ERA5 weather", "input", null, "Input points");
    box(0, 2, 2, "WRD-SMS gauges, CHIRPS v3 1991–2026", "input", null, "Input rainfall");
    box(1, 0, 1, [{ text: "Pre-processing: ", options: { bold: true } }, { text: "cloud mask, offset correction, dry-season and monthly medians, 15 indices" }], "process", C.text2, "Pre-processing");
    box(1, 2, 2, [{ text: "Gauge cleaning, ", options: { bold: true } }, { text: "no imputation" }], "process", track[2], "Gauge cleaning");
    box(2, 0, 0, [{ text: "Weak labels ", options: { bold: true } }, { text: "→ RF, SVM, AdaBoost" }], "process", track[0], "Weak labels");
    box(2, 1, 1, [{ text: "Weather-adjusted NDRE ", options: { bold: true } }, { text: "→ proxy labels" }], "process", track[1], "Proxy labels");
    box(2, 2, 2, [{ text: "Rolling forecasts ", options: { bold: true } }, { text: "(RF, RBF-SVR)" }], "process", track[2], "Rolling forecasts");
    box(3, 0, 0, "Spatial CV over 1 km blocks", "check", track[0], "Spatial validation");
    box(3, 1, 1, "Risk models: 15 blocks × 5 repeats", "check", track[1], "Risk classifiers");
    box(3, 2, 2, "With vs without rainfall, same points", "check", track[2], "Paired comparison");
    box(4, 0, 0, [{ text: "Arecanut map, ", options: { bold: true } }, { text: "confidence, acreage" }], "product", track[0], "Arecanut map");
    box(4, 1, 1, [{ text: "Monthly decline layer, ", options: { bold: true } }, { text: "vs typical gardens" }], "process", track[1], "Decline layer");
    box(4, 2, 2, "Rainfall vs decline tests", "check", track[2], "Association tests");
    box(5, 0, 0, [{ text: "Risk-priority map", options: { bold: true } }], "product", track[0], "Risk-priority map");
    box(5, 1, 1, [{ text: "Monthly monitor, ", options: { bold: true } }, { text: "visit lists" }], "product", track[1], "Monthly monitor");
    box(5, 2, 2, "Field verification → retrain", "check", C.text2, "Field verification");
    [0, 1, 2].forEach((c) => { for (let r = 0; r < 5; r++) down(c, r, r === 0 ? C.accent6 : track[c]); });
    across(4, 0, track[0]); across(4, 1, track[1]); across(5, 1, track[1]);
    // legend
    const ly = 6.62, items = [["input", "Data input"], ["process", "Process"], ["check", "Validation / test"], ["product", "Product"]];
    items.forEach(([k, lab], i) => {
      const x = x0 + i * 2.2, o = { x, y: ly, w: 0.42, h: 0.22, objectName: "Legend " + lab };
      if (k === "input") s.addShape(pres.shapes.PARALLELOGRAM, { ...o, fill: { color: C.background2 }, line: { color: C.accent6, width: 1 } });
      else s.addShape(pres.shapes.ROUNDED_RECTANGLE, { ...o, rectRadius: 0.04, fill: { color: k === "product" ? C.background2 : C.background1 },
        line: { color: C.text2, width: k === "product" ? 2.25 : 1.25, dashType: k === "check" ? "dash" : "solid" } });
      s.addText(lab, T({ x: x + 0.52, y: ly - 0.02, w: 1.6, h: 0.26, fontSize: 11, color: C.accent6, valign: "middle", objectName: "Legend label " + lab }));
    });
  }
  s.addNotes("Satellite data share one pre-processing chain: cloud masking, removal of the processing-baseline offset, seasonal and monthly medians and fifteen indices. Plantation mapping trains on weak labels and is validated over 1 km blocks. The YLD track builds weather-adjusted proxy labels, a monthly decline layer on the arecanut mask, and the monitor. The rainfall track forecasts rainfall, tests fusion and runs 170 association tests. Field verification closes the loop.");

  // ================================================================ 12. Pre-processing
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Methodology" });
  kicker(s, "04 · Methodology");
  s.addText("Composites match the Earth Engine values", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{ name: "Correlation (2025)", labels: ["B2", "B3", "B4", "B5", "B8", "B11"], values: [0.953, 0.951, 0.942, 0.973, 0.927, 0.975] }],
    { x: MX, y: TOP, w: 6.6, h: BOTTOM - TOP, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "0.000", valAxisMinVal: 0.8, valAxisMaxVal: 1.0, valAxisLabelFormatCode: "0.00", showLegend: false,
      showTitle: true, title: "Our composites vs Earth Engine at 100 points (correlation, 2025)", barGapWidthPct: 80,
      objectName: "Calibration chart", ...chartStyle() });
  card(s, 7.55, TOP, 5.18, BOTTOM - TOP, "Pre-processing card");
  s.addText(bullets([
    "Scene Classification Layer masks cloud, shadow and cirrus",
    "Offset fix: newer products add 1000 to every value; unfixed, NDVI 0.75 reads as 0.46",
    "Dry-season (January–April) and monthly medians; 107 monthly composites",
    "Matches Earth Engine composites closely (correlation 0.90–0.97)",
    "15 indices: NDVI, NDRE, CIre, MTCI, IRECI, PSRI, NDMI, MSI and more",
  ]), T({ x: 7.85, y: TOP + 0.3, w: 4.6, h: BOTTOM - TOP - 0.5, fontSize: 15, objectName: "Pre-processing notes" }));
  s.addNotes("Before any modelling we checked the data. The key fix is the reflectance offset: products since 2022 add 1000 to every value, and ignoring it shrinks NDVI from 0.75 to 0.46. After the fix our composites agree with the Earth Engine values with correlations between 0.90 and 0.97.");

  // ================================================================ 13. Arecanut
  pres.addSection({ title: "Results" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("Arecanut covers 110,905 ha, 37% of the four taluks", { placeholder: "title" });
  await framed(s, F("four_landcover.jpg"), { x: MX, y: TOP, w: 5.6, h: BOTTOM - TOP }, "Land cover and arecanut maps, four taluks",
    "Land cover and arecanut, four taluks");
  s.addChart(pres.charts.BAR, [{ name: "Arecanut (ha)", labels: ["Tirthahalli", "Sulya", "Koppa", "Sringeri"], values: [56092, 24529, 17374, 12910] }],
    // largest first, top to bottom
    { x: 6.45, y: TOP, w: 6.28, h: 2.55, barDir: "bar", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "#,##0", valAxisLabelFormatCode: "#,##0", valAxisMaxVal: 70000, showLegend: false, showTitle: true,
      title: "Arecanut area by taluk (ha)", barGapWidthPct: 60, catAxisOrientation: "maxMin", objectName: "Acreage chart", ...chartStyle() });
  s.addText("Agreement with rule-based labels (kappa, 1 = perfect)", T({ x: 6.45, y: 4.75, w: 6.28, h: 0.3, fontSize: 14, bold: true, color: C.text2, objectName: "Kappa table title" }));
  table(s, [["Taluk", "Random Forest", "SVM", "AdaBoost"], ["Sringeri", "0.861", "0.858", "0.879"], ["Sulya", "0.855", "0.859", "0.874"],
    ["Koppa", "0.886", "0.902", "0.907"], ["Tirthahalli", "0.911", "0.899", "0.929"]],
    { x: 6.45, y: 5.1, w: 6.28, colW: [1.9, 1.6, 1.2, 1.58], rowH: 0.31, objectName: "Kappa table" });
  s.addNotes("With no field labels, three classifiers learn from strict weak-label rules, with the rule variables kept out of the features. Arecanut is 37 percent of the four taluks, from 29 percent in Sringeri to 45 percent in Tirthahalli. Kappa against the weak labels is 0.86 to 0.93; field accuracy still has to be measured with the 300-point sample per taluk.");

  // ================================================================ 14. YLD risk
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("YLD risk from proxy labels is modest: agreement 0.22", { placeholder: "title" });
  await framed(s, F("sringeri_map_08_risk_priority_rf.jpg"), { x: MX, y: TOP, w: 6.3, h: BOTTOM - TOP }, "Field-check priority map, Sringeri",
    "Field-check priority on arecanut, Sringeri");
  [["0.22", "Agreement (kappa)", C.accent3], ["59%", "At-risk points caught", C.accent5], ["0.65", "Ranking score (0.5 = chance)", C.accent4]]
    .forEach(([big, lab, col], i) => stat(s, 7.15 + i * 1.9, TOP, 1.72, 1.75, big, lab, col, "Risk stat " + (i + 1), 30));
  s.addText(bullets([
    "Labels: weather-adjusted canopy change, 2023 to 2025; 64 Healthy, 29 Stressed, 2 Suspected",
    "Features from 2023–2024 only, so the task is early warning without leakage",
    "Tested on held-out map blocks, repeated five times",
    "The 0.80 target needs field-verified labels",
  ]), T({ x: 7.15, y: 4.05, w: 5.58, h: 2.75, fontSize: 15, objectName: "Risk notes" }));
  s.addNotes("The YLD labels are proxies built from the same spectral signal, so kappa is 0.22 against a target of 0.80. We report it honestly. Applied to the arecanut map, the model still gives a useful field-check priority map.");

  // ================================================================ 15. Decline
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("Persistent decline grew 67% in five years", { placeholder: "title" });
  const yrs = ["2021", "2022", "2023", "2024", "2025", "2026"];
  const dec = { Sringeri: [234, 225, 333, 441, 474, 507], Sulya: [423, 411, 671, 965, 962, 937],
    Koppa: [433, 414, 480, 687, 741, 753], Tirthahalli: [1726, 1792, 2183, 2631, 2654, 2501] };
  s.addChart(pres.charts.LINE, TALUK.map((t) => ({ name: t, labels: yrs, values: dec[t] })),
    { x: MX, y: TOP, w: 7.9, h: BOTTOM - TOP, chartColors: TALUK_HEX, lineSize: 2.5, lineDataSymbol: "circle",
      lineDataSymbolSize: 7, valAxisLabelFormatCode: "#,##0", showLegend: true, legendPos: "t", showTitle: true,
      title: "Arecanut in persistent decline, November of each year (ha)", objectName: "Decline chart", ...chartStyle() });
  card(s, 8.85, TOP, 3.88, 2.25, "Decline headline card");
  s.addText("+67%", T({ x: 9.1, y: TOP + 0.15, w: 3.4, h: 0.95, fontSize: 54, bold: true, color: C.accent3, valign: "middle", objectName: "Decline headline" }));
  s.addText("2,816 ha (Nov 2021) → 4,698 ha (Nov 2026); up in every taluk", T({ x: 9.1, y: TOP + 1.15, w: 3.4, h: 0.95, fontSize: 14, objectName: "Decline headline label" }));
  stat(s, 8.85, 4.45, 1.86, 2.35, "12,233", "ha persistent at some time since Dec 2020", C.accent5, "Ever persistent", 24);
  stat(s, 10.87, 4.45, 1.86, 2.35, "7,536", "ha of those have recovered", C.accent1, "Recovered", 24);
  s.addNotes("Every month, each 40 m arecanut cell's NDRE change from the same month of 2018 is compared with typical arecanut in the same taluk, which cancels taluk-wide weather. A cell is in persistent decline when it is Suspected in at least half of its clear months in a rolling 24-month window. The area rose 67 percent, in wet and dry years alike. Many cells recover, so this marks recurring decline, not irreversible spread.");

  // ================================================================ 16. Monitor
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("The monthly monitor says which gardens to visit first", { placeholder: "title" });
  await framed(s, F("four_monitor_sringeri.jpg"), { x: MX, y: TOP, w: 6.3, h: BOTTOM - TOP }, "Monitor map, Sringeri, November 2026",
    "Monitor, Sringeri, November 2026: the 20 gardens to visit first");
  s.addText("Garden units, November 2026", T({ x: 7.15, y: TOP, w: 5.58, h: 0.3, fontSize: 14, bold: true, color: C.text2, objectName: "Monitor table title" }));
  table(s, [["Taluk", "Garden units", "Flagged", "Persistent"], ["Sringeri", "7,462", "9.5%", "3.8%"], ["Sulya", "13,694", "9.3%", "3.6%"],
    ["Koppa", "10,294", "8.6%", "4.1%"], ["Tirthahalli", "32,085", "7.7%", "4.1%"], ["Total", "63,535", "", ""]],
    { x: 7.15, y: TOP + 0.38, w: 5.58, colW: [1.6, 1.5, 1.2, 1.28], rowH: 0.34, boldLast: true, objectName: "Monitor table" });
  s.addText(bullets([
    "Flagged: Suspected or in persistent decline",
    "Top gardens are 0.5–2.0 ha with 75–100% of their area in persistent decline",
    "Visit lists with GPS points, exported as CSV, KML and a QField project",
  ]), T({ x: 7.15, y: 4.95, w: 5.58, h: 1.85, fontSize: 15, objectName: "Monitor notes" }));
  s.addNotes("The monitor summarises the newest month for every garden unit and ranks units by the share of their area in persistent decline. Between 7.7 and 9.5 percent of arecanut is flagged. The ranked lists, with coordinates, are what we ask ICAR-CPCRI to verify in the field.");

  // ================================================================ 17. Rainfall
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("Rain forecasts beat baselines; 2026 monsoon was weak", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [
    { name: "Sringeri", labels: ["Random Forest", "RBF-SVR", "Seasonal-naive", "Persistence"], values: [253, 282, 258, 285] },
    { name: "Sulya", labels: ["Random Forest", "RBF-SVR", "Seasonal-naive", "Persistence"], values: [203, 235, 233, 220] }],
    { x: MX, y: TOP, w: 5.9, h: BOTTOM - TOP, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent1, HEX.accent4],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", valAxisLabelFormatCode: "0", valAxisMinVal: 0,
      showLegend: true, legendPos: "t", showTitle: true, title: "12-month hold-out MAE, mm (lower is better)", barGapWidthPct: 60,
      objectName: "Rainfall MAE chart", ...chartStyle() });
  const yrs9 = ["2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"];
  const pn = { Sringeri: [83, 89, 115, 88, 107, 59, 109, 64, 44], Sulya: [96, 91, 125, 92, 106, 59, 100, 84, 57],
    Koppa: [80, 85, 119, 92, 108, 57, 108, 62, 41], Tirthahalli: [79, 93, 115, 89, 104, 50, 113, 73, 51] };
  s.addChart(pres.charts.LINE, [...TALUK.map((t) => ({ name: t, labels: yrs9, values: pn[t] })),
    { name: "Normal (1991–2017)", labels: yrs9, values: yrs9.map(() => 100) }],
    { x: 6.75, y: TOP, w: 5.98, h: BOTTOM - TOP, chartColors: [...TALUK_HEX, "9CA3AF"], lineSize: 2.25, lineDataSymbol: "circle",
      lineDataSymbolSize: 6, valAxisMinVal: 0, valAxisMaxVal: 140, valAxisMajorUnit: 20, showLegend: true, legendPos: "t",
      showTitle: true, title: "June–September rainfall, % of normal (CHIRPS v3)", objectName: "Monsoon chart", ...chartStyle() });
  s.addNotes("Random Forest beats the seasonal-naive and persistence baselines on the gauge records: 253 mm mean absolute error in Sringeri and 203 in Sulya. On the right, CHIRPS shows the 2026 monsoon was the driest since 2018, at 41 to 57 percent of the 1991 to 2017 normal.");

  // ================================================================ 18. Rainfall vs decline
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("Rainfall neither explains nor predicts the decline", { placeholder: "title" });
  [["0 of 170", "rainfall–decline tests show a real link", C.accent3], ["Same skill", "real rain forecasts vs randomly shuffled rainfall", C.accent4],
   ["No gain", "rain does not improve next-month canopy forecasts", C.accent1]]
    .forEach(([big, lab, col], i) => stat(s, MX, TOP + i * 1.6, 4.4, 1.45, big, lab, col, "Rain stat " + (i + 1), 28));
  s.addChart(pres.charts.BAR, [{ name: "Change in agreement", labels: ["RF, forecasts", "AdaBoost, forecasts", "SVM, forecasts", "RF, ERA5-filled", "RF, observed rain"],
    values: [0.009, -0.049, -0.065, -0.004, 0.078] }],
    { x: 5.3, y: TOP, w: 7.43, h: 3.9, barDir: "bar", chartColors: [HEX.accent4], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "+0.000;−0.000", valAxisMinVal: -0.1, valAxisMaxVal: 0.1, valAxisLabelFormatCode: "0.00", showLegend: false,
      showTitle: true, title: "Change in YLD-risk agreement when rainfall is added", barGapWidthPct: 60, catAxisOrientation: "maxMin", catAxisLabelPos: "low",
      objectName: "Fusion chart", ...chartStyle() });
  s.addText("Every change is within chance. Even observed rainfall, which a forecast cannot have, gives no reliable gain.",
    T({ x: 5.3, y: 6.05, w: 7.43, h: 0.75, fontSize: 14, objectName: "Fusion note" }));
  s.addNotes("This is the central negative result. Satellite-only and fused models were compared on identical points and folds. No variant helps, real forecasts do no better than shuffled ones, and none of the 170 association tests between monsoon rainfall and yearly decline holds up once chance findings are allowed for.");

  // ================================================================ 19. Sensors
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("Radar and Sentinel-3 add no skill on proxy labels", { placeholder: "title" });
  await framed(s, F("four_s1_monsoon_fcc_sringeri.jpg"), { x: MX, y: TOP, w: 7.1, h: 2.33 }, "Sentinel-1 monsoon composite, Sringeri");
  await framed(s, F("four_s3_fcc_sringeri.jpg"), { x: MX, y: 4.47, w: 7.1, h: 2.33 }, "Sentinel-3 false colour, Sringeri");
  s.addChart(pres.charts.BAR, [{ name: "Change in agreement", labels: ["Sentinel-1", "Sentinel-3 optical", "Sentinel-3 LST", "All three"], values: [-0.04, -0.03, -0.05, -0.13] }],
    { x: 7.95, y: TOP, w: 4.78, h: 2.95, barDir: "bar", chartColors: [HEX.accent6], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "+0.00;−0.00", valAxisMinVal: -0.15, valAxisMaxVal: 0, valAxisLabelFormatCode: "0.00", showLegend: false,
      showTitle: true, title: "Change in YLD-risk agreement, Random Forest", barGapWidthPct: 60, catAxisOrientation: "maxMin", catAxisLabelPos: "low",
      objectName: "Sensor chart", ...chartStyle() });
  s.addText(bullets([
    "Top: Sentinel-1 monsoon composite. Bottom: Sentinel-3 false colour",
    "Plantation mapping: extra sensors barely change agreement (at most 0.02)",
    "Alone, at 20 m to 1 km, they cannot map gardens (agreement 0.33–0.51)",
  ]), T({ x: 7.95, y: 5.15, w: 4.78, h: 1.65, fontSize: 14, objectName: "Sensor notes" }));
  s.addNotes("Radar sees through monsoon cloud and Sentinel-3 gives daily coarse data, but on the current proxy labels neither improves the risk model, and together they make it worse. They stay available for when field labels arrive.");

  // ================================================================ 20. Monsoon coverage, 2018-2026
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Results");
  s.addText("Radar fills the monsoon gap that cloud leaves", { placeholder: "title" });
  await framed(s, F("four_monthly_coverage_koppa.png"), { x: MX, y: TOP, w: 7.1, h: BOTTOM - TOP }, "Monthly coverage by sensor, Koppa",
    "Share of Koppa seen each month, 2018–2026 (June–September shaded)");
  s.addChart(pres.charts.BAR, [
    { name: "Sentinel-2 optical", labels: TALUK, values: [42, 62, 39, 40] },
    { name: "Sentinel-1 radar", labels: TALUK, values: [97, 97, 97, 97] }],
    { x: 7.95, y: TOP, w: 4.78, h: 2.95, barDir: "col", chartColors: [HEX.accent4, HEX.accent5], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "0\"%\"", valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 25, valAxisLabelFormatCode: "0\"%\"",
      showLegend: true, legendPos: "t", showTitle: true, title: "Taluk seen in a June–September month", barGapWidthPct: 50,
      objectName: "Coverage chart", ...chartStyle({ catAxisLabelFontSize: 11, dataLabelFontSize: 10 }) });
  s.addText(bullets([
    "Outside the monsoon Sentinel-2 sees 98–99% of each taluk",
    "In 5–17 of 36 monsoon months it sees under a quarter",
    "Sentinel-3 is too coarse for gardens: 1–6% of 300 m cells are pure arecanut",
  ]), T({ x: 7.95, y: 5.15, w: 4.78, h: 1.65, fontSize: 14, objectName: "Coverage notes" }));
  s.addNotes("With the full 2018 to 2026 series for all four taluks, the value of radar is coverage rather than accuracy. In an average June to September month Sentinel-2 sees only 39 to 62 percent of a taluk through cloud; Sentinel-1 sees 97 percent and misses a quarter of the taluk in only one monsoon month. Sentinel-3 cannot resolve gardens: only 1 to 6 percent of its 300 metre cells are pure arecanut. The November 2026 monitors use the radar composites; the decline figures do not change.");

  // ================================================================ 21. Testing
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  kicker(s, "05 · Testing and validation");
  s.addText("Tested for correctness and reproducibility", { placeholder: "title" });
  [["305", "automated tests: unit, integration, QGIS plugin", C.accent1], ["0.90–0.97", "correlation with Earth Engine, all bands and years", C.accent4],
   ["5 × 5", "held-out areas: 5 splits, repeated 5 times", C.accent5], ["Identical", "outputs reproduce byte for byte (hash fixture)", C.accent3]]
    .forEach(([big, lab, col], i) => stat(s, MX + i * 3.08, TOP, 2.85, 2.35, big, lab, col, "Test stat " + (i + 1), 30));
  card(s, MX, 4.65, CW, 2.15, "Validation card");
  dot(s, MX + 0.3, 5.3, 0.8, C.accent1, I.check, "Validation icon");
  s.addText(bullets([
    "Repeating on fresh splits removed an earlier gain that came from one lucky split",
    "Every comparison uses the same points and splits, with a shuffled-rainfall control",
    "Continuous integration runs the plugin in real QGIS; downloads are resumable and retried",
  ]), T({ x: MX + 1.4, y: 4.9, w: CW - 1.7, h: 1.75, fontSize: 15, valign: "middle", objectName: "Validation notes" }));
  s.addNotes("Testing covers unit, integration and system levels with 305 automated tests, and an output-hash fixture proves that published defaults reproduce exactly. The cross-validation fix matters: when repeats could duplicate partitions, a single lucky split suggested rainfall helped; with distinct repeats the gain disappeared.");

  // ================================================================ 21. Conclusion
  pres.addSection({ title: "Conclusion" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Conclusion" });
  kicker(s, "06 · Conclusion");
  s.addText("The decline is real, growing and not rainfall", { placeholder: "title" });
  card(s, MX, TOP, 5.95, 3.7, "Findings card");
  dot(s, MX + 0.3, TOP + 0.25, 0.62, C.accent1, I.leaf, "Findings icon");
  s.addText("What we found", T({ x: MX + 1.1, y: TOP + 0.25, w: 4.5, h: 0.62, fontSize: 20, bold: true, color: C.text2, valign: "middle", objectName: "Findings title" }));
  s.addText(bullets([
    "110,905 ha of arecanut mapped across four taluks",
    "Persistent decline +67% since 2021, in every taluk",
    "No rainfall link in 170 tests; no skill from fusion",
    "Radar fills the monsoon gap but adds no skill yet",
    "Monthly visit lists ready for field teams",
  ]), T({ x: MX + 0.3, y: TOP + 1.1, w: 5.4, h: 2.5, fontSize: 15, objectName: "Findings" }));
  card(s, 6.78, TOP, 5.95, 3.7, "Next steps card");
  dot(s, 7.08, TOP + 0.25, 0.62, C.accent5, I.list, "Next steps icon");
  s.addText("Next steps", T({ x: 7.88, y: TOP + 0.25, w: 4.5, h: 0.62, fontSize: 20, bold: true, color: C.text2, valign: "middle", objectName: "Next steps title" }));
  s.addText(bullets([
    "Field season with ICAR-CPCRI: visit-list gardens, 0–4 severity form",
    "Accuracy assessment with RRSC-South: 300 points per taluk",
    "Retrain on field labels; repeat the fusion test",
    "Operational monthly monitor for neighbouring YLD belts",
  ]), T({ x: 7.08, y: TOP + 1.1, w: 5.4, h: 2.5, fontSize: 15, objectName: "Next steps" }));
  s.addText("Free satellite data can map arecanut and show where to look for YLD; field-verified labels are the key to measuring how well it works.",
    T({ x: MX, y: 6.0, w: CW, h: 0.75, fontSize: 17, italic: true, bold: true, color: C.accent3, valign: "middle", objectName: "Closing statement" }));
  s.addNotes("The system works end to end on free data and is open about its uncertainty. The single most valuable next step is field-verified labels; the tooling to collect and use them already exists.");

  // ================================================================ 22. References
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Conclusion" });
  kicker(s, "References");
  s.addText("Key references", { placeholder: "title" });
  s.addText(bullets([
    "NRSC/ISRO and Coffee Board, Coffee Plantation Atlas of India (Geo-CUP)",
    "ESA, Sentinel-2 User Handbook, 2015",
    "Funk et al., The climate hazards infrared precipitation with stations, Scientific Data 2, 2015",
    "Hersbach et al., The ERA5 global reanalysis, Q. J. R. Meteorol. Soc. 146, 2020",
    "Breiman, Random forests, Machine Learning 45, 2001",
    "Roberts et al., Cross-validation strategies for structured data, Ecography 40, 2017",
    "Olofsson et al., Good practices for estimating area and assessing accuracy, RSE 148, 2014",
    "Benjamini and Hochberg, Controlling the false discovery rate, J. R. Stat. Soc. B 57, 1995",
    "Rousseeuw and Croux, Alternatives to the median absolute deviation, JASA 88, 1993",
  ]), T({ x: MX, y: TOP, w: CW, h: BOTTOM - TOP, fontSize: 15, objectName: "References list" }));
  s.addNotes("Full references are in the project report.");

  // ================================================================ 23. Thank you + QR (last slide)
  s = pres.addSlide({ masterName: "RVCE_CLOSING", sectionTitle: "Conclusion" });
  s.addText("Thank you", { placeholder: "title" });
  s.addText("Acknowledgements", { placeholder: "body" });
  // as in the project report's acknowledgement
  const ack = [
    ["Dr. Andhe Dharani", "Professor, Department of MCA, RVCE (internal guide)"],
    ["Dr. Vijayalakshmi M N", "Associate Professor, AI & ML, CoE RVCE-BOSTON (external guide)"],
    ["Dr. Jasmine K S", "Associate Professor & Director, Department of MCA, RVCE"],
    ["Dr. Murali Gopal", "Principal Scientist, ICAR-CPCRI, Kasaragod"],
    ["Dr. Ramasubromaniam S", "Scientist, Regional Remote Sensing Centre – South, NRSC"],
    ["Mr. Varun K J", "Senior Assistant Director, Department of Horticulture, Udupi"],
    ["BOSTON-RVCE Centre of Excellence", "in AI Research and Business Solutions"],
  ];
  s.addText(ack.flatMap(([who, role], i) => [
    { text: who, options: { bold: true, color: C.background1 } },
    { text: "  " + role, options: { color: C.background2, breakLine: i < ack.length - 1 } },
  ]), T({ x: MX, y: 3.95, w: 8.1, h: 1.95, fontSize: 13, paraSpaceAfter: 3, objectName: "Acknowledgements" }));
  s.addText([
    { text: "Akash Gurusiddappa Bhagoji  ·  Anmol Jain P  ·  Gopal Krishna J S  ·  Hemanth S", options: { breakLine: true } },
    { text: "Department of MCA, RV College of Engineering, Bengaluru", options: { color: C.background2, fontSize: 12 } },
  ], T({ x: MX, y: 6.15, w: 8.1, h: 0.7, fontSize: 14, color: C.accent2, paraSpaceAfter: 2, objectName: "Team footer" }));
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 9.1, y: 1.65, w: 3.4, h: 3.4, rectRadius: 0.12, fill: { color: C.background1 },
    line: { color: C.accent2, width: 2 }, objectName: "QR tile" });
  s.addImage({ path: A("qr_outputs.png"), x: 9.3, y: 1.85, w: 3.0, h: 3.0, altText: "QR code linking to the project outputs on GitHub", objectName: "QR code" });
  s.addText("Scan for the project outputs", T({ x: 8.7, y: 5.2, w: 4.2, h: 0.35, fontSize: 16, bold: true, color: C.background1, align: "center", objectName: "QR caption" }));
  s.addText("Maps, tables, reports and code on GitHub", T({ x: 8.7, y: 5.55, w: 4.2, h: 0.3, fontSize: 13, color: C.background2, align: "center", objectName: "QR sub-caption" }));
  s.addText("github.com/Kr1szz/yld-analysis/tree/main/outputs", T({ x: 8.5, y: 5.9, w: 4.6, h: 0.3, fontSize: 12, color: C.accent2,
    align: "center", hyperlink: { url: OUTPUTS_URL }, objectName: "QR link" }));
  s.addNotes("Thank the guides, the Department and the domain experts from ICAR-CPCRI, RRSC-South and the Department of Horticulture. The QR code opens the outputs folder of the project repository on GitHub: maps, tables, reports and code.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
