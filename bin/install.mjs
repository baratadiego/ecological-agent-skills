#!/usr/bin/env node

// ecological-agent-skills installer
// Usage: npx ecological-agent-skills [--claude | --gemini | --cursor | --copilot | --codex | --path <dir>]

import { existsSync, mkdirSync, cpSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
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
};

const TARGETS = {
  "--claude": {
    path: () => join(process.cwd(), ".claude", PACKAGE_NAME),
    // Claude Code only finds skills at .claude/skills/<skill-name>/SKILL.md
    skillsPath: () => join(process.cwd(), ".claude", "skills"),
    label: "Claude Code",
    postInstall: `Claude Code finds the skills by itself. For the complete workflows, add to your CLAUDE.md:\n  Read AGENT_CONTEXT.md from .claude/${PACKAGE_NAME}/ before any ecology task.`,
  },
  "--gemini": {
    path: () => join(homedir(), ".gemini", PACKAGE_NAME, "skills"),
    label: "Gemini CLI / Antigravity",
    postInstall: "Skills will be auto-discovered by Gemini CLI.",
  },
  "--cursor": {
    path: () => join(process.cwd(), ".cursor", "skills", PACKAGE_NAME),
    label: "Cursor",
    postInstall: `Add to .cursor/rules/:\n  Read AGENT_CONTEXT.md from .cursor/skills/${PACKAGE_NAME}/ before any ecology task.`,
  },
  "--copilot": {
    path: () => join(process.cwd(), ".github", "skills", PACKAGE_NAME),
    label: "GitHub Copilot",
    postInstall: `Reference in .github/copilot-instructions.md:\n  Read AGENT_CONTEXT.md from .github/skills/${PACKAGE_NAME}/ before any ecology task.`,
  },
  "--codex": {
    path: () => join(process.cwd(), ".codex", "skills", PACKAGE_NAME),
    label: "Codex CLI",
    postInstall: "Skills installed for Codex CLI.",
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

// True when a file of the folder was written after the installer wrote `stamp`, its last file.
function changedSince(dir, stamp) {
  const installed = statSync(stamp).mtimeMs;
  return readdirSync(dir, { withFileTypes: true }).some((e) => {
    const path = join(dir, e.name);
    if (!notCache(path)) return false;
    return e.isDirectory() ? changedSince(path, stamp) : statSync(path).mtimeMs > installed;
  });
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
  let old = { skills: [] };
  try {
    old = JSON.parse(readFileSync(join(targetPath, "skills", "SKILL_INDEX.json"), "utf8"));
  } catch {
    // first installation here
  }
  if (old._metadata?.repository === PACKAGE_NAME) {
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
    if (!customPath) {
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
    mkdirSync(targetPath, { recursive: true });

    const kept = removeOld(targetPath, skillsPath); // before the new files replace the stamps

    const filesToCopy = [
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

    for (const item of filesToCopy) {
      const src = join(SOURCE, item);
      const dest = join(targetPath, item);
      if (existsSync(src)) {
        cpSync(src, dest, { recursive: true, filter: notCache });
      }
    }

    const skipped = skillsPath ? installSkills(skillsPath) : [];

    console.log("\nInstalled successfully!\n");
    console.log(`  ${countContents(SOURCE)}\n`);
    if (skipped.length > 0) {
      console.warn(`Not installed in ${skillsPath}, because a skill with the same name is already there:`);
      console.warn(`  ${skipped.join(", ")}\n`);
    }
    if (kept.length > 0) {
      console.warn("These folders are from an earlier version and are no longer part of the package.");
      console.warn("They were left because files in them changed after the installation. Delete them if you do not need them:");
      console.warn(`  ${kept.join("\n  ")}\n`);
    }
    const oldPath = skillsPath && join(skillsPath, PACKAGE_NAME);
    if (oldPath && existsSync(oldPath)) {
      console.warn(`${oldPath} comes from an earlier version, where Claude Code did not find the skills. You can delete it.\n`);
    }
    console.log(`Next steps:`);
    console.log(`  ${postInstall}\n`);
    console.log(
      `Environment setup (optional, for running R/Python scripts):`
    );
    console.log(`  conda env create -f ${join(targetPath, "environment.yaml")}`);
    console.log(`  conda activate ecological-agent-skills\n`);
  } catch (err) {
    console.error("Installation failed:", err.message);
    process.exit(1);
  }
}

main();
