#!/bin/sh
# Invoked only inside the network-disabled, read-only scanner container.
set -eu

for revision in "${MSP_BASE_SHA-}" "${MSP_HEAD_SHA-}"; do
    case "$revision" in
        ''|*[!0-9a-f]*)
            printf '%s\n' 'The PR base and head must be explicit Git commit SHAs.' >&2
            exit 2
            ;;
    esac
    if [ "${#revision}" -ne 40 ]; then
        printf '%s\n' 'The PR base and head must be full Git commit SHAs.' >&2
        exit 2
    fi
done

if [ ! -d /src/.git ]; then
    printf '%s\n' 'The offline scan requires the full checkout and Git history.' >&2
    exit 2
fi

# Semgrep checks out the baseline during a differential scan. Copy both source
# and Git data so those writes never touch the runner's read-only source mount.
# Plain -R avoids ownership-preservation operations with all capabilities dropped.
mkdir /tmp/msp-semgrep-source
cp -R /src/. /tmp/msp-semgrep-source/
cd /tmp/msp-semgrep-source
git config --global --add safe.directory /tmp/msp-semgrep-source

actual_head=$(git rev-parse --verify 'HEAD^{commit}')
actual_base=$(git rev-parse --verify "${MSP_BASE_SHA}^{commit}")
if [ "$actual_head" != "$MSP_HEAD_SHA" ] || [ "$actual_base" != "$MSP_BASE_SHA" ]; then
    printf '%s\n' 'The offline checkout does not match the PR revision metadata.' >&2
    exit 2
fi
if [ -n "$(git status --porcelain --untracked-files=all)" ]; then
    printf '%s\n' 'The scanner checkout must be clean before comparing revisions.' >&2
    exit 2
fi
baseline=$(git merge-base "$MSP_BASE_SHA" "$MSP_HEAD_SHA")
if [ "$baseline" = "$MSP_HEAD_SHA" ]; then
    printf '%s\n' 'The PR head cannot be its own scan baseline.' >&2
    exit 2
fi
printf 'PR head: %s\nPR base: %s\nScan merge base: %s\n' "$actual_head" "$actual_base" "$baseline"

# Keep both pinned rule sets, parser-error enforcement, and failure on findings.
# A passing differential check does not clear findings inherited from the base.
exec semgrep scan --oss-only --metrics=off --disable-version-check --error --strict \
    --baseline-commit "$baseline" \
    --config /rules/frappe --config /rules/python-correctness.yml .
