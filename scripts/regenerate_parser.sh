#!/usr/bin/env bash
# Regenerate Python parser from VB6 grammar.
# Requires: antlr4-tools (pip install antlr4-tools) and Java.
# Usage: ./scripts/regenerate_parser.sh [path/to/VisualBasic6.g4]
set -euo pipefail

GRAMMAR="${1:-../proleap-vb6-parser/src/main/antlr4/io/proleap/vb6/VisualBasic6.g4}"
OUT="vb6parser/_antlr"

antlr4 -Dlanguage=Python3 -visitor -o "$OUT" "$GRAMMAR"
echo "Generated parser in $OUT"
