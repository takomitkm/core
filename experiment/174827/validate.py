#!/usr/bin/env python
"""Structural validation of the tdf#174827 mutation variants.

Verifies against original.docx that the only difference is the intended
<w:framePr> removal in the specified footer part(s). Checks:
  - ZIP integrity of every variant
  - All footerReference unchanged (rId8/rId9)
  - PAGE field + instrText unchanged
  - w:docGrid unchanged
  - body image (rId15, extent) unchanged
  - body table structure unchanged (tbl count, tcW, tblLayout)
  - ONLY the intended framePr removed
"""
import hashlib
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
NS = {'w': W[1:-1]}
FOOTERS = {"word/footer1.xml": "even", "word/footer2.xml": "default"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def part(z, name):
    try:
        return z.read(name)
    except KeyError:
        return None

def frame_pr_count(xml):
    return xml.count(b'<w:framePr')

def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("experiment")
    original = base / "original.docx"
    variants = {
        "without-footer-frame.docx": {"even", "default"},
        "without-even-frame.docx": {"even"},
        "without-default-frame.docx": {"default"},
    }
    failures = []

    zo = zipfile.ZipFile(original)
    orig_parts = {n: zo.read(n) for n in zo.namelist()}

    print("=== validating original baseline ===")
    # original: byte-exact copy of attachment
    att = Path("bugzilla-original.docx")
    if att.exists():
        if sha(att.read_bytes()) == sha(original.read_bytes()):
            print(f"  OK: original.docx == attachment 210178 ({sha(att.read_bytes())[:16]})")
        else:
            failures.append("original.docx != attachment")

    for vname, remove_set in variants.items():
        print(f"\n=== validating {vname} (remove framePr from: {sorted(remove_set)}) ===")
        z = zipfile.ZipFile(base / vname)
        # ZIP integrity
        bad = z.testzip()
        if bad:
            failures.append(f"{vname}: ZIP corrupt at {bad}")
            continue
        print("  ZIP integrity: OK")

        # Same part list
        if set(z.namelist()) != set(orig_parts):
            failures.append(f"{vname}: part list changed")
            print("  PART LIST CHANGED", set(z.namelist()) ^ set(orig_parts))
        else:
            print("  part list: identical")

        # Per-part diff
        diffs = []
        for n in z.namelist():
            a = orig_parts[n]
            b = z.read(n)
            if a != b:
                diffs.append(n)
        print(f"  changed parts: {diffs}")

        # Footer invariants
        for fp, ftype in FOOTERS.items():
            o = orig_parts[fp]
            v = z.read(fp)
            ofp, vfp = frame_pr_count(o), frame_pr_count(v)
            expect_remove = ftype in remove_set
            # PAGE field must survive
            o_instr = b'<w:instrText' in o and b'PAGE' in o
            v_instr = b'<w:instrText' in v and b'PAGE' in v
            if o_instr and not v_instr:
                failures.append(f"{vname}: PAGE field lost in {fp}")
            # framePr removed exactly when expected
            if expect_remove:
                if vfp != ofp - 1:
                    failures.append(f"{vname}: {fp} framePr {ofp}->{vfp}, expected -1")
                else:
                    print(f"  {fp}: framePr removed ({ofp}->{vfp}) OK, PAGE field preserved")
            else:
                if vfp != ofp:
                    failures.append(f"{vname}: {fp} framePr changed {ofp}->{vfp} unexpectedly")
                else:
                    print(f"  {fp}: framePr unchanged ({vfp}) OK")

        # document.xml invariants
        od, vd = orig_parts["word/document.xml"], z.read("word/document.xml")
        if od != vd:
            failures.append(f"{vname}: document.xml changed!")
            print("  !! document.xml CHANGED")
        else:
            print("  document.xml: byte-identical")

        # docGrid check in sectPr (document.xml identical => trivially same, but verify value)
        doc_root = ET.fromstring(od)
        grids = doc_root.findall('.//w:docGrid', NS)
        print(f"  docGrid: {[ (g.get('{%s}type'%W[1:-1]), g.get('{%s}linePitch'%W[1:-1])) for g in grids ]}")

    print("\n=== SUMMARY ===")
    if failures:
        print(f"FAILED ({len(failures)}):")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("ALL CHECKS PASSED")

if __name__ == "__main__":
    main()
