package extension_test

import "testing"

func Test_R2_F1(t *testing.T) {
	table, render := grid(t, heading+"a|b|c\n^|d|e\n^|f|g\n")
	if cell(table, 1, 0).RowSpan != 3 || cell(table, 3, 0).Column != 1 {
		t.Fatal("continuation")
	}
	contains(t, render(), `<td rowspan="3">a</td>`)
	count(t, render(), "<td", 7)
}
func Test_R2_F2(t *testing.T) {
	_, render := grid(t, heading+"^|b|c\n^|`^`|\\^\nx|^|y\n")
	html := render()
	count(t, html, "rowspan", 1)
	count(t, html, "<td", 8)
	contains(t, html, "<code>^</code>")
}
func Test_R2_X1(t *testing.T) {
	table, render := grid(t, heading+"wide|>|c\n^|^|x\n^|z|y\n")
	if cell(table, 1, 0).RowSpan != 2 || cell(table, 2, 0).Column != 2 || cell(table, 3, 0).Column != 0 {
		t.Fatal("rectangle")
	}
	count(t, render(), "<td", 6)
}
