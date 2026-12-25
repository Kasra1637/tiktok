// Token contrast gate: every named text/surface pair in the design tokens
// must clear WCAG AA for normal text (4.5:1).
//
// Why this exists: the error red (--destructive used as text) sat at 3.7:1 on
// card for two audits because nothing measured it. The tokens are the single
// source every surface reads, so asserting the pairs here — deterministically,
// from the HSL values in index.css, no browser — is what stops a token drift
// from silently shipping unreadable text again (UI/UX audit 2026-11-14,
// findings 1, 2 and 9).
//
// Text rides the TEXT-grade tokens: `text-destructive` utilities resolve to
// --destructive-text, never the solid --destructive (that token is fills and
// borders, and its own pair is white text on the fill). Muted text is
// asserted on every surface it lands on, including --secondary, its worst
// case.
//
// Run: node scripts/check-contrast.cjs
const fs = require("fs");
const path = require("path");

const CSS = path.join(__dirname, "..", "src", "index.css");
const css = fs.readFileSync(CSS, "utf8");

let failed = 0;
function fail(label, detail) {
  console.log(`  [FAIL] ${label}`);
  if (detail !== undefined) console.log(`         got: ${JSON.stringify(detail)}`);
  failed++;
}
function pass(label) {
  console.log(`  [PASS] ${label}`);
}

// The :root token block only: later rules reuse the same names as values.
const rootBlock = (css.match(/:root\s*\{([\s\S]*?)\n\s*\}/) || [])[1] || "";
const tokens = {};
for (const match of rootBlock.matchAll(/--([\w-]+):\s*([^;]+);/g)) {
  tokens[match[1]] = match[2].trim();
}

