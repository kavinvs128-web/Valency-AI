// Builds content/lessons/*.md from the Valency website pages. Only reads the website.
//   node tools/extract_lessons.js [path-to-website-frontend]
// Output = hand-checked notes from content/notes/<id>.md (if any) + text pulled from the page.
const fs = require("fs");
const path = require("path");

const site = path.resolve(process.argv[2] || "D:/Valency/frontend");
const { parse } = require(path.join(site, "node_modules/@babel/parser"));
const root = path.resolve(__dirname, "..");

const PAGES = {
  redox: ["OxidationReduction.jsx", "Oxidation and Reduction"],
  mole: ["MoleConcept.jsx", "Mole Concept"],
  periodic: ["PeriodicClassification.jsx", "Periodic Classification of Elements", ["data/periodicData.js"]],
  empirical: ["EmpiricalMolecularFormula.jsx", "Empirical and Molecular Formula"],
  quantum: ["QuantumMechanics.jsx", "Quantum Mechanical Model of the Atom"],
  hydrogen: ["HydrogenLesson.jsx", "Hydrogen", ["data/hydrogenData.js"]],
  sblock: ["AlkaliLesson.jsx", "Alkali and Alkaline Earth Metals", ["data/alkaliData.js"]],
  gaseous: ["GaseousLesson.jsx", "Gaseous State", ["data/gaseousData.js"]],
  thermodynamics: ["ThermodynamicsLesson.jsx", "Thermodynamics", ["data/thermoData.js"]],
  equilibrium: ["EquilibriumLesson.jsx", "Physical and Chemical Equilibrium", ["data/equilibriumData.js", "components/equilibrium/problems.js"]],
  solutions: ["SolutionsLesson.jsx", "Solutions", ["data/solutionsData.js", "components/solutions/problems.js"]],
  bonding: ["ChemicalBondingLesson.jsx", "Chemical Bonding", ["data/bondingData.js", "components/bonding/problems.js"]],
  // This lesson's text is split into "stations", so those files are read as page text too.
  organic: ["OrganicChemistryLesson.jsx", "Fundamentals of Organic Chemistry", ["data/organicData.js"],
    [1, 2, 3, 4, 5, 6, 7].map((n) => `components/organic/stations/station${n}.jsx`)],
  reactions: ["OrganicReactionsLesson.jsx", "Basic Concepts of Organic Reactions", ["data/reactionsData.js"],
    [1, 2, 3, 4, 5, 6, 7].map((n) => `components/reactions/stations/station${n}.jsx`)],
  hydrocarbons: ["HydrocarbonsLesson.jsx", "Hydrocarbons", ["data/hydrocarbonsData.js"],
    [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `components/hydrocarbons/stations/station${n}.jsx`)],
  haloalkanes: ["HaloalkanesLesson.jsx", "Haloalkanes and Haloarenes", ["data/haloalkanesData.js"],
    [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => `components/haloalkanes/stations/station${n}.jsx`)],
  environment: ["EnvironmentalLesson.jsx", "Environmental Chemistry", ["data/environmentData.js"]],
};
// Navigation, styling, widget settings and career material are not chemistry lesson text.
const SKIP_DATA = /nav|career|higherEd|jobs|global|_META$|^SYM$|^FILL$|PRESETS|SYMBOLS|^NAMES$|SUP_MAP|LETTERS|HERO|SHELF|^chain$|^cls$|^skills$|^TREND_SETS$|^NEWLANDS|^PULL|^TREND_PROPS$/i;
const SKIP_KEY = /^(id|key|icon|ic|color|c|cls|pdf|num|className|src|file|img|image|href|type|x|y)$/;
const TEXT_ATTRS = ["title", "caption", "desc"];
const INLINE = new Set(["strong", "b", "em", "i", "span", "sup", "sub", "code", "small", "br", "mark", "u", "a"]);
const SKIP_TAG = new Set(["svg", "button", "nav", "input", "select", "style", "video"]);
// Page furniture that teaches nothing: media placeholders, click instructions, quiz banners.
const JUNK = /click|\btap\b|\bpress\b|swipe|\bdrag\b|video|your browser|public\/|🎬|🔍|it's quiz time|take this quiz|get 60%|^fig \d|\bpick (a|an|any|the)\b|switch between|lock in|no pressure|notebook|reveal|^class 11 chemistry|quick quiz|higher.education|a quick map|by the end of|try it yourself|^hund example|build an electron|^choose |global opportunities|career|your future plan|formula match-up|flip two tiles|rapid revision|true or false, then|mark each|say the answer|final concept map|^watch |honest note|^\d{1,2} [a-z]+( [a-z]+){0,2}$/i;
const HEADINGS = {
  midQuizData: "Solved questions",
  fullQuizData: "More solved questions",
  thinkQs: "Think and answer",
  tfItems: "True or false",
  examTips: "Exam tips",
  keyTerms: "Key terms",
  models: "Models (name | idea or year | details)",
  TRIADS: "Triads (elements | symbol and atomic mass of each)",
  GAPS: "Mendeleev's gaps (predicted name | symbol | element | predicted mass | actual mass | year found)",
  MASS_PAIRS: "Pairs out of order by mass (pair | symbols and atomic masses | explanation)",
  substances: "Substances (formula | name | molar mass in g/mol)",
  comparisonRows: "Comparison (compound | empirical formula | molecular formula)",
  methodRows: "Method table (element | percent | mass | atomic mass | moles | ratio)",
  fractionRows: "Fractional ratios (decimal | multiply by | example ratio | whole-number ratio)",
  configExamples: "Electronic configurations (atom | Z | configuration)",
  shapeInfo: "Orbital shapes (subshell: orbitals | maximum electrons | shape | description)",
  SPECIAL_NOTES: "Special notes (by atomic number)",
};

