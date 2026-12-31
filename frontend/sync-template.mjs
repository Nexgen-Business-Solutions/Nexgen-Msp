import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const here = dirname(fileURLToPath(import.meta.url));
const built = resolve(here, "../nexgen_msp/public/frontend/index.html");
const target = resolve(here, "../nexgen_msp/www/msp.html");
const output = dirname(built);
const repository = resolve(here, "..");

// The page Frappe serves is the built one, verbatim. Anything added to index.html —
// a favicon, a meta tag, a font — therefore reaches production without touching this file.
const html = readFileSync(built, "utf8");

const asset = html.match(/src="([^"]*\/assets\/index-[^"]+\.js)"/);

if (!asset) {
  console.error(
    "sync-template: the built index.html carries no bundle — did the build run?"
  );
  process.exit(1);
}

if (!html.includes("frappe.session.csrf_token")) {
  console.error("sync-template: index.html no longer injects the CSRF token");
  process.exit(1);
}

writeFileSync(target, html);

// Write identity only after the complete build and the served template exist. Every
// emitted file is recorded, including lazy chunks that index.html does not mention.
const artifacts = {};
const record = (folder) => {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const file = resolve(folder, entry.name);
    if (entry.isDirectory()) record(file);
    else if (entry.isFile() && file !== resolve(output, "release.json")) {
      const key = relative(output, file).split(sep).join("/");
      artifacts[key] = createHash("sha256")
        .update(readFileSync(file))
        .digest("hex");
    }
  }
};
record(output);
const git = (...args) => {
  try {
    return execFileSync("git", args, {
      cwd: repository,
      encoding: "utf8",
      timeout: 3000,
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch {
    return null;
  }
};
const identity = {
  manifest_version: 1,
  git_sha: git("rev-parse", "HEAD"),
  dirty:
    git(
      "status",
      "--porcelain",
      "--untracked-files=normal",
      "--",
      ".",
      ":(exclude)nexgen_msp/public/frontend",
      ":(exclude)nexgen_msp/www/msp.html"
    ) !== "",
  built_at: new Date().toISOString(),
  artifacts,
};
writeFileSync(
  resolve(output, "release.json"),
  `${JSON.stringify(identity, null, 2)}\n`
);

console.log(`sync-template: msp.html now points at ${asset[1]}`);
