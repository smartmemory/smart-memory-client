#!/usr/bin/env bash
# check-version.sh: refuse to publish when this package's version differs from core's.
#
# Core's VERSION is the single product version (OWNER 2026-12-01: "SDK version, service,
# common, web should all sync to the core version when they publish"). The same script
# lives in sdk-js, client, service, common and web; it checks whichever of these files
# the repo has:
#   VERSION                         must equal core's version
#   package.json "version"          must equal core's version
#   pyproject.toml smartmemory-core==X pin (exact pins only) must pin core's version
#   CHANGELOG.md                    must carry a "## <version>" heading
#
# Usage: scripts/check-version.sh [CORE_VERSION]
#   core version, first found: $1, $CORE_VERSION, $CORE_DIR/VERSION,
#   ../smart-memory-core/VERSION (sibling checkout).
# Exit 0 = match, 1 = mismatch (one line naming both versions), 2 = core version unknown.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="$(basename "$ROOT")"

# 1. Resolve core's version
core="${1:-${CORE_VERSION:-}}"
if [ -z "$core" ]; then
  for f in "${CORE_DIR:-/nonexistent}/VERSION" "$ROOT/../smart-memory-core/VERSION"; do
    if [ -f "$f" ]; then core="$(tr -d '[:space:]' < "$f")"; break; fi
  done
fi
if ! [[ "$core" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "check-version: $NAME: core version unknown or malformed ('$core'); pass it as \$1 or CORE_VERSION" >&2
  exit 2
fi

fail() { echo "check-version: $NAME: $1" >&2; exit 1; }

# 2. VERSION file
if [ -f "$ROOT/VERSION" ]; then
  v="$(tr -d '[:space:]' < "$ROOT/VERSION")"
  [ "$v" = "$core" ] || fail "VERSION is $v, core is $core"
fi

# 3. package.json version
if [ -f "$ROOT/package.json" ]; then
  v="$(sed -n 's/^  "version": *"\([^"]*\)".*/\1/p' "$ROOT/package.json" | head -1)"
  [ "$v" = "$core" ] || fail "package.json version is ${v:-missing}, core is $core"
fi

# 4. exact core pin in pyproject.toml (service pins ==; a >= floor is not checked)
if [ -f "$ROOT/pyproject.toml" ]; then
  pin="$(sed -n 's/.*["'\'']smartmemory-core\(\[[^]]*\]\)\{0,1\}==\([0-9][0-9.]*\)["'\''].*/\2/p' "$ROOT/pyproject.toml" | head -1)"
  if [ -n "$pin" ] && [ "$pin" != "$core" ]; then
    fail "pyproject.toml pins smartmemory-core==$pin, core is $core"
  fi
fi

# 5. CHANGELOG heading for this version
if [ -f "$ROOT/CHANGELOG.md" ]; then
  grep -qE "^## \[?${core//./\\.}\]?([[:space:]]|$)" "$ROOT/CHANGELOG.md" \
    || fail "CHANGELOG.md has no '## $core' heading (core is $core)"
else
  fail "CHANGELOG.md missing (core is $core)"
fi

echo "check-version: $NAME matches core $core"
