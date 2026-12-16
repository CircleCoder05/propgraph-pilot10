package extension_test

import "testing"

func Test_R4_F1(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\nd|e|f\n")
	if !table.SetStub(2) || !cell(table, 1, 1).RowHeading || cell(table, 0, 0).RowHeading {
		t.Fatal("role")
	}
	count(t, render(), `scope="row"`, 4)
	if !table.SetStub(0) {
		t.Fatal("reset")
	}
	count(t, render(), "scope", 0)
}
func Test_R4_F2(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\nd|>|f\n")
	if !table.SetStub(2) {
		t.Fatal("setup")
	}
	before := render()
	if table.SetStub(1) || table.SetStub(-1) || table.SetStub(4) || before != render() {
		t.Fatal("invalid cut")
	}
	count(t, before, "scope", 3)
}
func Test_R4_X1(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\n^|d|e\n")
	if !table.SetStub(1) || cell(table, 2, 0).RowHeading {
		t.Fatal("promoted data")
	}
	count(t, render(), `scope="row"`, 1)
	contains(t, render(), "<td>d</td>")
}
