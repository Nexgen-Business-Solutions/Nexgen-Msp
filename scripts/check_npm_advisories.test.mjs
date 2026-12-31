import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { affectedVersion, compareLockfile } from "./check_npm_advisories.mjs";

test("patched releases and multiple release lines are distinguished", () => {
  const affected = {
    ranges: [
      {
        type: "SEMVER",
        events: [
          { introduced: "4.0.0" },
          { fixed: "6.4.6" },
          { introduced: "7.0.0" },
          { fixed: "7.3.8" },
        ],
      },
    ],
  };
  for (const [version, expected] of [
    ["6.4.3", true],
    ["6.4.5", true],
    ["6.4.6", false],
    ["7.3.7", true],
    ["7.3.8", false],
    ["3.9.0", false],
  ]) {
    assert.equal(affectedVersion(version, affected), expected, version);
  }
});

test("inclusive last-affected, open intervals and prereleases keep their semantics", () => {
  assert.equal(
    affectedVersion("1.0.0", {
      ranges: [
        {
          type: "SEMVER",
          events: [{ introduced: "0" }, { last_affected: "1.0.0" }],
        },
      ],
    }),
    true
  );
  assert.equal(
    affectedVersion("1.0.1", {
      ranges: [
        {
          type: "SEMVER",
          events: [{ introduced: "0" }, { last_affected: "1.0.0" }],
        },
      ],
    }),
    false
  );
  assert.equal(
    affectedVersion("0.0.0-alpha.1", {
      ranges: [{ type: "SEMVER", events: [{ introduced: "0" }] }],
    }),
    true
  );
  assert.equal(
    affectedVersion("5.0.0-beta.3", {
      ranges: [
        {
          type: "SEMVER",
          events: [{ introduced: "5.0.0-beta.0" }, { fixed: "5.0.0-beta.4" }],
        },
      ],
    }),
    true
  );
  assert.equal(
    affectedVersion("5.0.0-beta.4", {
      ranges: [
        {
          type: "SEMVER",
          events: [{ introduced: "5.0.0-beta.0" }, { fixed: "5.0.0-beta.4" }],
        },
      ],
    }),
    false
  );
  assert.throws(() => affectedVersion("invalid", { versions: ["1.0.0"] }));
  assert.throws(() =>
    affectedVersion("1.0.0", {
      ranges: [{ type: "GIT", events: [{ introduced: "0" }] }],
    })
  );
});

test("a complete report retains development paths and refuses empty advisory input", () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "msp-public-advisory-"));
  const lock = {
    lockfileVersion: 3,
    packages: {
      "": { name: "local-app" },
      "node_modules/sample": { version: "1.0.0" },
      "node_modules/tool/node_modules/sample": { version: "1.1.0", dev: true },
    },
  };
  try {
    assert.throws(() => compareLockfile(lock, folder), /empty/);
    fs.writeFileSync(
      path.join(folder, "public.json"),
      JSON.stringify({
        id: "GHSA-sample",
        summary: "Known public boundary fixture",
        database_specific: { severity: "HIGH" },
        affected: [
          {
            package: { ecosystem: "npm", name: "sample" },
            ranges: [
              {
                type: "SEMVER",
                events: [{ introduced: "0" }, { fixed: "1.1.0" }],
              },
            ],
          },
        ],
      })
    );
    const report = compareLockfile(lock, folder);
    assert.equal(report.findings.length, 1);
    assert.equal(report.findings[0].path, "node_modules/sample");
    assert.equal(report.findings[0].development, false);
    assert.equal(report.errors.length, 0);
  } finally {
    fs.rmSync(folder, { recursive: true, force: true });
  }
});

test("unsupported explicit versions are errors before any version or interval can match", () => {
  // Both reviewed total4 records GHSA-pwvp-h579-hfxg/GHSA-q3x9-28f7-w8rc
  // contain this unsupported "12.0" value. Do not silently infer its meaning.
  for (const versions of [
    ["12.0"],
    ["12.0.0", "12.0"],
    ["12.0", "12.0.0"],
    null,
    "12.0.0",
    [null],
  ]) {
    assert.throws(() => affectedVersion("12.0.0", { versions }), /version/i);
    assert.throws(
      () =>
        affectedVersion("12.0.0", {
          versions,
          ranges: [{ type: "ECOSYSTEM", events: [{ introduced: "0" }] }],
        }),
      /version/i
    );
  }
  assert.equal(
    affectedVersion("1.0.0-beta.2", { versions: ["1.0.0-beta.2"] }),
    true
  );
  assert.equal(
    affectedVersion("1.0.0-beta.3", { versions: ["1.0.0-beta.2"] }),
    false
  );
});

