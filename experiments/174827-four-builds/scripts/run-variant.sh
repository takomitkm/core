#!/usr/bin/env bash
# Run one LibreOffice binary variant headless on a DOCX file and convert it to PDF.
#
# Usage: run-variant.sh <S0|S1|S2|S3> /path/to/file.docx [timeout-seconds]
#
# Environment overrides:
#   LO_RUN_TIMEOUT   default timeout in seconds (default: 180)
#   LO_RUNS_DIR      directory that receives one isolated subdirectory per run
#                    (default: <package-root>/runs)
#
# Behaviour:
#   - takes the exclusive runtime lock for the whole run (no concurrent switch/run)
#   - refuses to start if another process is already using the runtime without the lock
#   - installs the requested variant's files, verifies SHA-256 of the whole runtime
#   - uses a brand-new LibreOffice user profile for this run
#   - runs headless DOCX -> PDF with a bounded timeout, kills the process group on timeout
#   - records exit code, elapsed time, variant, actual build id, source sha and binary hashes
#     in <run-dir>/result.json
set -u
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

usage() {
    cat >&2 <<'EOF'
usage: run-variant.sh <S0|S1|S2|S3> /path/to/file.docx [timeout-seconds]
EOF
    exit 1
}

json_escape() {
    # Minimal JSON string escaping for values written into result.json.
    printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/\t/\\t/g' | tr '\n' ' '
}

