#!/bin/sh
# Runs the tests from the host, with Node in CT 104's homepage container
# (the host has no Node). jsdom is installed there temporarily for the page
# test and removed afterwards along with the copied files.
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp /tmp/ptp-tests.XXXXXX.tar)
tar -cf "$tmp" -C "$here" index.html shared pokemon fire-emblem tests
pct push 104 "$tmp" /root/ptp-tests.tar
rm -f "$tmp"
pct exec 104 -- sh -c 'docker cp /root/ptp-tests.tar homepage:/tmp/ptp-tests.tar && rm -f /root/ptp-tests.tar'
run() { pct exec 104 -- docker exec homepage sh -c "cd /tmp/ptp && $1"; }
pct exec 104 -- docker exec homepage sh -c 'rm -rf /tmp/ptp && mkdir -p /tmp/ptp && cd /tmp/ptp && tar -xf /tmp/ptp-tests.tar'
fail=0
check() { out=$(run "$1" 2>&1); code=$?; printf '%s\n' "$out" | tail -25; [ $code = 0 ] || fail=1; }
echo "== logic"; check "node tests/test_logic.mjs"
echo "== fire emblem logic"; check "node tests/test_fe_logic.mjs"
if [ "${1:-}" != "--logic" ]; then
  run "[ -d /tmp/ptp-jsdom/node_modules/jsdom ] || (mkdir -p /tmp/ptp-jsdom && cd /tmp/ptp-jsdom && npm install --silent --no-audit --no-fund jsdom@24.1.3 >/dev/null 2>&1)"
  echo "== page"; check "JSDOM=/tmp/ptp-jsdom/node_modules/jsdom node tests/test_page.mjs"
  echo "== fire emblem page"; check "JSDOM=/tmp/ptp-jsdom/node_modules/jsdom node tests/test_fe_page.mjs"
fi
pct exec 104 -- docker exec homepage sh -c 'rm -rf /tmp/ptp /tmp/ptp-tests.tar /tmp/ptp-jsdom'
[ "$fail" = 0 ] && echo "test run finished" || { echo "something failed"; exit 1; }
