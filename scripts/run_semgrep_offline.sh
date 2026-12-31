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

# Validate the mounted checkout before cloning, so a fresh clone cannot conceal
# tracked edits or untracked source. Ignored tool caches are not scan inputs.
git config --global --add safe.directory /src
# Local clone validates the Git directory itself under the container's owner.
# Trust only this mounted repository in the disposable global configuration.
git config --global --add safe.directory /src/.git
actual_head=$(git -C /src rev-parse --verify 'HEAD^{commit}')
actual_base=$(git -C /src rev-parse --verify "${MSP_BASE_SHA}^{commit}")
if [ "$actual_head" != "$MSP_HEAD_SHA" ] || [ "$actual_base" != "$MSP_BASE_SHA" ]; then
    printf '%s\n' 'The offline checkout does not match the PR revision metadata.' >&2
    exit 2
fi
source_status=$(git --no-optional-locks -C /src status --porcelain --untracked-files=all)
if [ -n "$source_status" ]; then
    printf '%s\n' 'The scanner checkout must be clean before comparing revisions.' >&2
    exit 2
fi

# Semgrep writes a baseline checkout during a differential scan. A local clone
# retains Git history and committed source without reading restrictive ignored
# files such as pre-commit's .ruff_cache. No hardlinks or writes reach /src.
git clone --quiet --no-hardlinks --no-checkout /src /tmp/msp-semgrep-source
cd /tmp/msp-semgrep-source
git config --global --add safe.directory /tmp/msp-semgrep-source
git checkout --quiet --detach "$MSP_HEAD_SHA"

baseline=$(git merge-base "$MSP_BASE_SHA" "$MSP_HEAD_SHA")
if [ "$baseline" = "$MSP_HEAD_SHA" ]; then
    printf '%s\n' 'The PR head cannot be its own scan baseline.' >&2
    exit 2
fi
printf 'PR head: %s\nPR base: %s\nScan merge base: %s\n' "$actual_head" "$actual_base" "$baseline"

# The only writable host mount is the dedicated results directory. Keep the raw
# report and actual revision/engine evidence for the separately reviewed gate.
printf '{"head_commit":"%s","baseline_commit":"%s"}\n' "$actual_head" "$baseline" \
    > /results/source-revisions.json
semgrep --version > /results/engine-version.txt

# Keep both pinned rule sets, parser-error enforcement, and the raw finding exit
# status. The workflow evaluates only individually reviewed, unchanged findings;
# a passing reviewed baseline does not mean this raw report has zero findings.
exec semgrep scan --oss-only --metrics=off --disable-version-check --error --strict \
    --json --output /results/semgrep.json \
    --baseline-commit "$baseline" \
    --config /rules/frappe --config /rules/python-correctness.yml .
