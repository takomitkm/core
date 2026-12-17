#!/usr/bin/env bash
# Shared helpers for the tdf#174827 four-variant LibreOffice runtime package.
# Sourced by switch-variant.sh, run-variant.sh, restore-baseline.sh, verify-variants.sh.
# shellcheck shell=bash

set -u

# ROOT = package root (directory that contains runtime/, variants/, manifests/, scripts/)
_lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${LO_VARIANTS_ROOT:-$(cd "$_lib_dir/.." && pwd)}"
RUNTIME="$ROOT/runtime"
MANIFESTS="$ROOT/manifests"
VARIANTS_DIR="$ROOT/variants"
LOCK_FILE="$ROOT/.runtime.lock"
ACTIVE_FILE="$ROOT/.active-variant"
ALL_VARIANTS="S0 S1 S2 S3"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '%s\n' "$*" >&2; }

validate_variant() {
    case "${1:-}" in
        S0|S1|S2|S3) ;;
        *) die "unknown variant '${1:-}' (expected one of: $ALL_VARIANTS)" ;;
    esac
}

# Acquire the exclusive runtime lock (non-blocking). A second concurrent
# switch/run against the same runtime directory fails immediately instead of
# mixing files. Held on fd 9 for the life of the calling script.
acquire_runtime_lock() {
    exec 9>"$LOCK_FILE"
    if ! flock -n 9; then
        die "runtime lock is held by another process ($LOCK_FILE); refusing concurrent access to the runtime directory"
    fi
}

release_runtime_lock() {
    flock -u 9 2>/dev/null || true
}

