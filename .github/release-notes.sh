#!/usr/bin/env bash
# Release notes for a tag, from the Conventional Commit subjects since the previous tag.
# Usage: .github/release-notes.sh v0.2.0 > notes.md
set -euo pipefail

tag=$1
previous=$(git describe --tags --abbrev=0 "$tag^" 2>/dev/null || true)
range=${previous:+$previous..}$tag

# Lines of `- <subject>` for one commit type, prefix stripped: "feat(cli): x" -> "**cli**: x"
commits() {
  git log --no-merges --reverse --format='- %s' "$range" |
    grep -E "^- $1(\([^)]+\))?!?: " |
    sed -E 's/^- [a-z]+\(([^)]+)\)!?: /- **\1**: /; s/^- [a-z]+!?: /- /' || true
}

section() {
  local lines
  lines=$(commits "$2")
  if [ -n "$lines" ]; then
    printf '## %s\n\n%s\n\n' "$1" "$lines"
  fi
}

section Features feat
section Fixes fix
section Performance perf

repo=https://github.com/rafael-takahashi/wingq
if [ -n "$previous" ]; then
  echo "**Full changelog**: $repo/compare/$previous...$tag"
else
  echo "**Full changelog**: $repo/commits/$tag"
fi
