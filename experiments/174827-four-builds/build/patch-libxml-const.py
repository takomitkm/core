#!/usr/bin/env python3
"""Fix LO 6.2 for libxml2 >= 2.12 const-correctness.

libxml2 2.12 made the xmlError pointer const in the places LO 6.2 uses:

  sax/source/fastparser/fastparser.cxx:556
    xmlErrorPtr error = xmlCtxtGetLastError( ctxt );

  helpcompiler/source/HelpLinker.cxx:818
    static void StructuredXMLErrorFunction(void *, xmlErrorPtr error)
    (xmlStructuredErrorFunc is void (*)(void*, const xmlError*))

  filter/source/xsltfilter/LibXSLTTransformer.cxx:323
    xmlErrorPtr lastErr = xmlGetLastError();

  unoxml/source/xpath/xpathapi.cxx:249/292
    make_error_message(xmlErrorPtr) and structured_error_func(void*, xmlErrorPtr)

Change all to const xmlError* (the readers only read the fields).

This is a working-tree-only change: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.

Usage: patch-libxml-const.py <core-source-dir>
"""
import os
import sys

if len(sys.argv) < 2:
    print("usage: patch-libxml-const.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

EDITS = [
    (
        os.path.join("sax", "source", "fastparser", "fastparser.cxx"),
        "    xmlErrorPtr error = xmlCtxtGetLastError( ctxt );",
        "    const xmlError* error = xmlCtxtGetLastError( ctxt );",
        "const xmlError* error = xmlCtxtGetLastError",
    ),
    (
        os.path.join("helpcompiler", "source", "HelpLinker.cxx"),
        "static void StructuredXMLErrorFunction(SAL_UNUSED_PARAMETER void *, xmlErrorPtr error)",
        "static void StructuredXMLErrorFunction(SAL_UNUSED_PARAMETER void *, const xmlError* error)",
        "StructuredXMLErrorFunction(SAL_UNUSED_PARAMETER void *, const xmlError* error)",
    ),
    (
        os.path.join("filter", "source", "xsltfilter", "LibXSLTTransformer.cxx"),
        "            xmlErrorPtr lastErr = xmlGetLastError();",
        "            const xmlError* lastErr = xmlGetLastError();",
        "const xmlError* lastErr = xmlGetLastError()",
    ),
    (
        os.path.join("unoxml", "source", "xpath", "xpathapi.cxx"),
        "static OUString make_error_message(xmlErrorPtr pError)",
        "static OUString make_error_message(const xmlError* pError)",
        "make_error_message(const xmlError* pError)",
    ),
    (
        os.path.join("unoxml", "source", "xpath", "xpathapi.cxx"),
        "static void structured_error_func(void *, xmlErrorPtr error)",
        "static void structured_error_func(void *, const xmlError* error)",
        "structured_error_func(void *, const xmlError* error)",
    ),
]

rc = 0
for rel, old, new, done_marker in EDITS:
    p = os.path.join(srcdir, rel)
    if not os.path.isfile(p):
        print("file not found:", p, file=sys.stderr)
        rc = 3
        continue
    with open(p, "r", encoding="utf-8") as fh:
        s = fh.read()
    if done_marker in s:
        print("already patched:", p)
        continue
    if old not in s:
        print("anchor not found in", p, file=sys.stderr)
        rc = 3
        continue
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(s.replace(old, new, 1))
    print("patched:", p)
sys.exit(rc)
