#!/usr/bin/env python3
"""Provide xmlSecBase64Decode for system xmlsec >= 1.3.

The 3-argument xmlSecBase64Decode() was removed in xmlsec 1.3 (replaced by
xmlSecBase64Decode_ex with an outWritten parameter). LO 6.2 still calls it:

  xmlsecurity/source/gpg/SecurityEnvironment.cxx:121
  xmlsecurity/source/gpg/xmlsignature_gpgimpl.cxx:197/365/417
  xmlsecurity/source/xmlsec/nss/securityenvironment_nssimpl.cxx:482

with the same in/out buffer. Since the decode length equals the buffer size
(strlen), add an inline compat shim to xmlsecurity/inc/xmlsec-wrapper.h that
calls xmlSecBase64Decode_ex and returns the number of bytes written (or -1 on
failure), exactly like the removed function. It is only active when SYSTEM
xmlsec is in use (SYSTEM_XMLSEC is defined), so the bundled xmlsec (which
still has the 3-arg function) is unaffected.

This is a working-tree-only change: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.

Usage: patch-xmlsec-base64.py <core-source-dir>
"""
import os
import sys

if len(sys.argv) < 2:
    print("usage: patch-xmlsec-base64.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

p = os.path.join(srcdir, "xmlsecurity", "inc", "xmlsec-wrapper.h")
if not os.path.isfile(p):
    print("xmlsec-wrapper.h not found:", p, file=sys.stderr)
    sys.exit(3)

with open(p, "r", encoding="utf-8") as fh:
    s = fh.read()

MARKER = "// tdf174827-xmlsec-base64"
if MARKER in s:
    print("already patched:", p)
    sys.exit(0)

# Insert before the closing #endif of the include guard.
anchor = "#endif\n\n/* vim:set"
if anchor not in s:
    print("anchor (closing #endif) not found in", p, file=sys.stderr)
    sys.exit(3)

shim = (
    "\n" + MARKER + "\n"
    "// xmlSecBase64Decode() was removed in xmlsec 1.3; LO 6.2 calls it with\n"
    "// an in/out buffer of size strlen(str). Recreate it via\n"
    "// xmlSecBase64Decode_ex (returns bytes written, or -1 on error).\n"
    "#if defined SYSTEM_XMLSEC\n"
    "inline int xmlSecBase64Decode(const xmlChar* str, xmlSecByte* out, xmlSecSize outSize)\n"
    "{\n"
    "    xmlSecSize nWritten = 0;\n"
    "    return xmlSecBase64Decode_ex(str, out, outSize, &nWritten) < 0\n"
    "        ? -1 : static_cast<int>(nWritten);\n"
    "}\n"
    "#endif\n"
)
s = s.replace(anchor, shim + anchor, 1)

with open(p, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s)
print("patched:", p)
