#!/usr/bin/env node
// build_comp.mjs: turn a checked remake plan, the page captures and the narration words into a HyperFrames
// project (one index.html and one sub-composition file for each visual). Node only, no packages.
//
//   node build_comp.mjs --plan saves/remake_plan.json --words prior/narration_words.json \
//        --audio comp-src/narration.wav --duration 31.4 --outdir comp --gsap vendor/gsap.min.js \
//        [--video prior/narration.mp4] [--captures prior/captures.json] [--captures-dir prior/captures] \
//        [--layout prior/breakdown.json] [--beat-starts work/beat_starts.json] [--script prior/script.md] \
//        [--presenter-focus-y 20] [--fullframe-zoom 1] [--presenter-handles yes] \
//        [--looks work/looks.json] [--names work/names.json] [--theme work/theme.json] \
//        [--receipt saves/comp_receipt.json]
//
// The look of the paper page comes from --theme, a small JSON file {"accent":"4C7FEA","paper":"F3F2EE",
// "ink":"14181F","font":"Helvetica Neue"} (every key optional, those are the defaults). It is read and checked
// here: three colours of six hex digits and a plain font family name, and no other key. The four values are
// never passed on a command line. For old callers --accent, --paper, --ink and --font still work, but not
// together with --theme.
//
// --outdir is deleted and built again, so it is checked first: it may not be the work folder, may not be or
// lie inside prior, saves, inputs or ref, and may not hold any input file. It must be missing, empty, or a
// folder this script built before (it leaves a marker file, .build_comp.json, in every project it writes).
//
// What it builds, for each visual of the plan:
//   fullframe_presenter    the narration video fills the frame
//   split_presenter_media  a page card above the presenter card (a 2 px accent border; 8 square
//                         selection handles only with --presenter-handles yes)
//   media_only             a page card on its own; a plan label adds a "No. N" pill and the item's name
//   illustration_only      a 5 by 5 grid of names
// --captures-dir says where the page pictures are now, when the receipt names them somewhere else.
// Captions come from the plan's caption cues. Every word of every cue is from our own script. Each cue is
// moved onto the moment the narration says its words (from --words), and the plan's pill word gets the pill.
//
// Page card maths (the same as the e-page-scroll effect): the page picture is scaled to the card width, and
// the window shows it scrolled so that the picture fraction from_y passes the card top at the start and
// to_y at the end, while it zooms from zoom[0] to zoom[1] about the top centre. In HTML, so it renders in
// one pass.
//
// The plan's times are the reference's. They are stretched by duration / plan.duration_s so the
// visuals cover the narration exactly. The presenter video keeps one continuous offset: a visual that starts
// at second T of the reel plays the narration from second T (data-media-start).
// When the narration was recorded before the plan (a presenter clip the person already made), its beats
// are not the reference's beats, and one stretch would put a card on the wrong item. --beat-starts then
// names the narration second at which each beat starts ({"item_1": 7.66, ...}; "hook" is 0 and the last
// beat's end is the narration's end). The plan's times are mapped piece by piece between those moments.
// The presenter card shows the narration video at --presenter-focus-y percent down the picture (default 20: a
// portrait avatar's face sits high). A landscape clip is padded by make_base_reel.py into a strip in the middle
// of the 9:16 frame: --presenter-focus-y 50 puts that strip in the card, and --fullframe-zoom (1 to 4; 3.2 fills
// the frame from a 16:9 strip) enlarges the picture about its middle in a full-frame visual so no black bars show.
// A label name or a grid name must be a word of the narration. A speech tool can mishear a name (Claude heard
// as "cloud"), so with --script the words of our own script count as well: they are ours, and still no word
// of anything else gets onto the screen.
//
// Exit 0 built, 1 the plan cannot be built (a visual with no page, a bad scroll window), 2 bad input.
// No text of the plan, the words or a page ever reaches a script as code: it is escaped into the markup, and
// the only script in a page is the timeline. The project passes b-hyperframes's check_local.py.
import fs from "node:fs";
import path from "node:path";

const W = 1080;
const H = 1920;
const ORDINALS = ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
const BAR_H = 36;
const DEFAULT_BOX = {
  media_card_split: { x: 0.087, y: 0.133, w: 0.826, h: 0.375 },
  media_card_full: { x: 0.05, y: 0.14, w: 0.91, h: 0.54 },
  presenter_card: { x: 0.1, y: 0.698, w: 0.8, h: 0.325 },
};
const DEFAULT_CAPTION_Y = { split: 0.55, media_only: 0.73, fullframe: 0.72 };
const DEFAULT_LOOK = { from_y: 0.02, to_y: 0.08, zoom: [1.0, 1.08] };

class Refusal extends Error {
  constructor(message, code) {
    super(message);
    this.code = code;
  }
}
const bad = (m) => new Refusal(m, 2);
const cannot = (m) => new Refusal(m, 1);

// ---- small helpers ----------------------------------------------------------------------------------------

const r2 = (n) => Math.round(n * 100) / 100;
const r3 = (n) => Math.round(n * 1000) / 1000;
const esc = (s) =>
  String(s).replace(/[&<>"'`]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;" })[c]);
const norm = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "");

