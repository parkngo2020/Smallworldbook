#!/usr/bin/env bash
# Usage: ./upload_pdfs.sh /path/to/folder-with-pdfs
# Sends every PDF to the private R2 bucket (key: pdf/<name>.pdf). Run `npx wrangler login` first.
set -euo pipefail
dir="${1:?folder with the PDFs}"
n=0
for f in "$dir"/*.pdf; do
  name="$(basename "$f")"
  npx wrangler r2 object put "petits-dodos-pdf/pdf/$name" --file "$f" --content-type application/pdf --remote >/dev/null
  n=$((n+1)); echo "[$n] $name"
done
echo "Done: $n files"
