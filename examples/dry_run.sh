#!/usr/bin/env bash
# Offline dry run of XDP on the synthetic sample book. Makes no network calls.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cp -R "$here/sample-book/." "$work/"
python3 "$here/../scripts/xdp.py" package --project "$work"
echo
python3 "$here/../scripts/xdp.py" check --project "$work"
echo
python3 "$here/../scripts/xdp.py" publish-drafts --project "$work"
echo
echo "--- launch-post.txt"
cat "$work/edition/launch-post.txt"
echo "--- article drafts"
ls "$work/edition/articles"
