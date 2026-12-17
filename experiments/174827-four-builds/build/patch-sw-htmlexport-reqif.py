#!/usr/bin/env python3
"""Fix sw_htmlexport testReqIfTable for libxml2 >= 2.13.

libxml2 2.13+ HTML parser no longer strips namespace prefixes from element
names: <reqif-xhtml:th> is kept as a literal element name "reqif-xhtml:th"
with no namespace. The test parsed the exported ReqIF fragment with
htmlParseDoc and asserted an unprefixed XPath (/html/body/div/table/tr/th),
which now matches 0 nodes ("Extra content"-style failure: equality assertion,
Expected 1 / Actual 0).

The export is correct (the fragment contains <reqif-xhtml:th>). This is a
test-only failure from the libxml2 behavior change, not a product bug.

Fix: parse the fragment as XML (wrapFragment + parseXmlStream), exactly like
the sibling ReqIF tests in the same file, and use the namespace-qualified
XPath /reqif-xhtml:html/reqif-xhtml:div/reqif-xhtml:table/reqif-xhtml:tr/
reqif-xhtml:th. The reqif-xhtml prefix is registered to
http://www.w3.org/1999/xhtml in swmodeltestbase.hxx::registerNamespaces,
and wrapFragment declares the same URI, so the XPath resolves.

This matches upstream master's refactored testReqIfTable (which uses
WrapReqifFromTempFile and the reqif-xhtml:-qualified XPath).

Working-tree-only change, re-applied after each variant checkout; never
committed to a variant commit. Idempotent.

Usage: patch-sw-htmlexport-reqif.py <core-source-dir>
"""
import sys
import os

if len(sys.argv) < 2:
    print("usage: patch-sw-htmlexport-reqif.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

p = os.path.join(srcdir, "sw", "qa", "extras", "htmlexport", "htmlexport.cxx")
if not os.path.isfile(p):
    print("htmlexport.cxx not found:", p, file=sys.stderr)
    sys.exit(3)

with open(p, "r", encoding="utf-8") as fh:
    s = fh.read()

OLD = """DECLARE_HTMLEXPORT_TEST(testReqIfTable, "reqif-table.xhtml")
{
    htmlDocPtr pDoc = parseHtml(maTempFile);
    CPPUNIT_ASSERT(pDoc);

    // <div> was missing, so the XHTML fragment wasn't a valid
    // xhtml.BlkStruct.class type anymore.
    assertXPath(pDoc, "/html/body/div/table/tr/th", 1);
    // The attribute was present to contain "background" and "border", which is
    // ignored in reqif-xhtml.
    assertXPathNoAttribute(pDoc, "/html/body/div/table/tr/th", "style");
    // The attribute was present, which is not valid in reqif-xhtml.
    assertXPathNoAttribute(pDoc, "/html/body/div/table/tr/th", "bgcolor");
}"""

NEW = """DECLARE_HTMLEXPORT_TEST(testReqIfTable, "reqif-table.xhtml")
{
    // The exported ReqIF fragment uses the reqif-xhtml namespace, which the
    // HTML parser no longer strips (libxml2 >= 2.13 keeps the prefix as part
    // of the element name). Parse it as XML like the other ReqIF tests, so
    // the namespace-qualified XPath below can match.
    SvMemoryStream aStream;
    wrapFragment(aStream);
    xmlDocPtr pDoc = parseXmlStream(&aStream);
    CPPUNIT_ASSERT(pDoc);

    // <div> was missing, so the XHTML fragment wasn't a valid
    // xhtml.BlkStruct.class type anymore.
    assertXPath(pDoc,
                "/reqif-xhtml:html/reqif-xhtml:div/reqif-xhtml:table/reqif-xhtml:tr/reqif-xhtml:th",
                1);
    // The attribute was present to contain "background" and "border", which is
    // ignored in reqif-xhtml.
    assertXPathNoAttribute(pDoc,
                           "/reqif-xhtml:html/reqif-xhtml:div/reqif-xhtml:table/reqif-xhtml:tr/reqif-xhtml:th",
                           "style");
    // The attribute was present, which is not valid in reqif-xhtml.
    assertXPathNoAttribute(pDoc,
                           "/reqif-xhtml:html/reqif-xhtml:div/reqif-xhtml:table/reqif-xhtml:tr/reqif-xhtml:th",
                           "bgcolor");
}"""

if NEW in s:
    print("already patched:", p)
    sys.exit(0)
if OLD not in s:
    print("OLD block not found in", p, file=sys.stderr)
    sys.exit(3)

s = s.replace(OLD, NEW, 1)
with open(p, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(s)
print("patched:", p)
