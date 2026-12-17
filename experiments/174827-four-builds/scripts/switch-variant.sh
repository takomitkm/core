#!/usr/bin/env bash
# Select one of the four LibreOffice binary variants (S0, S1, S2, S3) inside
# this package and make $ROOT/runtime contain exactly that variant's files.
#
# Usage: switch-variant.sh <S0|S1|S2|S3>
#
# Guarantees:
#   - refuses to switch while a LibreOffice process is using the runtime
#   - exclusive non-blocking flock: no concurrent switch/run on the same runtime
#   - installs the selected variant's binary files atomically
#   - verifies SHA-256 of every runtime file (common + variant) before returning
#   - writes .active-variant with the selected variant and its build id
set -u
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

main() {
    local variant="${1:-}"
    if [ -z "$variant" ]; then
        die "usage: $0 <S0|S1|S2|S3>"
    fi
    validate_variant "$variant"

    acquire_runtime_lock
    trap 'release_runtime_lock' EXIT

    refuse_if_runtime_in_use
    install_variant_files "$variant"

    if ! verify_runtime_state "$variant"; then
        die "hash verification failed after installing variant $variant; runtime is NOT in a trusted state"
    fi

    local build_id source_sha
    build_id="$(variant_build_id "$variant")"
    source_sha="$(variant_source_sha "$variant")"
    {
        printf 'variant=%s\n' "$variant"
        printf 'source_sha=%s\n' "$source_sha"
        printf 'build_id=%s\n' "$build_id"
        printf 'switched_at=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    } > "$ACTIVE_FILE"

    printf 'active variant: %s\n' "$variant"
    printf 'source sha:     %s\n' "$source_sha"
    printf 'build id:       %s\n' "$build_id"
}

main "$@"
