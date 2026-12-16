#!/usr/bin/env python3
"""Make the bundled orcus 0.14 build with GCC 13.

The bundled orcus predates GCC 13's removal of transitive standard-library
includes and fails under -std=gnu++17 with:

  include/orcus/types.hpp uses uint8_t without <stdint.h>
    -> "'uint8_t' does not name a type"
  src/liborcus/orcus_xlsx.cpp:313, xlsx_revision_context.cpp:362,
  xls_xml_context.cpp:58/225 (and other files) use std::numeric_limits
    -> "'numeric_limits' is not a member of 'std'"

The system orcus is too new for LO 6.2 (liborcus-0.21 vs required
liborcus-0.14), so orcus stays bundled. Instead of patching every affected
source file, force-include <stdint.h> and <limits> for orcus compiles by
appending to liborcus_CXXFLAGS in external/liborcus/ExternalProject_liborcus.mk
(those two headers define only typedefs / numeric_limits and cannot clash with
orcus's `using namespace std;` files).

This is a working-tree-only change: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.

Usage: patch-orcus-mk.py <core-source-dir> [patch-src-dir (unused)]
"""
import os
import sys

if len(sys.argv) < 2:
    print("usage: patch-orcus-mk.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

mk = os.path.join(srcdir, "external", "liborcus", "ExternalProject_liborcus.mk")
with open(mk, "r", encoding="utf-8") as fh:
    s = fh.read()

MARKER = "# tdf174827-orcus-force-includes"
if MARKER in s:
    print("already patched:", mk)
    sys.exit(0)

anchor = "liborcus_CXXFLAGS=$(CXXFLAGS) $(gb_VISIBILITY_FLAGS) $(gb_VISIBILITY_FLAGS_CXX) $(CXXFLAGS_CXX11) -DBOOST_SYSTEM_NO_DEPRECATED"
if anchor not in s:
    print("CXXFLAGS anchor not found in", mk, file=sys.stderr)
    sys.exit(3)

block = (
    anchor
    + "\n"
    + MARKER
    + "\n"
    + "# GCC 13 removed transitive standard-library includes orcus 0.14 relied on.\n"
    + "liborcus_CXXFLAGS += -include stdint.h -include limits\n"
)
s = s.replace(anchor, block, 1)
with open(mk, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s)
print("patched:", mk)
