#!/bin/bash
# Publishes the version in manifest.json: ./release.sh "Title" notes.md
# HACS installs auto_matic.zip, so a release without that file cannot be installed.
# Only packs the file, publishing nothing: ./release.sh --pack out.zip [commit or tree]
set -euo pipefail
cd "$(dirname "$0")"
pack() { git archive --format=zip -o "$1" "${2:-HEAD}:custom_components/auto_matic"; }
if [ "${1:-}" = "--pack" ]; then pack "$2" "${3:-HEAD}"; exit; fi
title=$1 notes=$2
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first."; exit 1; }
git fetch -q origin main
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || { echo "Push to main first."; exit 1; }
version=$(python3 -c "import json; print(json.load(open('custom_components/auto_matic/manifest.json'))['version'])")
dir=$(mktemp -d)
pack "$dir/auto_matic.zip"
gh release create "v$version" "$dir/auto_matic.zip" --target "$(git rev-parse HEAD)" --title "$version: $title" --notes-file "$notes"
