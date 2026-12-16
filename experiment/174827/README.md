# tdf#174827 footer-object isolation experiment

Controlled differential experiment on the Writer layout non-convergence in
**tdf#174827** (`MINIMAL_hang.docx`, attachment 210178).

## Critical Phase 1 finding

The maintainer (Buovjaga) closed tdf#174827 as duplicate of tdf#149424 after
bibisecting to `7ed962571df02d1d7b286e7af534fadd717a8003`
("tdf#122878: enable wrap for flys in footer"), commenting:

> "attachment 210178 does have an image in footer, so let's close as dupe."

A full-package scan of the attachment shows this is **not literally true**:
neither footer part contains a picture. The footer object is a
**`framePr` floating frame (fly)** holding a `PAGE` field — the same class of
object tdf#122878 enabled wrapping for. There is no footer `<pic:pic>` /
`<a:blip>`.

See `phase1_evidence.json` for the complete scan.

## Mutation

Removes the footer floating frame (`<w:framePr>`) while preserving the `PAGE`
field, both `w:footerReference`, `w:docGrid type="lines" linePitch="312"`, the
main-body as-character image (`sch_inv3load.png`, rId15, 5.9x9.83 in) and its
containing table, and all section/page/paragraph properties.

Variants: `original.docx`, `without-footer-frame.docx` (both footers),
`without-even-frame.docx`, `without-default-frame.docx`.

## Baseline

LibreOffice **26.8.2.2**, commit `9dea406ab7695df6325b11b0e19fdca8db4b7276` —
the exact version in the bug report. Contains **no** `WouldFit()` mitigation
(`8d5c473`). The branch is created from this commit.

## Workflow

`.github/workflows/tdf174827-footer-isolation.yml` builds the baseline and
converts each variant with a fresh user profile, bounded timeout, recording
exit code, elapsed time, stdout/stderr, PDF presence and size.
