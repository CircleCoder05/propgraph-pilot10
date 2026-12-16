#!/bin/sh
set -eu
app=${REQBENCH_APP:-/app}
results=${REQBENCH_RESULTS:-/results}
round=${1:?expected active round}
mkdir -p "$results" "$app/node_modules/quickselect"
tar -xzf - -C "$app/node_modules/quickselect" < "$app/.reqbench/deps/quickselect.tar.gz"
{
    printf '<testsuite name="rbush-nearest-metrics">\n'
    for id in R1_F1 R1_F2 R2_F1 R2_X1 R3_F1 R3_X1 R4_F1 R4_X1 \
        R5_F1 R5_X1 R6_F1 R6_X1 R7_F1 R7_X1; do
        stage=${id#R}
        [ "${stage%%_*}" -le "$round" ] || continue
        if node "$app/.reqbench/check.mjs" "$app" "$id" >&2; then
            printf '<testcase name="test_%s"/>\n' "$id"
        else
            printf '<testcase name="test_%s"><failure/></testcase>\n' "$id"
        fi
    done
    printf '</testsuite>\n'
} >"$results/replay.xml"
