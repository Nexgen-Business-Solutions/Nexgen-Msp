# Pre-commit remediation and review

This follow-up repairs the existing all-files pre-commit gate without dropping its rules. The separate network-isolated Semgrep workflow is recorded in the development plan. Work started from the source tree published as candidate `1da591c`; the PR baseline is `3dd2e89`.

## Reproduced scope

Using the repository's pinned Ruff 0.14.10:

| Checkout | Lint findings | Files with findings | Files needing formatting |
| --- | ---: | ---: | ---: |
| Original baseline `3dd2e89` | 133 | 68 | 261 |
| Integrated candidate `1da591c` | 154 | 82 | 279 |

The pre-commit configuration, Ruff configuration, and linter workflow were unchanged from the baseline. The full local hook run also reproduced JSON comments in `frontend/tsconfig.node.json`, one trailing-whitespace line in the invoice print template, and Prettier changes in the two frontend tooling scripts. These were source-check failures; dependency setup completed locally after using the workspace's existing trusted CA bundle for Git.

GitHub run `52815879517`, job `163489044661`, reports a pre-commit exit status of 1. The job-log connector returned a transport error twice, so the complete remote log was unavailable. Public annotations show a Node-runtime warning for the nested cache action and the nonzero exit; they do not establish a cache setup failure. No speculative workflow or action-version change was made.

## Separate, reviewable changes

### Python normalization

This commit contains the pinned import sorter and formatter only: 279 Python files, with 55 import-sort findings fixed. The large line count comes mainly from the existing tab-indentation and quote/layout policy. No unsafe Ruff fixes were used.

Every changed Python file was parsed before and after. After excluding import nodes and docstrings, all executable ASTs were identical. Import ordering was reviewed separately, because AST equality without imports cannot prove initialization safety. Independent review found identical atomic import/alias multisets, no imports moved across executable statements or scope boundaries, and 32 module-level groups that actually changed atom order. The static module/class-body import graph across 421 application modules had no cycles. The existing repeated `frappe`/`frappe.auth` binding retained its relative order. Native Frappe registration and dynamic-import behavior remain part of the integration CI gate.

### Other mechanical normalization

Prettier formats `frontend/eslint.config.js` and `frontend/sync-template.mjs`; independent parser comparisons found identical JavaScript ASTs. Removing two comments from `frontend/tsconfig.node.json` makes it strict JSON without changing any compiler option. The invoice HTML change removes whitespace from one blank line.

### Generated output exclusion

Only the Prettier and ESLint generated-file exclusions gain `nexgen_msp/public/frontend/.*`. This is the exact Vite `outDir`, with `emptyOutDir: true`, and follows the existing `public/dist` exclusion. Generated minified bundles are rebuilt and checked by the build/release pipeline. Source under `frontend/`, DocType scripts, and every other existing source path remains checked. No hook is removed or skipped, and no rule is disabled.

### Workflow configuration coverage

A later root check found that the original global exclusion `node_modules|.git` also matched `.github`. The exclusion now matches only actual `node_modules` and `.git` directory components. Both GitHub workflow files and the pre-commit configuration pass `check-yaml`; no source directory is newly excluded.

### Reviewed lint corrections

The remaining source-rule corrections are separate from the formatting commits:

- Six shared dictionaries are explicitly annotated `ClassVar[dict]`. Their values and sharing behavior are unchanged. The isolated closure harness receives the standard-library `ClassVar` binding because it intentionally removes production imports before compiling a class on Python 3.12.
- Unused bindings receive underscore-prefixed names; their calls, reads, and unpacking remain in place.
- Fourteen assigned lambdas become equivalent local functions with the same parameters, closures, and return expressions.
- Thirty-three reviewed list/tuple concatenations become ordered unpacking expressions. Operands are built-in lists/tuples, their slices, known tuple constants, `tuple(...)`, or `sorted(...)`; container kind and evaluation order are retained.
- Eight `zip` calls specify `strict=True`. The production invoice mapping already checks equal lengths immediately before pairing. The remaining calls pair equal-length fixture records or the two endpoints of a month; malformed fixture lengths now fail explicitly.
- Existing display punctuation is expressed with Unicode escapes, preserving the exact rendered strings and assertions. One explanatory comment uses an ordinary hyphen.
- `datetime.UTC` replaces the equivalent `timezone.utc` alias. Safe formatting/import cleanup follows the reviewed edits.

No application authorization, billing allocation, notification recipient, lifecycle, schema, or release decision was changed by these corrections.

## Verification

The mechanical-normalization and lint-correction state passed:

- All 12 configured pre-commit hooks with `pre-commit run --all-files`.
- All 105 isolated Python regressions.
- All 12 Desk/access compatibility tests.
- `npm --prefix frontend run lint`, using the existing workspace dependencies.
- Node syntax checks for both tooling scripts, JavaScript AST equivalence, identical TypeScript compiler options, and `git diff --check`.

Reproduction commands, after creating a task virtual environment:

```sh
python -m pip install pre-commit==4.5.1 ruff==0.14.10
pre-commit run --all-files
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests -p test_desk_landing.py -v
npm --prefix frontend run lint
```

Local verification used Python 3.12.16 and Node 24.24.0. The project CI uses Python 3.14 and remains responsible for real Frappe/ERPNext imports, native tests, Semgrep, and the exact published candidate. No local bench or site was used. These local checks involved no production operation, deployment, credentials or authentication-state artifact. Branch publication and subsequent native CI evidence are recorded in the development plan.
