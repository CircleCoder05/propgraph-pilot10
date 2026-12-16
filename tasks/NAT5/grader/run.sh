#!/bin/sh
set -eu
cd "${REQBENCH_APP:-/app}"
out=${REQBENCH_RESULTS:-/results}
mkdir -p "$out"
due=$1
set --
case "$(uname -s)" in MINGW*|MSYS*) set -- -static ;; esac
mkdir -p "$out/include/ogg"
cat >"$out/include/ogg/config_types.h" <<'CONFIG'
#include <stdint.h>
typedef int16_t ogg_int16_t;
typedef uint16_t ogg_uint16_t;
typedef int32_t ogg_int32_t;
typedef uint32_t ogg_uint32_t;
typedef int64_t ogg_int64_t;
typedef uint64_t ogg_uint64_t;
CONFIG
"${CC:-gcc}" "$@" -std=c99 -I"$out/include" -Iinclude src/bitwise.c src/framing.c .reqbench/cases.c -DDUE="$due" -o "$out/check.exe"
{
echo '<testsuite name="native">'
for id in R1_F1 R1_F2 R2_F1 R2_F2 R2_X1 R3_F1 R3_F2 R3_X1 R4_F1 R4_F2 R4_X1 R5_F1 R5_F2 R5_X1 R6_F1 R6_F2 R6_X1; do
 n=${id#R}
 [ "${n%%_*}" -le "$due" ] || continue
 if "$out/check.exe" "$id"; then
  echo "<testcase name='test_$id'/>"
 else
  echo "<testcase name='test_$id'><failure/></testcase>"
 fi
done
echo '</testsuite>'
} > "$out/replay.xml"
