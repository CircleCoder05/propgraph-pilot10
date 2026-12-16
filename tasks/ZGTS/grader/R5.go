package extension_test

import "testing"

func Test_R5_F1(t *testing.T) {
	table, render := grid(t, "Top|>|C\n---|---|---\na|>|c\n")
	if !table.LinkHeaders("x-7") || cell(table, 1, 0).Headers != "x-7-c0" {
		t.Fatal("duplicate")
	}
	contains(t, render(), `id="x-7-c0"`, `headers="x-7-c2"`)
	if !table.Clip(0, 1, 1, 3) || cell(table, 1, 1).Headers != "x-7-c1" {
		t.Fatal("stale")
	}
}
func Test_R5_F2(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\n")
	if !table.LinkHeaders("one") || table.LinkHeaders("bad id") || table.LinkHeaders("a\"") {
		t.Fatal("prefix")
	}
	count(t, render(), "one-c", 6)
	if !table.LinkHeaders("") {
		t.Fatal("clear")
	}
	count(t, render(), "headers=", 0)
	count(t, render(), " id=", 0)
}
func Test_R5_X1(t *testing.T) {
	table, render := grid(t, heading+"north|m|1\n^|n|2\n")
	table.LinkHeaders("g")
	table.SetStub(1)
	if cell(table, 2, 0).Headers != "g-c1 g-r0-c0" {
		t.Fatal("carried role")
	}
	contains(t, render(), `headers="g-c2 g-r0-c0"`)
	count(t, render(), `id="g-r0-c0"`, 1)
}
