#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Regenerate docs/TEST_REPORT.md and docs/test_vectors/ from fresh simulations.
#
#   pip install -r test/requirements.txt   # cocotb 2.1, pytest
#   test/report/run_report.sh              # needs iverilog on PATH
#
# Runs the full-chip suite and the MAC suite with tracing, the standalone
# data-prep bench and the reference-model cross-check, then writes the report.
set -uo pipefail

REPORT="$(cd "$(dirname "$0")" && pwd)"
TEST="$(dirname "$REPORT")"
mkdir -p "$REPORT/out"

echo "Icarus $(iverilog -V 2>&1 | head -1 | awk '{print $4}'), cocotb $(python3 -c 'import cocotb; print(cocotb.__version__)'), Python $(python3 -c 'import platform; print(platform.python_version())')." > "$REPORT/out/tools.txt"

echo "== full chip (RTL)"
( cd "$TEST" && PYTHONPATH="$REPORT:$TEST:${PYTHONPATH:-}" make -B COCOTB_TEST_MODULES=test_report > "$REPORT/out/fullchip.log" 2>&1 )
grep "TESTS=" "$REPORT/out/fullchip.log"

echo "== MAC unit"
( cd "$TEST/mac" && PYTHONPATH="$REPORT:$TEST/mac:${PYTHONPATH:-}" make -B COCOTB_TEST_MODULES=test_mac_report > "$REPORT/out/mac.log" 2>&1 )
grep "TESTS=" "$REPORT/out/mac.log"

echo "== data prep unit"
make -C "$TEST/prep" clean > /dev/null
make -s -C "$TEST/prep" > "$REPORT/out/prep.log" 2>&1
total=$(grep -cE "^(PASS|FAIL)" "$REPORT/out/prep.log")
pass=$(grep -c "^PASS" "$REPORT/out/prep.log")
echo "$pass/$total pass: N,K = 4,4 · 2,2 · 8,8 · 4,8 · 8,4, each with and without random \`step\` stalls" > "$REPORT/out/prep.txt"
make -C "$TEST/prep" clean > /dev/null
cat "$REPORT/out/prep.txt"

echo "== reference model cross-check"
( cd "$TEST" && python3 -m pytest -q -p no:cacheprovider test_model_xcheck.py > "$REPORT/out/xcheck.log" 2>&1 )
res=$(tail -1 "$REPORT/out/xcheck.log" | sed -E 's/=+//g; s/ in [0-9.]+s//; s/^ +| +$//g')
echo "$res" > "$REPORT/out/xcheck.txt"
cat "$REPORT/out/xcheck.txt"

python3 "$REPORT/make_report.py"