# List PIDs of processes that have files from $RUNTIME mapped (or are running
# the runtime's binaries). Prints one pid per line.
runtime_users() {
    local pid exe maps
    for pid in /proc/[0-9]*; do
        pid="${pid#/proc/}"
        [ -r "/proc/$pid/maps" ] || continue
        exe="$(readlink "/proc/$pid/exe" 2>/dev/null || true)"
        case "$exe" in
            "$RUNTIME"/*) printf '%s\n' "$pid"; continue ;;
        esac
        if grep -qF -- "$RUNTIME" "/proc/$pid/maps" 2>/dev/null; then
            printf '%s\n' "$pid"
        fi
    done
}

refuse_if_runtime_in_use() {
    local users
    users="$(runtime_users | sort -u | tr '\n' ' ')"
    if [ -n "${users// /}" ]; then
        die "LibreOffice runtime is in use by running process(es): ${users}; close them before switching"
    fi
}

manifest_exists() {
    [ -f "$1" ]
}

# Verify a sha256sum-format manifest against a base directory.
# Lines: "<sha256>  <relpath>" (regular files). Blank lines / '#' comments ignored.
verify_checksum_manifest() {
    local manifest="$1" base="$2" label="${3:-$1}"
    [ -f "$manifest" ] || die "missing manifest: $manifest"
    local rc=0 count=0
    local line hash path actual
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in ''|'#'*) continue ;; esac
        hash="${line%%  *}"
        path="${line#*  }"
        count=$((count + 1))
        if [ ! -f "$base/$path" ] || [ -L "$base/$path" ]; then
            printf 'FAIL %s: missing or non-regular file: %s\n' "$label" "$path" >&2
            rc=1
            continue
        fi
        actual="$(sha256sum -- "$base/$path" | awk '{print $1}')"
        if [ "$actual" != "$hash" ]; then
            printf 'FAIL %s: hash mismatch: %s (expected %s, got %s)\n' "$label" "$path" "$hash" "$actual" >&2
            rc=1
        fi
    done < "$manifest"
    if [ "$rc" -ne 0 ]; then
        return 1
    fi
    printf 'OK   %s: %d files verified\n' "$label" "$count" >&2
    return 0
}

# Verify a symlink manifest: lines "<target>  <relpath>" (target relative or absolute).
verify_symlink_manifest() {
    local manifest="$1" base="$2" label="${3:-$manifest}"
    [ -f "$manifest" ] || return 0
    local rc=0 line target path actual
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in ''|'#'*) continue ;; esac
        target="${line%%  *}"
        path="${line#*  }"
        if [ ! -L "$base/$path" ]; then
            printf 'FAIL %s: expected symlink: %s\n' "$label" "$path" >&2
            rc=1
            continue
        fi
        actual="$(readlink -- "$base/$path")"
        if [ "$actual" != "$target" ]; then
            printf 'FAIL %s: symlink target mismatch: %s (expected %s, got %s)\n' "$label" "$path" "$target" "$actual" >&2
            rc=1
        fi
    done < "$manifest"
    return "$rc"
}

# Verify that the runtime directory contains exactly the files of variant $1
# (no missing files and no unexpected extra files/symlinks).
verify_runtime_path_set() {
    local variant="$1"
    local want actual
    want="$( { awk 'NF>=2 {p=$0; sub(/^[^ ]+  /, "", p); print p}' "$MANIFESTS/runtime-$variant.sha256"
               if [ -f "$MANIFESTS/runtime-$variant.links.txt" ]; then
                   awk 'NF>=2 {p=$0; sub(/^[^ ]+  /, "", p); print p}' "$MANIFESTS/runtime-$variant.links.txt"
               fi
             } | LC_ALL=C sort )"
    actual="$(cd "$RUNTIME" && find . -mindepth 1 \( -type f -o -type l \) -printf '%P\n' | LC_ALL=C sort)"
    if [ "$want" != "$actual" ]; then
        printf 'FAIL runtime path set differs from manifests/runtime-%s.sha256\n' "$variant" >&2
        diff <(printf '%s\n' "$want") <(printf '%s\n' "$actual") | head -40 >&2
        return 1
    fi
    return 0
}

# Verify a complete runtime state (common + variant files) for variant $1.
verify_runtime_state() {
    local variant="$1"
    validate_variant "$variant"
    verify_checksum_manifest "$MANIFESTS/common-files.sha256" "$RUNTIME" "runtime/common" || return 1
    verify_symlink_manifest "$MANIFESTS/common-links.txt" "$RUNTIME" "runtime/common-links" || return 1
    verify_checksum_manifest "$MANIFESTS/runtime-$variant.sha256" "$RUNTIME" "runtime/$variant" || return 1
    verify_symlink_manifest "$MANIFESTS/runtime-$variant.links.txt" "$RUNTIME" "runtime/$variant-links" || return 1
    verify_runtime_path_set "$variant" || return 1
    return 0
}

# Copy the variant-specific files of $1 over $RUNTIME (atomic per file).
install_variant_files() {
    local variant="$1"
    validate_variant "$variant"
    local vdir="$VARIANTS_DIR/$variant"
    [ -d "$vdir" ] || die "missing variant directory: $vdir"
    local path src dst tmp
    while IFS= read -r path || [ -n "$path" ]; do
        case "$path" in ''|'#'*) continue ;; esac
        src="$vdir/$path"
        dst="$RUNTIME/$path"
        [ -e "$src" ] || [ -L "$src" ] || die "variant $variant is missing required file: $src"
        [ -d "$(dirname "$dst")" ] || die "runtime directory missing: $(dirname "$dst")"
        tmp="$dst.variant-tmp.$$"
        cp -p -- "$src" "$tmp" || die "failed to copy $src -> $dst"
        mv -f -- "$tmp" "$dst" || die "failed to install $dst"
    done < "$MANIFESTS/variant-paths.txt"
}

variant_build_id() {
    local manifest="$MANIFESTS/build-info.json"
    [ -f "$manifest" ] || { printf 'unknown\n'; return 0; }
    # No jq dependency: pull the "build_id" of the requested variant with python3 if present.
    local variant="$1"
    if command -v python3 >/dev/null 2>&1; then
        python3 - "$manifest" "$variant" 2>/dev/null <<'PY' || printf 'unknown\n'
import json, sys
with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)
print(data["variants"][sys.argv[2]]["build_id"])
PY
    else
        printf 'unknown\n'
    fi
}

variant_source_sha() {
    local manifest="$MANIFESTS/build-info.json"
    local variant="$1"
    if command -v python3 >/dev/null 2>&1; then
        python3 - "$manifest" "$variant" 2>/dev/null <<'PY' || printf 'unknown\n'
import json, sys
with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)
print(data["variants"][sys.argv[2]]["source_sha"])
PY
    else
        printf 'unknown\n'
    fi
}
