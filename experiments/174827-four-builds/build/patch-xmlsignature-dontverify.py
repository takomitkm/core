#!/usr/bin/env python3
"""Fix ECDSA signature generation with system NSS >= 3.x.

LO 6.2's xmlsecurity NSS sign path (XMLSignature_NssImpl::generate) creates the
xmlSecDSigCtx and calls xmlSecDSigCtxSign without setting
XMLSEC_KEYINFO_FLAGS_X509DATA_DONT_VERIFY_CERTS on keyInfoReadCtx. During
signing, xmlSecKeysMngrGetKey resolves the signing key from the X509Data and
xmlSecNssX509StoreVerifyCert verifies the cert chain. With modern system NSS
(3.120 in WSL Ubuntu 24.04), a self-signed ECDSA test certificate whose issuer
is not explicitly trusted now fails with SEC_ERROR_UNTRUSTED_ISSUER (-8172),
so the key is not found and xmlSecDSigCtxSign returns non-zero, producing a
signature that fails to verify.

The verify path in the same file already sets this flag ("We do certificate
verification ourselves"), and upstream master sets it in the sign path too
(before xmlSecDSigCtxSign). This backports that: set the flag in generate()
before signing. Certificate chain verification for signing is done by LO
itself (the certificate is explicitly selected by the user), so skipping the
NSS-side chain check during key lookup is correct and matches upstream.

Repro/evidence: xmlsecurity CppunitTest_xmlsecurity_signing testECDSA and
testECDSAOOXML failed with "Expected: 1 / Actual: 0" at signing.cxx:354/395
(SecurityOperationStatus != OPERATION_SUCCEEDED). Debug showed
xmlSecNssX509StoreVerifyCert reason=-8172 (SEC_ERROR_UNTRUSTED_ISSUER) ->
xmlSecKeysMngrGetKey failed -> xmlSecDSigCtxSign returned non-zero. After the
fix, all 25 signing tests pass (OK (25)).

Working-tree-only change, re-applied after each variant checkout; never
committed to a variant commit. Idempotent.

Usage: patch-xmlsignature-dontverify.py <core-source-dir>
"""
import sys
import os

if len(sys.argv) < 2:
    print("usage: patch-xmlsignature-dontverify.py <core-source-dir>", file=sys.stderr)
    sys.exit(2)
srcdir = sys.argv[1]

p = os.path.join(srcdir, "xmlsecurity", "source", "xmlsec", "nss", "xmlsignature_nssimpl.cxx")
if not os.path.isfile(p):
    print("xmlsignature_nssimpl.cxx not found:", p, file=sys.stderr)
    sys.exit(3)

with open(p, "r", encoding="utf-8") as fh:
    s = fh.read()

OLD = """    //Create Signature context
    std::unique_ptr<xmlSecDSigCtx> pDsigCtx(xmlSecDSigCtxCreate(pMngr.get()));
    if( pDsigCtx == nullptr )
    {
        //throw XMLSignatureException() ;
        clearErrorRecorder();
        return aTemplate;
    }

    //Sign the template"""

NEW = """    //Create Signature context
    std::unique_ptr<xmlSecDSigCtx> pDsigCtx(xmlSecDSigCtxCreate(pMngr.get()));
    if( pDsigCtx == nullptr )
    {
        //throw XMLSignatureException() ;
        clearErrorRecorder();
        return aTemplate;
    }

    // We do certificate verification ourselves.
    pDsigCtx->keyInfoReadCtx.flags |= XMLSEC_KEYINFO_FLAGS_X509DATA_DONT_VERIFY_CERTS;

    //Sign the template"""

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
