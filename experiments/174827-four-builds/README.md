# tdf#174827 — four runnable LibreOffice binaries (2019 tdf#122878 commit split into S0..S3)

This package preserves **four runnable LibreOffice runtimes** built from the same 2019
source commit, differing only in two independent source changes, so the behaviour of
each change can be compared locally over and over again.

* Repository: `takomitkm/core` (fork of `LibreOffice/core`)
* Base commit: `7ed962571df02d1d7b286e7af534fadd717a8003` — *tdf#122878: enable wrap for flys in footer*
  (author: Patrick Jaap; cherry-picked onto libreoffice-6-2, LibreOffice 6.2.1.0.0+)
* Parent commit: `66f633086e2cf0c814df04627bff810d08e73329`
* This is a **binary preservation** package. No production fix is implemented.

## Variants

| Variant | Change A: `sw/source/core/text/txtfly.cxx` | Change B: `writerfilter/source/dmapper/DomainMapperTableHandler.cxx` |
|---|---|---|
| `S0` | original commit behavior | original commit behavior |
| `S1` | revert A (restore `!pHeader->IsFooterFrame() &&`) | original commit behavior |
| `S2` | original commit behavior | revert B (restore `else if (!m_rDMapper_Impl.IsInFooter())`) |
| `S3` | revert A | revert B |

Change A restore patch: `patches/revert-A.patch`
Change B restore patch: `patches/revert-B.patch`

Both patches only touch the two production files above. `S3` (both reverts applied on top
of `7ed9625`) is **not** byte-identical to the parent tree: the commit also carried QA-only
changes (`sw/qa/extras/layout/layout.cxx` and the `tdf116989.docx` → `tdf122878.docx`
fixture rename). Those QA files are intentionally left at the `7ed9625` state; the
production files of `S3` equal the parent tree. See `manifests/s3-vs-parent.txt`.

## What differs between the variants

The complete installed runtime of each variant was inspected file-by-file (SHA-256).
`manifests/differing-files.txt` lists **every** runtime file whose content (or presence)
is not identical across S0..S3; `manifests/variant-paths.txt` is the machine readable list.
Only those files are overlaid when switching variants; everything else is shared and
verified against `manifests/common-files.sha256`.

## Package layout

```
lo-tdf174827-four-variants/
├── runtime/                  complete LibreOffice runtime (S0 baseline)
├── variants/S0..S3/          the differing files for each variant (same relative paths)
├── manifests/                runtime-S*.sha256, variant-S*.sha256, common-files.sha256,
│                             variant-paths.txt, differing-files.txt, build-info.json
├── scripts/                  switch-variant.sh, run-variant.sh, restore-baseline.sh,
│                             verify-variants.sh, lib.sh
├── logs/                     build logs of S0..S3 (zstd compressed)
├── samples/MINIMAL_hang.docx original attachment of tdf#174827
├── README.md
└── SHA256SUMS.txt            checksums of every file in this package
```

## Extraction

```bash
tar --zstd -xf lo-tdf174827-four-variants.tar.zst -C /some/where
cd /some/where/lo-tdf174827-four-variants
sha256sum -c SHA256SUMS.txt          # verifies every packaged file
./scripts/verify-variants.sh         # verifies all four configurations (no conversion)
./scripts/verify-variants.sh --full  # additionally materialises each variant runtime and verifies it
```

The runtime is relocatable (any absolute path works) and runs on Linux x86-64; it was
built in WSL2 on Ubuntu 26.04 LTS (GCC 13.4.0, system libxml2 2.15.2, NSS 3.120,
xmlsec 1.3.9, bison 3.8.2, gawk 5.3.2, 16 cores, ccache).

## Selecting a variant (no compilation)

```bash
./scripts/switch-variant.sh S1      # S0 | S1 | S2 | S3
./scripts/restore-baseline.sh       # equivalent to switch-variant.sh S0
```

`switch-variant.sh`

1. takes an exclusive non-blocking lock on the runtime directory (a second concurrent
   switch/run fails immediately instead of mixing files),
2. refuses to switch while any process has files of this runtime mapped,
3. installs the selected variant's differing files atomically,
4. verifies SHA-256 of the complete runtime (common + variant files),
5. records the selected variant, its source commit and build id in `.active-variant`.

