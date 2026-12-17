#!/usr/bin/env bash
# Build the four source variants (S0..S3) of LibreOffice 6.2.1.0.0+ at commit
# 7ed962571df02d1d7b286e7af534fadd717a8003 and snapshot each installed runtime.
#
# Variants (Change A = sw/source/core/text/txtfly.cxx,
#           Change B = writerfilter/source/dmapper/DomainMapperTableHandler.cxx):
#   S0  original commit (no revert)
#   S1  revert A only
#   S2  revert B only
#   S3  revert A and revert B
#
# Required environment:
#   SRC_DIR    git checkout of the LibreOffice core source (contains commit 7ed9625)
#   TOOLS_DIR  stable copy of build/ and patches/ (OUTSIDE SRC_DIR, because SRC_DIR is
#              switched between commits while this script runs)
#   OUT_DIR    output directory (runtime snapshots, meta json, logs)
# Optional:
#   JOBS (default: nproc), CC (default gcc-13), CXX (default g++-13)
#   VARIANTS (default: "S0 S1 S2 S3") - subset for quick local experiments
#   SKIP_CONFIGURE=1 (reuse an already-configured source tree)
set -euo pipefail

BASE_COMMIT="${BASE_COMMIT:-7ed962571df02d1d7b286e7af534fadd717a8003}"
PARENT_COMMIT="${PARENT_COMMIT:-66f633086e2cf0c814df04627bff810d08e73329}"

: "${SRC_DIR:?SRC_DIR must point at the LibreOffice core checkout}"
: "${TOOLS_DIR:?TOOLS_DIR must point at the directory holding build/ and patches/}"
: "${OUT_DIR:?OUT_DIR must be set}"

JOBS="${JOBS:-$(nproc)}"
# ccache must be part of CC/CXX explicitly: LO 6.2's --enable-ccache auto-detection
# mis-parses ccache >= 4.x `ccache -s` output and silently disables ccache.
CC="${CC:-ccache gcc-13}"
CXX="${CXX:-ccache g++-13}"
VARIANTS="${VARIANTS:-S0 S1 S2 S3}"

mkdir -p "$OUT_DIR/runtime" "$OUT_DIR/meta" "$OUT_DIR/logs"

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }

# ---------------------------------------------------------------------------
# 0. sanity: source checkout state
# ---------------------------------------------------------------------------
cd "$SRC_DIR"
git cat-file -e "$BASE_COMMIT^{commit}" || { echo "base commit $BASE_COMMIT missing in $SRC_DIR" >&2; exit 1; }
git cat-file -e "$PARENT_COMMIT^{commit}" || { echo "parent commit $PARENT_COMMIT missing in $SRC_DIR" >&2; exit 1; }
if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "source tree $SRC_DIR has uncommitted tracked changes; refusing to build" >&2
    exit 1
fi

# Deterministic variant commits: fixed author/committer/date so the commit SHA
# (and therefore the build id embedded in etc/setuprc) is reproducible.
export GIT_AUTHOR_NAME="takomitkm"
export GIT_AUTHOR_EMAIL="takomitkm@gmail.com"
export GIT_AUTHOR_DATE="2026-12-17T00:00:00 +0000"
export GIT_COMMITTER_NAME="takomitkm"
export GIT_COMMITTER_EMAIL="takomitkm@gmail.com"
export GIT_COMMITTER_DATE="2026-12-17T00:00:00 +0000"

declare -A VARIANT_PATCHES VARIANT_MSG VARIANT_SHA
VARIANT_PATCHES[S0]=""
VARIANT_PATCHES[S1]="$TOOLS_DIR/patches/revert-A.patch"
VARIANT_PATCHES[S2]="$TOOLS_DIR/patches/revert-B.patch"
VARIANT_PATCHES[S3]="$TOOLS_DIR/patches/revert-A.patch $TOOLS_DIR/patches/revert-B.patch"
VARIANT_MSG[S0]="S0 baseline (no revert)"
VARIANT_MSG[S1]="S1: revert A (restore footer exclusion in SwTextFly::GetTop)"
VARIANT_MSG[S2]="S2: revert B (restore footer exclusion in DomainMapperTableHandler::endTable)"
VARIANT_MSG[S3]="S3: revert A and revert B"

