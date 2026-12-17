#!/usr/bin/env bash
# Verify all four binary configurations WITHOUT running a document conversion.
#
# Usage: verify-variants.sh [--full]
#
#   (default)  Verify every variant's own files against its manifest, verify the
#              common runtime files against the common manifest, check that all
#              variants provide the exact same set of variant-specific paths, and
#              check that common + variant == the complete runtime manifest.
#   --full     Additionally, for each variant, materialise a scratch runtime
#              (copy of runtime/ + overlay of variants/<V>/) in a temporary
#              directory and verify it against manifests/runtime-<V>.sha256.
set -u
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

FULL=0
[ "${1:-}" = "--full" ] && FULL=1

manifest_paths() {
    # Print the sorted list of relpaths in a sha256sum-style manifest.
    awk 'NF>=2 {p=$0; sub(/^[^ ]+  /, "", p); print p}' "$1" | LC_ALL=C sort
}

rc=0

# 1. common runtime files
if ! verify_checksum_manifest "$MANIFESTS/common-files.sha256" "$RUNTIME" "runtime/common"; then
    rc=1
fi
verify_symlink_manifest "$MANIFESTS/common-links.txt" "$RUNTIME" "runtime/common-links" || rc=1
verify_runtime_path_set S0 || rc=1

# 1b. the runtime directory itself must be in a consistent variant state:
#     the active variant's files must match its manifest (baseline S0 if no marker yet).
active_variant="S0"
if [ -f "$ACTIVE_FILE" ]; then
    active_variant="$(sed -n 's/^variant=//p' "$ACTIVE_FILE" | head -n 1)"
    case "$active_variant" in
        S0|S1|S2|S3) ;;
        *) printf 'FAIL: %s names unknown variant "%s"\n' "$ACTIVE_FILE" "$active_variant" >&2; rc=1; active_variant=S0 ;;
    esac
fi
if ! verify_checksum_manifest "$MANIFESTS/runtime-$active_variant.sha256" "$RUNTIME" "runtime state ($active_variant)"; then
    rc=1
fi
verify_symlink_manifest "$MANIFESTS/runtime-$active_variant.links.txt" "$RUNTIME" "runtime state ($active_variant) links" || rc=1

# 2. per-variant files
for v in $ALL_VARIANTS; do
    if [ ! -d "$VARIANTS_DIR/$v" ]; then
        printf 'FAIL variant %s: missing directory %s\n' "$v" "$VARIANTS_DIR/$v" >&2
        rc=1
        continue
    fi
    if ! verify_checksum_manifest "$MANIFESTS/variant-$v.sha256" "$VARIANTS_DIR/$v" "variant $v"; then
        rc=1
    fi
    verify_symlink_manifest "$MANIFESTS/variant-$v.links.txt" "$VARIANTS_DIR/$v" "variant $v links" || rc=1

    # exact path set: variant dir must contain exactly the paths in variant-paths.txt
    want="$(LC_ALL=C sort "$MANIFESTS/variant-paths.txt")"
    have="$(cd "$VARIANTS_DIR/$v" && find . -mindepth 1 \( -type f -o -type l \) -printf '%P\n' | LC_ALL=C sort)"
    if [ "$want" != "$have" ]; then
        printf 'FAIL variant %s: file set differs from manifests/variant-paths.txt\n' "$v" >&2
        printf '  expected:\n%s\n  actual:\n%s\n' "$want" "$have" >&2
        rc=1
    fi

    # common + variant must equal the complete runtime manifest for this variant
    combined="$(mktemp)"
    cat "$MANIFESTS/common-files.sha256" "$MANIFESTS/variant-$v.sha256" | LC_ALL=C sort > "$combined"
    if ! diff -q <(LC_ALL=C sort "$MANIFESTS/runtime-$v.sha256") "$combined" >/dev/null; then
        printf 'FAIL variant %s: common+variant manifests do not add up to runtime-%s.sha256\n' "$v" "$v" >&2
        rc=1
    fi
    rm -f "$combined"
done

# 3. all variants must cover exactly the same path set
for v in $ALL_VARIANTS; do
    if ! diff -q <(manifest_paths "$MANIFESTS/variant-$v.sha256") <(LC_ALL=C sort "$MANIFESTS/variant-paths.txt") >/dev/null; then
        printf 'FAIL variant %s: manifest paths differ from variant-paths.txt\n' "$v" >&2
        rc=1
    fi
done

# 4. optional full materialisation check
if [ "$FULL" -eq 1 ]; then
    tmpbase="$(mktemp -d "${TMPDIR:-/tmp}/lo-variants-verify.XXXXXX")"
    trap 'rm -rf -- "$tmpbase"' EXIT
    for v in $ALL_VARIANTS; do
        sim="$tmpbase/$v"
        mkdir -p "$sim"
        cp -a "$RUNTIME/." "$sim/"
        cp -a "$VARIANTS_DIR/$v/." "$sim/"
        if ! verify_checksum_manifest "$MANIFESTS/runtime-$v.sha256" "$sim" "simulated runtime $v"; then
            rc=1
        fi
        verify_symlink_manifest "$MANIFESTS/runtime-$v.links.txt" "$sim" "simulated runtime $v links" || rc=1
        # clean up the copy to bound disk usage
        rm -rf -- "$sim"
    done
fi

if [ "$rc" -eq 0 ]; then
    printf 'ALL VARIANTS VERIFIED\n'
else
    printf 'VERIFICATION FAILED\n' >&2
fi
exit "$rc"
