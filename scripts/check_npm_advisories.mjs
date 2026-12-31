/** Compare a local lockfile with downloaded public GHSA data. No network calls. */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(
  new URL("../frontend/package.json", import.meta.url)
);
const semver = require("semver");

export function affectedVersion(version, affected) {
  if (!semver.valid(version))
    throw new Error(`Unsupported installed version: ${version}`);
  const versions = affected.versions === undefined ? [] : affected.versions;
  const ranges = affected.ranges === undefined ? [] : affected.ranges;
  if (!Array.isArray(versions) || !Array.isArray(ranges))
    throw new Error("Invalid affected-version data");
  for (const candidate of versions) {
    if (typeof candidate !== "string" || !semver.valid(candidate))
      throw new Error(`Unsupported advisory version: ${candidate}`);
  }

  // Validate the complete record before matching. Otherwise a valid early match
  // can hide unsupported data, and an invalid interval can look unaffected.
  const intervals = [];
  for (const range of ranges) {
    if (
      !range ||
      !["SEMVER", "ECOSYSTEM"].includes(range.type) ||
      !Array.isArray(range.events) ||
      !range.events.length
    ) {
      throw new Error(
        `Unsupported npm advisory range: ${JSON.stringify(range)}`
      );
    }
    let active = false;
    let introduced = null;
    let previousEnd = null;
    for (const event of range.events) {
      const keys =
        event && typeof event === "object" && !Array.isArray(event)
          ? Object.keys(event)
          : [];
      if (
        keys.length !== 1 ||
        !["introduced", "fixed", "last_affected", "limit"].includes(keys[0])
      ) {
        throw new Error(`Invalid advisory event: ${JSON.stringify(event)}`);
      }
      const key = keys[0];
      if (typeof event[key] !== "string")
        throw new Error(`Invalid advisory version: ${JSON.stringify(event)}`);
      if (key === "introduced") {
        if (active)
          throw new Error("Invalid advisory interval: repeated introduction");
        introduced = event.introduced === "0" ? null : event.introduced;
        if (introduced !== null && !semver.valid(introduced))
          throw new Error("Invalid introduced version");
        if (
          previousEnd &&
          (introduced === null ||
            semver.lt(introduced, previousEnd.version) ||
            (previousEnd.inclusive &&
              semver.eq(introduced, previousEnd.version)))
        ) {
          throw new Error(
            "Invalid advisory interval: unordered or overlapping events"
          );
        }
        active = true;
        continue;
      }
      if (!active || !semver.valid(event[key]))
        throw new Error("Invalid advisory interval");
      const inclusive = key === "last_affected";
      if (
        introduced !== null &&
        (inclusive
          ? semver.gt(introduced, event[key])
          : semver.gte(introduced, event[key]))
      ) {
        throw new Error("Invalid advisory interval: empty or reversed bounds");
      }
      intervals.push({ introduced, end: event[key], inclusive });
      previousEnd = { version: event[key], inclusive };
      active = false;
    }
    if (active) intervals.push({ introduced, end: null, inclusive: false });
  }
  if (!intervals.length && !versions.length)
    throw new Error("Advisory has no affected-version data");
  return (
    versions.some((candidate) => semver.eq(version, candidate)) ||
    intervals.some(({ introduced, end, inclusive }) => {
      const lower = introduced === null || semver.gte(version, introduced);
      const upper =
        end === null ||
        (inclusive ? semver.lte(version, end) : semver.lt(version, end));
      return lower && upper;
    })
  );
}

function* advisoryFiles(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const name = path.join(directory, entry.name);
    if (entry.isDirectory()) yield* advisoryFiles(name);
    else if (entry.isFile() && name.endsWith(".json")) yield name;
  }
}

export function compareLockfile(lock, advisoryDirectory) {
  if (!lock.packages || ![2, 3].includes(lock.lockfileVersion))
    throw new Error("A v2/v3 npm lockfile is required");
  const installed = new Map();
  for (const [location, value] of Object.entries(lock.packages)) {
    if (value.link)
      throw new Error(
        `Unsupported linked dependency at ${location}; its target is not compared`
      );
    const parts = location.split("/");
    const scoped = parts.at(-2)?.startsWith("@");
    const start = parts.length - (scoped ? 2 : 1);
    if (parts[start - 1] !== "node_modules") {
      if (parts.includes("node_modules"))
        throw new Error(`Unsupported dependency path: ${location}`);
      continue;
    }
    const pathName = parts.slice(start).join("/");
    if (!parts.at(-1) || (pathName.startsWith("@") && !scoped))
      throw new Error(`Unsupported dependency path: ${location}`);
    const name = value.name || pathName;
    if (typeof name !== "string" || !name)
      throw new Error(`Unsupported package name at ${location}`);
    if (!semver.valid(value.version))
      throw new Error(`Cannot compare ${name} at ${location}`);
    const versions = installed.get(name) || [];
    versions.push({
      version: value.version,
      path: location,
      development: value.dev === true,
    });
    installed.set(name, versions);
  }
  if (!installed.size)
    throw new Error("The lockfile contains no dependency versions");

  const findings = [];
  const errors = [];
  let reviewedRecords = 0;
  let npmRecords = 0;
  for (const file of advisoryFiles(advisoryDirectory)) {
    const advisory = JSON.parse(fs.readFileSync(file, "utf8"));
    reviewedRecords += 1;
    if (advisory.withdrawn) continue;
    const npm = (advisory.affected || []).filter(
      (entry) => entry.package?.ecosystem === "npm"
    );
    if (npm.length) npmRecords += 1;
    for (const affected of npm) {
      const name = affected.package.name;
      for (const item of installed.get(name) || []) {
        try {
          if (!affectedVersion(item.version, affected)) continue;
          findings.push({
            id: advisory.id,
            package: name,
            ...item,
            severity: (
              advisory.database_specific?.severity || "UNKNOWN"
            ).toLowerCase(),
            summary: advisory.summary,
            url: `https://github.com/advisories/${advisory.id}`,
            fixed: (affected.ranges || []).flatMap((range) =>
              range.events
                .filter((event) => event.fixed)
                .map((event) => event.fixed)
            ),
          });
        } catch (error) {
          errors.push({
            id: advisory.id,
            package: name,
            version: item.version,
            error: error.message,
          });
        }
      }
    }
  }
  if (!reviewedRecords || !npmRecords)
    throw new Error(
      "The public advisory data is empty or contains no npm records"
    );
  findings.sort((a, b) =>
    `${a.package}:${a.id}:${a.path}`.localeCompare(
      `${b.package}:${b.id}:${b.path}`
    )
  );
  return {
    source:
      "Public GitHub-reviewed advisory JSON; comparison performed locally without network access",
    reviewedRecords,
    npmRecords,
    installedPackages: installed.size,
    findings,
    errors,
  };
}

if (
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    const [lockfile, advisoryDirectory] = process.argv.slice(2);
    if (!lockfile || !advisoryDirectory)
      throw new Error(
        "Usage: node scripts/check_npm_advisories.mjs LOCKFILE PUBLIC_REVIEWED_DIRECTORY"
      );
    const report = compareLockfile(
      JSON.parse(fs.readFileSync(lockfile, "utf8")),
      advisoryDirectory
    );
    process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
    process.exitCode = report.errors.length
      ? 2
      : report.findings.some((finding) =>
          ["high", "critical", "unknown"].includes(finding.severity)
        )
      ? 1
      : 0;
  } catch (error) {
    process.stderr.write(`${error.message}\n`);
    process.exitCode = 2;
  }
}
