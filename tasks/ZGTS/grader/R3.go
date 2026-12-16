package extension_test

import "testing"

func Test_R3_F1(t *testing.T) {
	table, render := grid(t, "a|b|c\n---|---:|---\nx|y|z\nu|**v**|w\n")
	before := cell(table, 2, 1)
	if !table.Clip(1, 2, 1, 3) || cell(table, 1, 0) != before || before.Column != 0 || len(table.Alignments) != 2 {
		t.Fatal("clip")
	}
	contains(t, render(), `<td align="right"><strong>v</strong></td>`)
	count(t, render(), "<td", 2)
}
func Test_R3_F2(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\n")
	old := render()
	if table.Clip(0, 2, 0, 3) || table.Clip(0, 1, 1, 1) || table.Clip(-1, 1, 1, 2) || render() != old {
		t.Fatal("non atomic")
	}
	if !table.Clip(0, 1, 0, 2) || !table.Clip(0, 0, 1, 2) {
		t.Fatal("repeated")
	}
	count(t, render(), "<tbody>", 0)
	count(t, render(), "<th>", 1)
}
func Test_R3_X1(t *testing.T) {
	table, render := grid(t, heading+"a|**shared**|c\nx|^|z\nu|^|w\n")
	anchor := cell(table, 1, 1)
	if !table.Clip(1, 3, 0, 3) || cell(table, 1, 1) != anchor || anchor.RowSpan != 2 {
		t.Fatal("lost carried label")
	}
	contains(t, render(), `<td rowspan="2"><strong>shared</strong></td>`)
	count(t, render(), "shared", 1)
}