function parseArgs(argv) {
  const known = new Set(["plan", "words", "audio", "duration", "outdir", "gsap", "video", "captures", "layout", "looks",
    "names", "theme", "accent", "paper", "ink", "font", "receipt", "captures-dir", "beat-starts", "script", "presenter-focus-y", "fullframe-zoom", "presenter-handles"]);
  const out = {};
  for (let i = 0; i < argv.length; i += 2) {
    const k = argv[i];
    if (!k.startsWith("--") || !known.has(k.slice(2)) || i + 1 >= argv.length) throw bad(`unknown or incomplete option ${String(k).slice(0, 30)}`);
    out[k.slice(2)] = argv[i + 1];
  }
  for (const need of ["plan", "words", "audio", "duration", "outdir", "gsap"]) if (!out[need]) throw bad(`--${need} is required`);
  return out;
}

const CWD = fs.realpathSync(process.cwd());

function inside(p) {
  const abs = path.resolve(p);
  const rel = path.relative(CWD, abs);
  if (rel.startsWith("..") || path.isAbsolute(rel)) throw bad(`${path.basename(p)} is outside the work folder`);
  let at = CWD;
  for (const part of rel.split(path.sep).filter(Boolean)) {
    at = path.join(at, part);
    if (fs.existsSync(at) && fs.lstatSync(at).isSymbolicLink()) throw bad(`${rel} passes through a symbolic link`);
  }
  return abs;
}

function readJson(p, what) {
  try {
    return JSON.parse(fs.readFileSync(inside(p), "utf8"));
  } catch (e) {
    if (e instanceof Refusal) throw e;
    throw bad(`${what} could not be read as JSON`);
  }
}