main() {
    local variant="${1:-}" docx="${2:-}" timeout_s="${3:-${LO_RUN_TIMEOUT:-180}}"
    [ -n "$variant" ] && [ -n "$docx" ] || usage
    validate_variant "$variant"
    case "$timeout_s" in
        ''|*[!0-9]*) die "timeout must be an integer number of seconds, got: $timeout_s" ;;
    esac
    [ -f "$docx" ] || die "input document not found: $docx"
    local docx_abs
    docx_abs="$(cd "$(dirname "$docx")" && pwd)/$(basename "$docx")"

    acquire_runtime_lock
    trap 'release_runtime_lock' EXIT

    refuse_if_runtime_in_use
    install_variant_files "$variant"
    if ! verify_runtime_state "$variant"; then
        die "hash verification failed after installing variant $variant; refusing to execute"
    fi

    local source_sha build_id
    source_sha="$(variant_source_sha "$variant")"
    build_id="$(variant_build_id "$variant")"
    {
        printf 'variant=%s\n' "$variant"
        printf 'source_sha=%s\n' "$source_sha"
        printf 'build_id=%s\n' "$build_id"
        printf 'switched_at=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    } > "$ACTIVE_FILE"

    local runs_dir="${LO_RUNS_DIR:-$ROOT/runs}"
    mkdir -p "$runs_dir"
    local stamp run_dir
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    run_dir="$runs_dir/${variant}-${stamp}-$$"
    mkdir -p "$run_dir/out" "$run_dir/profile"

    local started_utc started_ns
    started_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    started_ns="$(date +%s%N)"

    # Actual version/build-id reported by the selected binaries (fresh profile).
    local version_out version_rc
    mkdir -p "$run_dir/version-profile"
    version_out="$(timeout 60 "$RUNTIME/program/soffice" \
        -env:UserInstallation="file://$run_dir/version-profile" \
        --headless --version 2>&1)"
    version_rc=$?

    # Headless DOCX -> PDF conversion in its own session/process group.
    local soffice_log="$run_dir/soffice.log"
    local -a cmd=(
        "$RUNTIME/program/soffice"
        "--headless"
        "--invisible"
        "--norestore"
        "--nolockcheck"
        "--nodefault"
        "--nofirststartwizard"
        "-env:UserInstallation=file://$run_dir/profile"
        "--convert-to" "pdf"
        "--outdir" "$run_dir/out"
        "$docx_abs"
    )
    setsid "${cmd[@]}" >"$soffice_log" 2>&1 &
    local child=$!
    local pgid
    pgid="$(ps -o pgid= -p "$child" 2>/dev/null | tr -d ' ')"
    [ -n "$pgid" ] || pgid="$child"

    local timed_out=0
    while kill -0 "$child" 2>/dev/null; do
        local now_ns elapsed_s
        now_ns="$(date +%s%N)"
        elapsed_s=$(( (now_ns - started_ns) / 1000000000 ))
        if [ "$elapsed_s" -ge "$timeout_s" ]; then
            timed_out=1
            kill -TERM -"$pgid" 2>/dev/null || true
            sleep 2
            kill -KILL -"$pgid" 2>/dev/null || true
            break
        fi
        sleep 0.2
    done
    wait "$child" 2>/dev/null
    local rc=$?
    # Make sure no stray process from the group survives.
    sleep 0.2
    kill -KILL -"$pgid" 2>/dev/null || true

    local finished_utc finished_ns elapsed_ms
    finished_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    finished_ns="$(date +%s%N)"
    elapsed_ms=$(( (finished_ns - started_ns) / 1000000 ))

    local docx_sha
    docx_sha="$(sha256sum -- "$docx_abs" | awk '{print $1}')"

    # Variant binary hashes recorded from the manifest that was just verified.
    local variant_hash_lines
    variant_hash_lines="$(cat "$MANIFESTS/runtime-$variant.sha256")"

    local pdf_path="" pdf_sha="" pdf_size="null"
    local expected_pdf="$run_dir/out/$(basename "${docx_abs%.*}").pdf"
    if [ -f "$expected_pdf" ]; then
        pdf_path="$expected_pdf"
        pdf_sha="$(sha256sum -- "$expected_pdf" | awk '{print $1}')"
        pdf_size="$(stat -c %s -- "$expected_pdf")"
    fi

    local result="$run_dir/result.json"
    {
        printf '{\n'
        printf '  "variant": "%s",\n' "$variant"
        printf '  "source_sha": "%s",\n' "$source_sha"
        printf '  "declared_build_id": "%s",\n' "$build_id"
        printf '  "soffice_version_output": "%s",\n' "$(json_escape "$version_out")"
        printf '  "soffice_version_exit_code": %s,\n' "$version_rc"
        printf '  "runtime_dir": "%s",\n' "$(json_escape "$RUNTIME")"
        printf '  "document": "%s",\n' "$(json_escape "$docx_abs")"
        printf '  "document_sha256": "%s",\n' "$docx_sha"
        printf '  "timeout_seconds": %s,\n' "$timeout_s"
        printf '  "timed_out": %s,\n' "$([ "$timed_out" -eq 1 ] && echo true || echo false)"
        printf '  "exit_code": %s,\n' "$rc"
        printf '  "elapsed_ms": %s,\n' "$elapsed_ms"
        printf '  "started_utc": "%s",\n' "$started_utc"
        printf '  "finished_utc": "%s",\n' "$finished_utc"
        printf '  "output_dir": "%s",\n' "$(json_escape "$run_dir/out")"
        printf '  "soffice_log": "%s",\n' "$(json_escape "$soffice_log")"
        printf '  "pdf": '
        if [ -n "$pdf_path" ]; then
            printf '{"path": "%s", "size": %s, "sha256": "%s"},\n' "$(json_escape "$pdf_path")" "$pdf_size" "$pdf_sha"
        else
            printf 'null,\n'
        fi
        printf '  "variant_files_sha256": {\n'
        local first=1 line h p
        while IFS= read -r line || [ -n "$line" ]; do
            case "$line" in ''|'#'*) continue ;; esac
            h="${line%%  *}"; p="${line#*  }"
            if [ "$first" -eq 1 ]; then first=0; else printf ',\n'; fi
            printf '    "%s": "%s"' "$(json_escape "$p")" "$h"
        done <<< "$variant_hash_lines"
        printf '\n  }\n'
        printf '}\n'
    } > "$result"

    printf 'variant:        %s\n' "$variant"
    printf 'run dir:        %s\n' "$run_dir"
    printf 'result:         %s\n' "$result"
    printf 'exit code:      %s\n' "$rc"
    printf 'timed out:      %s\n' "$([ "$timed_out" -eq 1 ] && echo yes || echo no)"
    printf 'elapsed:        %s ms\n' "$elapsed_ms"
    if [ -n "$pdf_path" ]; then
        printf 'pdf:            %s (%s bytes, sha256 %s)\n' "$pdf_path" "$pdf_size" "$pdf_sha"
        exit "$rc"
    fi
    printf 'pdf:            NOT PRODUCED\n'
    if [ "$timed_out" -eq 1 ]; then
        exit 124
    fi
    exit "$rc"
}

main "$@"
