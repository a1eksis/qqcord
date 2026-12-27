#!/bin/sh
# No Discord credentials. Downloads pinned upstream references unless local paths are supplied.
set -eu
cd "$(dirname "$0")/.."
qq --version
qq sync --locked
qq pkg-verify
(cd voice_native && qq sync --locked && qq pkg-verify)
qq fmt --check src/*.qq tests/*.qq examples/*.qq bench/*.qq voice_native/src/*.qq voice_native/tests/*.qq
qq check --warn-leaks src/*.qq tests/*.qq examples/*.qq bench/*.qq
qq lint src/*.qq tests/*_test.qq
for entry in examples/*.qq bench/*.qq tests/live*.qq; do
  qq lint "$entry"
done
qq audit --summary --no-std src/*.qq
qq test -t interp --strict-borrows --fail-only src tests examples
qq d src tests examples
python3 tools/consumer.py
python3 tools/coverage.py
if [ "$#" -gt 0 ]; then
  refs=$1
  spec=$refs/discord-api-spec/specs/openapi.json
  python3 tools/routes.py --spec "$spec" --check
  python3 tools/parity.py --spec "$spec" --docs "$refs/discord-api-docs"
  python3 tools/discordgo.py --source "$refs/discordgo"
  python3 tools/names.py --check --data "$refs/ucd"
else
  python3 tools/routes.py --check
  python3 tools/parity.py
  python3 tools/discordgo.py
  python3 tools/names.py --check
fi
