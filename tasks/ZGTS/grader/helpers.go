package extension_test

import (
	"bytes"
	"github.com/yuin/goldmark"
	"github.com/yuin/goldmark/extension"
	"github.com/yuin/goldmark/extension/ast"
	"github.com/yuin/goldmark/text"
	"strings"
	"testing"
)

func grid(t *testing.T, body string) (*ast.Table, func() string) {
	md := goldmark.New(goldmark.WithExtensions(extension.NewGridTable(extension.WithTableCellAlignMethod(extension.TableCellAlignAttribute))))
	source := []byte(body)
	root := md.Parser().Parse(text.NewReader(source))
	table, ok := root.FirstChild().(*ast.Table)
	if !ok {
		t.Fatal("no table")
	}
	return table, func() string {
		var out bytes.Buffer
		if err := md.Renderer().Render(&out, source, root); err != nil {
			t.Fatal(err)
		}
		return out.String()
	}
}
func ordinary(t *testing.T, source string) string {
	var out bytes.Buffer
	if err := goldmark.New(goldmark.WithExtensions(extension.Table)).Convert([]byte(source), &out); err != nil {
		t.Fatal(err)
	}
	return out.String()
}
func contains(t *testing.T, html string, parts ...string) {
	t.Helper()
	for _, part := range parts {
		if !strings.Contains(html, part) {
			t.Fatalf("missing %q in %s", part, html)
		}
	}
}
func count(t *testing.T, html, part string, want int) {
	t.Helper()
	if strings.Count(html, part) != want {
		t.Fatalf("wrong count for %q in %s", part, html)
	}
}

const heading = "A|B|C\n---|---|---\n"

func cell(table *ast.Table, row, index int) *ast.TableCell {
	line := table.FirstChild()
	for ; row > 0; row-- {
		line = line.NextSibling()
	}
	node := line.FirstChild()
	for ; index > 0; index-- {
		node = node.NextSibling()
	}
	return node.(*ast.TableCell)
}

type gridCell = ast.TableCell
