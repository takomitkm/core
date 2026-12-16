#!/usr/bin/env python3
"""Patch the non-MSVC branch of external/libgpg-error/ExternalProject_libgpg-error.mk
to invoke `make AWK=mawk` instead of `make`.

The bundled libgpg-error (1.27-era) awk scripts (mkstrtable.awk / mkerrnos.awk)
use `namespace` as a variable, which GNU awk >= 5 rejects as a reserved builtin
("cannot use gawk builtin `namespace' as variable name"). mawk accepts it, so
the ExternalProject must invoke the sub-make with AWK=mawk.

This is a working-tree-only patch: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.
"""
import os
import sys

if len(sys.argv) < 2:
    print("usage: patch-libgpg-error-mawk.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
p = os.path.join(sys.argv[1], "external", "libgpg-error", "ExternalProject_libgpg-error.mk")
p = os.path.normpath(p)
if not os.path.isfile(p):
    print("mk file not found:", p, file=sys.stderr)
    sys.exit(2)
with open(p, "r", encoding="utf-8") as fh:
    s = fh.read()

if "AWK=mawk" in s:
    print("already patched:", p)
    sys.exit(0)

# Non-MSVC branch: it ends with the DISABLE_DYNLOADING configure line followed
# by "&& $(MAKE) \\". Target that specific block.
marker = "--disable-static) \\"
i = s.find(marker)
if i < 0:
    print("MARKER NOT FOUND (unexpected structure)", file=sys.stderr)
    sys.exit(2)
j = s.find("&& $(MAKE) \\", i)
if j < 0:
    print("MAKE INVOCATION NOT FOUND after marker", file=sys.stderr)
    sys.exit(2)
s2 = s[:j] + "&& $(MAKE) AWK=mawk \\" + s[j + len("&& $(MAKE) \\"):]
with open(p, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s2)
print("patched:", p)