make_variant_commit() {
    local name="$1"
    if [ "$name" = "S0" ]; then
        VARIANT_SHA[S0]="$BASE_COMMIT"
        return 0
    fi
    git checkout -q --detach "$BASE_COMMIT"
    git reset -q "$BASE_COMMIT"
    local p
    for p in ${VARIANT_PATCHES[$name]}; do
        git apply --index "$p"
    done
    git -c commit.gpgsign=false commit -q --no-verify -m "experiment 174827 four-builds: ${VARIANT_MSG[$name]}"
    VARIANT_SHA[$name]="$(git rev-parse HEAD)"
}

log "resolving variant commits"
for v in $VARIANTS; do
    make_variant_commit "$v"
    log "variant $v -> source commit ${VARIANT_SHA[$v]}"
done
git checkout -q --detach "$BASE_COMMIT"

# ---------------------------------------------------------------------------
# 1. configure (once)
# ---------------------------------------------------------------------------
CONFIGURE_ARGS=(
    --with-lang=en-US
    --without-java
    --disable-python
    --disable-odk
    --disable-extensions
    --disable-extension-integration
    --disable-report-builder
    --disable-scripting-beanshell
    --disable-scripting-javascript
    --disable-gtk
    --disable-gtk3
    --disable-qt5
    --disable-kde4
    --disable-gstreamer-1-0
    --disable-dconf
    --disable-pdfimport
    --disable-pdfium
    --disable-postgresql-sdbc
    --disable-firebird-sdbc
    --disable-coinmp
    --disable-lpsolve
    --disable-online-update
    --disable-dbus
    --disable-evolution2
    --disable-avahi
    --disable-breakpad
    --disable-lotuswordpro
    --with-tls=openssl
    --with-system-nss
    --with-system-liblangtag
    --with-system-clucene
    --with-system-redland
    --with-system-lcms2
    --with-system-librevenge
    --with-system-libodfgen
    --with-system-libepubgen
    --with-system-libwpd
    --with-system-libwpg
    --with-system-libwps
    --with-system-libvisio
    --with-system-libcdr
    --with-system-libmspub
    --with-system-libmwaw
    --with-system-libetonyek
    --with-system-libfreehand
    --with-system-libebook
    --with-system-libabw
    --with-system-libpagemaker
    --with-system-libqxp
    --with-system-libzmf
    --with-system-libstaroffice
    --with-system-libeot
    --with-system-libnumbertext
    --with-system-xmlsec
    --without-myspell-dicts
    --disable-symbols
    --disable-dependency-tracking
    --without-help
    --without-doxygen
    --enable-ccache
    --with-parallelism="$JOBS"
)

if [ "${SKIP_CONFIGURE:-0}" != "1" ]; then
    log "autogen + configure"
    CC="$CC" CXX="$CXX" ./autogen.sh "${CONFIGURE_ARGS[@]}" > "$OUT_DIR/logs/configure.log" 2>&1 || {
        echo "configure failed; tail of $OUT_DIR/logs/configure.log:" >&2
        tail -n 80 "$OUT_DIR/logs/configure.log" >&2
        exit 1
    }
fi

# Save the resolved configure command line for the manifests.
{
    printf 'CC=%s\nCXX=%s\nJOBS=%s\n' "$CC" "$CXX" "$JOBS"
    printf 'CONFIGURE_ARGS=%s\n' "${CONFIGURE_ARGS[*]}"
    printf 'CONFIGURE_LOG_SHA256=%s\n' "$(sha256sum "$OUT_DIR/logs/configure.log" | awk '{print $1}')"
} > "$OUT_DIR/logs/configure.meta.txt"

log "configure done (log: $OUT_DIR/logs/configure.log)"