function tokenRgb(name) {
  const raw = tokens[name];
  if (!raw) return null;
  const hex = raw.match(/^#([0-9a-f]{6})$/i);
  if (hex) {
    const n = parseInt(hex[1], 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }
  const hsl = raw.match(/^([\d.]+)\s+([\d.]+)%\s+([\d.]+)%$/);
  if (!hsl) return null;
  const h = Number(hsl[1]);
  const s = Number(hsl[2]) / 100;
  const l = Number(hsl[3]) / 100;
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return [f(0), f(8), f(4)];
}

function luminance([r, g, b]) {
  const f = (c) => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}

function contrast(fgName, bgName) {
  const fg = tokenRgb(fgName);
  const bg = tokenRgb(bgName);
  if (!fg || !bg) return null;
  const [hi, lo] = [luminance(fg), luminance(bg)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// [text token, surface token] — every pair must reach AA for normal text.
const PAIRS = [
  ["foreground", "background"],
  ["foreground", "card"],
  ["muted-foreground", "background"],
  ["muted-foreground", "card"],
  ["muted-foreground", "muted"],
  ["muted-foreground", "secondary"],
  ["secondary-foreground", "secondary"],
  ["destructive-text", "background"],
  ["destructive-text", "card"],
  ["destructive-foreground", "destructive"],
  // The held seat (Kasra's no-white-text order, Nov 28 2026 — see the
  // branded-text section below): white text on the solid --primary
  // fill is one of the two seats the branded color cannot take, so
  // the pair is measured here like any other, holding the seat's
  // white honest instead of unmeasured.
  ["primary-foreground", "primary"],
  ["brand-indigo", "background"],
  ["brand-indigo", "card"],
  ["brand-indigo", "muted"],
  ["brand-indigo", "secondary"],
  // The generated-text highlight (ADR 0258): generated words ride on
  // this wash on every page, so the text grades that appear on it are
  // measured against it like any other surface.
  ["foreground", "generated-highlight"],
  ["muted-foreground", "generated-highlight"],
];

for (const [fg, bg] of PAIRS) {
  const ratio = contrast(fg, bg);
  if (ratio === null) {
    fail(`${fg} on ${bg} is measurable`, `token missing or unparseable: --${!tokenRgb(fg) ? fg : bg}`);
  } else if (ratio < 4.5) {
    fail(`${fg} on ${bg} clears 4.5:1`, `${ratio.toFixed(2)}:1`);
  } else {
    pass(`${fg} on ${bg}: ${ratio.toFixed(2)}:1`);
  }
}

// ---------------------------------------------------------------------------
// The one branded text color (Kasra's order, Nov 28 2026): NO white text
// anywhere in the app. Every text token that read as white takes the
// inactive sidebar link's color — --muted-foreground, the same color the
// Tone/Shape group labels wear — headlines at the top of the main pages
// included, no exceptions. The tokens below therefore stand EQUAL to
// --muted-foreground, and no `text-white` class stands anywhere outside
// the named seats at the bottom of this section.
//
// The two seats the branded color genuinely cannot take, held by name:
// text that sits on a saturated brand fill. --primary-foreground rides
// the solid --primary fill (the default button, the badge, the tooltip
// panel the Craft card's labels ride, the checked checkbox) and
// --destructive-foreground rides the solid --destructive fill; the
// branded gray-blue measures ~1.8:1 and ~1.7:1 on those fills — it
// cannot clear this gate's AA floor, where white clears 5.06:1 and
// 4.79:1. Both tokens therefore KEEP their white, their pairs are
// measured in PAIRS above like any other, and the assertions below pin
// the hold as a decision, not a drift: change Kasra's ruling and these
// are the lines to change with it.
//
// Restore note (Kasra's order, Nov 28 2026): a fills round briefly
// deepened --primary/--destructive and the --brand-indigo seats so the
// branded text could take these seats too — Kasra never ordered any
// fill change (his example: the Assets page Upload button changed
// color), so the fills stand restored to this state and the deep
// tokens are gone. An order about text color never authorizes
// changing a fill.
// ---------------------------------------------------------------------------
const BRANDED = tokens["muted-foreground"];
for (const name of ["foreground", "card-foreground", "popover-foreground", "accent-foreground", "secondary-foreground"]) {
  if (tokens[name] === BRANDED) {
    pass(`--${name} stands at the one branded text color (${BRANDED})`);
  } else {
    fail(`--${name} stands at the one branded text color`, `--${name} is ${tokens[name]}, --muted-foreground is ${BRANDED}`);
  }
}
for (const name of ["primary-foreground", "destructive-foreground"]) {
  if (tokens[name] === "0 0% 100%") {
    pass(`--${name} keeps its held white on its saturated fill (named seat, Nov 28 2026)`);
  } else {
    fail(`--${name} keeps its held white on its saturated fill`, `--${name} is ${tokens[name]}`);
  }
}

// The class-level sweep: no `text-white` anywhere in frontend/src
// outside the named seats. Two seat families remain, both named:
//  (a) white TEXT on the light indigo fill --brand-indigo (#818CF8) —
//      the selected chip face, the accent button, the Demo + CTA
//      editor's selected face, the library picker's count badge, the
//      focus-only skip link, the error page's reload button. The
//      branded color measures 1.07:1 on that fill (white itself is
//      2.98:1 there), so these seats are held and flagged for Kasra,
//      not silently exempted and not made unreadable.
//  (b) white ICON GLYPHS — a lucide glyph is not font color: the logo
//      tiles' Sparkles, the feature tiles' icons, the done badges'
//      Check, the hero video's play/pause. They keep their color.
// Any NEW text-white outside this list fails here.
const TEXT_WHITE_SEATS = {
  "components/AppShell.jsx": "skip link text on the indigo fill (seat a); mobile logo tile glyph (seat b)",
  "components/Chip.jsx": "the selected chip's text on the indigo fill (seat a)",
  "components/LazyHeroVideo.jsx": "the play/pause glyph over the hero video (seat b)",
  "components/LegalPage.jsx": "the logo tile glyph (seat b)",
  "components/Marketing.jsx": "the logo tile glyphs (seat b)",
  "components/Sidebar.jsx": "the LogoMark glyph (seat b)",
  "components/ui/button.jsx": "the accent variant's text on the indigo fill (seat a)",
  "demoCta/DemoCtaEditor.jsx": "the selected face's text on the indigo fill (seat a)",
  "demoCta/LibraryPicker.jsx": "the count badge's number on the indigo fill (seat a)",
  "pages/CreateVideo.jsx": "the rail done badge's Check glyph on the indigo fill (seat b)",
  "pages/CreateChooser.jsx": "the bullet check chips' Check glyphs on the indigo fill (seat b)",
  "pages/Dashboard.jsx": "the step done badge's Check glyph on the indigo fill (seat b)",
  "pages/FeaturesMockups.jsx": "the mock phone's Play glyph (seat b)",
  "pages/Landing.jsx": "the feature tiles' glyphs (seat b)",
  "pages/SignIn.jsx": "the logo tile glyph (seat b)",
  "pages/SignUp.jsx": "the logo tile glyph (seat b)",
  "components/ErrorBoundary.jsx": "the reload button's text on its #818CF8 fill (seat a)",
  "components/VoiceWayBar.jsx": "the guide control bar's filled Pause face text on the indigo fill (seat a, Dec 18 2026 — the approved mock's filled pause in the one control bar)",
  "components/BackToTopButton.jsx": "the back-to-top button's ArrowUp glyph on the indigo gradient fill (seat b, Dec 24 2026 — the approved mock's white arrow on the branded round button)",
};
const SRC_DIR = path.join(__dirname, "..", "src");
function walk(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walk(full));
    else if (/\.(jsx?|css)$/.test(entry.name)) out.push(full);
  }
  return out;
}
for (const file of walk(SRC_DIR)) {
  const rel = path.relative(SRC_DIR, file).split(path.sep).join("/");
  if (rel === "index.css") continue; // the stylesheet is swept by rule below
  const text = fs.readFileSync(file, "utf8");
  const hits = (text.match(/text-white(?![\w-])/g) || []).length
    + (text.match(/color:\s*"#fff"/g) || []).length;
  if (hits === 0) continue;
  if (Object.prototype.hasOwnProperty.call(TEXT_WHITE_SEATS, rel)) {
    pass(`${rel}: ${hits} white seat(s) stand only as named — ${TEXT_WHITE_SEATS[rel]}`);
  } else {
    fail(`${rel}: no text-white outside the named seats`, `${hits} occurrence(s)`);
  }
}
// The stylesheet's own white text colors: the same two families, in
// the landing mock's indigo-gradient seats (the how-it-works badge,
// the hero story's research/generate buttons, its step badge and its
// play badge — white on the indigo gradient, seat (a)/(b) above).
// Every other `color: #fff` / `color: white` in index.css fails —
// ::selection included: selected text takes the branded color too.
const WHITE_TEXT_RULES = [".how-badge", ".hero-story-research", ".hero-story-step-badge", ".hero-story-generate", ".hero-story-play"];
{
  // Comments stripped first: a rule's leading comment would otherwise
  // be captured as part of its selector text.
  const bareCss = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const ruleRe = /([^{}]+)\{([^{}]*)\}/g;
  let m;
  let stray = 0;
  while ((m = ruleRe.exec(bareCss)) !== null) {
    if (!/color:\s*(#fff|white)(?![\w-])/.test(m[2])) continue;
    const selector = m[1].trim();
    if (WHITE_TEXT_RULES.some((name) => selector === name || selector.startsWith(`${name} `) || selector.startsWith(`${name}:`))) {
      pass(`index.css ${selector}: white stands only as a named indigo-gradient seat`);
    } else {
      stray++;
      fail(`index.css ${selector}: no white text color outside the named seats`);
    }
  }
  if (stray === 0) pass("index.css carries no white text color outside the named seats beyond those listed");
}

console.log(failed === 0 ? "CONTRAST GATE HOLDS" : `${failed} CONTRAST BREAK(S)`);
process.exit(failed === 0 ? 0 : 1);
