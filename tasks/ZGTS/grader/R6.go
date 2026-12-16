package extension_test

import "testing"

func Test_R6_F1(t *testing.T) {
	table, _ := grid(t, heading+"z|>|3\n^|^|k\na|b|c\nd|e|f\n")
	first := cell(table, 1, 0)
	second := cell(table, 3, 1)
	third := cell(table, 4, 1)
	calls := 0
	if !table.SortBands(1, func(node *gridCell) string {
		calls++
		if node == first {
			return "z"
		}
		return "a"
	}, false) || calls != 3 || cell(table, 1, 1) != second || cell(table, 2, 1) != third || cell(table, 3, 0) != first {
		t.Fatal("stable order")
	}
}
func Test_R6_F2(t *testing.T) {
	table, _ := grid(t, heading+"a|b|c\n^|q|d\nu|^|e\nf|g|h\n")
	last := cell(table, 4, 0)
	calls := 0
	key := func(node *gridCell) string {
		calls++
		if node == last {
			return "x"
		}
		return "a"
	}
	if table.SortBands(3, key, false) || table.SortBands(0, nil, true) || calls != 0 || !table.SortBands(0, key, true) || calls != 2 || cell(table, 1, 0) != last {
		t.Fatal("transitive")
	}
}
func Test_R6_X1(t *testing.T) {
	table, render := grid(t, heading+"old|b|c\nnew|e|f\n")
	table.SetStub(1)
	table.LinkHeaders("t")
	last := cell(table, 2, 0)
	table.SortBands(0, func(node *gridCell) string {
		if node == last {
			return "a"
		}
		return "z"
	}, false)
	if last.HeaderID != "t-r0-c0" || cell(table, 1, 1).Headers != "t-c1 t-r0-c0" {
		t.Fatal("stale links")
	}
	contains(t, render(), `headers="t-c1 t-r0-c0">e</td>`)
}
