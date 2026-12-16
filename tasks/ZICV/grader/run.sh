#!/bin/sh
set -eu
app=${REQBENCH_APP:-/app}
results=${REQBENCH_RESULTS:-/results}
due=${1:?round}
export GO111MODULE=off GOENV=off GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off CGO_ENABLED=0
mkdir -p "$results"
cd "$app"
cp .reqbench/helpers.go grid_helpers_test.go
for fixture in .reqbench/R*.go; do
    index=${fixture##*/R}
    index=${index%.go}
    [ "$index" -le "$due" ] || continue
    cp "$fixture" "grid_r${index}_test.go"
done
compiler=go
if ! command -v go >/dev/null; then compiler=/opt/go/bin/go; fi
"$compiler" test -c -o "$results/check.exe" convolution.go utils.go scanner.go tools.go grid_*_test.go
{
    printf '<testsuite name="grid">\n'
    for id in R1_F1 R1_F2 R1_F3 R2_F1 R2_F2 R2_X1 R3_F1 R3_F2 R3_X1 R4_F1 R4_F2 R4_X1 R5_F1 R5_F2 R5_X1 R6_F1 R6_F2 R6_X1 R7_F1 R7_F2 R7_X1; do
        stage=${id#R}
        [ "${stage%%_*}" -le "$due" ] || continue
        if "$results/check.exe" "-test.run=^Test_$id$" >&2; then
            printf '<testcase name="test_%s"/>\n' "$id"
        else
            printf '<testcase name="test_%s"><failure/></testcase>\n' "$id"
        fi
    done
    printf '</testsuite>\n'
} > "$results/replay.xml"
