#!/usr/bin/env python3
"""Force-include the standard headers that GCC 13 stopped providing
transitively, for every LibreOffice C++ compile.

LO 6.2 (2019) was written against libstdc++ of GCC 8/9, which pulled many
standard headers in transitively. GCC 13 removed most of those transitive
includes, so old code that used std::malloc without <cstdlib> or
std::numeric_limits without <limits> no longer compiles. Observed failures:

  store/source/storbase.hxx:532  'malloc' is not a member of 'std'   (<cstdlib>)
  store/source/storbase.hxx:536  'free' is not a member of 'std'     (<cstdlib>)

Fix: append -include directives for the commonly needed standard headers to
gb_LinkTarget_CXXFLAGS in solenv/gbuild/platform/unxgcc.mk. That variable is
used for LO's own C++ compiles only (T_CXXFLAGS); ExternalProject builds
(such as the bundled orcus) use CXXFLAGS/CXXFLAGS_CXX11 and are unaffected,
which matters because orcus has 89 files with `using namespace std;` where
extra headers could introduce ambiguities.

This is a working-tree-only change: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.

Usage: patch-force-includes.py <core-source-dir>
"""
import os
import sys

if len(sys.argv) < 2:
    print("usage: patch-force-includes.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

mk = os.path.join(srcdir, "solenv", "gbuild", "platform", "unxgcc.mk")
if not os.path.isfile(mk):
    print("unxgcc.mk not found:", mk, file=sys.stderr)
    sys.exit(3)

MARKER = "# tdf174827-force-includes"
# Only C++03-safe headers. <cstdint> and <type_traits> require C++11 and break
# the libreofficekit checkapi unit test, which is compiled with gb_CXX03FLAGS
# (C++03). GCC 13's cstdint would #error "requires C++11" there.
HEADERS = [
    "cstddef", "cstdlib", "cstring", "climits", "limits",
    "cmath", "cstdio", "cctype", "algorithm", "memory", "utility",
    "functional", "string", "vector", "map", "set", "list", "deque",
    "iterator", "numeric", "stdexcept",
]

with open(mk, "r", encoding="utf-8") as fh:
    s = fh.read()

if MARKER in s:
    print("already patched:", mk)
    sys.exit(0)

anchor = "gb_LinkTarget_CXXFLAGS := $(gb_CXXFLAGS)"
if anchor not in s:
    print("anchor not found in", mk, file=sys.stderr)
    sys.exit(3)

block = [
    "",
    MARKER,
    "# GCC 13 removed transitive standard-library includes that LO 6.2 relied on.",
    "gb_LinkTarget_CXXFLAGS += \\",
]
for i, h in enumerate(HEADERS):
    sep = " \\" if i != len(HEADERS) - 1 else ""
    block.append("\t-include %s%s" % (h, sep))
s2 = s.replace(anchor, anchor + "\n" + "\n".join(block), 1)

with open(mk, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s2)
print("patched:", mk)
