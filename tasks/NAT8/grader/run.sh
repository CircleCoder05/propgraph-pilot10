#!/bin/sh
set -eu
cd "${REQBENCH_APP:-/app}"
out=${REQBENCH_RESULTS:-/results}
mkdir -p "$out"
due=$1
set --
case "$(uname -s)" in MINGW*|MSYS*) set -- -static ;; esac
"$CC" "$@" -std=c99 -I. adler32.c crc32.c deflate.c trees.c zutil.c inflate.c inffast.c inftrees.c gzlib.c gzread.c gzwrite.c gzclose.c .reqbench/cases.c -DDUE="$due" -o "$out/check.exe"
cd "$out"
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
