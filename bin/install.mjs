#!/usr/bin/env node

// ecological-agent-skills installer
// Usage: npx ecological-agent-skills [--claude | --gemini | --cursor | --copilot | --codex | --path <dir>]

import { existsSync, mkdirSync, cpSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { basename, dirname, resolve, join } from "node:path";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";

const PACKAGE_NAME = "ecological-agent-skills";
// The npm package (or a git clone) already holds every file, in the version being installed.
const SOURCE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const VERSION = JSON.parse(readFileSync(join(SOURCE, "package.json"), "utf8")).version;
const MARKER = `.${PACKAGE_NAME}`;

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

function countContents(root) {
  const dirs = (d) => readdirSync(join(root, d), { withFileTypes: true }).filter((e) => e.isDirectory());
  const skills = dirs("skills");
  const scripts = skills.flatMap((e) =>
    readdirSync(join(root, "skills", e.name, "scripts")).filter((f) => /\.(R|py|sh)$/.test(f) && !f.includes("_common."))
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
    console.log(`  ${countContents(targetPath)}\n`);
    if (skipped.length > 0) {
      console.warn(`Not installed in ${skillsPath}, because a skill with the same name is already there:`);
      console.warn(`  ${skipped.join(", ")}\n`);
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
