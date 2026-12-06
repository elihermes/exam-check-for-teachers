#!/bin/bash
# קידום גרסה בלבד (בלי commit ובלי push)
# שימוש: ./ver.sh [patch|minor|major|X.Y.Z] "הערת שחרור"
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
node "$DIR/tools/bump-version.cjs" "$@"
