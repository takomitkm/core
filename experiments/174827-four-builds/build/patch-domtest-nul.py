#!/usr/bin/env python3
"""Fix unoxml domtest: SAL_N_ELEMENTS includes the C-string NUL terminator.

libxml2 >= 2.12 (our WSL system has 2.15.2) rejects a trailing NUL byte after
the root element with "Extra content at the end of the document". The test
feeds SAL_N_ELEMENTS(x) bytes to the XML stream, which includes the terminator
NUL, so the valid/warning test files now throw a SAXParseException and the
CppunitTest_unoxml_domtest fails 3/4.

This is a pre-existing LO 6.2 test bug (not introduced by our change set). The
upstream fix is commit cbb17a548b5c (Caolán McNamara, 2024-01-04):
"std::size/SAL_N_ELEMENTS also counts the null terminator, which libxml2 2.12
will fail on with error: 'Extra content at the end of the document'". Our tree
uses the SAL_N_ELEMENTS macro (older than std::size), so we subtract 1.

This is a working-tree-only change applied after each variant checkout; it is
never committed to a variant commit. Idempotent: if already applied, no-op.

Usage: patch-domtest-nul.py <core-source-dir>
"""
import sys
import os

if len(sys.argv) < 2:
    print("usage: patch-domtest-nul.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

p = os.path.join(srcdir, "unoxml", "qa", "unit", "domtest.cxx")
if not os.path.isfile(p):
    print("domtest.cxx not found:", p, file=sys.stderr)
    sys.exit(3)

with open(p, "r", encoding="utf-8") as fh:
    s = fh.read()

MARKER = "SAL_N_ELEMENTS(validTestFile)"
# All four call sites use SAL_N_ELEMENTS(<file>) and must become - 1.
changed = False
for arr in ("validTestFile", "warningTestFile", "errorTestFile"):
    bad = "SAL_N_ELEMENTS(%s))" % arr
    good = "SAL_N_ELEMENTS(%s) - 1)" % arr
    if bad in s:
        s = s.replace(bad, good)
        changed = True

if not changed:
    # Check if it's already applied (all four are - 1).
    if "SAL_N_ELEMENTS(validTestFile) - 1)" in s and \
       "SAL_N_ELEMENTS(warningTestFile) - 1)" in s and \
       "SAL_N_ELEMENTS(errorTestFile) - 1)" in s:
        print("already patched:", p)
        sys.exit(0)
    print("no matching SAL_N_ELEMENTS sites in", p, file=sys.stderr)
    sys.exit(3)

with open(p, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s)
print("patched:", p)
