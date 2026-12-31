# Frontend dependency review

The frontend installation log for candidate `8c97f3` reported 20 npm dependency
advisories. The existing `Vulnerable Dependency Check` job ran `pip-audit` and
therefore did not clear the JavaScript graph. The source branch now also compares
the npm lockfile locally with downloaded public GitHub-reviewed advisory data.

## Data handling and comparison scope

Automatic approval review rejected an online `npm audit` because it would submit
the project's dependency metadata to the npm registry. That command was not
retried or moved to a remote runner. npm's automatic audit upload is disabled in
the installation/build commands and CI environment.

The replacement downloads the public `github/advisory-database` repository,
records its revision, and reads its reviewed JSON locally. The comparison has no
network calls and does not submit the lockfile, source, package graph or findings
to an external analysis service. Normal downloads of public dependency packages
remain necessary to install/build the application.

The reviewed snapshot is `bdd76e69c704729d194d158c914c20f90f7a456c`: 39,055 reviewed
records, including 8,078 active npm advisory records. Before correction, the local
comparison reported 31 direct version/advisory/path matches. After the dependency
refresh it reported two moderate development-dependency matches, no high or
critical match, and no comparison error. These direct matches are not the same
counting unit as npm's earlier 20-package summary.

The [before/after evidence](evidence/frontend-advisory-review-2026-12-30.json)
retains IDs, versions, paths and severity without describing these as separately
exploited application defects. The comparison covers this public reviewed
snapshot and the recorded lockfile; it is not a general security certification or
proof against undisclosed vulnerabilities.

## Changes

| Dependency | Before | Resolved candidate | Reason |
| --- | --- | --- | --- |
| React Router / DOM | 6.30.4 | 7.18.8 | The maintained 7.x line fixes the route-matching advisory affecting browser and server modes, plus redirect handling. Retain React 18 and the existing router APIs. |
| Vite | 6.4.3 | 6.4.6 | Apply the patched 6.x release, including the critical network-exposed development-server fix. The current development configuration binds to all interfaces, so this is a relevant build-environment correction. |
| jsdom / parse5 | 25.x / 7.3.0 | 27.4.0 / 8.1.1 | Use a jsdom release that officially depends on the corrected parser major, without forcing an incompatible transitive override. Node 24 is supported. |
| `xlsx` | 0.18.5 | Removed | Full-source search found no frontend import or use. Existing spreadsheet upload/export calls go to the backend and remain. Removing the unused library also removes its two advisory matches. |
| i18next family | i18next 24.2.3 and two integrations | Removed | No source import, initialization, provider or translation-hook use was found. The browser-translation protection in the app remains independent. |
| Supporting tools | Older locked versions | Compatible refreshed versions | Refresh cross-spawn, brace-expansion, js-yaml, nanoid, source-map-js and semver within supported version lines. semver is explicitly declared for the local comparator. |

Primary references:

- [React Router route-matching advisory](https://github.com/remix-run/react-router/security/advisories/GHSA-x8j4-g9rr-8j87)
- [React Router 7.18.3 DOM reexports](https://github.com/remix-run/react-router/blob/react-router@7.18.3/packages/react-router-dom/index.ts)
- [Vite patched versions and exposure condition](https://github.com/vitejs/vite/security/advisories/GHSA-p4f5-76q4-ffq7)
- [jsdom 27.4.0 dependencies and Node engines](https://github.com/jsdom/jsdom/blob/v27.4.0/package.json)
- [jsdom 27.4.0 changes](https://github.com/jsdom/jsdom/blob/v27.4.0/Changelog.md)
- [SheetJS prototype-pollution advisory](https://cdn.sheetjs.com/advisories/CVE-2023-30533)
- [SheetJS parser advisory](https://cdn.sheetjs.com/advisories/CVE-2024-22363)

## Remaining development-tool findings

Both remaining matches are `minimatch@10.2.6` beneath
`@typescript-eslint/typescript-estree`:

- [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4)
- [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249)

They remain reported. The new JavaScript gate fails for high, critical or unknown
severity, and for unsupported/indeterminate comparison data; its exit status zero
does not mean zero findings. A minimatch major override was not forced beneath a
consumer declaring a different range. Its future supported consumer upgrade
requires its own compatibility check. No finding-specific suppression was added.

## Comparator verification and limits

Independent review reproduced five failing cases in nine tests before correction.
All nine now pass. Invalid explicit versions and malformed intervals fail
explicitly, including invalid data appearing after a valid earlier match. Linked
packages are explicitly unsupported rather than silently skipped. Scoped package
names, nested installations and named aliases retain their canonical identity.

The comparator reads npm lockfile v2/v3 and public reviewed npm advisories. It
does not assess runtime reachability automatically. Unsupported version data or
linked dependencies need review; they cannot become a silent clean result.

The upgraded application passes frontend ESLint, TypeScript compilation and the
production Vite 6.4.6 build. The build still warns about its large main bundle;
compilation is not a performance result. The complete frontend regression suite
and real-browser acceptance remain required. Short probes and a successful
dependency comparison are not substitutes. In particular, rerun dirty-navigation
blockers, company switching, deep links, role redirects, overlays and rich-text
selection after the router and jsdom changes.

## Complete-suite follow-up

The first complete run on the upgraded dependencies finished **901 passed /
6 failed**, across 88 files and 907 cases. All six failures were investigated:

- Account-invitation setup now awaits the visible loaded account identity before
  its existing accessible-button query. Delivery assertions and timeouts remain.
- Select links its visible label and value with `aria-labelledby`, preserving the
  explicit `ariaLabel` override and avoiding CSS-dependent word spacing.
- Overlay focus candidates are collected in document order and then filtered for
  disabled controls, negative tab indices and hidden ancestors. Existing forward
  Tab, Escape and navigation checks remain; reverse Tab and exclusions are covered.

All three previously failing files subsequently passed together: **24 tests**,
including four added accessibility regressions. The customer exemption test is
unchanged. Full exact-candidate frontend CI remains required; a targeted rerun is
not reported as a later complete-suite pass.