const humanize = (name) =>
  HEADINGS[name] ?? name.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
const clean = (s) => s.replace(/\s+/g, " ").replace(/\s+([.,;:?!)])/g, "$1").trim();
const isText = (t) => t.length > 8 && (/[a-z]{3,}/i.test(t) || t.includes(" | "));

function literal(node) {
  if (!node) return undefined;
  if (["StringLiteral", "NumericLiteral", "BooleanLiteral"].includes(node.type)) return node.value;
  if (node.type === "TemplateLiteral" && !node.expressions.length) return node.quasis[0].value.cooked;
  if (node.type === "UnaryExpression" && node.operator === "-") return -literal(node.argument);
  if (node.type === "ArrayExpression") return node.elements.map(literal).filter((v) => v !== undefined);
  if (node.type === "ObjectExpression") {
    const out = {};
    for (const p of node.properties) {
      if (p.type !== "ObjectProperty") continue;
      const value = literal(p.value);
      if (value !== undefined) out[p.key.name ?? p.key.value] = value;
    }
    return out;
  }
  if (node.type === "JSXElement" || node.type === "JSXFragment") return clean(inline(node));
  return undefined;
}

// Quiz items keep only the right answer, so wrong options are never studied as facts.
// True/false items keep their verdict, so a false statement is never read as a fact.
function describe(value) {
  if (Array.isArray(value)) return value.map(describe).filter(Boolean).join(" | ");
  if (value && typeof value === "object") {
    if (typeof value.a === "boolean" && value.q) {
      return `${value.a ? "TRUE" : "FALSE (do not treat as fact)"} statement: "${value.q}" ${value.why ?? ""}`;
    }
    if (Array.isArray(value.options)) {
      const right = value.options[value.correct ?? value.answer];
      return right === undefined ? "" : `Question: ${value.q} Answer: ${right}. ${value.explain ?? value.why ?? ""}`;
    }
    return Object.entries(value)
      .filter(([k, v]) => !SKIP_KEY.test(k) && typeof v !== "boolean")
      .map(([, v]) => describe(v))
      .filter(Boolean)
      .join(" | ");
  }
  return typeof value === "string" || typeof value === "number" ? clean(String(value)) : "";
}

function inline(node) {
  if (node.type === "JSXText") return node.value;
  if (node.type === "JSXExpressionContainer") {
    const v = literal(node.expression);
    return typeof v === "string" || typeof v === "number" ? String(v) : "";
  }
  const tag = node.openingElement?.name?.name;
  const body = (node.children || []).map(inline).join("");
  if (tag === "sup") return `^${body}`;
  if (tag === "sub") return `_${body}`;
  if (tag === "br") return " ";
  // Spans are often separate boxes on screen, so keep their words apart.
  if (tag === "span") return ` ${body} `;
  return body;
}

function walkJsx(node, lines) {
  if (!node || typeof node.type !== "string") return;
  // Lists written directly inside the page stay under the section where they appear.
  if (node.type === "ArrayExpression") {
    const items = literal(node).map(describe).filter(isText);
    if (items.length) {
      lines.push(...items.map((t) => `- ${t}`));
      return;
    }
  }
  if (node.type === "JSXElement" || node.type === "JSXFragment") {
    const tag = node.openingElement?.name?.name ?? "";
    if (SKIP_TAG.has(tag) || /Video/.test(tag)) return;
    for (const attr of node.openingElement?.attributes ?? []) {
      if (TEXT_ATTRS.includes(attr.name?.name) && attr.value?.type === "StringLiteral") {
        lines.push(tag === "SectionHead" ? `\n### ${attr.value.value}` : clean(attr.value.value));
      }
    }
    if (tag === "tr") {
      const cells = node.children.filter((c) => c.type === "JSXElement").map((c) => clean(inline(c)));
      if (cells.some(Boolean)) {
        lines.push(`| ${cells.join(" | ")} |`);
        return;
      }
    }
    let buffer = "";
    const flush = () => {
      const text = clean(buffer);
      if (text.length > 2) lines.push(/^h[1-4]$/.test(tag) ? `\n### ${text}` : text);
      buffer = "";
    };
    for (const child of node.children) {
      const childTag = child.openingElement?.name?.name;
      if (child.type === "JSXText" || INLINE.has(childTag)) buffer += inline(child);
      else if (child.type === "JSXExpressionContainer" && typeof literal(child.expression) === "string") buffer += inline(child);
      else {
        flush();
        walkJsx(child, lines);
      }
    }
    flush();
    return;
  }
  for (const value of Object.values(node)) {
    if (Array.isArray(value)) value.forEach((v) => walkJsx(v, lines));
    else if (value && typeof value.type === "string") walkJsx(value, lines);
  }
}

