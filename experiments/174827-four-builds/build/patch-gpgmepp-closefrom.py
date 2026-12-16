#!/usr/bin/env python3
"""Install the gpgme closefrom patch into the LO core tree and register it in
external/gpgmepp/UnpackedTarball_gpgmepp.mk.

The bundled gpgme (inside the gpgmepp tarball) is built against glibc 2.39 on
Ubuntu 24.04, where closefrom() returns void (since glibc 2.34). Its
src/posix-io.c uses the return value:

    src/posix-io.c:492:23: error: void value not ignored as it ought to be
      492 |             while ((i = closefrom (fd)) && errno == EINTR)

The patch makes the glibc branch call closefrom(fd) as void and keep the old
return-value code for other platforms.

The gpgmepp unpacked tarball uses patch level 0
(gb_UnpackedTarball_set_patchlevel(gpgmepp,0)), so the patch paths are
relative to the tarball root (src/posix-io.c).

This is a working-tree-only change: it is applied after each variant checkout
(which resets the tree) and is never committed to a variant.

Usage: patch-gpgmepp-closefrom.py <core-source-dir> <patch-src-dir>
"""
import os
import sys

if len(sys.argv) < 3:
    print("usage: patch-gpgmepp-closefrom.py <core-source-dir> <patch-src-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]
patch_src = sys.argv[2]

PATCHFILE = "0002-gpgmepp-closefrom-void.patch"
MARKER = "external/gpgmepp/version.patch \\"

mk = os.path.join(srcdir, "external", "gpgmepp", "UnpackedTarball_gpgmepp.mk")
with open(os.path.join(patch_src, PATCHFILE), "rb") as fh:
    data = fh.read()
with open(os.path.join(srcdir, "external", "gpgmepp", PATCHFILE), "wb") as fh:
    fh.write(data)

with open(mk, "r", encoding="utf-8") as fh:
    s = fh.read()
entry = "external/gpgmepp/" + PATCHFILE
if entry in s:
    print("already registered:", mk)
else:
    if MARKER not in s:
        print("patch-list marker not found in", mk, file=sys.stderr)
        sys.exit(3)
    s = s.replace(MARKER, MARKER + "\n    " + entry + " \\", 1)
    with open(mk, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(s)
    print("registered patch in:", mk)

# Apply to an already-unpacked tree if the patch has not run yet (resumed builds).
p = os.path.join(srcdir, "workdir", "UnpackedTarball", "gpgmepp", "src", "posix-io.c")
if os.path.isfile(p):
    with open(p, "r", encoding="utf-8") as fh:
        t = fh.read()
    if "glibc >= 2.34 declares closefrom" in t:
        print("already applied in tree:", p)
    else:
        old = (
            "#else /*!__sun */\n"
            "            while ((i = closefrom (fd)) && errno == EINTR)\n"
            "              ;\n"
            "            if (!i || errno == EBADF)\n"
            "              max_fds = fd;\n"
            "#endif /*!__sun*/\n"
        )
        new = (
            "#else /*!__sun */\n"
            "#ifdef __GLIBC__\n"
            "            /* glibc >= 2.34 declares closefrom as returning void.  */\n"
            "            closefrom (fd);\n"
            "            max_fds = fd;\n"
            "#else\n"
            "            while ((i = closefrom (fd)) && errno == EINTR)\n"
            "              ;\n"
            "            if (!i || errno == EBADF)\n"
            "              max_fds = fd;\n"
            "#endif\n"
            "#endif /*!__sun*/\n"
        )
        if old not in t:
            print("anchor not found in", p, file=sys.stderr)
            sys.exit(3)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(t.replace(old, new, 1))
        print("patched in place:", p)
