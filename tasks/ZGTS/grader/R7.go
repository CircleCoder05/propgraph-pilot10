package extension_test

import "testing"

func Test_R7_F1(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\nd|e|f\ng|h|i\nj|k|l\n")
	before := render()
	plan, ok := table.PageBreaks(3, true)
	if !ok || len(plan) != 2 || plan[0] != 2 || plan[1] != 4 {
		t.Fatal(plan)
	}
	plan, ok = table.PageBreaks(3, false)
	if !ok || plan[0] != 3 || render() != before {
		t.Fatal("changed")
	}
}
func Test_R7_F2(t *testing.T) {
	table, _ := grid(t, heading+"a|b|c\n^|e|f\n^|h|i\nj|k|l\n")
	if plan, ok := table.PageBreaks(1, true); ok || plan != nil {
		t.Fatal(plan)
	}
	plan, ok := table.PageBreaks(2, false)
	if !ok || len(plan) != 2 || plan[0] != 3 || plan[1] != 4 {
		t.Fatal(plan)
	}
	table.Clip(0, 0, 0, 3)
	plan, ok = table.PageBreaks(2, true)
	if !ok || len(plan) != 0 {
		t.Fatal(plan)
	}
}
func Test_R7_X1(t *testing.T) {
	table, _ := grid(t, heading+"a|b|c\nd|e|f\n^|g|h\nj|^|k\nl|m|n\n")
	plan, ok := table.PageBreaks(3, false)
	if !ok || len(plan) != 3 || plan[0] != 1 || plan[1] != 4 || plan[2] != 5 {
		t.Fatal(plan)
	}
}
