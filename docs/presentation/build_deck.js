// RVCE-format project presentation: Spotting Yellow Leaf Disease from Space
const path = require("path");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const fa = require("react-icons/fa");
const gi = require("react-icons/gi");
const { applyTheme } = require(process.env.SKILL_DIR + "/scripts/apply_theme.js");

const FIG = process.env.FIG_DIR;               // docs/report/figures
const OUT = process.env.OUT_FILE;              // docs/presentation/YLD_Presentation.pptx
const LOGO = path.join(__dirname, "rvce_logo.png");

const THEME = {
  name: "RVCE Arecanut YLD",
  headFontFace: "Times New Roman",
  bodyFontFace: "Arial",
  colors: {
    dk1: "1A1A1A", lt1: "FFFFFF", dk2: "1F4E3D", lt2: "EEF3EF",
    accent1: "2E7D4F", accent2: "D9A400", accent3: "8B1E2D",
    accent4: "1C5CAB", accent5: "8C2D04", accent6: "6B7280",
    hlink: "1C5CAB", folHlink: "6B7280",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Spotting Yellow Leaf Disease from Space";
pres.author = "Akash Gurusiddappa Bhagoji, Anmol Jain P, Gopal Krishna, Hemanth";
pres.subject = "MCA Project, RV College of Engineering";
const C = pres.SchemeColor;

const W = 13.333, H = 7.5, MX = 0.6;

// ------------------------------------------------------------------ icons
async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

async function fit(slide, file, box, name) {
  const p = path.join(FIG, file);
  const m = await sharp(p).metadata();
  const r = Math.min(box.w / m.width, box.h / m.height);
  const w = m.width * r, h = m.height * r;
  slide.addImage({ path: p, x: box.x + (box.w - w) / 2, y: box.y + (box.h - h) / 2, w, h,
                   altText: name, objectName: name });
}

// ------------------------------------------------------------------ layouts (RVCE frame)
const header = [
  { image: { x: 0.35, y: 0.22, w: 0.8, h: 0.8, path: LOGO, altText: "RV College of Engineering logo" } },
  { text: { text: "RV College of Engineering", options: { x: 1.25, y: 0.28, w: 7, h: 0.4, fontSize: 18, bold: true, color: C.accent3, margin: 0 } } },
  { text: { text: "Department of Master of Computer Applications, Bengaluru", options: { x: 1.25, y: 0.66, w: 8, h: 0.3, fontSize: 12, color: C.accent6, margin: 0 } } },
];
const footer = [
  { text: { text: "Go, change the world", options: { x: (W - 4) / 2, y: H - 0.5, w: 4, h: 0.35, align: "center", italic: true, fontSize: 14, color: C.accent3, margin: 0 } } },
];

pres.defineSlideMaster({
  title: "RVCE_TITLE",
  background: { color: "FFFFFF" },
  objects: [
    ...header, ...footer,
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 2.0, w: W - 2 * MX, h: 1.5, fontSize: 40, bold: true, color: C.text2, align: "center", valign: "middle" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MX, y: 3.55, w: W - 2 * MX, h: 0.7, fontSize: 20, color: C.accent1, align: "center", valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "RVCE_CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    ...header, ...footer,
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 1.15, w: W - 2 * MX, h: 0.75, fontSize: 32, bold: true, color: C.text2, align: "left", valign: "middle", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: W - 1.0, y: H - 0.5, w: 0.5, h: 0.35, fontSize: 11, color: C.accent6, align: "right" },
});

pres.defineSlideMaster({
  title: "RVCE_SECTION",
  background: { color: "1F4E3D" },
  objects: [
    { rect: { x: 0.3, y: 0.17, w: 0.9, h: 0.9, fill: { color: "FFFFFF" }, line: { color: "FFFFFF" } } },
    { image: { x: 0.35, y: 0.22, w: 0.8, h: 0.8, path: LOGO, altText: "RV College of Engineering logo" } },
    { text: { text: "RV College of Engineering", options: { x: 1.25, y: 0.28, w: 7, h: 0.4, fontSize: 18, bold: true, color: C.background1, margin: 0 } } },
    { text: { text: "Department of Master of Computer Applications, Bengaluru", options: { x: 1.25, y: 0.66, w: 8, h: 0.3, fontSize: 12, color: C.background2, margin: 0 } } },
    { text: { text: "Go, change the world", options: { x: (W - 4) / 2, y: H - 0.5, w: 4, h: 0.35, align: "center", italic: true, fontSize: 14, color: C.accent2, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 2.6, w: W - 2 * MX, h: 1.2, fontSize: 44, bold: true, color: C.background1, align: "center", valign: "middle" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MX + 1, y: 3.85, w: W - 2 * MX - 2, h: 0.9, fontSize: 20, color: C.accent2, align: "center", valign: "top" }, text: "" } },
  ],
});

// shared text styles
const body = (o = {}) => ({ fontSize: 16, color: C.text1, valign: "top", isTextBox: true, ...o });
const bullets = (items, o = {}) => items.map((t, i) => ({
  text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 8, ...o } }));

function card(slide, x, y, w, h, name, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill },
    line: { color: fill }, objectName: name });
}

