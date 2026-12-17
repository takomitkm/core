#!/usr/bin/env python3
"""Fix SAL_STREAM in sal/log.hxx for GCC >= 11.

SAL_STREAM uses a dynamic_cast to std::ostringstream&:

  include/sal/log.hxx:169
    (dynamic_cast< ::std::ostringstream & >(::std::ostringstream() << stream).str())

On GCC >= 11 the operator<< on a temporary ostringstream returns
std::ostringstream&& (rvalue ref), which dynamic_cast cannot bind:

  error: invalid 'static_cast' from type 'std::basic_ostringstream<char>'
         to type 'std::ostringstream&'

The _LIBCPP branch already uses the plain (::std::ostringstream() << stream).str()
form; that works on GCC too (the temporary lives until the end of the full
expression, i.e. past .str()). Use it for all compilers.

This is a working-tree-only change: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.

Usage: patch-sal-stream.py <core-source-dir>
"""
import os
import sys

if len(sys.argv) < 2:
    print("usage: patch-sal-stream.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

p = os.path.join(srcdir, "include", "sal", "log.hxx")
if not os.path.isfile(p):
    print("log.hxx not found:", p, file=sys.stderr)
    sys.exit(3)

with open(p, "r", encoding="utf-8") as fh:
    s = fh.read()

if "#define SAL_STREAM(stream) \\\n    (::std::ostringstream() << stream).str()\n#else" not in s:
    print("SAL_STREAM already in plain form or anchor not found:", p, file=sys.stderr)
    sys.exit(3)

old = (
    "#else\n"
    "#define SAL_STREAM(stream) \\\n"
    "    (dynamic_cast< ::std::ostringstream & >(::std::ostringstream() << stream).str())\n"
    "#endif\n"
)
new = (
    "#else\n"
    "#define SAL_STREAM(stream) \\\n"
    "    (::std::ostringstream() << stream).str()\n"
    "#endif\n"
)
if old not in s:
    # Already applied: both the _LIBCPP and the non-_LIBCPP branch use the
    # plain form (the dynamic_cast form is gone). Detect that as no-op success.
    if "#define SAL_STREAM(stream) \\\n    (::std::ostringstream() << stream).str()\n#endif" in s:
        print("already patched:", p)
        sys.exit(0)
    print("SAL_STREAM body not found:", p, file=sys.stderr)
    sys.exit(3)

s = s.replace(old, new, 1)
with open(p, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s)
print("patched:", p)
