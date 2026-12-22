// Lints every skill: frontmatter, sections, size, references, cross-skill coupling, engine profiles.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { docsDrift } from "./sync-docs.mjs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const skillsDir = path.join(root, "skills");
const templates = path.join(skillsDir, "blender-setup", "templates");
const REQUIRED = ["## Requires", "## Inputs", "## Steps", "## Hard rules", "## Done when", "## On fail", "## Next"];
const ENGINE_REQUIRED = ["## Import", "## Coordinates and scale", "## Limits", "## Mesh rules", "## Naming", "## Rig", "## Animation", "## Materials", "## VFX", "## Camera", "## Export call", "## Import test"];
// Made per project at setup time. style.md is the 4.2 name of theme.md: only setup's update step
// (the migration) may name it, which the stale-path check below enforces.
const RUNTIME_ONLY = new Set(["engine.md", "theme.md", "style.md"]);
const MAX_LINES = 140, MAX_DESC = 420;

const errors = [], warnings = [];
const err = (m) => errors.push(m);
const warn = (m) => warnings.push(m);

function frontmatter(text) {
  const m = text.match(/^---\n([\s\S]*?)\n---\n/);
  if (!m) return null;
  const o = {};
  for (const line of m[1].split("\n")) {
    const i = line.indexOf(":");
    if (i > 0) {
      let val = line.slice(i + 1).trim();
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
        val = val.slice(1, -1);
      }
      o[line.slice(0, i).trim()] = val;
    }
  }
  return o;
}
const exists = (p) => fs.existsSync(p);

