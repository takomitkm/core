#!/usr/bin/env python3
"""Build runtime manifests and the four-variant LibreOffice package layout.

Subcommands:
  manifests  Inspect four runtime snapshots (S0..S3) and write manifests/*.
  package    Materialise the package directory (common runtime + variant overlays
             + manifests + scripts + README + logs + samples + SHA256SUMS.txt).

Everything is pure standard library and uses explicit UTF-8 for text files.
"""
import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess

VARIANTS = ["S0", "S1", "S2", "S3"]


def sha256_file(path, bufsize=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(bufsize)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def snapshot(root):
    """Return dict relpath -> tuple describing the entry.

    ('F', sha256, mode) for regular files, ('L', target) for symlinks.
    """
    entries = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        for name in list(dirnames):
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                rel = os.path.relpath(full, root).replace(os.sep, "/")
                entries[rel] = ("L", os.readlink(full))
                dirnames.remove(name)
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode):
                entries[rel] = ("L", os.readlink(full))
            elif stat.S_ISREG(st.st_mode):
                entries[rel] = ("F", sha256_file(full), stat.S_IMODE(st.st_mode))
            else:
                raise SystemExit("unexpected file type: %s" % full)
    return entries


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def build_manifests(args):
    out = args.manifests
    os.makedirs(out, exist_ok=True)
    snaps = {v: snapshot(os.path.join(args.runtimes, v)) for v in VARIANTS}

    all_paths = sorted(set().union(*[set(s.keys()) for s in snaps.values()]))
    common_files, common_links, differing = [], [], []
    for path in all_paths:
        tuples = [snaps[v].get(path) for v in VARIANTS]
        if all(t is not None for t in tuples) and all(
            t[0] == "F" and t[1] == tuples[0][1] for t in tuples
        ):
            common_files.append((path, tuples[0][1]))
        elif all(t is not None for t in tuples) and all(
            t[0] == "L" and t[1] == tuples[0][1] for t in tuples
        ):
            common_links.append((path, tuples[0][1]))
        else:
            differing.append(path)

    differing_set = set(differing)
    for v in VARIANTS:
        missing = [p for p in differing if p not in snaps[v]]
        if missing:
            raise SystemExit(
                "variant %s is missing differing paths, overlay format cannot represent "
                "absent files: %s" % (v, missing[:10])
            )

    # common manifests
    write_text(
        os.path.join(out, "common-files.sha256"),
        "".join("%s  %s\n" % (sha, path) for path, sha in common_files),
    )
    if common_links:
        write_text(
            os.path.join(out, "common-links.txt"),
            "".join("%s  %s\n" % (target, path) for path, target in common_links),
        )
    elif os.path.exists(os.path.join(out, "common-links.txt")):
        os.remove(os.path.join(out, "common-links.txt"))

    write_text(os.path.join(out, "variant-paths.txt"), "".join(p + "\n" for p in differing))

    for v in VARIANTS:
        vfiles = []
        vlinks = []
        rtfiles = []
        rtlinks = []
        for path, t in sorted(snaps[v].items()):
            if t[0] == "F":
                rtfiles.append((path, t[1]))
            else:
                rtlinks.append((path, t[1]))
            if path in differing_set:
                if t[0] == "F":
                    vfiles.append((path, t[1]))
                else:
                    vlinks.append((path, t[1]))
        write_text(
            os.path.join(out, "variant-%s.sha256" % v),
            "".join("%s  %s\n" % (sha, path) for path, sha in vfiles),
        )
        if vlinks:
            write_text(
                os.path.join(out, "variant-%s.links.txt" % v),
                "".join("%s  %s\n" % (target, path) for path, target in vlinks),
            )
        write_text(
            os.path.join(out, "runtime-%s.sha256" % v),
            "".join("%s  %s\n" % (sha, path) for path, sha in rtfiles),
        )
        if rtlinks:
            write_text(
                os.path.join(out, "runtime-%s.links.txt" % v),
                "".join("%s  %s\n" % (target, path) for path, target in rtlinks),
            )

    # human readable differing-files report
    lines = []
    lines.append("Differing runtime files across S0/S1/S2/S3")
    lines.append("base commit:    %s" % args.base_commit)
    lines.append("parent commit:  %s" % args.parent_commit)
    lines.append("total runtime files (union): %d" % len(all_paths))
    lines.append("common files:   %d regular, %d symlink" % (len(common_files), len(common_links)))
    lines.append("differing files: %d" % len(differing))
    lines.append("")
    for path in differing:
        parts = []
        for v in VARIANTS:
            t = snaps[v][path]
            parts.append("%s=%s" % (v, t[1][:16] if t[0] == "F" else "LINK:" + t[1]))
        sizes = "/".join(
            str(os.path.getsize(os.path.join(args.runtimes, v, path))) for v in VARIANTS
        )
        lines.append("%s" % path)
        lines.append("    " + "  ".join(parts))
        lines.append("    sizes S0/S1/S2/S3: " + sizes)
    write_text(os.path.join(out, "differing-files.txt"), "\n".join(lines) + "\n")

    # build-info.json from per-variant metadata JSON
    meta = {}
    for v in VARIANTS:
        mpath = os.path.join(args.meta, "%s.json" % v)
        if os.path.exists(mpath):
            meta[v] = json.loads(read_text(mpath))
        else:
            meta[v] = {}
    info = {
        "task": "tdf#174827 four-variant LibreOffice binary preservation",
        "base_commit": args.base_commit,
        "parent_commit": args.parent_commit,
        "variants": {},
        "differing_files": differing,
        "common_file_count": len(common_files),
    }
    for v in VARIANTS:
        info["variants"][v] = meta[v]
    write_text(os.path.join(out, "build-info.json"), json.dumps(info, indent=2, sort_keys=True) + "\n")

    summary = {
        "common_files": len(common_files),
        "common_links": len(common_links),
        "differing": differing,
        "total_files": len(all_paths),
    }
    print(json.dumps(summary, indent=2))
    return summary


