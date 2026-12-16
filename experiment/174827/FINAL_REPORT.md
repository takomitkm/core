# tdf#174827 footer-object isolation experiment — final technical report

**Run:** GitHub Actions 49694707429 (completed successfully, 2026-12-16)
**Branch:** `experiment/174827-footer-image-isolation` @ `bb2bd56`
**Baseline:** LibreOffice 26.8.2.2, commit `9dea406` (tag `libreoffice-26.8.2.2`),
built from the exact branch; build ID reported by `soffice --version`:
**`LibreOfficeDev 26.8.2.2 bb2bd5687b7698b6059e089598b1a63d2b92674b`**
**Artifact:** `tdf174827-footer-isolation`

## 1. Critical Phase 1 finding

The maintainer (Buovjaga) closed tdf#174827 as a duplicate of tdf#149424,
commenting: *"attachment 210178 does have an image in footer, so let's close as
dupe."*

A full-package scan of attachment 210178 (`MINIMAL_hang.docx`, sha256
`c3a4a542…`, 27,637 B) shows there is **no footer picture**. The footers
contain only a `PAGE` field inside a **floating frame** (`<w:framePr
w:wrap="around" w:vAnchor="text" w:hAnchor="margin" w:xAlign="right"
w:y="1"/>`), with no `<w:drawing>`, `<wp:inline>`, `<pic:pic>`, `<a:blip>`, or
`<v:imagedata>`. There are no `word/footer*.xml.rels` and only one media file
(`word/media/image5.png`), referenced only from the body.

The footer object is therefore a **framePr floating frame (fly)** — the same
class of object that tdf#122878 ("enable wrap for flys in footer", commit
`7ed962571`, the maintainer's bibisect target) enabled wrapping for. The
maintainer's "image in footer" is a loose description of this frame, not a
literal picture. See `phase1_evidence.json`.

## 2. Mutation

The `framePr` (footer floating frame) is removed from the footer part(s) while
preserving the `PAGE` field, both `w:footerReference`, `w:docGrid
type="lines" linePitch="312"`, the body as-character image
(`sch_inv3load.png`, rId15, 5.9 x 9.83 in) and its table, and all
section/page/paragraph properties. `validate.py` confirms `document.xml` is
byte-identical between variants; only the intended `framePr` is removed.

| Variant | Mutation | sha256 |
|---|---|---|
| `original.docx` | none | `c3a4a542…` |
| `without-footer-frame.docx` | `framePr` removed from both footers | `4d5bc901…` |
| `without-even-frame.docx` | `framePr` removed from footer1 (even) only | `f8b5a367…` |
| `without-default-frame.docx` | `framePr` removed from footer2 (default) only | `1ef32482…` |

## 3. Results

All conversions used the same binary (`soffice --headless --convert-to pdf`),
fresh user profile per variant, and a 180 s bounded timeout.

| Test | LibreOffice result | Elapsed | PDF | Page count |
|---|---|---|---:|---|
| `original.docx` (attachment 210178) | **TIMEOUT (hang)** | 180 s | no | — |
| `without-footer-frame.docx` (both removed) | converted (rc=0) | 1 s | yes (100,770 B) | 4 |
| `without-even-frame.docx` (even removed) | **TIMEOUT (hang)** | 180 s | no | — |
| `without-default-frame.docx` (default removed) | converted (rc=0) | 0 s | yes (100,770 B) | 4 |

The two converted PDFs are valid PDF 1.7, **4 pages, A4**
(595.304 x 841.89 pts), each with the body image present (1 image object) and
the footer `PAGE` field rendered (page numbers 1 and 4 verified via
`pdftotext`). They are content-identical (differ only in metadata timestamp).

## 4. Interpretation — Result A (supported)

- **The original document reproduces the hang** on the exact 26.8.2.2 baseline
  (rc=124, 180 s timeout, no PDF). This validates the baseline reproduction.
- **Removing the default footer floating frame eliminates the hang**
  (`without-default-frame.docx` converts in 0 s). This is **Result A**: the
  footer frame is a necessary co-factor in this particular reproduction.
- **Removing only the even footer frame does not** (`without-even-frame.docx`
  still times out at 180 s): the **default** footer frame alone is a sufficient
  co-factor. This localizes the trigger to the default footer's floating frame.
- Removing both footers' frames also converts (`without-footer-frame.docx`,
  1 s), consistent with the default-frame result.

This **supports** the hypothesis that the footer floating frame (the object
tdf#122878 enabled wrapping for) is a necessary co-factor, and **strengthens
the connection** with the footer wrapping regression identified by the
maintainer. It does **not** independently prove the complete root cause of
tdf#149424, and it does not show that a footer *picture* (as literally
described) is involved — the attachment has none.

## 5. What the experiment establishes / does not establish

**Establishes:**
- The original attachment's footer object is a floating frame, not a picture
  (correcting the maintainer's "image in footer" description).
- On the exact known-bad build, the footer floating frame — specifically the
  **default** footer's frame — is a **necessary co-factor** for this
  reproduction. Removing it converts the document in <1 s.

**Does not establish:**
- The complete root cause of tdf#149424.
- Whether a footer *picture* (in other documents, e.g. tdf#149424's own
  attachments) behaves the same.
- Whether the `WouldFit()` mitigation (8d5c473) is the correct or complete fix
  (it addresses a different aspect — the unsplittable as-character-fly
  paragraph — and was not exercised by this experiment).

## 6. Deliverables (all on branch `experiment/174827-footer-image-isolation`)

- `experiment/174827/original.docx` + 3 variants
- `experiment/174827/mutate.py`, `validate.py`
- `experiment/174827/footer-xml-diff.txt`, `mutation-manifest.json`,
  `phase1_evidence.json`, `README.md`
- `.github/workflows/tdf174827-footer-isolation.yml`
- GitHub Actions artifact `tdf174827-footer-isolation` (run 49694707429)

## 7. Acceptance criteria check

- ✅ Original document reproduces the hang on the selected binary (rc=124).
- ✅ The DOCX variants differ only by the intended footer frame removal
  (`validate.py`, `document.xml` byte-identical).
- ✅ Footer and `PAGE` field intact (verified in converted PDFs).
- ✅ Main-body image and table intact (byte-identical `document.xml`).
- ✅ `docGrid` and section properties intact.
- ✅ Both conversions used the same binary, environment, and 180 s timeout.
- ✅ Results and artifacts accessible (run 49694707429, artifact
  `tdf174827-footer-isolation`).
- ✅ Conclusion claims only what the experiment proves (Result A, scoped).
