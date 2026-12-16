package extension_test

import "testing"

func Test_R1_F1(t *testing.T) {
	table, render := grid(t, "Title|>|C\n:---|---:|---\n**x**|>|>\n")
	if table.FirstChild().ChildCount() != 2 || cell(table, 0, 1).Column != 2 || cell(table, 1, 0).ColSpan != 3 || cell(table, 1, 0).RowSpan != 1 {
		t.Fatal("layout")
	}
	contains(t, render(), `<th colspan="2" align="left">Title</th>`, `<td colspan="3" align="left"><strong>x</strong></td>`)
}
func Test_R1_F2(t *testing.T) {
	_, render := grid(t, heading+"| > | > | z |\n| | > | > |\n| x | `>` | \\> |\n")
	html := render()
	count(t, html, "colspan", 0)
	count(t, html, "<td", 9)
	contains(t, html, "<code>&gt;</code>")
}
func Test_R1_F3(t *testing.T) {
	source := heading + "| a | > |\n"
	table, render := grid(t, source)
	if cell(table, 1, 1).Column != 2 {
		t.Fatal("padding")
	}
	count(t, render(), "<td", 2)
	count(t, ordinary(t, source), "<td", 3)
}