function hex(v, what, fallback) {
  if (v === undefined) return fallback;
  if (typeof v !== "string" || !/^#?[0-9A-Fa-f]{6}$/.test(v)) throw bad(`${what} must be six hex digits`);
  return "#" + v.replace("#", "").toUpperCase();
}

function pngSize(file) {
  const b = fs.readFileSync(file);
  if (b.length < 24 || b.toString("latin1", 1, 4) !== "PNG") throw bad(`${path.basename(file)} is not a PNG file`);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}

function copyTo(src, ...dests) {
  for (const d of dests) {
    fs.mkdirSync(path.dirname(d), { recursive: true });
    fs.copyFileSync(src, d);
  }
}

// ---- the plan, the narration and the optional files -------------------------------------------------------

function loadAll(a) {
  const plan = readJson(a.plan, "the plan");
  if (!plan || !Array.isArray(plan.visuals) || !plan.visuals.length || !(plan.duration_s > 0)) throw bad("the plan has no visuals");
  const words = readJson(a.words, "the narration words");
  if (!Array.isArray(words) || !words.length) throw bad("the narration words list is empty");
  for (const w of words) if (typeof w.text !== "string" || !Number.isFinite(w.start) || !Number.isFinite(w.end)) throw bad("a narration word has no text or time");
  const duration = Number(a.duration);
  if (!Number.isFinite(duration) || duration < 3 || duration > 180) throw bad("--duration must be 3 to 180 seconds");
  const layoutDoc = a.layout ? readJson(a.layout, "the layout file") : {};
  const layout = (layoutDoc && layoutDoc.layout) || layoutDoc || {};
  const looks = a.looks ? readJson(a.looks, "the looks file") : {};
  const names = a.names ? readJson(a.names, "the names file") : {};
  const captures = a.captures ? readJson(a.captures, "the capture receipt") : { pages: [] };
  const pages = new Map();
  for (const p of captures.pages || []) {
    if (typeof p.id === "string" && typeof p.file === "string") pages.set(p.id, p);
  }
  if (a.video && plan.presenter !== "yes") throw bad("--video is for a plan with presenter yes");
  const beatStarts = a["beat-starts"] ? readJson(a["beat-starts"], "the beat starts file") : null;
  return { plan, words, duration, layout, looks, names, pages, capturesDir: a["captures-dir"] || null, beatStarts };
}

function boxOf(layout, key) {
  const b = layout[key] || DEFAULT_BOX[key];
  const px = { x: Math.round(b.x * W), y: Math.round(b.y * H), w: Math.round(b.w * W), h: Math.round(b.h * H) };
  if (key === "presenter_card") px.h = Math.min(px.h, 1900 - px.y); // keep the bottom edge of the card on screen
  return px;
}

// Narration timing for caption cues: find the cue's words in the narration near the planned moment.
function matchCue(words, cue, target, lo, hi) {
  const want = cue.words.map(norm);
  let best = null;
  for (let i = 0; i < words.length; i++) {
    if (norm(words[i].text) !== want[0]) continue;
    const d = Math.abs(words[i].start - target);
    if (d > 1.5) continue;
    let n = 1;
    while (n < want.length && words[i + n] && norm(words[i + n].text) === want[n]) n++;
    const score = (n === want.length ? 0 : 10) + d; // a full match beats a first-word match
    if (!best || score < best.score) best = { i, n, score };
  }
  if (!best) return { t: target, times: cue.words.map((_, k) => target + k * 0.14), matched: false };
  const t = Math.min(Math.max(words[best.i].start, lo), hi);
  const times = cue.words.map((_, k) => (k < best.n ? words[best.i + k].start : t + k * 0.14));
  return { t, times: times.map((x, k) => Math.max(x, k ? t + 0.05 : t)), matched: best.n === want.length };
}

// ---- styles shared by every page --------------------------------------------------------------------------

function fontFace(font) {
  const families = [font];
  if (font !== "Helvetica") families.push("Helvetica");
  const src = [...families.map((f) => `local("${f}")`), 'local("Arial")'].join(", ");
  return `@font-face { font-family: "${font}"; src: ${src}; }`;
}

function baseCss(id, o) {
  return `
  ${fontFace(o.font)}
  #${id} { position:absolute; left:0; top:0; width:${W}px; height:${H}px; font-family:"${o.font}", sans-serif; color:${o.ink}; overflow:hidden; }
  #${id} .win { position:absolute; background:#fff; border-radius:18px; overflow:hidden; box-shadow:0 18px 50px rgba(30,36,48,0.18), 0 0 0 1px #D3D2CC; }
  #${id} .bar { position:absolute; left:0; right:0; top:0; height:${BAR_H}px; background:#ECEBE6; border-bottom:1px solid #D3D2CC; }
  #${id} .dot { position:absolute; top:12px; width:12px; height:12px; border-radius:6px; }
  #${id} .urlpill { position:absolute; top:6px; left:84px; right:18px; height:24px; border-radius:12px; background:#fff; border:1px solid #D3D2CC; font-family:monospace; font-size:15px; line-height:24px; padding:0 12px; color:#4A5260; white-space:nowrap; overflow:hidden; }
  #${id} .body { position:absolute; left:0; right:0; bottom:0; top:${BAR_H}px; overflow:hidden; background:#fff; }
  #${id} .pgzoom, #${id} .pgscroll { position:absolute; left:0; top:0; }
  #${id} .pgimg { position:absolute; left:0; top:0; display:block; background:#fff; }
  #${id} .hl { position:absolute; border:2px solid ${o.accent}; border-radius:6px; background:rgba(76,127,234,0.14); opacity:0; box-sizing:border-box; }
  #${id} .pres { position:absolute; border:2px solid ${o.accent}; background:#14181F; box-sizing:border-box; }
  #${id} .pvid { position:absolute; left:0; top:0; right:0; bottom:0; overflow:hidden; }
  #${id} .pvid video, #${id} .fvid { position:absolute; left:0; top:0; width:100%; height:100%; object-fit:cover; object-position:50% ${o.presFocusY}%; display:block; }
  #${id} .fvid { object-position:50% 50%; transform:scale(${o.fullZoom}); transform-origin:50% 50%; }
${o.presenterHandles ? `  #${id} .handle { position:absolute; width:16px; height:16px; background:#fff; border:2px solid ${o.accent}; box-sizing:border-box; margin-left:-8px; margin-top:-8px; }
` : ""}  #${id} .cap { position:absolute; left:0; width:${W}px; height:0; display:flex; justify-content:center; align-items:center; }
  #${id} .cue { position:absolute; display:flex; align-items:center; justify-content:center; white-space:nowrap; font-weight:800; letter-spacing:-0.02em; opacity:0; }
  #${id} .cue.white { color:#fff; text-shadow:0 4px 24px rgba(0,0,0,0.45); }
  #${id} .w { display:inline-block; opacity:0; line-height:1.3; margin:0 0.14em; }
  #${id} .w.pill { background:${o.accent}; color:#fff; padding:0.04em 0.3em 0.1em; border-radius:16px; text-shadow:none; }
  #${id} .ord { position:absolute; height:68px; border-radius:16px; background:${o.accent}; color:#fff; font-weight:800; font-size:48px; line-height:68px; text-align:center; padding:0 34px; white-space:nowrap; }
  #${id} .itemname { position:absolute; left:0; width:${W}px; text-align:center; font-weight:800; font-size:76px; letter-spacing:-0.02em; color:${o.ink}; line-height:1; white-space:nowrap; }
  #${id} .chip { position:absolute; display:flex; align-items:center; justify-content:center; text-align:center; background:#fff; border:1px solid #D3D2CC; border-radius:18px; font-weight:800; letter-spacing:-0.02em; line-height:1.1; padding:0 8px; box-sizing:border-box; color:${o.ink}; box-shadow:0 6px 16px rgba(30,36,48,0.08); opacity:0; overflow:hidden; }
`;
}

// ---- the parts of a visual ---------------------------------------------------------------------------------

function windowChrome(id, rect, urlText, inner) {
  return `<div class="win" id="${id}-card" style="left:${rect.x}px;top:${rect.y}px;width:${rect.w}px;height:${rect.h}px;">
    <div class="bar"><span class="dot" style="left:14px;background:#FF5F57"></span><span class="dot" style="left:34px;background:#FEBC2E"></span><span class="dot" style="left:54px;background:#28C840"></span><div class="urlpill">${esc(urlText)}</div></div>
    <div class="body">${inner}</div>
  </div>`;
}

function pageCard(id, rect, v, dur, cueTimes, ctx, info) {
  const page = ctx.pages.get(v.id);
  if (!page) throw cannot(`visual ${v.id} is a page card but the capture receipt has no page with that id`);
  const png = inside(ctx.capturesDir ? path.join(ctx.capturesDir, path.basename(page.file)) : page.file);
  if (!fs.existsSync(png)) throw cannot(`visual ${v.id}: the page picture ${page.file} is missing`);
  const size = pngSize(png);
  const look = { ...DEFAULT_LOOK, ...(ctx.looks[v.id] || {}) };
  const zoom = Array.isArray(look.zoom) ? look.zoom : DEFAULT_LOOK.zoom;
  if (![look.from_y, look.to_y, ...zoom].every(Number.isFinite) || look.from_y < 0 || look.to_y < 0 || look.to_y >= 1 || zoom.some((z) => z < 1 || z > 2)) {
    throw cannot(`visual ${v.id}: the scroll window needs from_y and to_y from 0 to under 1, and a zoom from 1 to 2`);
  }
  const k = rect.w / size.w;
  const imgH = size.h * k;
  const bodyH = rect.h - BAR_H;
  if (Math.max(look.from_y, look.to_y) * imgH + bodyH > imgH + 0.5) {
    throw cannot(`visual ${v.id}: the window scrolls past the bottom of the page picture; lower to_y`);
  }
  const file = `${v.id.toLowerCase()}.png`;
  info.copies.push([png, file]);
  let boxes = "";
  let btl = "";
  if (look.highlight) {
    const h = look.highlight;
    if (![h.x, h.y, h.w, h.h].every((n) => Number.isFinite(n) && n >= 0 && n <= 1)) throw cannot(`visual ${v.id}: the highlight box is four fractions from 0 to 1`);
    const cue = Number.isInteger(h.cue) && cueTimes[h.cue] !== undefined ? cueTimes[h.cue] : 0;
    const t0 = r2(cue + (Number.isFinite(h.at) ? h.at : 0));
    boxes = `<div class="hl" id="${id}-hl" style="left:${r2(h.x * rect.w)}px;top:${r2(h.y * imgH)}px;width:${r2(h.w * rect.w)}px;height:${r2(h.h * imgH)}px"></div>`;
    btl = `tl.fromTo("#${id}-hl", { scaleX: 0, opacity: 0 }, { scaleX: 1, opacity: 1, duration: 0.6, ease: "power2.out", transformOrigin: "0% 50%" }, ${t0});\n`;
  }
  const inner = `<div class="pgzoom" id="${id}-zoom" style="width:${rect.w}px;height:${r2(imgH)}px"><div class="pgscroll" id="${id}-scroll" style="width:${rect.w}px;height:${r2(imgH)}px"><img class="pgimg" src="assets/${file}" width="${rect.w}" height="${r2(imgH)}" alt="">${boxes}</div></div>`;
  const tl =
    `tl.fromTo("#${id}-scroll", { y: ${r2(-look.from_y * imgH)} }, { y: ${r2(-look.to_y * imgH)}, duration: ${dur}, ease: "none" }, 0);\n` +
    `tl.fromTo("#${id}-zoom", { scale: ${zoom[0]} }, { scale: ${zoom[1]}, duration: ${dur}, ease: "none", transformOrigin: "50% 0%" }, 0);\n` + btl;
  const url = String(page.url || "").replace(/^https?:\/\//, "").slice(0, 70);
  return { html: windowChrome(id, rect, url, inner), tl, bottom: rect.y + rect.h };
}

function presenterCard(id, rect, start, dur, withHandles) {
  const pts = [[0, 0], [0.5, 0], [1, 0], [0, 0.5], [1, 0.5], [0, 1], [0.5, 1], [1, 1]];
  // the eight editor handles look like an editing mistake on a finished video: drawn only when asked for
  const handles = !withHandles ? "" : pts.map(([fx, fy]) => `<span class="handle" style="left:${r2(fx * 100)}%;top:${r2(fy * 100)}%"></span>`).join("");
  return `<div class="pres" id="${id}-pres" style="left:${rect.x}px;top:${rect.y}px;width:${rect.w}px;height:${rect.h}px;">
    <div class="pvid"><video id="${id}-pvid" src="assets/presenter.mp4" data-start="0" data-duration="${r2(dur)}" data-media-start="${r2(start)}" data-track-index="2" muted playsinline></video></div>
    ${handles}
  </div>`;
}

function captionFont(cue) {
  const chars = cue.words.join(" ").length;
  const em = chars * 0.6 + 0.6 + (cue.pill ? 0.7 : 0);
  return Math.max(60, Math.min(112, Math.floor(960 / em)));
}

function captions(id, cues, centerY, white) {
  let html = "";
  let tl = "";
  cues.forEach((c, i) => {
    const words = c.words
      .map((w, k) => `<span class="w${c.pill === w ? " pill" : ""}" id="${id}-c${i}w${k}">${esc(w)}</span>`)
      .join("");
    html += `<div class="cap" style="top:${centerY}px"><div class="cue${white ? " white" : ""}" id="${id}-c${i}" style="font-size:${captionFont(c)}px">${words}</div></div>\n`;
    tl += `tl.set("#${id}-c${i}", { opacity: 1 }, ${r2(c.local)});\n`;
    c.times.forEach((t, k) => {
      tl += `tl.fromTo("#${id}-c${i}w${k}", { opacity: 0, scale: 0.85 }, { opacity: 1, scale: 1, duration: 0.16, ease: "power2.out" }, ${r2(t)});\n`;
    });
    if (i + 1 < cues.length) tl += `tl.set("#${id}-c${i}", { opacity: 0 }, ${r2(cues[i + 1].local)});\n`;
  });
  return { html, tl };
}

function nameGrid(id, names, dur) {
  const CW = 192, CH = 108, GAP = 10;
  const gx = Math.round((W - (5 * CW + 4 * GAP)) / 2);
  const gy = 520;
  const step = Math.min(0.09, Math.max(0.02, (dur - 0.6) / names.length));
  let chips = "";
  let tl = `tl.fromTo("#${id}-grid", { opacity: 0 }, { opacity: 1, duration: 0.12, ease: "none" }, 0);\n`;
  names.forEach((name, i) => {
    const parts = name.split("-");
    const longest = Math.max(...parts.map((p, j) => p.length + (j < parts.length - 1 ? 1 : 0)));
    const size = Math.max(16, Math.min(30, Math.floor((CW - 18) / (longest * 0.6))));
    chips += `<div class="chip" id="${id}-chip${i}" style="left:${gx + (i % 5) * (CW + GAP)}px;top:${gy + Math.floor(i / 5) * (CH + GAP)}px;width:${CW}px;height:${CH}px;font-size:${size}px">${esc(name)}</div>`;
    tl += `tl.fromTo("#${id}-chip${i}", { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1, duration: 0.14, ease: "back.out(1.8)", transformOrigin: "50% 50%" }, ${r2(0.1 + i * step)});\n`;
  });
  return { html: `<div id="${id}-grid" style="position:absolute;left:0;top:0;width:${W}px;height:${H}px;">${chips}</div>`, tl };
}

// ---- one visual -------------------------------------------------------------------------------------------

function buildVisual(v, ctx, o, info) {
  const id = v.id.toLowerCase();
  const dur = r2(v.end - v.start);
  // the first visual is already on screen at second 0: its cards must not start half-drawn (frame 0 is the cover)
  const cardIn = (at) => v.start < 0.05 ? "" : `tl.fromTo("#${id}-card", { opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1, duration: 0.22, ease: "power2.out", transformOrigin: "50% 50%" }, ${at});\n`;
  const cy = (kind) => Math.round((ctx.layout.caption_center_y || DEFAULT_CAPTION_Y)[kind] * H);

  // caption cues moved onto the narration, in time order
  const cues = [];
  let last = v.start - 0.05;
  for (const c of [...v.caption_cues].sort((p, q) => p.t - q.t)) {
    const m = matchCue(ctx.words, c, v.start + (c.t - v.plan_start) * v.scale, v.start, v.end - 0.1);
    const t = Math.max(m.t, last + 0.05);
    last = t;
    cues.push({ words: c.words, pill: c.pill, local: t - v.start, times: m.times.map((x) => Math.max(x, t) - v.start) });
    info.cues += 1;
    if (!m.matched) info.cuesUnmatched += 1;
  }

  let html = "";
  let tl = "";
  let kind = "media_only";
  let white = false;
  let hasPresenter = false;
  const need = () => {
    if (!o.hasVideo) throw cannot(`visual ${v.id} (${v.shot_type}) needs the presenter video; pass --video`);
  };
  if (v.shot_type === "fullframe_presenter") {
    need();
    kind = "fullframe";
    white = true;
    hasPresenter = true;
    html += `<div id="${id}-card" style="position:absolute;left:0;top:0;width:${W}px;height:${H}px;"><video id="${id}-fvid" class="fvid" src="assets/presenter.mp4" data-start="0" data-duration="${dur}" data-media-start="${r2(v.start)}" data-track-index="2" muted playsinline></video></div>`;
    tl += `tl.fromTo("#${id}-card", { scale: 1 }, { scale: 1.05, duration: ${dur}, ease: "none", transformOrigin: "50% 40%" }, 0);\n`;
  } else if (v.shot_type === "split_presenter_media") {
    need();
    kind = "split";
    hasPresenter = true;
    const pc = pageCard(id, boxOf(ctx.layout, "media_card_split"), v, dur, cues.map((c) => c.local), ctx, info);
    html += pc.html + presenterCard(id, boxOf(ctx.layout, "presenter_card"), v.start, dur, o.presenterHandles);
    tl += cardIn(0) + pc.tl;
    if (!info.lastHadPresenter && v.start >= 0.05) tl += `tl.fromTo("#${id}-pres", { y: 420 }, { y: 0, duration: 0.35, ease: "power3.out" }, 0);\n`;
  } else if (v.shot_type === "media_only") {
    const box = boxOf(ctx.layout, "media_card_full");
    const pc = pageCard(id, box, v, dur, cues.map((c) => c.local), ctx, info);
    html += pc.html;
    tl += cardIn(0) + pc.tl;
    if (v.label) {
      const n = ORDINALS.indexOf(v.label.ordinal) + 1;
      if (n < 1) throw cannot(`visual ${v.id}: the label ordinal is not one of One to Ten`);
      const nameWords = labelName(v, ctx);
      const pillTop = Math.max(24, box.y - 68 - 28);
      html += `<div class="ord" id="${id}-ord" style="left:${Math.round(W / 2 - 80)}px;top:${pillTop}px;min-width:160px">No. ${n}</div>\n`;
      html += `<div class="itemname" id="${id}-name" style="top:${pc.bottom + 50}px">${esc(nameWords)}</div>\n`;
      tl += `tl.fromTo("#${id}-ord", { opacity: 0, x: -140 }, { opacity: 1, x: 0, duration: 0.2, ease: "power3.out" }, 0.08);\n`;
      tl += `tl.fromTo("#${id}-name", { opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1, duration: 0.18, ease: "power2.out" }, 0.3);\n`;
      info.labels += 1;
    }
  } else if (v.shot_type === "illustration_only") {
    const list = ctx.names[v.id];
    if (!Array.isArray(list) || !list.length || list.length > 25 || !list.every((s) => typeof s === "string" && /^[A-Za-z0-9][A-Za-z0-9-]{0,29}$/.test(s))) {
      throw cannot(`visual ${v.id} is a name grid: --names needs "${v.id}": [up to 25 names] (letters, digits, hyphens)`);
    }
    for (const nm of list) {
      if (!norm(nm).length || !ctx.spoken.has(norm(nm))) throw cannot(`visual ${v.id}: the grid name "${nm}" is not a word of the narration`);
    }
    const g = nameGrid(id, list, dur);
    html += g.html;
    tl += g.tl;
    info.grid = true;
  } else {
    throw cannot(`visual ${v.id}: this builder does not make ${v.shot_type}`);
  }

  if (cues.length) {
    const c = captions(id, cues, cy(kind), white);
    html += c.html;
    tl += c.tl;
  }
  info.lastHadPresenter = hasPresenter;
  const text = `<template>
  <style>${baseCss(id, o)}</style>
  <div id="${id}" data-composition-id="${id}" data-width="${W}" data-height="${H}" data-start="0" data-duration="${dur}">
${html}
  </div>
  <script>
    window.__timelines = window.__timelines || {};
    {
      const tl = gsap.timeline({ paused: true });
${tl}      window.__timelines["${id}"] = tl;
    }
  </script>
</template>
`;
  return { text, dur, hasPresenter, cues: cues.length };
}

// The item's name: the looks file may give it; otherwise the first words spoken at the start of the visual.
function labelName(v, ctx) {
  const given = (ctx.looks[v.id] || {}).label_name;
  if (given !== undefined) {
    if (typeof given !== "string" || !/^[A-Za-z0-9][A-Za-z0-9 '-]{0,60}$/.test(given)) throw cannot(`visual ${v.id}: label_name is plain words`);
    for (const t of given.split(/[ -]+/)) {
      if (norm(t) && !ctx.spoken.has(norm(t))) throw cannot(`visual ${v.id}: the label word "${t}" is not a word of the narration`);
    }
    return given;
  }
  const spoken = ctx.words.filter((w) => w.start >= v.start - 0.05).slice(0, v.label.name_words);
  return spoken.map((w) => w.text.replace(/[^A-Za-z0-9'-]+/g, "")).filter(Boolean).join(" ");
}

// ---- the whole project ------------------------------------------------------------------------------------

function paperPage(o, hosts, audioName) {
  const grid = Math.round(0.05 * W);
  const arc = (cx, cy, rad, a0, a1) => {
    const p = (a) => `${r2(cx + rad * Math.cos(a))},${r2(cy + rad * Math.sin(a))}`;
    return `<path d="M ${p(a0)} A ${rad} ${rad} 0 0 1 ${p(a1)}" fill="none" stroke="rgba(20,24,31,0.12)" stroke-width="2"/>`;
  };
  const svg = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="position:absolute;left:0;top:0">${arc(-80, 380, 760, -0.2, 1.1)}${arc(1160, 1560, 820, Math.PI * 0.75, Math.PI * 1.55)}</svg>`;
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=${W}, height=${H}" />
    <title>Reel</title>
    <script src="gsap.min.js"></script>
    <style>
      ${fontFace(o.font)}
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { margin: 0; width: ${W}px; height: ${H}px; overflow: hidden; background: ${o.paper}; }
      #root { position: relative; width: ${W}px; height: ${H}px; overflow: hidden; background: ${o.paper}; font-family: "${o.font}", sans-serif; }
      #paper { position: absolute; left: 0; top: 0; width: ${W}px; height: ${H}px; background-image: linear-gradient(rgba(20,24,31,0.07) 1px, transparent 1px), linear-gradient(90deg, rgba(20,24,31,0.07) 1px, transparent 1px); background-size: ${grid}px ${grid}px; }
      .clip { position: absolute; left: 0; top: 0; width: ${W}px; height: ${H}px; }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="${o.duration}" data-width="${W}" data-height="${H}">
      <div id="paper"></div>
      ${svg}
${hosts.join("\n")}
      <audio id="vo" src="${audioName}" data-start="0" data-duration="${o.duration}" data-track-index="0" data-volume="1"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      window.__timelines["main"] = gsap.timeline({ paused: true });
    </script>
  </body>
</html>
`;
}

// plan time -> narration time. Without --beat-starts it is one stretch. With it, the plan's beats start at the
// named narration seconds and the times between are stretched evenly inside each piece.
function timeMap(ctx, duration) {
  if (!ctx.beatStarts) return (t) => t * ctx.scale;
  const given = ctx.beatStarts;
  if (!given || typeof given !== "object" || Array.isArray(given)) throw bad("the beat starts file is an object of beat: second");
  const firstOf = new Map();
  for (const v of ctx.plan.visuals) if (!firstOf.has(v.mirrors_beat)) firstOf.set(v.mirrors_beat, v.start_s);
  const points = [[0, 0]];
  for (const [beat, at] of Object.entries(given)) {
    if (!firstOf.has(beat)) throw bad(`the beat starts file names ${String(beat).slice(0, 20)}, which is not a beat of the plan`);
    if (!Number.isFinite(at) || at <= 0 || at >= duration) throw bad(`the start of ${beat} is not inside the narration`);
    if (firstOf.get(beat) > 0) points.push([firstOf.get(beat), at]);
  }
  points.sort((p, q) => p[0] - q[0]);
  points.push([ctx.plan.duration_s, duration]);
  for (let i = 1; i < points.length; i++) {
    if (!(points[i][0] > points[i - 1][0]) || !(points[i][1] > points[i - 1][1])) throw bad("the beat starts must run in the plan's beat order, each later than the one before");
  }
  return (t) => {
    let i = 1;
    while (i < points.length - 1 && t >= points[i][0]) i++;
    const [p0, n0] = points[i - 1];
    const [p1, n1] = points[i];
    return n0 + ((t - p0) / (p1 - p0)) * (n1 - n0);
  };
}

function num(v, what, lo, hi, fallback) {
  if (v === undefined) return fallback;
  const n = Number(v);
  if (!/^[0-9]+(\.[0-9]+)?$/.test(String(v)) || !(n >= lo && n <= hi)) throw bad(`${what} is a number from ${lo} to ${hi}`);
  return n;
}

// an option that is off unless the caller says yes
function yesNo(v, what) {
  if (v === undefined || v === "no") return false;
  if (v === "yes") return true;
  throw bad(`${what} is yes or no`);
}

const THEME_KEYS = ["accent", "paper", "ink", "font"];
const MARKER = ".build_comp.json";
const PROTECTED_TOP = ["prior", "saves", "inputs", "ref"];

// the four look values: from the theme file, or (old callers) from the four options
function themeFrom(a) {
  if (!a.theme) return { src: a, label: (k) => `--${k}` };
  if (THEME_KEYS.some((k) => a[k] !== undefined)) throw bad("give --theme or --accent, --paper, --ink and --font, not both");
  const t = readJson(a.theme, "the theme file");
  if (t === null || typeof t !== "object" || Array.isArray(t)) throw bad("the theme file must be a JSON object");
  for (const k of Object.keys(t)) {
    if (!THEME_KEYS.includes(k)) throw bad(`the theme file has an unknown key (${k.slice(0, 20).replace(/[^\x20-\x7e]/g, "?")})`);
    if (typeof t[k] !== "string") throw bad(`the theme file's ${k} must be text`);
  }
  return { src: t, label: (k) => `the theme file's ${k}` };
}

// --outdir is deleted and rebuilt: refuse anything that is not clearly this script's own build folder
function checkOutdir(outdir, inputs) {
  if (outdir === CWD) throw bad("--outdir may not be the work folder");
  const top = path.relative(CWD, outdir).split(path.sep)[0];
  if (PROTECTED_TOP.includes(top)) throw bad(`--outdir may not be or lie inside ${top}`);
  for (const f of inputs) {
    if (f && (f === outdir || f.startsWith(outdir + path.sep) || outdir.startsWith(f + path.sep))) {
      throw bad("an input or output file is inside --outdir, or --outdir is inside it");
    }
  }
  if (!fs.existsSync(outdir)) return;
  const st = fs.lstatSync(outdir);
  if (st.isSymbolicLink() || !st.isDirectory()) throw bad("--outdir exists and is not a plain folder");
  const names = fs.readdirSync(outdir);
  if (names.length === 0) return;
  let ours = false;
  try {
    ours = fs.lstatSync(path.join(outdir, MARKER)).isFile();
  } catch (e) {
    ours = false;
  }
  if (!ours) throw bad("--outdir already holds files that this script did not build; choose an empty folder or a new name");
}

function main() {
  const a = parseArgs(process.argv.slice(2));
  const theme = themeFrom(a);
  const ctx = loadAll(a);
  const o = {
    accent: hex(theme.src.accent, theme.label("accent"), "#4C7FEA"),
    paper: hex(theme.src.paper, theme.label("paper"), "#F3F2EE"),
    ink: hex(theme.src.ink, theme.label("ink"), "#14181F"),
    font: theme.src.font === undefined ? "Helvetica Neue" : theme.src.font,
    presFocusY: num(a["presenter-focus-y"], "--presenter-focus-y", 0, 100, 20),
    fullZoom: num(a["fullframe-zoom"], "--fullframe-zoom", 1, 4, 1),
    presenterHandles: yesNo(a["presenter-handles"], "--presenter-handles"),
    duration: r2(ctx.duration),
    hasVideo: Boolean(a.video),
  };
  if (typeof o.font !== "string" || !/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}$/.test(o.font)) throw bad(`${theme.label("font")} must be a plain family name`);
  const outdir = inside(a.outdir);
  const gsapFile = inside(a.gsap);
  const audioFile = inside(a.audio);
  const videoFile = a.video ? inside(a.video) : null;
  const others = ["plan", "words", "captures", "captures-dir", "layout", "looks", "names", "theme", "beat-starts", "script", "receipt"];
  checkOutdir(outdir, [gsapFile, audioFile, videoFile, ...others.map((k) => (a[k] ? inside(a[k]) : null))]);
  for (const f of [gsapFile, audioFile, videoFile]) if (f && !fs.existsSync(f)) throw bad(`${path.basename(f)} does not exist`);

  // stretch the plan onto the narration: one stretch, or piece by piece between the named beat starts
  ctx.scale = ctx.duration / ctx.plan.duration_s;
  ctx.spoken = new Set(ctx.words.map((w) => norm(w.text)).filter(Boolean));
  if (a.script) {
    let text;
    try {
      text = fs.readFileSync(inside(a.script), "utf8");
    } catch (e) {
      if (e instanceof Refusal) throw e;
      throw bad("the script file could not be read");
    }
    for (const t of text.split(/[^A-Za-z0-9']+/)) if (norm(t)) ctx.spoken.add(norm(t));
  }
  const mapTime = timeMap(ctx, o.duration);
  const vis = ctx.plan.visuals.map((v, i, all) => {
    if (!/^V[0-9]{2,3}$/.test(v.id)) throw bad("a visual id is not V01 style");
    const planEnd = i === all.length - 1 ? ctx.plan.duration_s : all[i + 1].start_s;
    const start = i === 0 ? 0 : r2(mapTime(v.start_s));
    const end = i === all.length - 1 ? o.duration : r2(mapTime(planEnd));
    const scale = planEnd > v.start_s ? (end - start) / (planEnd - v.start_s) : ctx.scale;
    return { ...v, plan_start: v.start_s, start, end, scale };
  });
  const info = { copies: [], cues: 0, cuesUnmatched: 0, labels: 0, grid: false, lastHadPresenter: false };

  fs.rmSync(outdir, { recursive: true, force: true });
  fs.mkdirSync(path.join(outdir, "compositions"), { recursive: true });
  fs.writeFileSync(path.join(outdir, MARKER), JSON.stringify({ built_by: "build_comp.mjs", marker_version: 1 }) + "\n");
  const hosts = [];
  const rows = [];
  for (const v of vis) {
    const before = info.copies.length;
    const built = buildVisual(v, ctx, o, info);
    fs.writeFileSync(path.join(outdir, "compositions", `${v.id}.html`), built.text);
    for (const [src, name] of info.copies.slice(before)) copyTo(src, path.join(outdir, "assets", name), path.join(outdir, "compositions", "assets", name));
    hosts.push(`      <div id="host-${v.id.toLowerCase()}" class="clip" data-composition-id="${v.id.toLowerCase()}" data-composition-src="compositions/${v.id}.html" data-start="${v.start}" data-duration="${r3(built.dur - 0.001)}" data-track-index="1" data-width="${W}" data-height="${H}"></div>`);
    rows.push({ id: v.id, shot_type: v.shot_type, start_s: v.start, end_s: v.end, presenter: built.hasPresenter, caption_cues: built.cues });
  }
  if (videoFile && rows.some((r) => r.presenter)) copyTo(videoFile, path.join(outdir, "assets", "presenter.mp4"), path.join(outdir, "compositions", "assets", "presenter.mp4"));
  const audioName = "narration" + path.extname(audioFile).toLowerCase();
  copyTo(audioFile, path.join(outdir, audioName));
  copyTo(gsapFile, path.join(outdir, "gsap.min.js"));
  fs.writeFileSync(path.join(outdir, "index.html"), paperPage(o, hosts, audioName));

  const receipt = {
    receipt_version: 1, duration_s: o.duration, plan_duration_s: ctx.plan.duration_s, stretch: r3(ctx.scale), beat_starts_used: Boolean(ctx.beatStarts),
    visuals: rows, caption_cues: info.cues, caption_cues_not_found_in_narration: info.cuesUnmatched,
    label_cards: info.labels, name_grid: info.grid, presenter: rows.some((r) => r.presenter),
  };
  if (a.receipt) {
    const rp = inside(a.receipt);
    fs.mkdirSync(path.dirname(rp), { recursive: true });
    fs.writeFileSync(rp, JSON.stringify(receipt, null, 2) + "\n");
  }
  console.log(`COMP: ${rows.length} visuals, ${o.duration} s, ${info.cues} caption cues (${info.cuesUnmatched} not found in the narration) -> ${path.relative(CWD, outdir)}`);
}

try {
  main();
} catch (e) {
  if (e instanceof Refusal) {
    console.error(`build_comp.mjs: ${e.message}`);
    process.exit(e.code);
  }
  console.error(`build_comp.mjs: it could not build the project (${String((e && e.message) || e).replace(/[\x00-\x1f]+/g, " ").slice(0, 160)})`);
  process.exit(1);
}
