// Regenerates docs/blender/ (this repo's own sample project: engine generic-gltf, theme lowpoly, platform pc)
// from skills/blender-setup/templates/, laid out exactly as blender-setup step 3 lays out a real project,
// so the two can never drift again. Only docs/blender/assets.md (sample project data) is hand-written.
// Also keeps the repo's AGENTS.md block equal to templates/agents-block.md.
// `node scripts/sync-docs.mjs` writes; validate-skills.mjs imports docsDrift() to check.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const templatesDir = path.join(root, "skills", "blender-setup", "templates");
export const docsDir = path.join(root, "docs", "blender");

// The sample project's choices (what blender-setup would write for "glTF, low poly, PC").
export const SAMPLE = { engine: "generic-gltf", theme: "lowpoly", platform: "pc" };

// Kit-owned paths, as blender-setup step 3 copies them.
export const MIRRORED_DIRS = ["scripts", "reference", "themes", "engines"];
export const MIRRORED_FILES = ["ground-rules.md"];
export const PER_ASSET_TEMPLATES = ["brief.md", "state.md", "ref-analysis.md", "fx-spec.md", "shot-list.md"];
const GENERATED_PROJECT_FILES = ["config.md", "engine.md", "theme.md"];

// Build and OS litter that must never be mirrored (compileall and Blender write __pycache__ next to the scripts).
const IGNORED = (name) => name === "__pycache__" || name.endsWith(".pyc") || name === ".DS_Store" || name === "Thumbs.db";

function walk(dir, base = dir, out = []) {
  for (const name of fs.readdirSync(dir)) {
    if (IGNORED(name)) continue;
    const p = path.join(dir, name);
    if (fs.statSync(p).isDirectory()) walk(p, base, out);
    else out.push(path.relative(base, p));
  }
  return out;
}

/** Sets `key: value` in config.md text, keeping the comment column. Throws if the key is missing. */
export function setConfigKey(text, key, value) {
  const re = new RegExp(`^(${key}:[ \\t]*)(\\S+)([ \\t]*)(#.*)?$`, "m");
  if (!re.test(text)) throw new Error(`config.md template has no "${key}:" line`);
  return text.replace(re, (_m, pre, old, gap, comment) => {
    if (!comment) return `${pre}${value}`;
    const pad = Math.max(1, old.length + gap.length - value.length);
    return `${pre}${value}${" ".repeat(pad)}${comment}`;
  });
}

/** Map of docs/blender-relative path -> Buffer for every generated file. */
export function expectedDocsFiles() {
  const files = new Map();
  for (const d of MIRRORED_DIRS) {
    const src = path.join(templatesDir, d);
    for (const rel of walk(src)) files.set(path.join(d, rel), fs.readFileSync(path.join(src, rel)));
  }
  for (const f of MIRRORED_FILES) files.set(f, fs.readFileSync(path.join(templatesDir, f)));
  for (const f of PER_ASSET_TEMPLATES) files.set(path.join("templates", f), fs.readFileSync(path.join(templatesDir, f)));

  let config = fs.readFileSync(path.join(templatesDir, "config.md"), "utf8");
  for (const [k, v] of Object.entries(SAMPLE)) config = setConfigKey(config, k, v);
  files.set("config.md", Buffer.from(config));
  files.set("engine.md", fs.readFileSync(path.join(templatesDir, "engines", `${SAMPLE.engine}.md`)));
  files.set("theme.md", fs.readFileSync(path.join(templatesDir, "themes", `${SAMPLE.theme}.md`)));
  return files;
}

/** Generated-area files on disk (for drift and stale-file checks). */
export function actualGeneratedFiles() {
  const found = [];
  for (const d of [...MIRRORED_DIRS, "templates"]) {
    const p = path.join(docsDir, d);
    if (fs.existsSync(p)) for (const rel of walk(p)) found.push(path.join(d, rel));
  }
  for (const f of [...MIRRORED_FILES, ...GENERATED_PROJECT_FILES]) if (fs.existsSync(path.join(docsDir, f))) found.push(f);
  return found;
}

/** Returns {missing, differing, extra} relative paths. */
export function docsDrift() {
  const expected = expectedDocsFiles();
  const missing = [], differing = [];
  for (const [rel, buf] of expected) {
    const p = path.join(docsDir, rel);
    if (!fs.existsSync(p)) missing.push(rel);
    else if (!fs.readFileSync(p).equals(buf)) differing.push(rel);
  }
  const extra = actualGeneratedFiles().filter((rel) => !expected.has(rel));
  return { missing, differing, extra };
}

/** Puts the template block into the repo's AGENTS.md (between the blender-kit markers). Returns true if changed. */
export function syncAgentsBlock() {
  const block = fs.readFileSync(path.join(templatesDir, "agents-block.md"), "utf8").trim();
  const agentsPath = path.join(root, "AGENTS.md");
  const before = fs.existsSync(agentsPath) ? fs.readFileSync(agentsPath, "utf8") : "";
  const re = /<!-- blender-kit:start -->[\s\S]*?<!-- blender-kit:end -->/;
  const after = re.test(before) ? before.replace(re, block) : `${block}\n${before ? "\n" + before : ""}`;
  if (after === before) return false;
  fs.writeFileSync(agentsPath, after.endsWith("\n") ? after : `${after}\n`);
  return true;
}

function main() {
  if (syncAgentsBlock()) console.log("AGENTS.md blender-kit block updated from agents-block.md");
  const expected = expectedDocsFiles();
  let written = 0, removed = 0;
  for (const [rel, buf] of expected) {
    const p = path.join(docsDir, rel);
    if (fs.existsSync(p) && fs.readFileSync(p).equals(buf)) continue;
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, buf);
    written++;
  }
  for (const rel of actualGeneratedFiles()) {
    if (!expected.has(rel)) { fs.rmSync(path.join(docsDir, rel)); removed++; }
  }
  console.log(`docs/blender regenerated from templates: ${written} written, ${removed} removed, ${expected.size} generated files`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) main();