def copytree_preserve(src, dst):
    subprocess.run(["cp", "-a", "--", src + "/.", dst + "/"], check=True)


def build_package(args):
    dist = args.dist
    if os.path.exists(dist):
        shutil.rmtree(dist)
    os.makedirs(dist)
    manifests = args.manifests

    # complete baseline runtime (S0 snapshot)
    runtime_dst = os.path.join(dist, "runtime")
    os.makedirs(runtime_dst)
    copytree_preserve(os.path.join(args.runtimes, "S0"), runtime_dst)

    # variant overlays: every differing file for each variant
    differing = [l.strip() for l in read_text(os.path.join(manifests, "variant-paths.txt")).splitlines() if l.strip()]
    for v in VARIANTS:
        vdst = os.path.join(dist, "variants", v)
        os.makedirs(vdst)
        for rel in differing:
            src = os.path.join(args.runtimes, v, rel)
            dst = os.path.join(vdst, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            subprocess.run(["cp", "-a", "--", src, dst], check=True)

    # manifests
    shutil.copytree(manifests, os.path.join(dist, "manifests"))

    # scripts
    scripts_dst = os.path.join(dist, "scripts")
    shutil.copytree(args.scripts, scripts_dst)
    for dirpath, _, filenames in os.walk(scripts_dst):
        for fn in filenames:
            if fn.endswith(".sh"):
                os.chmod(os.path.join(dirpath, fn), 0o755)

    # README
    shutil.copy2(args.readme, os.path.join(dist, "README.md"))

    # samples
    if args.samples and os.path.isdir(args.samples):
        shutil.copytree(args.samples, os.path.join(dist, "samples"))

    # build logs (compressed if zstd available)
    if args.logs and os.path.isdir(args.logs):
        logs_dst = os.path.join(dist, "logs")
        os.makedirs(logs_dst)
        have_zstd = shutil.which("zstd") is not None
        for v in VARIANTS:
            src = os.path.join(args.logs, "%s-build.log" % v)
            if not os.path.exists(src):
                continue
            if have_zstd:
                out = os.path.join(logs_dst, "%s-build.log.zst" % v)
                subprocess.run(["zstd", "-q", "-f", "-3", "-T0", "-o", out, src], check=True)
                src_meta = os.path.join(args.logs, "%s-build.meta.txt" % v)
                if os.path.exists(src_meta):
                    shutil.copy2(src_meta, os.path.join(logs_dst, "%s-build.meta.txt" % v))
            else:
                shutil.copy2(src, os.path.join(logs_dst, "%s-build.log" % v))

    # SHA256SUMS.txt over every file in the package (relative to package root)
    sums = []
    for dirpath, dirnames, filenames in os.walk(dist):
        dirnames.sort()
        filenames.sort()
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, dist).replace(os.sep, "/")
            if rel == "SHA256SUMS.txt":
                continue
            if os.path.islink(full):
                continue
            sums.append((rel, sha256_file(full)))
    sums.sort()
    write_text(os.path.join(dist, "SHA256SUMS.txt"), "".join("%s  %s\n" % (h, p) for p, h in sums))
    print("package tree ready: %s (%d files)" % (dist, len(sums) + 1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("manifests")
    m.add_argument("--runtimes", required=True)
    m.add_argument("--meta", required=True)
    m.add_argument("--manifests", required=True)
    m.add_argument("--base-commit", required=True)
    m.add_argument("--parent-commit", required=True)

    p = sub.add_parser("package")
    p.add_argument("--runtimes", required=True)
    p.add_argument("--manifests", required=True)
    p.add_argument("--dist", required=True)
    p.add_argument("--scripts", required=True)
    p.add_argument("--readme", required=True)
    p.add_argument("--samples", default="")
    p.add_argument("--logs", default="")

    args = ap.parse_args()
    if args.cmd == "manifests":
        build_manifests(args)
    else:
        build_package(args)


if __name__ == "__main__":
    main()