const skillNames = fs.readdirSync(skillsDir).filter((d) => fs.statSync(path.join(skillsDir, d)).isDirectory());
for (const name of skillNames) {
  const dir = path.join(skillsDir, name);
  const file = path.join(dir, "SKILL.md");
  if (!exists(file)) { err(`${name}: SKILL.md missing`); continue; }
  const text = fs.readFileSync(file, "utf8");
  const fm = frontmatter(text);
  if (!fm) { err(`${name}: frontmatter missing`); continue; }
  if (fm.name !== name) err(`${name}: frontmatter name "${fm.name}" != folder`);
  // an unquoted value with ": " or " #" is not valid YAML: strict agents then ignore the whole skill (blender-setup 4.1-4.3 had this)
  for (const line of text.split("---\n")[1].split("\n")) {
    const m = line.match(/^[a-z_-]+:\s+(.*)$/i);
    if (m && !/^["']/.test(m[1]) && /: | #/.test(m[1])) err(`${name}: frontmatter value needs quotes (it contains ": " or " #"): ${m[1].slice(0, 60)}...`);
    if (m && m[1].startsWith('"') && !/^"(?:[^"\\]|\\.)*"\s*$/.test(m[1])) err(`${name}: frontmatter quotes do not close: ${m[1].slice(0, 60)}...`);
  }
  if (!fm.description) err(`${name}: description missing`);
  else {
    if (!/^use (when|for)/i.test(fm.description)) err(`${name}: description must start with "Use when" or "Use for"`);
    if (fm.description.length > MAX_DESC) err(`${name}: description ${fm.description.length} chars > ${MAX_DESC}`);
  }
  const lines = text.split("\n").length;
  if (lines > MAX_LINES) err(`${name}: ${lines} lines > ${MAX_LINES}`);
  for (const h of REQUIRED) if (!text.includes("\n" + h)) err(`${name}: missing section "${h}"`);
  if (text.includes("../")) err(`${name}: contains "../" (skills must be self-contained)`);

  // references inside the skill folder
  const refRe = /\b(references|variants)\/[A-Za-z0-9_./-]+\.md/g;
  for (const m of text.matchAll(refRe)) if (!exists(path.join(dir, m[0]))) err(`${name}: missing file ${m[0]}`);
  // project-level paths
  const docRe = /docs\/blender\/([A-Za-z0-9_./-]+?)(?=[\s`'")\],;:]|$)/g;
  for (const m of text.matchAll(docRe)) {
    let rel = m[1].replace(/[.]+$/, "");
    if (!rel || rel.endsWith("/")) continue;
    if (RUNTIME_ONLY.has(rel)) continue;
    if (rel.startsWith("templates/")) rel = rel.slice("templates/".length);
    if (!exists(path.join(templates, rel))) err(`${name}: docs/blender/${m[1]} has no template at blender-setup/templates/${rel}`);
  }
}

// cross-skill coupling in every md file under skills/
for (const f of fs.readdirSync(skillsDir)) {}
function walkAll(d, out = []) { for (const f of fs.readdirSync(d)) { const p = path.join(d, f); fs.statSync(p).isDirectory() ? walkAll(p, out) : out.push(p); } return out; }
for (const f of walkAll(skillsDir).filter((p) => p.endsWith(".md"))) {
  const t = fs.readFileSync(f, "utf8");
  const m = t.match(/blender-[a-z0-9-]+\/(references|variants|templates)\//);
  if (m && !f.includes(path.join("blender-setup", "templates"))) err(`${path.relative(root, f)}: cross-skill file path "${m[0]}" (use docs/blender/... instead)`);
}
// markdown image links must exist relative to the file
for (const f of walkAll(skillsDir).filter((p) => p.endsWith(".md"))) {
  const t = fs.readFileSync(f, "utf8");
  for (const m of t.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)) if (!/^https?:/.test(m[1]) && !exists(path.join(path.dirname(f), m[1]))) err(`${path.relative(root, f)}: missing image ${m[1]}`);
}
// reference files: contents for long files
function walk(d, out = []) { for (const f of fs.readdirSync(d)) { const p = path.join(d, f); fs.statSync(p).isDirectory() ? walk(p, out) : out.push(p); } return out; }
for (const f of walk(skillsDir).filter((p) => p.endsWith(".md") && !p.endsWith("SKILL.md"))) {
  const t = fs.readFileSync(f, "utf8");
  if (!f.includes(path.join("templates", "engines")) && t.split("\n").length > 100 && !/contents/i.test(t.slice(0, 600))) warn(`${path.relative(root, f)}: long file without a Contents line`);
}

// engine profiles
const engDir = path.join(templates, "engines");
for (const f of fs.readdirSync(engDir)) {
  const t = fs.readFileSync(path.join(engDir, f), "utf8");
  for (const h of ENGINE_REQUIRED) if (!t.includes(h)) err(`engines/${f}: missing "${h}"`);
  if (f !== "_template.md" && /status:\s*VERIFIED/.test(t) && /UNVERIFIED/.test(t)) err(`engines/${f}: VERIFIED but still has UNVERIFIED rows`);
}

// intents map to existing skills
const intents = fs.readFileSync(path.join(skillsDir, "blender", "references", "intents.md"), "utf8");
for (const m of intents.matchAll(/\bblender-[a-z0-9-]+\b/g)) if (!skillNames.includes(m[0])) err(`intents.md references unknown skill ${m[0]}`);
const routes = fs.readFileSync(path.join(skillsDir, "blender", "references", "routes.md"), "utf8");
for (const m of routes.matchAll(/\bblender-[a-z0-9-]+\b/g)) if (!skillNames.includes(m[0])) err(`routes.md references unknown skill ${m[0]}`);

// docs/blender (the repo's sample project) must mirror the kit-owned templates
{
  const d = docsDrift();
  for (const f of d.missing) err(`docs/blender/${f} missing (run npm run sync)`);
  for (const f of d.differing) err(`docs/blender/${f} differs from blender-setup/templates (run npm run sync)`);
  for (const f of d.extra) err(`docs/blender/${f} has no template (run npm run sync to remove it)`);
}

// themes: fixed fields in a fixed order, front matter = file name, every word owned by one theme,
// and the VFX table and FX audit presets cover every built-in theme
{
  const THEME_FIELDS = ["Looks like", "Use for", "Words", "Shapes", "Topology and budgets", "Materials and textures",
    "Shading", "Outlines", "Lighting", "Colour", "Post effects", "Animation timing", "VFX", "Sprites", "Render",
    "Rig and hands", "Pitfalls", "Audit overrides"];
  const themeDir = path.join(templates, "themes");
  const themes = [];
  const wordOwner = new Map();
  for (const f of fs.readdirSync(themeDir).filter((x) => x.endsWith(".md")).sort()) {
    const t = fs.readFileSync(path.join(themeDir, f), "utf8");
    const name = f.replace(/\.md$/, "");
    const fm = frontmatter(t);
    if (!fm) { err(`themes/${f}: front matter missing`); continue; }
    if (fm.theme !== name) err(`themes/${f}: front matter theme "${fm.theme}" != file name`);
    if (!fm.label) err(`themes/${f}: label missing`);
    const rows = [...t.matchAll(/^\| ([^|]+?) \| (.*) \|$/gm)].map((m) => [m[1].trim(), m[2].trim()]).filter(([k]) => k !== "Field");
    if (rows.map(([k]) => k).join("|") !== THEME_FIELDS.join("|")) err(`themes/${f}: rows must be exactly, in order: ${THEME_FIELDS.join(", ")}`);
    for (const [k, v] of rows) if (!v) err(`themes/${f}: row "${k}" is empty`);
    if (name.startsWith("_")) continue;
    themes.push(name);
    if (fm.based_on && !fs.existsSync(path.join(themeDir, `${fm.based_on}.md`))) err(`themes/${f}: based_on "${fm.based_on}" is not a theme`);
    const words = ((rows.find(([k]) => k === "Words") || [])[1] || "").split(",").map((w) => w.trim().toLowerCase()).filter(Boolean);
    if (!words.length) err(`themes/${f}: Words row has no words`);
    for (const w of words) {
      if (wordOwner.has(w)) err(`themes/${f}: word "${w}" already belongs to theme ${wordOwner.get(w)}`);
      else wordOwner.set(w, name);
    }
  }
  const vfx = fs.readFileSync(path.join(templates, "reference", "vfx-themes.md"), "utf8");
  const sections = vfx.split(/^## /m);
  for (const [i, title] of [[1, "theme table"], [2, "build checklist"], [3, "audit presets"]]) {
    for (const th of themes) if (!new RegExp(`^\\| ${th} \\|`, "m").test(sections[i] || "")) err(`vfx-themes.md section ${i} (${title}) has no row for theme ${th}`);
  }
  const audit = fs.readFileSync(path.join(templates, "scripts", "audit_fx_style.py"), "utf8");
  const presetBlock = (audit.match(/^PRESETS = \{([\s\S]*?)^\}/m) || [])[1] || "";
  const presets = [...presetBlock.matchAll(/^\s+"([a-z0-9_-]+)":/gm)].map((m) => m[1]);
  for (const th of themes) if (!presets.includes(th)) err(`audit_fx_style.py PRESETS has no theme ${th}`);
  for (const p of presets) if (!themes.includes(p)) err(`audit_fx_style.py PRESETS has ${p}, which is not a theme`);
  // old style-system paths must not come back (setup's update step and its eval name style.md for the 4.2 migration)
  const stale = [/vfx-styles\.md/, /templates\/styles\//, /\bstyles\/[<a-z]/, /\bstyle\.md\b/];
  const MIGRATION_DOCS = new Set([path.join("skills", "blender-setup", "SKILL.md"), path.join("evals", "cases.md")]);
  const scan = [...walkAll(skillsDir), ...walkAll(path.join(root, "mcp")), ...["README.md", "CONTRIBUTING.md", "AGENTS.md", "evals/cases.md", "scripts/sync-docs.mjs"].map((r) => path.join(root, r))]
    .filter((p) => /\.(md|py|mjs)$/.test(p) && !p.includes("__pycache__") && fs.existsSync(p));
  for (const p of scan) {
    const rel = path.relative(root, p);
    const t = fs.readFileSync(p, "utf8");
    for (const re of stale) {
      if (re.test(t) && !(MIGRATION_DOCS.has(rel) && String(re) === String(/\bstyle\.md\b/))) err(`${rel}: stale style-system path ${re} (themes replaced styles in 4.3.0)`);
    }
  }
}

// skills are not tied to a game engine: no file may name one, export profiles included (a user's own profile lives in their project)
{
  const ENGINE_NAMES = /\b(roblox|unity|unreal|godot|three\.js|threejs|web-three)\b/i;
  const allowedProfiles = new Set(["_template.md", "generic-gltf.md", "film-subd.md"]);
  for (const f of fs.readdirSync(engDir)) if (!allowedProfiles.has(f)) err(`engines/${f}: the kit ships only general profiles (${[...allowedProfiles].join(", ")})`);
  for (const f of walkAll(skillsDir).filter((p) => /\.(md|py)$/.test(p) && !p.includes("__pycache__"))) {
    const rel = path.relative(root, f);
    const t = fs.readFileSync(f, "utf8");
    const m = t.match(ENGINE_NAMES);
    if (m) err(`${rel}: names the engine "${m[0]}" (skills stay neutral)`);
  }
}

// one version everywhere
{
  const read = (rel) => fs.readFileSync(path.join(root, rel), "utf8");
  const versions = {
    "package.json": JSON.parse(read("package.json")).version,
    ".claude-plugin/plugin.json": JSON.parse(read(".claude-plugin/plugin.json")).version,
    "mcp/blender_kit_mcp/pyproject.toml": (read("mcp/blender_kit_mcp/pyproject.toml").match(/^version = "([^"]+)"/m) || [])[1],
    "mcp/blender_kit_mcp/installer.py (manifest)": (read("mcp/blender_kit_mcp/installer.py").match(/\nversion = "([^"]+)"/) || [])[1],
    "mcp/blender_kit_mcp/addon.py (bl_info)": ((m) => m && `${m[1]}.${m[2]}.${m[3]}`)(read("mcp/blender_kit_mcp/addon.py").match(/"version": \((\d+), (\d+), (\d+)\)/)),
    "mcp/blender_kit_mcp/addon.py (get_addon_info)": (read("mcp/blender_kit_mcp/addon.py").match(/"version": "([^"]+)"/) || [])[1],
    "handlers/ai_extensions.py (user agent)": (read("mcp/blender_kit_mcp/handlers/ai_extensions.py").match(/blender-kit-mcp\/([0-9.]+)/) || [])[1],
  };
  const want = versions["package.json"];
  for (const [where, v] of Object.entries(versions)) if (v !== want) err(`version ${v} in ${where} != package.json ${want}`);
  if (!read("CHANGELOG.md").includes(`## ${want}`)) err(`CHANGELOG.md has no "## ${want}" entry`);
}

// the repo's AGENTS.md block equals the template block
{
  const block = fs.readFileSync(path.join(templates, "agents-block.md"), "utf8").trim();
  const agents = fs.existsSync(path.join(root, "AGENTS.md")) ? fs.readFileSync(path.join(root, "AGENTS.md"), "utf8") : "";
  const m = agents.match(/<!-- blender-kit:start -->[\s\S]*?<!-- blender-kit:end -->/);
  if (!m || m[0].trim() !== block) err("AGENTS.md blender-kit block differs from blender-setup/templates/agents-block.md");
}

console.log(`skills: ${skillNames.length}`);
for (const w of warnings) console.log("WARN  " + w);
for (const e of errors) console.log("ERROR " + e);
console.log(errors.length ? `FAILED (${errors.length} errors)` : "OK");
process.exit(errors.length ? 1 : 0);
