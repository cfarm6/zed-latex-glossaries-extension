#!/usr/bin/env bash
set -euo pipefail

SVG_DIR="src/figures/svg"
PDF_DIR="src/figures/pdf"

find "$SVG_DIR" -type f -name '*.svg' | while read -r svg; do
  rel="${svg#$SVG_DIR/}"
  pdf="$PDF_DIR/${rel%.svg}.pdf"
  if [[ -f "$pdf" ]]; then
    continue
  fi
  mkdir -p "$(dirname "$pdf")"
  inkscape "$svg" --export-type=pdf --export-filename="$pdf"
done
