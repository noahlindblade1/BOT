#!/bin/sh
set -eu
CDPATH='' cd -P "$(dirname "$0")"
if ! command -v node >/dev/null 2>&1 || ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 22 ? 0 : 1)'; then
    echo 'Install Node.js 22 or newer, then run this script again.' >&2
    exit 1
fi
exec node scripts/start.mjs