function chartStyle(extra = {}) {
  return {
    catAxisLabelColor: "4B5563", valAxisLabelColor: "4B5563", catAxisLabelFontFace: "+mn-lt",
    valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 12, valAxisLabelFontSize: 11,
    dataLabelFontFace: "+mn-lt", dataLabelFontSize: 11, dataLabelColor: "1A1A1A",
    valGridLine: { color: "E5E7EB", size: 0.75 }, catGridLine: { style: "none" },
    titleFontFace: "+mn-lt", titleFontSize: 14, titleColor: "1A1A1A", legendFontFace: "+mn-lt",
    legendFontSize: 12, legendColor: "1A1A1A", ...extra,
  };
}

(async () => {
  const I = {
    sat: await icon(fa.FaSatellite, HEX.accent1), leaf: await icon(fa.FaLeaf, HEX.accent1),
    rain: await icon(fa.FaCloudRain, HEX.accent4), map: await icon(fa.FaMapMarkedAlt, HEX.accent3),
    layers: await icon(fa.FaLayerGroup, HEX.accent5), mountain: await icon(fa.FaMountain, HEX.accent6),
    road: await icon(fa.FaRoad, HEX.accent6), tree: await icon(gi.GiPalmTree, HEX.accent5),
    search: await icon(fa.FaSearch, HEX.accent3), chart: await icon(fa.FaChartLine, HEX.accent4),
    cloud: await icon(fa.FaCloudSun, HEX.accent4), calc: await icon(fa.FaCalculator, HEX.accent2),
    check: await icon(fa.FaCheckCircle, HEX.accent1), flask: await icon(fa.FaFlask, HEX.accent3),
    bug: await icon(fa.FaBug, HEX.accent3), users: await icon(fa.FaUsers, HEX.accent4),
  };

  // ================================================================ 1. Title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "RVCE_TITLE", sectionTitle: "Introduction" });
  s.addText("Spotting Yellow Leaf Disease from Space", { placeholder: "title" });
  s.addText("Satellite-based mapping of arecanut plantations and early detection of YLD in Sringeri and Sulya taluks, Karnataka", { placeholder: "body" });
  s.addText([
    { text: "Presented by", options: { bold: true, color: C.accent3, breakLine: true } },
    { text: "Akash Gurusiddappa Bhagoji  |  Anmol Jain P  |  Gopal Krishna  |  Hemanth", options: { breakLine: true } },
    { text: "Under the guidance of  ", options: { bold: true, color: C.accent3 } },
    { text: "[Guide Name], Department of MCA" },
  ], { x: MX, y: 4.75, w: W - 2 * MX, h: 1.3, align: "center", fontSize: 16, color: C.text1, isTextBox: true, paraSpaceAfter: 6, objectName: "Team and guide" });
  s.addNotes("Introduce the team and the project: using free Sentinel-2 satellite imagery to map arecanut gardens and flag Yellow Leaf Disease risk in Sringeri and Sulya taluks.");

  // ================================================================ 2. Outline
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Introduction" });
  s.addText("Outline", { placeholder: "title" });
  const outline = [["01", "Problem and objectives"], ["02", "Study area and data"], ["03", "Methodology and system design"],
    ["04", "FCC and vegetation indices"], ["05", "Arecanut plantation mapping"], ["06", "YLD risk modelling"],
    ["07", "Results, testing and validation"], ["08", "Conclusion and future work"]];
  outline.forEach(([n, t], i) => {
    const col = i < 4 ? 0 : 1, row = i % 4;
    const x = MX + col * 6.2, y = 2.15 + row * 1.12;
    s.addText(n, { x, y, w: 0.9, h: 0.8, fontSize: 30, bold: true, color: C.accent1, margin: 0, isTextBox: true, valign: "middle", objectName: "Outline number " + n });
    s.addText(t, { x: x + 1.0, y, w: 4.9, h: 0.8, fontSize: 20, color: C.text1, margin: 0, isTextBox: true, valign: "middle", objectName: "Outline item " + n });
  });
  s.addNotes("Eight parts: the problem, the data, the method, the maps, plantation mapping, YLD modelling, results with testing, and the conclusion.");

  // ================================================================ 3. Problem
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Introduction" });
  s.addText("YLD is spreading faster than surveys can track", { placeholder: "title" });
  const stats = [["87-96%", "YLD incidence recorded in Sringeri and Koppa villages (2018 survey)", C.accent3],
                 ["~50%", "Yield loss within three years of infection", C.accent5],
                 ["Few", "Gardens checked per village by ground scouting, usually after visible damage", C.accent6]];
  stats.forEach(([big, lab, col], i) => {
    const x = MX + i * 4.1;
    card(s, x, 2.2, 3.8, 2.7, "Stat card " + (i + 1));
    s.addText(big, { x: x + 0.3, y: 2.45, w: 3.2, h: 1.1, fontSize: 54, bold: true, color: col, margin: 0, isTextBox: true, objectName: "Stat value " + (i + 1) });
    s.addText(lab, { x: x + 0.3, y: 3.6, w: 3.2, h: 1.1, fontSize: 15, color: C.text1, margin: 0, isTextBox: true, objectName: "Stat label " + (i + 1) });
  });
  s.addText([
    { text: "Problem statement: ", options: { bold: true, color: C.accent3 } },
    { text: "build a reproducible, free-data system that maps arecanut gardens, flags canopy at elevated YLD risk while separating disease from weather stress, and reports results on maps bounded by district and taluk borders, evaluated against OA >= 85% and kappa >= 0.80." },
  ], body({ x: MX, y: 5.2, w: W - 2 * MX, h: 1.3, fontSize: 16, objectName: "Problem statement" }));
  s.addNotes("YLD is caused by a phytoplasma. Incidence in Sringeri and Koppa reached 87-96 percent and yields fall by about half within three years. Ground scouting covers few gardens and detects late, so we need wide-area monitoring.");

  // ================================================================ 4. Objectives
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Introduction" });
  s.addText("Objectives", { placeholder: "title" });
  const objs = [[I.sat, "Acquire and validate", "Three years (2023-2025) of Sentinel-2 imagery and the GEE point dataset"],
    [I.layers, "Composite and measure", "Cloud-free composites, False Colour Composites and 15 vegetation indices"],
    [I.tree, "Map arecanut", "Four-class plantation map with RF, SVM and AdaBoost, plus acreage"],
    [I.search, "Diagnose YLD risk", "Weather-adjusted Healthy / Stressed / Suspected YLD classes and models"],
    [I.map, "Map the risk", "Field-check priority maps restricted to arecanut gardens"],
    [I.check, "Validate honestly", "Spatial cross-validation and a stratified accuracy-assessment kit"]];
  objs.forEach(([ic, head, txt], i) => {
    const col = i % 3, row = Math.floor(i / 3);
    const x = MX + col * 4.1, y = 2.15 + row * 2.3;
    card(s, x, y, 3.8, 2.05, "Objective card " + (i + 1));
    s.addImage({ data: ic, x: x + 0.3, y: y + 0.3, w: 0.55, h: 0.55, altText: head + " icon", objectName: "Objective icon " + (i + 1) });
    s.addText(head, { x: x + 1.0, y: y + 0.28, w: 2.6, h: 0.6, fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true, valign: "middle", objectName: "Objective title " + (i + 1) });
    s.addText(txt, { x: x + 0.3, y: y + 1.0, w: 3.3, h: 0.95, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "Objective text " + (i + 1) });
  });
  s.addNotes("Six objectives map directly to the six-step method in the project specification: Collect, Clean, Measure, Find, Diagnose and Track.");

  // ================================================================ 5. Study area
  pres.addSection({ title: "Data and Methods" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Data and Methods" });
  s.addText("Study area: two arecanut taluks of the Western Ghats", { placeholder: "title" });
  await fit(s, "sringeri_map_01_study_area.jpg", { x: MX, y: 2.05, w: 5.9, h: 4.75 }, "Sringeri study area map");
  await fit(s, "sulya_map_01_study_area.jpg", { x: MX + 6.15, y: 2.05, w: 5.9, h: 3.4 }, "Sulya study area map");
  s.addText(bullets([
    "Sringeri (Chikkamagaluru): 44,397 ha; gardens at 640-750 m on the Tunga valley",
    "Sulya (Dakshina Kannada): 72,510 ha; gardens at 100-200 m",
    "77 of the 100 GEE sample points fall inside Sringeri; 23 lie in neighbouring Koppa",
  ]), body({ x: MX + 6.15, y: 5.5, w: 5.9, h: 1.4, fontSize: 14, objectName: "Study area facts" }));
  s.addNotes("Both taluks are high-incidence YLD areas. Sringeri is a hilly Malnad taluk; Sulya is lower and more forested. Note that 23 of the sample points fall just outside Sringeri, in Koppa; we keep them and tag them.");

  // ================================================================ 6. Data sources
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Data and Methods" });
  s.addText("Data sources: all free and open", { placeholder: "title" });
  const ds = [[I.sat, "Sentinel-2 L2A", "10-20 m multispectral, 3 years; dry (Jan-Apr) and post-monsoon composites"],
    [I.leaf, "GEE point export", "2,624 point-months at 100 points with bands, NDVI, NDRE, NDMI and weather"],
    [I.mountain, "Copernicus DEM + ESA WorldCover", "Slope, valley-floor height and land cover for weak labels"],
    [I.layers, "Sentinel-1 RTC radar", "VV, VH backscatter: canopy structure, monsoon back-up"],
    [I.rain, "ERA5 + rain gauge", "Calendar-complete monthly rainfall (r = 0.997 vs GEE values)"],
    [I.road, "geoBoundaries + OpenStreetMap", "State, district and taluk borders; roads and places"]];
  ds.forEach(([ic, head, txt], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = MX + col * 6.15, y = 2.15 + row * 1.5;
    s.addShape(pres.shapes.OVAL, { x, y: y + 0.05, w: 0.85, h: 0.85, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: "Source icon circle " + (i + 1) });
    s.addImage({ data: ic, x: x + 0.2, y: y + 0.25, w: 0.45, h: 0.45, altText: head + " icon", objectName: "Source icon " + (i + 1) });
    s.addText(head, { x: x + 1.05, y, w: 4.8, h: 0.42, fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Source title " + (i + 1) });
    s.addText(txt, { x: x + 1.05, y: y + 0.45, w: 4.8, h: 0.8, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "Source text " + (i + 1) });
  });
  s.addNotes("Everything is free: Sentinel-2 and Sentinel-1 via Microsoft Planetary Computer, the Copernicus DEM, ESA WorldCover, ERA5 rainfall, geoBoundaries and OpenStreetMap. The GEE export gives our 100 sample points over three years.");

  // ================================================================ 7. Methodology flow
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Data and Methods" });
  s.addText("Six-step methodology", { placeholder: "title" });
  const steps = [["1", "Collect", "Sentinel-2, weather, borders"], ["2", "Clean", "SCL cloud mask, offset fix, median composite"],
    ["3", "Measure", "15 vegetation indices"], ["4", "Find", "Arecanut map with three models"],
    ["5", "Diagnose", "Weather-adjusted YLD risk"], ["6", "Track", "Change maps, NDRE forecasting"]];
  const sw = (W - 2 * MX - 5 * 0.25) / 6;
  steps.forEach(([n, head, txt], i) => {
    const x = MX + i * (sw + 0.25);
    card(s, x, 2.2, sw, 2.9, "Step card " + n, i === 3 || i === 4 ? "FBF3D6" : C.background2);
    s.addShape(pres.shapes.OVAL, { x: x + (sw - 0.8) / 2, y: 2.4, w: 0.8, h: 0.8, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: "Step badge " + n });
    s.addText(n, { x: x + (sw - 0.8) / 2, y: 2.4, w: 0.8, h: 0.8, fontSize: 24, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Step number " + n });
    s.addText(head, { x: x + 0.1, y: 3.35, w: sw - 0.2, h: 0.5, fontSize: 18, bold: true, color: C.text2, align: "center", margin: 0, isTextBox: true, objectName: "Step title " + n });
    s.addText(txt, { x: x + 0.15, y: 3.9, w: sw - 0.3, h: 1.1, fontSize: 14, color: C.text1, align: "center", margin: 0, isTextBox: true, objectName: "Step text " + n });
  });
  s.addText([
    { text: "Method follows the NRSC Coffee Plantation Atlas: ", options: { bold: true, color: C.accent3 } },
    { text: "classification, accuracy assessment, refinement, plantation maps and acreage statistics, with spatial cross-validation throughout." },
  ], body({ x: MX, y: 5.45, w: W - 2 * MX, h: 1.0, objectName: "Method note" }));
  s.addNotes("The six steps come from the project specification. Steps 4 and 5 are the core: first find arecanut, then diagnose risk only on arecanut. The workflow mirrors the NRSC Coffee Plantation Atlas.");

  // ================================================================ 8. Architecture
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Data and Methods" });
  s.addText("System architecture: one Python pipeline", { placeholder: "title" });
  const layers = [["Data sources", "GEE PDF, Planetary Computer, geoBoundaries, Open-Meteo, OSM", "E5E7EB"],
    ["Acquisition", "extract, imagery, ancillary, boundaries, weather, osm", "DCEBE0"],
    ["Processing", "indices, features, labels, labelkit", "CFE3D6"],
    ["Modelling", "plantation (RF/SVM/AdaBoost), models, accuracy", "FBF3D6"],
    ["Presentation", "maps, plots, report, run_all CLI", "F6E3E5"]];
  layers.forEach(([head, txt, col], i) => {
    const y = 2.1 + i * 0.88;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: MX, y, w: 7.4, h: 0.72, rectRadius: 0.06, fill: { color: col }, line: { color: col }, objectName: "Layer " + head });
    s.addText(head, { x: MX + 0.25, y, w: 2.1, h: 0.72, fontSize: 16, bold: true, color: C.text2, margin: 0, valign: "middle", isTextBox: true, objectName: "Layer title " + head });
    s.addText(txt, { x: MX + 2.4, y, w: 4.9, h: 0.72, fontSize: 14, color: C.text1, margin: 0, valign: "middle", isTextBox: true, objectName: "Layer text " + head });
  });
  card(s, 8.5, 2.1, 4.23, 4.25, "Run card");
  s.addText("One command, both taluks", { x: 8.75, y: 2.3, w: 3.8, h: 0.5, fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Run card title" });
  s.addText("run_all.py --aoi all --step all", { x: 8.75, y: 2.85, w: 3.8, h: 0.45, fontFace: "Courier New", fontSize: 13, color: C.accent3, margin: 0, isTextBox: true, objectName: "Run command" });
  s.addText(bullets(["Cached downloads, fixed seeds", "Model bundles with data fingerprints", "30 offline unit tests", "Python only; maps as PNG and PDF"]),
    body({ x: 8.75, y: 3.45, w: 3.8, h: 2.7, fontSize: 15, objectName: "Run card bullets" }));
  s.addNotes("The package has five layers. A single command regenerates every output for both taluks. Downloads are cached, seeds are fixed, and every model is saved with a fingerprint of its training data.");

  // ================================================================ 9. Preprocessing and calibration
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Data and Methods" });
  s.addText("Preprocessing: composites match Earth Engine values", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{ name: "Pearson r (2025)", labels: ["B2", "B3", "B4", "B5", "B8", "B11"], values: [0.953, 0.951, 0.942, 0.973, 0.927, 0.975] }],
    { x: MX, y: 2.05, w: 6.6, h: 4.6, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
      valAxisMinVal: 0.8, valAxisMaxVal: 1.0, valAxisLabelFormatCode: "0.00", showLegend: false, showTitle: true,
      title: "Composite vs GEE values at 100 points (r)", objectName: "Calibration chart", ...chartStyle() });
  s.addText(bullets([
    "PDF table parsed: 2,624 rows, 100 points; recomputed indices match to 3e-7",
    "Cloud, shadow and cirrus removed with the Scene Classification Layer",
    "Offset fix: reflectance = (DN - 1000) / 10000; skipping it would turn NDVI 0.75 into 0.46",
    "Composites agree with GEE: r = 0.90-0.97 for all bands and years",
    "Rainfall gaps in monsoon months filled from ERA5",
  ]), body({ x: 7.55, y: 2.1, w: 5.2, h: 4.6, fontSize: 15, objectName: "Preprocessing bullets" }));
  s.addNotes("Before any modelling we checked the data. The key fix is the reflectance offset: Sentinel-2 products since 2022 add 1000 to every value, and ignoring it shrinks NDVI from 0.75 to 0.46. After the fix our composites agree with the Earth Engine values with r between 0.90 and 0.97.");

  // ================================================================ 10. Indices
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Data and Methods" });
  s.addText("Measuring canopy health: 15 vegetation indices", { placeholder: "title" });
  const groups = [["Greenness and biomass", "NDVI, RVI, SAVI, EVI", C.accent1],
    ["Chlorophyll and red edge", "GNDVI, NDRE, CIre, MTCI, IRECI", C.accent5],
    ["Yellowing and water stress", "PSRI, NDMI, MSI", C.accent2],
    ["Land-cover masking", "NDWI, NDBI, BSI", C.accent4]];
  groups.forEach(([head, txt, col], i) => {
    const y = 2.1 + i * 1.12;
    card(s, MX, y, 5.4, 0.95, "Index group " + (i + 1));
    s.addShape(pres.shapes.OVAL, { x: MX + 0.2, y: y + 0.27, w: 0.4, h: 0.4, fill: { color: col }, line: { color: col }, objectName: "Index group dot " + (i + 1) });
    s.addText(head, { x: MX + 0.8, y: y + 0.08, w: 4.5, h: 0.4, fontSize: 16, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Index group title " + (i + 1) });
    s.addText(txt, { x: MX + 0.8, y: y + 0.48, w: 4.5, h: 0.4, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "Index group list " + (i + 1) });
  });
  s.addText("NDRE = (B8 - B5) / (B8 + B5): the red-edge signal drops before leaves visibly yellow", body({ x: MX, y: 6.42, w: 5.4, h: 0.45, fontSize: 13, italic: true, color: C.accent3, objectName: "NDRE formula" }));
  await fit(s, "sringeri_eda_index_timeseries_rainfall.png", { x: 6.3, y: 2.0, w: 6.45, h: 4.95 }, "Monthly index and rainfall time series");
  s.addNotes("The indices fall into four groups. Red-edge indices such as NDRE respond to chlorophyll loss before visible yellowing, so they are central to early YLD detection; NDMI separates drought from disease. The chart shows three years of monthly medians with rainfall; grey bands are months with no cloud-free image.");

  // ================================================================ 11. FCC
  pres.addSection({ title: "Results" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("False Colour Composites: vegetation appears red", { placeholder: "title" });
  await fit(s, "sringeri_map_02_fcc_3yr.jpg", { x: MX, y: 2.0, w: W - 2 * MX, h: 3.7 }, "Sringeri FCC 2023-2025");
  s.addText([
    { text: "B8-B4-B3 (NIR-Red-Green): ", options: { bold: true, color: C.accent3 } },
    { text: "dense arecanut and forest canopy is deep red, paddy and grassland green-cyan, settlements and bare land cyan-white. Each panel is a cloud-free January-April median of 12 dates; the area outside the taluk is faded." },
  ], body({ x: MX, y: 5.85, w: W - 2 * MX, h: 0.9, fontSize: 15, objectName: "FCC caption" }));
  s.addNotes("The standard false colour composite puts near-infrared in red. Healthy canopy reflects strongly in NIR, so it shows deep red. The three years look stable at this scale; the change maps later quantify the differences.");

  // ================================================================ 12. Plantation mapping
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("Finding arecanut: weak labels, three models, confidence", { placeholder: "title" });
  await fit(s, "sringeri_map_10_arecanut_confidence.jpg", { x: 6.4, y: 1.95, w: 6.35, h: 5.0 }, "Sringeri arecanut confidence map");
  const pm = [["1", "Weak labels", "Strict rules: valley floor, evergreen in both seasons, near cultivation"],
    ["2", "Three models", "RF, SVM, AdaBoost on spectral, seasonal, texture and radar features"],
    ["3", "Refinement", "Majority filter, 0.1 ha minimum patch, DEM terrain check"],
    ["4", "Confidence", "High / Moderate published; Possible kept as uncertainty"]];
  pm.forEach(([n, head, txt], i) => {
    const y = 2.1 + i * 1.18;
    s.addShape(pres.shapes.OVAL, { x: MX, y, w: 0.6, h: 0.6, fill: { color: C.accent5 }, line: { color: C.accent5 }, objectName: "Plantation step badge " + n });
    s.addText(n, { x: MX, y, w: 0.6, h: 0.6, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Plantation step number " + n });
    s.addText(head, { x: MX + 0.8, y: y - 0.05, w: 4.9, h: 0.4, fontSize: 17, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Plantation step title " + n });
    s.addText(txt, { x: MX + 0.8, y: y + 0.36, w: 4.9, h: 0.7, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "Plantation step text " + n });
  });
  s.addNotes("With no field labels, we generated weak labels from strict rules and trained three models on spectral, seasonal, texture and radar features only. An important lesson: when the rule variables were also given to the models, they learned 'low ground means arecanut' and mapped half the taluk. Excluding them fixed that. Confidence grading then states the uncertainty openly.");

  // ================================================================ 13. Acreage chart
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("Acreage: arecanut is about a third of each taluk", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [
    { name: "Sringeri", labels: ["Arecanut", "Forest & tree crops", "Other vegetation", "Non-vegetation"], values: [12910, 24159, 5907, 1422] },
    { name: "Sulya", labels: ["Arecanut", "Forest & tree crops", "Other vegetation", "Non-vegetation"], values: [24529, 44626, 1298, 2057] },
  ], { x: MX, y: 2.05, w: 7.4, h: 4.7, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent5, HEX.accent1],
       showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "#,##0", valAxisLabelFormatCode: "#,##0",
       showLegend: true, legendPos: "t", showTitle: true, title: "Final land-cover map, hectares", objectName: "Acreage chart", ...chartStyle() });
  const rng = [["12,910 ha", "Sringeri arecanut (29%)", "Range 5,208 (High only) to 20,657 ha"],
               ["24,529 ha", "Sulya arecanut (34%)", "Range 14,784 (High only) to 33,936 ha"]];
  rng.forEach(([big, lab, sub], i) => {
    const y = 2.1 + i * 2.35;
    card(s, 8.4, y, 4.33, 2.1, "Acreage card " + (i + 1));
    s.addText(big, { x: 8.65, y: y + 0.15, w: 3.9, h: 0.8, fontSize: 36, bold: true, color: C.accent5, margin: 0, isTextBox: true, objectName: "Acreage value " + (i + 1) });
    s.addText(lab, { x: 8.65, y: y + 0.95, w: 3.9, h: 0.4, fontSize: 16, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Acreage label " + (i + 1) });
    s.addText(sub, { x: 8.65, y: y + 1.38, w: 3.9, h: 0.55, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "Acreage range " + (i + 1) });
  });
  s.addNotes("These are first-pass figures. The range on the right is the honest uncertainty: it depends on the confidence threshold. Our labelling kit of 300 stratified points per taluk will turn this into an accuracy-assessed estimate with confidence intervals.");

  // ================================================================ 14. Taluk sheet
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("Atlas-style taluk sheet with borders, roads and places", { placeholder: "title" });
  await fit(s, "sringeri_map_09_sringeri_taluk_sheet.jpg", { x: MX, y: 1.95, w: W - 2 * MX, h: 4.3 }, "Sringeri taluk sheet");
  s.addText("Layout follows the NRSC Coffee Plantation Atlas: FCC panel and single-class plantation map, compass rose, 0-2.5-5-10 km scale bar and Karnataka locator", body({ x: MX, y: 6.3, w: W - 2 * MX, h: 0.5, fontSize: 13, italic: true, color: C.accent6, objectName: "Taluk sheet caption" }));
  s.addNotes("This is the main deliverable map. Left: the Sentinel-2 FCC with major roads and places from OpenStreetMap. Right: the arecanut plantation map. Gardens concentrate in the north-east and north-west of Sringeri along the Tunga valley.");

  // ================================================================ 15. YLD classification
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("YLD risk classification: honest results, short of target", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [
    { name: "Random Forest", labels: ["Overall accuracy", "Kappa"], values: [0.642, 0.244] },
    { name: "SVM", labels: ["Overall accuracy", "Kappa"], values: [0.686, 0.162] },
    { name: "AdaBoost", labels: ["Overall accuracy", "Kappa"], values: [0.640, 0.198] },
    { name: "Target", labels: ["Overall accuracy", "Kappa"], values: [0.85, 0.80] },
  ], { x: MX, y: 2.05, w: 7.2, h: 4.7, barDir: "col", barGrouping: "clustered",
       chartColors: [HEX.accent1, HEX.accent2, HEX.accent4, "9CA3AF"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00",
       valAxisMinVal: 0, valAxisMaxVal: 1, valAxisLabelFormatCode: "0.0", showLegend: true, legendPos: "t",
       showTitle: true, title: "Healthy vs At-risk, repeated spatial cross-validation", objectName: "YLD classification chart", ...chartStyle() });
  s.addText(bullets([
    "Proxy labels: weather-adjusted NDRE decline 2023 to 2025 gives 64 Healthy, 29 Stressed, 2 Suspected YLD",
    "Features use 2023-24 only: an early-warning task with no leakage",
    "Spatial cross-validation avoids the optimistic scores of random splits",
    "The bottleneck is the lack of field-verified labels, not the algorithms",
  ]), body({ x: 8.1, y: 2.1, w: 4.63, h: 4.7, fontSize: 15, objectName: "YLD classification bullets" }));
  s.addNotes("We report these numbers honestly. Kappa reaches 0.24 against a target of 0.80. With 95 points and labels derived from the same spectral data, this is expected. The earlier Colab prototype reported perfect scores, but on a test set with only four positive samples and random splits.");

  // ================================================================ 16. Forecasting
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("Forecasting NDRE: 13% better than persistence", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{ name: "MAE", labels: ["Random Forest", "AdaBoost", "SVR", "Persistence"], values: [0.0281, 0.0295, 0.0308, 0.0323] }],
    { x: MX, y: 2.05, w: 5.6, h: 4.7, barDir: "bar", chartColors: [HEX.accent1, HEX.accent4, HEX.accent2, "9CA3AF"], invertedColors: [HEX.accent1, HEX.accent4, HEX.accent2, "9CA3AF"],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0000", valAxisMinVal: 0, valAxisLabelFormatCode: "0.000",
      showLegend: false, showTitle: true, title: "2025 hold-out MAE (lower is better)", objectName: "Forecast MAE chart", ...chartStyle() });
  await fit(s, "sringeri_reg_holdout_timeseries.png", { x: 6.5, y: 2.05, w: 6.25, h: 3.4 }, "Hold-out time series");
  s.addText("Random Forest: MAE 0.0281, R2 0.78 on 594 point-months in 2025. Grey band: June-October 2025 has no cloud-free targets.",
    body({ x: 6.5, y: 5.6, w: 6.25, h: 1.0, fontSize: 14, objectName: "Forecast caption" }));
  s.addNotes("Training on 2023-24 and testing on 2025, all three models beat simply repeating last month's value. Random Forest is best with MAE 0.0281, 13 percent lower than persistence.");

  // ================================================================ 17. Risk maps
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("Disease risk maps on arecanut gardens", { placeholder: "title" });
  await fit(s, "sringeri_map_08_risk_priority_rf.jpg", { x: MX, y: 1.95, w: 6.0, h: 4.4 }, "Field-check priority map");
  await fit(s, "sringeri_map_04b_relative_dndre_arecanut.jpg", { x: 6.75, y: 1.95, w: 6.0, h: 4.4 }, "Relative NDRE change map");
  s.addText("Field-check priority: 1,477 ha in the top 10% band", body({ x: MX, y: 6.4, w: 6.0, h: 0.45, fontSize: 14, bold: true, color: C.accent3, align: "center", objectName: "Priority caption" }));
  s.addText("Gardens declining beyond typical: 918 ha (z <= -1.5)", body({ x: 6.75, y: 6.4, w: 6.0, h: 0.45, fontSize: 14, bold: true, color: C.accent3, align: "center", objectName: "Relative change caption" }));
  s.addNotes("Risk is mapped only on arecanut, as YLD affects arecanut only. Left: field-check priority bands from the Random Forest risk model. Right: NDRE change relative to typical gardens, which removes the drier-2025 shift. Both point extension officers to where to look first.");

  // ================================================================ 18. Testing
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Results" });
  s.addText("Testing and validation", { placeholder: "title" });
  const tv = [["30", "unit tests pass", "Extraction, indices, labels, models, maps, accuracy estimator"],
              ["0.90-0.97", "raster vs GEE r", "All bands, all three years"],
              ["0%", "missing pixels", "Composites and final maps inside both taluks"],
              ["0.997", "ERA5 vs GEE rainfall r", "All 36 months filled"]];
  tv.forEach(([big, lab, sub], i) => {
    const x = MX + i * 3.08;
    card(s, x, 2.15, 2.85, 2.6, "Test card " + (i + 1));
    s.addText(big, { x: x + 0.2, y: 2.3, w: 2.45, h: 0.9, fontSize: 36, bold: true, color: C.accent1, margin: 0, isTextBox: true, objectName: "Test value " + (i + 1) });
    s.addText(lab, { x: x + 0.2, y: 3.2, w: 2.45, h: 0.4, fontSize: 15, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Test label " + (i + 1) });
    s.addText(sub, { x: x + 0.2, y: 3.65, w: 2.45, h: 1.0, fontSize: 13, color: C.text1, margin: 0, isTextBox: true, objectName: "Test detail " + (i + 1) });
  });
  s.addText(bullets([
    "Integration: every step run per taluk; two defects found and fixed (calibration join, feature-season mismatch)",
    "System: visual audit of every map and figure; hidden gaps and unreliable thin months now marked explicitly",
    "Accuracy estimator reproduces the published Olofsson et al. (2014) worked example exactly",
  ]), body({ x: MX, y: 5.0, w: W - 2 * MX, h: 1.8, fontSize: 15, objectName: "Testing bullets" }));
  s.addNotes("Testing covered unit, integration and system levels. Thirty unit tests pass. The composites agree with Earth Engine, the final maps have no missing pixels, and our accuracy estimator reproduces the published Olofsson example exactly.");

  // ================================================================ 19. Conclusion
  pres.addSection({ title: "Conclusion" });
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Conclusion" });
  s.addText("Conclusion and future work", { placeholder: "title" });
  card(s, MX, 2.1, 5.9, 3.45, "Conclusion card");
  s.addText("What we delivered", { x: MX + 0.3, y: 2.3, w: 5.3, h: 0.5, fontSize: 20, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Delivered title" });
  s.addText(bullets([
    "Free-data, Python-only pipeline for Sringeri and Sulya",
    "Calibrated composites, FCCs and 15 indices",
    "Confidence-graded arecanut maps and acreage",
    "Weather-adjusted YLD risk and priority maps",
    "Next-month NDRE forecast 13% better than persistence",
  ]), body({ x: MX + 0.3, y: 2.9, w: 5.3, h: 2.55, fontSize: 15, objectName: "Delivered bullets" }));
  card(s, 6.85, 2.1, 5.88, 3.45, "Future card", "FBF3D6");
  s.addText("Next steps", { x: 7.15, y: 2.3, w: 5.3, h: 0.5, fontSize: 20, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Next steps title" });
  s.addText(bullets([
    "Label the 300-point kits per taluk for accuracy-assessed acreage",
    "Collect field-verified YLD points and retrain",
    "Monthly tracking with Sentinel-1 radar for monsoon gaps",
    "Official KGIS taluk and village boundaries",
    "Extend to Koppa and Thirthahalli",
  ]), body({ x: 7.15, y: 2.9, w: 5.3, h: 2.55, fontSize: 15, objectName: "Next steps bullets" }));
  s.addText("Free satellite data can map arecanut gardens and prioritise YLD field checks; field-verified labels are the key to reaching the accuracy targets.",
    body({ x: MX, y: 5.85, w: W - 2 * MX, h: 0.75, fontSize: 18, italic: true, bold: true, color: C.accent3, objectName: "Closing statement" }));
  s.addNotes("The system works end to end and is honest about its uncertainty. The single most valuable next step is field-verified labels, both for arecanut and for YLD; the tooling to use them is already built.");

  // ================================================================ 20. References
  s = pres.addSlide({ masterName: "RVCE_CONTENT", sectionTitle: "Conclusion" });
  s.addText("Key references", { placeholder: "title" });
  s.addText(bullets([
    "NRSC/ISRO and Coffee Board, Coffee Plantation Atlas of India (Geo-CUP)",
    "ESA, Sentinel-2 User Handbook, 2015",
    "Hou et al., UAV detection of arecanut yellowing disease, Trans. CSAE 42(9), 2026",
    "Breiman, Random forests, Machine Learning 45, 2001",
    "Cortes and Vapnik, Support-vector networks, Machine Learning 20, 1995",
    "Freund and Schapire, AdaBoost, J. Computer and System Sciences 55, 1997",
    "Olofsson et al., Good practices for estimating area and assessing accuracy, RSE 148, 2014",
    "Roberts et al., Cross-validation strategies for structured data, Ecography 40, 2017",
  ], { fontSize: 15 }), body({ x: MX, y: 2.05, w: W - 2 * MX, h: 4.7, objectName: "References list" }));
  s.addNotes("Full references are in the project report.");

  // ================================================================ 21. Thank you
  s = pres.addSlide({ masterName: "RVCE_SECTION", sectionTitle: "Conclusion" });
  s.addText("Thank you", { placeholder: "title" });
  s.addText("Questions and discussion", { placeholder: "body" });
  s.addNotes("Thank the panel and invite questions.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