function addData(name, node, found) {
  const value = literal(node);
  // Element trend values are bare numbers, so label each one.
  if (name === "TREND") {
    const labels = { r: ["atomic radius", " pm"], ie: ["ionisation enthalpy", " kJ/mol"], ea: ["electron gain enthalpy", " kJ/mol"], en: ["electronegativity", ""] };
    const rows = Object.entries(value).map(
      ([symbol, v]) => `- ${symbol}: ${Object.entries(v).map(([k, n]) => `${labels[k][0]} ${n}${labels[k][1]}`).join("; ")}`
    );
    found.push("\n### Trend values by element", ...rows);
    return;
  }
  const entries = Array.isArray(value)
    ? value.map(describe)
    : Object.entries(value).map(([k, v]) => (describe(v) ? `${k}: ${describe(v)}` : ""));
  const items = entries.filter(isText);
  if (items.length) found.push(`\n### ${humanize(name)}`, ...items.map((t) => `- ${t}`));
}

// Named arrays and objects of text, at the top of a file or inside a component.
function findData(node, found) {
  if (!node || typeof node.type !== "string") return;
  if (node.type === "VariableDeclarator" && node.init) {
    const name = node.id.name ?? "";
    if (SKIP_DATA.test(name)) return;
    if (/^(Array|Object)Expression$/.test(node.init.type)) return addData(name, node.init, found);
  }
  for (const value of Object.values(node)) {
    if (Array.isArray(value)) value.forEach((v) => findData(v, found));
    else if (value && typeof value.type === "string") findData(value, found);
  }
}

const read = (file) => parse(fs.readFileSync(path.join(site, "src", file), "utf8"), { sourceType: "module", plugins: ["jsx"] });

// Name lessons to rebuild only those:  node tools/extract_lessons.js <frontend> hydrogen gaseous
const only = process.argv.slice(3);

for (const [id, [file, title, dataFiles = [], textFiles = []]] of Object.entries(PAGES)) {
  if (only.length && !only.includes(id)) continue;
  const prose = [];
  const data = [];
  for (const top of read(`pages/${file}`).program.body) {
    // Prose comes from the lesson page itself; helper widgets mostly hold live readouts and controls.
    if (top.type === "ExportDefaultDeclaration") walkJsx(top.declaration.body, prose);
    findData(top, data);
  }
  for (const extra of dataFiles.filter((f) => fs.existsSync(path.join(site, "src", f)))) findData(read(extra).program, data);
  for (const extra of textFiles) {
    const program = read(extra).program;
    walkJsx(program, prose);
    findData(program, data);
  }

  const seen = new Set();
  const kept = [...prose, ...data].filter((line) => {
    if (line.startsWith("\n")) return !JUNK.test(line.slice(5));
    // List and table entries are real content; loose page text may be furniture.
    if (!/^[-|]/.test(line) && (JUNK.test(line) || !/[A-Za-z0-9]{2}/.test(line))) return false;
    if (seen.has(line)) return false;
    seen.add(line);
    return true;
  });
  // Drop table header rows whose rows live elsewhere, then headings with nothing under them.
  const rows = kept.filter((line, i) => !line.startsWith("|") || kept[i - 1]?.startsWith("|") || kept[i + 1]?.startsWith("|"));
  const body = rows.filter((line, i) => !line.startsWith("\n") || (rows[i + 1] && !rows[i + 1].startsWith("\n")));

  const notesFile = path.join(root, "content/notes", `${id}.md`);
  const notes = fs.existsSync(notesFile)
    ? fs.readFileSync(notesFile, "utf8").split("\n").slice(1).join("\n").trim() : "";
  const text = [`# ${title}`, notes && `## Core notes\n\n${notes}`, `## From the website lesson\n${body.join("\n")}`]
    .filter(Boolean).join("\n\n") + "\n";
  fs.writeFileSync(path.join(root, "content/lessons", `${id}.md`), text);
  console.log(`${id}: ${text.length} characters`);
}