## Running a conversion

```bash
./scripts/run-variant.sh S0 /path/to/test.docx [timeout-seconds]
```

* selects the requested variant (same lock + hash verification as above),
* runs a headless DOCX → PDF conversion with a **fresh LibreOffice user profile** per run,
* uses a bounded timeout (default 180 s, override with the 3rd argument or `LO_RUN_TIMEOUT`);
  on timeout the whole process group is killed,
* writes an isolated run directory `runs/<variant>-<UTC timestamp>-<pid>/` containing
  `out/`, `profile/`, `soffice.log`, the converted PDF (if any) and `result.json` with:
  variant, source SHA, declared build id, actual `soffice --version` output, document
  SHA-256, exit code, elapsed time, timeout flag, and the SHA-256 of every variant file.

## Manifests and build identity

* `manifests/build-info.json` — per variant: source commit SHA, patch SHA-256, build id
  embedded in `etc/setuprc` (= the variant's git commit SHA), actual `soffice --version`
  output, compiler, configure arguments, incremental-rebuild evidence.
* `manifests/runtime-<V>.sha256` — complete runtime file hashes for variant `<V>`.
* `manifests/common-files.sha256` + `manifests/variant-<V>.sha256` add up to
  `manifests/runtime-<V>.sha256`.
* The four variants were built in the **same** source tree and build directory: S0 is a
  clean build; S1..S3 are incremental rebuilds after switching only the committed source
  patch, with the affected object files and libraries verified to be rebuilt and
  relinked (see `incremental_evidence` in `build-info.json`).

## Reproducing the build

The experiment branch `experiment/174827-four-builds` in `takomitkm/core` carries
everything used to produce this package:

* `experiments/174827-four-builds/build/build-variants.sh` — creates the deterministic
  variant commits, configures LibreOffice once, builds S0 then S1..S3 incrementally,
  snapshots each installed runtime, records metadata and logs.
* `experiments/174827-four-builds/build/lo_variants_pack.py` — manifests + package tree.
* `experiments/174827-four-builds/patches/revert-A.patch`, `revert-B.patch`.
* `.github/workflows/174827-four-builds.yml` — GitHub Actions workflow (ubuntu-24.04)
  that builds all four variants, packages the archive and uploads it as the
  `lo-tdf174827-four-variants` artifact.

Build environment: WSL2 Ubuntu 26.04 LTS x86-64, GCC 13.4.0, system libxml2 2.15.2,
NSS 3.120, xmlsec 1.3.9, bison 3.8.2, gawk 5.3.2, 16 cores, ccache, LibreOffice
configure options in `manifests/build-info.json` (`configure_args`).

The working-tree toolchain patches in `build/` target the modern system libraries
of Ubuntu 26.04 (libxml2 >= 2.12 const-correctness, xmlsec >= 1.3
`xmlSecBase64Decode` removal, Bison >= 3.8, GCC 13 missing includes, gawk 5).
The bundled GitHub Actions workflow targets `ubuntu-24.04` (libxml2 2.9, xmlsec
1.2); it was used to iterate on the build script during development but has not
been re-validated with the final scripts. The package described here was produced
by the WSL2 Ubuntu 26.04 build.

## Measured variant behaviour on the tdf#174827 attachment

`scripts/run-variant.sh` converts `samples/MINIMAL_hang.docx` (original tdf#174827
attachment, sha256 `c3a4a542f60259e2e7be3d1754d341fd06461db7f73ed6021901a3b30d4f64f3`)
headless to PDF with a fresh profile per run and a 120 s bounded timeout
(WSL2 Ubuntu 26.04, 2026-12-17):

| Variant | Changes | Result | Elapsed | PDF |
|---|---|---|---|---|
| S0 | original 7ed9625 (A + B) | timeout (hang) | 122.4 s | none |
| S1 | revert A | converted | 1.9 s | 64,311 B, 4 pages A4 |
| S2 | revert B | timeout (hang) | 122.3 s | none |
| S3 | revert A + B | converted | 1.3 s | 64,311 B, 4 pages A4 |

Only reverting Change A (`sw/source/core/text/txtfly.cxx`) removes the hang;
reverting Change B alone does not. The S1 and S3 PDFs have identical text
(`pdftotext`) and differ only in metadata (creation time).
