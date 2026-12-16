#!/usr/bin/env python
"""Mutate the tdf#174827 MINIMAL_hang.docx: remove the footer floating frame
(framePr fly) that tdf#122878 enabled wrapping for, keeping the PAGE field.

Variant matrix:
  original.docx            - byte-exact copy of attachment 210178
  without-footer-frame.docx - framePr removed from BOTH footer parts
  without-even-frame.docx   - framePr removed from footer1 (even) only
  without-default-frame.docx - framePr removed from footer2 (default) only

The mutation is targeted string surgery on the footer XML: exactly the
<w:framePr .../> self-closing element is deleted. Everything else (PAGE field,
paragraph, pPr, footerReference, docGrid, body image, table) is untouched.
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("bugzilla-original.docx")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("experiment")

FOOTERS = {"word/footer1.xml": "even", "word/footer2.xml": "default"}
FRAMEPR_RE = re.compile(r'<w:framePr\b[^>]*/>')


def mutate_footer(xml: str, remove_frame: bool) -> str:
    if remove_frame:
        n = len(FRAMEPR_RE.findall(xml))
        if n != 1:
            raise SystemExit(f"expected exactly 1 framePr, found {n}")
        xml = FRAMEPR_RE.sub("", xml)
    return xml


def build_variant(out_name: str, which_footers: set[str]):
    zin = zipfile.ZipFile(SRC)
    out_path = OUT / out_name
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in FOOTERS:
                ftype = FOOTERS[item.filename]
                xml = data.decode("utf-8")
                xml = mutate_footer(xml, ftype in which_footers)
                data = xml.encode("utf-8")
            # preserve the original zip entry metadata where possible
            zout.writestr(item, data)
    return out_path


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # original: byte-exact copy
    shutil.copy2(SRC, OUT / "original.docx")
    build_variant("without-footer-frame.docx", {"even", "default"})
    build_variant("without-even-frame.docx", {"even"})
    build_variant("without-default-frame.docx", {"default"})
    print("wrote:", [p.name for p in OUT.glob("*.docx")])


if __name__ == "__main__":
    main()