# The bundled boost 1.66 uses std::allocator::rebind, which was removed in
# C++20. GCC 13 makes the LO 6.2 configure pick -std=gnu++2a (it is the first
# candidate that compiles), which then breaks the bundled boost with
# "no class template named 'rebind' in std::allocator". Force -std=gnu++17
# (where rebind still exists, deprecated) for the whole build. This is a
# generated file (config_host.mk), so it is not affected by git checkout.
# Also remove the system boost flag if it got set (boost >= 1.74 removed
# date_time, which LO 6.2 requires, so system boost is not usable).
if [ -f config_host.mk ]; then
    sed -i 's/^export CXXFLAGS_CXX11=.*/export CXXFLAGS_CXX11=-std=gnu++17/' config_host.mk
    sed -i 's/^export SYSTEM_BOOST=TRUE/export SYSTEM_BOOST=/' config_host.mk
    log "config_host.mk: CXXFLAGS_CXX11 forced to -std=gnu++17"
fi

# Fetch all external tarballs once (with retries; the download server occasionally hiccups).
if [ "${SKIP_FETCH:-0}" != "1" ]; then
    log "make fetch"
    fetch_ok=0
    for attempt in 1 2 3 4 5; do
        if make fetch > "$OUT_DIR/logs/fetch.log" 2>&1; then
            fetch_ok=1
            break
        fi
        log "make fetch attempt $attempt failed; retrying in 15s"
        sleep 15
    done
    if [ "$fetch_ok" != "1" ]; then
        echo "make fetch failed; tail of log:" >&2
        tail -n 60 "$OUT_DIR/logs/fetch.log" >&2
        exit 1
    fi
    log "make fetch done"
fi

# ---------------------------------------------------------------------------
# 2. per-variant build
# ---------------------------------------------------------------------------
OBJ_SW="workdir/CxxObject/sw/source/core/text/txtfly.o"
OBJ_WF="workdir/CxxObject/writerfilter/source/dmapper/DomainMapperTableHandler.o"
LIB_SW="workdir/LinkTarget/Library/libswlo.so"
LIB_WF="workdir/LinkTarget/Library/libwriterfilterlo.so"

file_sig() {
    # sha256 + mtime of a file (or "missing")
    if [ -f "$1" ]; then
        printf '%s %s' "$(sha256sum "$1" | awk '{print $1}')" "$(stat -c %Y "$1")"
    else
        printf 'missing'
    fi
}