test("every interval is validated before reporting a matching version as affected", () => {
  const matching = {
    type: "ECOSYSTEM",
    events: [{ introduced: "0" }, { fixed: "4.0.0" }],
  };
  const invalid = [
    { type: "ECOSYSTEM", events: [] },
    {
      type: "ECOSYSTEM",
      events: [{ introduced: "2.0.0" }, { fixed: "1.0.0" }],
    },
    {
      type: "ECOSYSTEM",
      events: [
        { introduced: "0" },
        { introduced: "2.0.0" },
        { fixed: "3.0.0" },
      ],
    },
    { type: "ECOSYSTEM", events: [{ introduced: "1.0.0", fixed: "2.0.0" }] },
    { type: "ECOSYSTEM", events: [{ fixed: "2.0.0" }] },
    { type: "ECOSYSTEM", events: [{ introduced: "0" }, { fixed: "2.0" }] },
    { type: "ECOSYSTEM", events: [{ introduced: null }] },
    {
      type: "ECOSYSTEM",
      events: [
        { introduced: "0" },
        { fixed: "3.0.0" },
        { introduced: "2.0.0" },
      ],
    },
    { type: "GIT", events: [{ introduced: "0" }] },
  ];
  for (const range of invalid) {
    const label = JSON.stringify(range);
    assert.throws(
      () => affectedVersion("1.0.0", { ranges: [range] }),
      undefined,
      label
    );
    assert.throws(
      () => affectedVersion("1.0.0", { ranges: [matching, range] }),
      undefined,
      label
    );
    assert.throws(
      () => affectedVersion("1.0.0", { versions: ["1.0.0"], ranges: [range] }),
      undefined,
      label
    );
  }
});

test("inclusive single-version intervals and exclusive limits remain representable", () => {
  assert.equal(
    affectedVersion("1.0.0", {
      ranges: [
        {
          type: "SEMVER",
          events: [{ introduced: "1.0.0" }, { last_affected: "1.0.0" }],
        },
      ],
    }),
    true
  );
  const limited = {
    ranges: [
      {
        type: "SEMVER",
        events: [
          { introduced: "0" },
          { limit: "1.0.0" },
          { introduced: "2.0.0" },
        ],
      },
    ],
  };
  for (const [version, expected] of [
    ["0.9.0", true],
    ["1.0.0", false],
    ["1.5.0", false],
    ["2.0.0", true],
  ]) {
    assert.equal(affectedVersion(version, limited), expected, version);
  }
});

function withAdvisories(
  names,
  callback,
  affected = {
    ranges: [
      { type: "ECOSYSTEM", events: [{ introduced: "0" }, { fixed: "2.0.0" }] },
    ],
  }
) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "msp-public-advisory-"));
  try {
    for (const [index, name] of names.entries()) {
      fs.writeFileSync(
        path.join(folder, `${index}.json`),
        JSON.stringify({
          id: `GHSA-local-${index}`,
          database_specific: { severity: "HIGH" },
          affected: [{ package: { ecosystem: "npm", name }, ...affected }],
        })
      );
    }
    callback(folder);
  } finally {
    fs.rmSync(folder, { recursive: true, force: true });
  }
}

test("unsupported linked packages fail rather than disappearing behind ordinary entries", () => {
  const lock = {
    lockfileVersion: 3,
    packages: {
      "": { name: "root" },
      "node_modules/benign": { version: "1.0.0" },
      "vendor/sample": { name: "sample", version: "1.0.0" },
      "node_modules/sample": { resolved: "vendor/sample", link: true },
    },
  };
  withAdvisories(["sample"], (folder) => {
    assert.throws(() => compareLockfile(lock, folder), /link/i);
  });
});

test("package path segments preserve scopes, nested packages and named aliases", () => {
  const names = [
    "@node_modules/sample",
    "@scope/node_modules",
    "@scope/sample",
  ];
  const lock = {
    lockfileVersion: 3,
    packages: {
      "": { name: "root" },
      "node_modules/@node_modules/sample": { version: "1.0.0" },
      "node_modules/@scope/node_modules": { version: "1.0.0" },
      "node_modules/parent/node_modules/@scope/sample": { version: "1.0.0" },
      "node_modules/sample-alias": { name: "@scope/sample", version: "1.0.0" },
    },
  };
  withAdvisories(names, (folder) => {
    const report = compareLockfile(lock, folder);
    assert.equal(report.errors.length, 0);
    assert.deepEqual(
      new Set(
        report.findings.map(
          ({ package: name, path: location }) => `${name}:${location}`
        )
      ),
      new Set([
        "@node_modules/sample:node_modules/@node_modules/sample",
        "@scope/node_modules:node_modules/@scope/node_modules",
        "@scope/sample:node_modules/parent/node_modules/@scope/sample",
        "@scope/sample:node_modules/sample-alias",
      ])
    );
  });
});

test("unsupported advisory data produces a comparison error instead of a clean report", () => {
  const lock = {
    lockfileVersion: 3,
    packages: {
      "": { name: "root" },
      "node_modules/total4": { version: "12.0.0" },
    },
  };
  withAdvisories(
    ["total4"],
    (folder) => {
      const report = compareLockfile(lock, folder);
      assert.equal(report.findings.length, 0);
      assert.equal(report.errors.length, 1);
      assert.equal(report.errors[0].package, "total4");
      assert.match(report.errors[0].error, /12\.0/);
    },
    { versions: ["12.0"] }
  );
});
