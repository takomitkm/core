#!/usr/bin/env python3
"""Write per-variant build metadata JSON (called from build-variants.sh)."""
import json
import os
import sys

e = os.environ


def env(name, default=""):
    return e.get(name, default)


out = {
    "variant": env("V"),
    "role": env("ROLE"),
    "source_sha": env("SOURCE_SHA"),
    "base_commit": env("BASE_COMMIT"),
    "parent_commit": env("PARENT_COMMIT"),
    "patch_sha256_source_diff": env("PATCH_HASH_SOURCE"),
    "patch_sha256_production_diff": env("PATCH_HASH_PRODUCTION"),
    "revert_patches": env("REVERT_PATCHES"),
    "build_id": env("BUILD_ID"),
    "soffice_version_output": env("VERSION_OUTPUT").strip(),
    "compiler_cxx": env("COMPILER_CXX"),
    "compiler_cc": env("COMPILER_CC"),
    "configure_args": env("CONFIGURE_ARGS"),
    "jobs": env("JOBS"),
    "build_started_utc": env("START_UTC"),
    "build_finished_utc": env("END_UTC"),
    "build_seconds": int(env("BUILD_SECONDS", "0") or 0),
    "incremental_evidence": {
        "sw/source/core/text/txtfly.o": {"pre": env("PRE_SW"), "post": env("POST_SW")},
        "writerfilter/source/dmapper/DomainMapperTableHandler.o": {
            "pre": env("PRE_WF"),
            "post": env("POST_WF"),
        },
        "libswlo.so": {"pre": env("PRE_LIBSW"), "post": env("POST_LIBSW")},
        "libwriterfilterlo.so": {"pre": env("PRE_LIBWF"), "post": env("POST_LIBWF")},
    },
    "log": env("LOG_REL"),
    "log_sha256": env("LOG_SHA"),
    "install_log_sha256": env("INSTALL_LOG_SHA"),
    "configure_log": "logs/configure.log",
}

out_path = sys.argv[1]
with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(out, fh, indent=2, sort_keys=True)
    fh.write("\n")
print("wrote", out_path)