for v in $VARIANTS; do
    sha="${VARIANT_SHA[$v]}"
    log "================ variant $v ($sha) ================"
    start_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    start_epoch="$(date +%s)"
    git checkout -q --detach "$sha"
    git diff "$BASE_COMMIT" --stat > "$OUT_DIR/meta/${v}-source-diffstat.txt"
    git diff "$BASE_COMMIT" > "$OUT_DIR/meta/${v}-source.diff"
    git diff "$BASE_COMMIT" -- sw/source/core/text/txtfly.cxx writerfilter/source/dmapper/DomainMapperTableHandler.cxx > "$OUT_DIR/meta/${v}-production.diff" || true

    # The embedded build id is `git log -1 --format=%H` evaluated when
    # workdir/CustomTarget/instsetoo_native/setup/setuprc is generated, and it
    # has no prerequisites, so force regeneration for every variant.
    rm -f workdir/CustomTarget/instsetoo_native/setup/setuprc
    rm -f instdir/etc/setuprc instdir/program/setuprc 2>/dev/null || true

    # Working-tree-only patches required for the modern toolchain (GCC 13 /
    # gawk 5). These are never committed to a variant commit, so re-apply
    # after every checkout.
    python3 "$TOOLS_DIR/build/patch-libgpg-error-mawk.py" "$SRC_DIR"
    python3 "$TOOLS_DIR/build/patch-orcus-mk.py" "$SRC_DIR"
    python3 "$TOOLS_DIR/build/patch-gpgmepp-closefrom.py" "$SRC_DIR" "$TOOLS_DIR/patches"
    # GCC 13 removed transitive standard-library includes that LO 6.2 relied
    # on (std::malloc/std::free without <cstdlib> in store/source/storbase.hxx,
    # std::numeric_limits without <limits> in orcus). Force-include the common
    # ones for LO's own C++ compiles (gb_LinkTarget_CXXFLAGS in unxgcc.mk;
    # ExternalProject builds are not affected).
    python3 "$TOOLS_DIR/build/patch-force-includes.py" "$SRC_DIR"
    # libxml2 >= 2.12 returns const xmlError* from xmlCtxtGetLastError();
    # LO 6.2's sax fastparser still stores it in xmlErrorPtr.
    python3 "$TOOLS_DIR/build/patch-libxml-const.py" "$SRC_DIR"
    # bison >= 3.8 renamed the GLR rule variable yyn -> yyrule; LO 6.2's
    # sqlbison.y SQL_NEW_* macros still use yyr1[yyn].
    python3 "$TOOLS_DIR/build/patch-sqlbison-yyn.py" "$SRC_DIR"
    # xmlsec >= 1.3 removed the 3-arg xmlSecBase64Decode; LO 6.2's xmlsecurity
    # still calls it. Add an inline compat shim in xmlsec-wrapper.h.
    python3 "$TOOLS_DIR/build/patch-xmlsec-base64.py" "$SRC_DIR"
    # GCC >= 11 makes SAL_STREAM's dynamic_cast to ostringstream& invalid
    # (temporary ostringstream << returns rvalue ref); use the plain .str().
    python3 "$TOOLS_DIR/build/patch-sal-stream.py" "$SRC_DIR"
    # libxml2 >= 2.12 rejects a trailing NUL after the root element
    # ("Extra content at the end of the document"). The unoxml domtest feeds
    # SAL_N_ELEMENTS(x) bytes to the XML stream, which includes the C-string
    # NUL terminator, so the valid/warning test files fail. Upstream fix:
    # cbb17a548b5c ("std::size/SAL_N_ELEMENTS also counts the null terminator").
    python3 "$TOOLS_DIR/build/patch-domtest-nul.py" "$SRC_DIR"
    # libxml2 >= 2.13 HTML parser no longer strips namespace prefixes, so the
    # sw_htmlexport testReqIfTable XPath (unprefixed) matches 0 nodes. Parse
    # the ReqIF fragment as XML with the reqif-xhtml namespace, like the other
    # ReqIF tests (matches upstream master's refactored testReqIfTable).
    python3 "$TOOLS_DIR/build/patch-sw-htmlexport-reqif.py" "$SRC_DIR"
    # System NSS >= 3.x rejects an untrusted self-signed ECDSA signing cert
    # during xmlSecKeysMngrGetKey (SEC_ERROR_UNTRUSTED_ISSUER), so ECDSA
    # signature generation fails. Set XMLSEC_KEYINFO_FLAGS_X509DATA_DONT_VERIFY_CERTS
    # in the sign path (the verify path already does); matches upstream master.
    python3 "$TOOLS_DIR/build/patch-xmlsignature-dontverify.py" "$SRC_DIR"

    # The variant commits differ only in the two production source files, but
    # `git checkout --detach` between variants does not reliably make `make`
    # rebuild the changed objects (the source mtime set by checkout can be
    # older than a previously built object, so make skips it and the build
    # silently keeps the previous variant's code — e.g. S0 build using S1's
    # txtfly.o). Force-remove the variant objects and their libraries so make
    # rebuilds them for the checked-out variant. This is what makes the four
    # variants actually differ in the produced binaries.
    rm -f "$OBJ_SW" "$OBJ_WF" "$LIB_SW" "$LIB_WF"

    # record pre-build signatures for the incremental-rebuild evidence
    pre_sw="$(file_sig "$OBJ_SW")"; pre_wf="$(file_sig "$OBJ_WF")"
    pre_libsw="$(file_sig "$LIB_SW")"; pre_libwf="$(file_sig "$LIB_WF")"

    log "make -j$JOBS ($v)"
    # gb_SUPPRESS_TESTS=1: build the product binaries only, skipping the unit
    # test run. The S1/S3 variants revert Change A (tdf#122878 footer wrap),
    # so CppunitTest_sw_layoutwriter::testTdf122878 is EXPECTED to fail for
    # them (32 paragraphs instead of the fixed 30). That test gate would abort
    # the make before the product snapshot, so we build the product with tests
    # suppressed for all variants and validate the variant-specific tests
    # separately after the snapshot (S0/S2: testTdf122878 passes; S1/S3: it
    # fails, proving the revert took effect).
    if ! make gb_SUPPRESS_TESTS=1 -j"$JOBS" > "$OUT_DIR/logs/${v}-build.log" 2>&1; then
        echo "build failed for variant $v; tail of log:" >&2
        tail -n 100 "$OUT_DIR/logs/${v}-build.log" >&2
        exit 1
    fi
    if [ ! -x "$SRC_DIR/instdir/program/soffice" ]; then
        echo "build finished but instdir/program/soffice is missing" >&2
        exit 1
    fi
    install_log_sha=""

    post_sw="$(file_sig "$OBJ_SW")"; post_wf="$(file_sig "$OBJ_WF")"
    post_libsw="$(file_sig "$LIB_SW")"; post_libwf="$(file_sig "$LIB_WF")"

    # Snapshot the installed runtime.
    rm -rf "$OUT_DIR/runtime/$v"
    cp -a instdir "$OUT_DIR/runtime/$v"
    log "snapshot $OUT_DIR/runtime/$v ($(du -sh "$OUT_DIR/runtime/$v" | awk '{print $1}'))"

    # Actual version string reported by the freshly built binary (fresh profile).
    ver_profile="$(mktemp -d)"
    version_out="$(timeout 120 "$OUT_DIR/runtime/$v/program/soffice" \
        -env:UserInstallation="file://$ver_profile" --headless --version 2>&1 || true)"
    rm -rf "$ver_profile"

    end_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    end_epoch="$(date +%s)"

    case "$v" in
        S0) role="original commit behavior (Change A + Change B as in 7ed9625)" ;;
        S1) role="Change A reverted; Change B original" ;;
        S2) role="Change A original; Change B reverted" ;;
        S3) role="Change A reverted; Change B reverted" ;;
        *)  role="unknown" ;;
    esac

    V="$v" \
    ROLE="$role" \
    SOURCE_SHA="$sha" \
    BASE_COMMIT="$BASE_COMMIT" \
    PARENT_COMMIT="$PARENT_COMMIT" \
    PATCH_HASH_SOURCE="$(sha256sum "$OUT_DIR/meta/${v}-source.diff" | awk '{print $1}')" \
    PATCH_HASH_PRODUCTION="$(sha256sum "$OUT_DIR/meta/${v}-production.diff" | awk '{print $1}')" \
    REVERT_PATCHES="$( [ "$v" = "S0" ] && echo "" || echo "${VARIANT_PATCHES[$v]}" | sed "s|$TOOLS_DIR/||g" )" \
    BUILD_ID="$(git -C "$SRC_DIR" log -1 --format=%H)" \
    VERSION_OUTPUT="$version_out" \
    COMPILER_CXX="$( $CXX --version | head -n 1 )" \
    COMPILER_CC="$( $CC --version | head -n 1 )" \
    CONFIGURE_ARGS="${CONFIGURE_ARGS[*]}" \
    JOBS="$JOBS" \
    START_UTC="$start_utc" \
    END_UTC="$end_utc" \
    BUILD_SECONDS="$((end_epoch - start_epoch))" \
    PRE_SW="$pre_sw" POST_SW="$post_sw" \
    PRE_WF="$pre_wf" POST_WF="$post_wf" \
    PRE_LIBSW="$pre_libsw" POST_LIBSW="$post_libsw" \
    PRE_LIBWF="$pre_libwf" POST_LIBWF="$post_libwf" \
    LOG_REL="logs/${v}-build.log" \
    LOG_SHA="$(sha256sum "$OUT_DIR/logs/${v}-build.log" | awk '{print $1}')" \
    INSTALL_LOG_SHA="$install_log_sha" \
    python3 "$TOOLS_DIR/build/record_meta.py" "$OUT_DIR/meta/$v.json"

    log "variant $v done: build_id=$(git -C "$SRC_DIR" rev-parse HEAD) version=[$version_out]"
done

log "all requested variants built: $VARIANTS"
