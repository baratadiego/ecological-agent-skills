#!/usr/bin/env node

// ecological-agent-skills installer
// Usage: npx ecological-agent-skills [--claude | --gemini | --cursor | --copilot | --codex | --path <dir>]

import { existsSync, mkdirSync, cpSync, lstatSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { basename, dirname, resolve, join } from "node:path";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";

const PACKAGE_NAME = "ecological-agent-skills";
// The npm package (or a git clone) already holds every file, in the version being installed.
const SOURCE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const VERSION = JSON.parse(readFileSync(join(SOURCE, "package.json"), "utf8")).version;
const MARKER = `.${PACKAGE_NAME}`;

// Folders of earlier versions that no longer exist. An agent would still find and use them.
const REMOVED = {
  skills: [
    "acoustic-monitoring",
    "camera-trap-processing",
    "ecosystem-services-assessment",
    "environmental-time-series",
    "geoprocessing-for-ecology",
    "landscape-connectivity",
    "reproducible-ecology-pipeline",
    "spatial-prioritization",
  ],
  workflows: ["assess-ecosystem-services", "run-acoustic-monitoring", "run-conservation-prioritization"],
  examples: ["impact/ecosystem_services_atlantic_forest.md"],
};

// What the installer copies, in this order.
const CONTENTS = [
  "skills",
  "workflows",
  "templates",
  "examples",
  "docs",
  "AGENT_CONTEXT.md",
  "CATALOG.md",
  "KNOWN_ISSUES.md",
  "environment.yaml",
  "environment-python.yaml",
  "requirements.txt",
  "renv.lock",
];
// Versions up to 3.2.1 did not copy these, so next to such an installation they belong to the user.
const NEW_SINCE_3 = ["KNOWN_ISSUES.md", "environment-python.yaml", "requirements.txt"];

// R packages that conda-forge does not have. Keep in step with environment.yaml and the README.
const R_PACKAGES = `Rscript -e "install.packages(c('CoordinateCleaner', 'blockCV', 'rinat', 'auk'), repos = 'https://cloud.r-project.org')"`;

const TARGETS = {
  "--claude": {
    path: () => join(process.cwd(), ".claude", PACKAGE_NAME),
    // Claude Code only finds skills at .claude/skills/<skill-name>/SKILL.md
    skillsPath: () => join(process.cwd(), ".claude", "skills"),
    label: "Claude Code",
    postInstall: `Claude Code finds the skills by itself. For the complete workflows, add to your CLAUDE.md:\n  Read AGENT_CONTEXT.md from .claude/${PACKAGE_NAME}/ before any ecology task.`,
  },
  "--gemini": {
    path: () => join(homedir(), ".gemini", PACKAGE_NAME),
    // Gemini CLI only finds skills at ~/.gemini/skills/<skill-name>/SKILL.md
    skillsPath: () => join(homedir(), ".gemini", "skills"),
    label: "Gemini CLI",
    postInstall: `Gemini CLI finds the skills by itself (to check: gemini skills list). For the complete workflows, start it with\n  gemini --include-directories "${join(homedir(), ".gemini", PACKAGE_NAME)}"\n  and ask it to read AGENT_CONTEXT.md from that folder before any ecology task.`,
  },
  "--cursor": {
    path: () => join(process.cwd(), ".cursor", "skills", PACKAGE_NAME),
    label: "Cursor",
    postInstall: `Add to .cursor/rules/:\n  Read AGENT_CONTEXT.md from .cursor/skills/${PACKAGE_NAME}/ before any ecology task.`,
  },
  "--copilot": {
    path: () => join(process.cwd(), ".github", "skills", PACKAGE_NAME),
    label: "GitHub Copilot",
    postInstall: `Copilot CLI finds the skills by itself. For the complete workflows, or in an editor, reference in .github/copilot-instructions.md:\n  Read AGENT_CONTEXT.md from .github/skills/${PACKAGE_NAME}/ before any ecology task.`,
  },
  "--codex": {
    path: () => join(process.cwd(), ".codex", "skills", PACKAGE_NAME),
    label: "Codex CLI",
    postInstall: `Codex CLI finds the skills by itself. For the complete workflows, add to your AGENTS.md:\n  Read AGENT_CONTEXT.md from .codex/skills/${PACKAGE_NAME}/ before any ecology task.`,
  },
};

function printUsage() {
  console.log(`
ecological-agent-skills — installer for quantitative ecology AI skills

Usage:
  npx ecological-agent-skills --claude       Install for Claude Code (project-local)
  npx ecological-agent-skills --gemini       Install for Gemini CLI (~/.gemini/)
  npx ecological-agent-skills --cursor       Install for Cursor (project-local)
  npx ecological-agent-skills --copilot      Install for GitHub Copilot (project-local)
  npx ecological-agent-skills --codex        Install for Codex CLI (project-local)
  npx ecological-agent-skills --path <dir>   Install to a custom directory

Options:
  --help       Show this help message
  --version    Show version
`);
}

const notCache = (src) => basename(src) !== "__pycache__" && !src.endsWith(".pyc");

// One folder per skill. A skill of the same name that this installer did not create is left alone.
function installSkills(skillsPath) {
  const skipped = [];
  for (const entry of readdirSync(join(SOURCE, "skills"), { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const dest = join(skillsPath, entry.name);
    if (existsSync(dest) && !existsSync(join(dest, MARKER))) {
      skipped.push(entry.name);
      continue;
    }
    cpSync(join(SOURCE, "skills", entry.name), dest, { recursive: true, filter: notCache });
    writeFileSync(join(dest, MARKER), `${VERSION}\n`);
  }
  return skipped;
}

// The skill index of an installation of this package in `root`, or null.
function readIndex(root) {
  try {
    const index = JSON.parse(readFileSync(join(root, "skills", "SKILL_INDEX.json"), "utf8"));
    return index._metadata?.repository === PACKAGE_NAME ? index : null;
  } catch {
    return null; // never installed here
  }
}

// Files in the target that are not from this installer and that the copy would replace.
function foreignFiles(targetPath) {
  if (existsSync(join(targetPath, MARKER))) return [];
  const found = [];
  const compare = (src, dest) => {
    if (!notCache(src) || !existsSync(src) || !existsSync(dest)) return;
    const isDir = statSync(src).isDirectory();
    if (isDir !== statSync(dest).isDirectory()) found.push(dest);
    else if (isDir) readdirSync(src).forEach((name) => compare(join(src, name), join(dest, name)));
    else if (!readFileSync(src).equals(readFileSync(dest))) found.push(dest);
  };
  for (const item of readIndex(targetPath) ? NEW_SINCE_3 : CONTENTS) {
    compare(join(SOURCE, item), join(targetPath, item));
  }
  return found;
}

// True when the file, or a file of the folder, was written after the installer wrote `stamp`, its last file.
function changedSince(path, stamp) {
  if (!notCache(path)) return false;
  const info = lstatSync(path); // a link may point to nothing
  if (info.isDirectory()) return readdirSync(path).some((name) => changedSince(join(path, name), stamp));
  return info.mtimeMs > statSync(stamp).mtimeMs;
}

// Deletes folders of an earlier version. Only folders that this installer wrote and nobody changed since:
// in .claude/skills the marker tells; elsewhere, the index that came with the earlier version.
function removeOld(targetPath, skillsPath) {
  const kept = [];
  const remove = (dir, stamp) => {
    if (!existsSync(dir) || !existsSync(stamp)) return;
    if (changedSince(dir, stamp)) kept.push(dir);
    else rmSync(dir, { recursive: true });
  };
  for (const name of skillsPath ? REMOVED.skills : []) {
    remove(join(skillsPath, name), join(skillsPath, name, MARKER));
  }
  const old = readIndex(targetPath);
  if (old) {
    const stamp = join(targetPath, "AGENT_CONTEXT.md"); // written after skills/ and workflows/
    const names = {
      skills: old.skills.map((s) => s.skill_id),
      workflows: old.skills.flatMap((s) => s.called_by_workflows ?? []),
    };
    for (const kind of ["skills", "workflows"]) {
      for (const name of REMOVED[kind]) {
        if (names[kind].includes(name)) remove(join(targetPath, kind, name), stamp);
      }
    }
    if (names.skills.includes("ecosystem-services-assessment")) {
      for (const name of REMOVED.examples) remove(join(targetPath, "examples", name), stamp);
    }
  }
  // Up to 3.2.1, --gemini copied everything one level too deep, where Gemini CLI does not look.
  const nested = join(targetPath, "skills");
  if (skillsPath && readIndex(nested) && !existsSync(join(nested, ".git"))) { // not a clone of the user
    for (const item of CONTENTS.filter((name) => !NEW_SINCE_3.includes(name))) {
      remove(join(nested, item), join(nested, "renv.lock")); // the last one is the stamp
    }
  }
  return kept;
}

function countContents(root) {
  const dirs = (d) => readdirSync(join(root, d), { withFileTypes: true }).filter((e) => e.isDirectory());
  const skills = dirs("skills");
  const scripts = skills.flatMap((e) =>
    readdirSync(join(root, "skills", e.name, "scripts")).filter((f) => /\.(R|py|sh)$/.test(f))
  );
  return `${skills.length} skills, ${dirs("workflows").length} workflows, ${scripts.length} scripts`;
}

function main() {
  const args = process.argv.slice(2);

  if (args.includes("--help") || args.length === 0) {
    printUsage();
    process.exit(0);
  }

  if (args.includes("--version")) {
    console.log(VERSION);
    process.exit(0);
  }

  let targetPath;
  let label;
  let postInstall;
  let skillsPath;

  if (args.includes("--path")) {
    const idx = args.indexOf("--path");
    const customPath = args[idx + 1];
    if (!customPath || customPath.startsWith("--")) {
      console.error("Error: --path requires a directory argument.");
      process.exit(1);
    }
    targetPath = resolve(customPath);
    label = "Custom path";
    postInstall = `Skills installed to ${targetPath}`;
  } else {
    const flag = args.find((a) => TARGETS[a]);
    if (!flag) {
      console.error(`Unknown option: ${args[0]}`);
      printUsage();
      process.exit(1);
    }
    const target = TARGETS[flag];
    targetPath = target.path();
    label = target.label;
    postInstall = target.postInstall;
    skillsPath = target.skillsPath?.();
  }

  console.log(`\nInstalling ecological-agent-skills ${VERSION} for ${label}...`);
  console.log(`Target: ${targetPath}\n`);

  try {
    const foreign = args.includes("--path") ? foreignFiles(targetPath) : []; // the other targets have a folder of their own
    if (foreign.length > 0) {
      console.error("Nothing was installed. These files are already there, and the installation would replace them:");
      console.error(`  ${foreign.slice(0, 10).join("\n  ")}${foreign.length > 10 ? `\n  and ${foreign.length - 10} more` : ""}`);
      console.error(`Use an empty folder, for example: --path ${join(targetPath, PACKAGE_NAME)}`);
      process.exit(1);
    }
    mkdirSync(targetPath, { recursive: true });

    const kept = removeOld(targetPath, skillsPath); // before the new files replace the stamps

    for (const item of CONTENTS) {
      const src = join(SOURCE, item);
      const dest = join(targetPath, item);
      if (existsSync(src)) {
        cpSync(src, dest, { recursive: true, filter: notCache });
      }
    }
    writeFileSync(join(targetPath, MARKER), `${VERSION}\n`);

    const skipped = skillsPath ? installSkills(skillsPath) : [];

    console.log("\nInstalled successfully!\n");
    console.log(`  ${countContents(SOURCE)}\n`);
    if (skipped.length > 0) {
      console.warn(`Not installed in ${skillsPath}, because a skill with the same name is already there:`);
      console.warn(`  ${skipped.join(", ")}\n`);
    }
    if (kept.length > 0) {
      console.warn("These files and folders are from an earlier version and are no longer part of the package.");
      console.warn("They were left because something in them changed after the installation. Delete them if you do not need them:");
      console.warn(`  ${kept.join("\n  ")}\n`);
    }
    const oldPath = label === "Claude Code" && join(skillsPath, PACKAGE_NAME);
    if (oldPath && existsSync(oldPath)) {
      console.warn(`${oldPath} comes from an earlier version, where Claude Code did not find the skills. You can delete it.\n`);
    }
    console.log(`Next steps:`);
    console.log(`  ${postInstall}\n`);
    console.log(
      `Environment setup (optional, for running R/Python scripts):`
    );
    console.log(`  conda env create -f ${join(targetPath, "environment.yaml")}`);
    console.log(`  conda activate ecological-agent-skills`);
    console.log(`  ${R_PACKAGES}\n`);
  } catch (err) {
    console.error("Installation failed:", err.message);
    process.exit(1);
  }
}

main();
