#!/bin/bash
# Queue for heavy jobs (renders, headless browsers): at most three at a time, and none starts while less than 3 GB of
# memory is free, so a machine with 4 cores and 16 GB stays usable. Usage: tools/heavy.sh <command>...
SLOTS=/tmp/revuelto-heavy
mkdir -p "$SLOTS"
roomy() { [ "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)" -gt 3000 ]; }
while :; do
  for i in 1 2 3; do
    exec 9> "$SLOTS/$i"
    if flock -n 9 && roomy; then
      "$@" 9>&-
      exit $?
    fi
    exec 9>&-
  done
  sleep 0.7
done
