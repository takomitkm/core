#!/usr/bin/env bash
# Restore the baseline (S0 = unmodified tdf#122878 commit 7ed9625) binary set.
#
# Usage: restore-baseline.sh
set -u
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/switch-variant.sh" S0
