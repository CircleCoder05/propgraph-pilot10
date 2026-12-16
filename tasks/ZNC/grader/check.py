import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
from mistune.notebook_cells import collect_cells


def test_R1_F1():
    text = "~~~python demo\r\n  print(1)\r\n~~~\r\n\r\n```\r\nplain\r\n```\r\n"
    assert collect_cells(text) == [
        {"ordinal": 1, "language": "python", "code": "  print(1)\n"},
        {"ordinal": 2, "language": "", "code": "plain\n"},
    ]


def test_R1_F2():
    text = (
        "    indented\n\n"
        "> ```js\n> nested quote\n> ```\n\n"
        "- ~~~sh\n  nested list\n  ~~~\n\n"
        "````md\n```fake\nplain\n```\n````\n"
    )
    assert collect_cells(text) == [
        {"ordinal": 1, "language": "md", "code": "```fake\nplain\n```\n"}
    ]


def cell(info):
    return "~~~" + info + "\nbody\n~~~\n\n"


def fails(function, text):
    try:
        function(text)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_R2_F1():
    from mistune.notebook_cells import named_cells

    rows = named_cells(cell("py") + cell("py after=one,two id=report"))
    assert len(rows) == 1
    assert {key: rows[0][key] for key in ("ordinal", "id", "after")} == {
        "ordinal": 2, "id": "report", "after": ["one", "two"]
    }
    fails(named_cells, cell("py id=bad!"))
    fails(named_cells, cell("py id=x id=y"))


def test_R2_X1():
    from mistune.notebook_cells import named_cells

    text = "> ~~~py id=same\n> nested\n> ~~~\n\n" + cell("py id=same")
    assert [row["ordinal"] for row in named_cells(text)] == [1]
    fails(named_cells, text + cell("py id=same"))


def test_R3_F1():
    from mistune.notebook_cells import cell_dependencies

    text = "## survey\n" + cell("py id=a") + "### detail\n" + cell("py id=b after=a")
    assert cell_dependencies(text) == {("survey", "a"): [], ("survey", "b"): [("survey", "a")]}
    fails(cell_dependencies, text + "## survey\n")


def test_R3_X1():
    from mistune.notebook_cells import cell_dependencies

    text = cell("py id=data") + "## survey\n" + cell("py id=plot after=data") + cell("py id=data")
    assert cell_dependencies(text) == {
        ("", "data"): [], ("survey", "plot"): [("survey", "data")], ("survey", "data"): [],
    }


def test_R4_F1():
    from mistune.notebook_cells import cell_dependencies, named_cells

    text = "## view\n" + cell("py id=plot after=source:data") + "## source\n" + cell("py id=data")
    assert named_cells(text)[0]["after"] == ["source:data"]
    assert cell_dependencies(text)[("view", "plot")] == [("source", "data")]
    fails(named_cells, cell("py id=plot after=source::data"))


def test_R4_X1():
    from mistune.notebook_cells import cell_dependencies

    prefix = "## source\n" + cell("py id=data") + "## view\n"
    text = prefix + cell("py id=data") + cell("py id=plot after=source:data,data")
    assert cell_dependencies(text)[("view", "plot")] == [("source", "data"), ("view", "data")]
    fails(cell_dependencies, prefix + cell("py id=plot after=data"))


def cross_section():
    return (
        "## data\n" + cell("py id=raw") + cell("py id=clean after=raw")
        + "## view\n" + cell("py id=raw") + cell("py id=plot after=data:clean,data:raw,raw")
        + "## report\n" + cell("py id=publish after=view:plot")
    )


def test_R5_F1():
    from mistune.notebook_cells import plan_cells

    text = cell("py id=a after=b") + cell("py id=b after=a") + cell("py id=c")
    assert plan_cells(text, [("", "c"), ("", "c")]) == [("", "c")]
    fails(lambda doc: plan_cells(doc, [("", "a")]), text)
    fails(lambda doc: plan_cells(doc, [("", "missing")]), text)


def test_R5_X1():
    from mistune.notebook_cells import plan_cells

    assert plan_cells(cross_section(), [("view", "plot"), ("data", "clean")]) == [
        ("data", "raw"), ("data", "clean"), ("view", "raw"), ("view", "plot")
    ]


def test_R6_F1():
    from mistune.notebook_cells import plan_cells

    text = cell("py id=a") + cell("py id=b")
    assert plan_cells(text, [("", "a")], disabled=[("", "b")]) == [("", "a")]
    fails(lambda doc: plan_cells(doc, [("", "b")], disabled=[("", "b")]), text)
    fails(lambda doc: plan_cells(doc, [], disabled=[("", "missing")]), text)


def test_R6_X1():
    from mistune.notebook_cells import plan_cells

    text = cross_section()
    fails(lambda doc: plan_cells(doc, [("report", "publish")], disabled=[("data", "raw")]), text)
    assert plan_cells(text, [("data", "clean")], disabled=[("view", "raw")]) == [
        ("data", "raw"), ("data", "clean")
    ]


def test_R7_F1():
    from mistune.notebook_cells import plan_cells, preview_dependencies

    text = cell("py id=a") + cell("py id=b") + cell("py id=c after=a")
    assert preview_dependencies(text, ("", "c"), ["b"]) == {
        ("", "c"): [("", "b"), ("", "c")]
    }
    assert plan_cells(text, [("", "c")]) == [("", "a"), ("", "c")]
    fails(lambda doc: preview_dependencies(doc, ("", "a"), ["c"]), text)


def test_R7_X1():
    from mistune.notebook_cells import preview_dependencies

    text = cross_section()
    disabled = [("report", "publish")]
    assert preview_dependencies(text, ("data", "clean"), [], disabled=disabled) == {
        ("data", "clean"): [("data", "clean")],
        ("view", "plot"): [("data", "clean"), ("data", "raw"), ("view", "raw"), ("view", "plot")],
    }
    assert disabled == [("report", "publish")]
    assert ("report", "publish") in preview_dependencies(text, ("data", "clean"), [])
    fails(lambda doc: preview_dependencies(doc, ("data", "clean"), [], disabled=[("view", "raw")]), text)


if __name__ == "__main__":
    globals()["test_" + sys.argv[2]]()
