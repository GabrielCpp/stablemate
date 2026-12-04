"""`ostler book affected` follows a changed symbol through the functions that mention it, to the elements it reaches."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from book_fakes import code_repo, commit_files, sourced_book
from test_book_affected import affect

HANDLERS = ("package shelf\n\nfunc Put(id string) string {\n\treturn help(id)\n}\n\nfunc Remove(id string) string {\n\treturn help(id) + \"x\"\n}\n\n"
            "func help(id string) string {\n\treturn id\n}\n\nfunc Other(id string) string {\n\treturn id\n}\n")
LIMITS = ("package shelf\n\nconst (\n\tLimit = 5\n\tFloor = 1\n)\n\nfunc help(id string) int {\n\treturn len(id) + Limit\n}\n\n"
          "func Put(id string) int {\n\treturn help(id)\n}\n\nfunc Remove(id string) int {\n\treturn Floor\n}\n")
IMPORTS = "package shelf\n\nimport (\n\t\"fmt\"\n)\n\nfunc Put(id string) string {\n\treturn fmt.Sprint(id)\n}\n"
RENDER = "package shelf\n\nfunc Render() string {\n\treturn \"a\"\n}\n"
CALLER = "package shelf\n\nfunc {name}() string {{\n\treturn Render()\n}}\n"
BROKEN = ("package shelf\n\nfunc Put() string {\n\treturn \"p\"\n}\n\nfunc help() string {\n\treturn \"a\"\n}\n\n"
          "func broken() string {\n\treturn \"b\"\n")


def scene(tmp_path: Path, files: dict[str, str]) -> tuple[Path, str]:
    return tmp_path / "app", code_repo(tmp_path / "app", files)


def vias(found: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(c["function"], c["element"], c["via"]) for c in found["chains"]]


def test_a_helper_two_handlers_use_reaches_the_element_that_names_the_handler(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"h.go": HANDLERS})
    commit_files(where, {"h.go": HANDLERS.replace("func help(id string) string {\n\treturn id", "func help(id string) string {\n\treturn id + \"!\"")})
    book = sourced_book({"PutItem": ("h.go::help",), "RemoveItem": ("h.go::Remove",), "RestockItem": ("h.go::Other",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("help", "PutItem", "direct"), ("help", "RemoveItem", "through help")]
    assert (found["only"], found["widened"], found["fallbacks"], found["plan"]) == (["PutItem", "RemoveItem"], [], [], "partial")


def test_a_handler_no_other_handler_mentions_reaches_only_its_own_element(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"h.go": HANDLERS})
    commit_files(where, {"h.go": HANDLERS.replace("func Other(id string) string {\n\treturn id", "func Other(id string) string {\n\treturn id + \"!\"")})
    book = sourced_book({"PutItem": ("h.go::Put",), "RemoveItem": ("h.go::Remove",), "RestockItem": ("h.go::Other",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Other", "RestockItem", "direct")]
    assert found["only"] == ["RestockItem"]


def test_a_changed_constant_reaches_the_elements_whose_functions_mention_it(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"c.go": LIMITS})
    commit_files(where, {"c.go": LIMITS.replace("Limit = 5", "Limit = 6")})
    book = sourced_book({"PutItem": ("c.go::Put",), "RemoveItem": ("c.go::Remove",)})
    _, found, out = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Limit", "PutItem", "through help")]
    assert (found["widened"], found["fallbacks"], found["uncovered"], found["plan"]) == ([], [], [], "partial")
    assert any(line.startswith("  c.go::Limit -> PutItem (endpoint, through help) -> ") for line in out.splitlines())


def test_a_constant_the_element_names_is_direct(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"c.go": LIMITS})
    commit_files(where, {"c.go": LIMITS.replace("Floor = 1", "Floor = 2")})
    book = sourced_book({"PutItem": ("c.go::Put",), "RemoveItem": ("c.go::Floor",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Floor", "RemoveItem", "direct")]


def test_a_go_import_only_hunk_is_listed_under_imports_and_widens_nothing(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"i.go": IMPORTS})
    commit_files(where, {"i.go": IMPORTS.replace('\t"fmt"\n', '\t"fmt"\n\t"strings"\n')})
    code, found, out = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("i.go::Put",)}), where, base, capsys)
    assert found["imports"] == ["i.go"]
    assert (found["chains"], found["widened"], found["fallbacks"], found["uncovered"]) == ([], [], [], [])
    assert (code, found["plan"], found["mapped"]) == (0, "none", ["i.go"])
    assert "imports" in out


def test_a_blank_import_stays_unplaceable_and_counts_at_the_file(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"i.go": IMPORTS})
    commit_files(where, {"i.go": IMPORTS.replace('\t"fmt"\n', '\t"fmt"\n\t_ "embed"\n')})
    _, found, _ = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("i.go::Put",)}), where, base, capsys)
    assert found["imports"] == []
    assert vias(found) == [("", "PutItem", "direct")]
    assert [w["path"] for w in found["widened"]] == ["i.go"]


def test_a_single_line_go_import_is_an_import_hunk(monkeypatch, tmp_path, capsys):
    one = "package shelf\n\nimport \"fmt\"\n\nfunc Put(id string) string {\n\treturn fmt.Sprint(id)\n}\n"
    where, base = scene(tmp_path, {"i.go": one})
    commit_files(where, {"i.go": one.replace('import "fmt"', 'import str "fmt"')})
    _, found, _ = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("i.go::Put",)}), where, base, capsys)
    assert (found["imports"], found["chains"]) == (["i.go"], [])


def test_a_same_name_collision_is_followed_on_both(monkeypatch, tmp_path, capsys):
    files = {"a.go": RENDER, "b.go": RENDER.replace('"a"', '"b"'), "p.go": CALLER.format(name="Put"), "r.go": CALLER.format(name="Remove")}
    where, base = scene(tmp_path, files)
    commit_files(where, {"a.go": RENDER.replace('"a"', '"z"')})
    book = sourced_book({"PutItem": ("p.go::Put",), "RemoveItem": ("r.go::Remove",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Render", "PutItem", "through Render"), ("Render", "RemoveItem", "through Render")]


def test_a_file_whose_extents_cannot_be_read_is_one_unit(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"u.go": BROKEN})
    commit_files(where, {"u.go": BROKEN.replace('return "a"', 'return "z"')})
    _, found, _ = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("u.go::Put",)}), where, base, capsys)
    assert vias(found) == [("help", "PutItem", "through help")]


def test_the_same_file_closed_properly_keeps_the_extents_apart(monkeypatch, tmp_path, capsys):
    closed = BROKEN + "}\n"
    where, base = scene(tmp_path, {"u.go": closed})
    commit_files(where, {"u.go": closed.replace('return "a"', 'return "z"')})
    code, found, _ = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("u.go::Put",)}), where, base, capsys)
    assert (found["chains"], found["uncovered"], code) == ([], [{"path": "u.go", "function": "help"}], 1)


def test_a_record_whose_type_mentions_the_changed_symbol_is_touched_and_leaves_the_plan_partial(monkeypatch, tmp_path, capsys):
    text = "package shelf\n\ntype Level int\n\nfunc Hold() int {\n\treturn Level(2)\n}\n\nfunc Put() int {\n\treturn Level(1)\n}\n"
    where, base = scene(tmp_path, {"r.go": text})
    commit_files(where, {"r.go": text.replace("type Level int", "type Level int64")})
    _, found, out = affect(monkeypatch, tmp_path, sourced_book({"Drawer": ("r.go::Hold",), "PutItem": ("r.go::Put",)}), where, base, capsys)
    assert vias(found) == [("Level", "PutItem", "through Level"), ("Level", "Drawer", "through Level")]
    assert (found["plan"], found["fallbacks"], found["only"]) == ("partial", [], ["PutItem"])


def test_a_changed_symbol_that_is_the_records_own_makes_the_plan_whole(monkeypatch, tmp_path, capsys):
    text = "package shelf\n\ntype Level int\n\nfunc Put() int {\n\treturn 1\n}\n"
    where, base = scene(tmp_path, {"r.go": text})
    commit_files(where, {"r.go": text.replace("type Level int", "type Level int64")})
    _, found, _ = affect(monkeypatch, tmp_path, sourced_book({"Drawer": ("r.go::Level",), "PutItem": ("r.go::Put",)}), where, base, capsys)
    assert vias(found) == [("Level", "Drawer", "direct")]
    assert (found["plan"], found["fallbacks"]) == ("whole", [{"path": "r.go", "why": "record Drawer changed: the whole book"}])


def test_a_changed_symbol_nothing_mentions_and_no_element_names_is_uncovered(monkeypatch, tmp_path, capsys):
    z = "package shelf\n\nfunc Stray() int {\n\treturn 1\n}\n\nfunc Lone() int {\n\treturn Stray()\n}\n"
    where, base = scene(tmp_path, {"h.go": HANDLERS, "z.go": z})
    commit_files(where, {"z.go": z.replace("return 1", "return 2")})
    code, found, _ = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("h.go::Put",)}), where, base, capsys)
    assert (code, found["chains"], found["uncovered"]) == (1, [], [{"path": "z.go", "function": "Stray"}])


def test_a_function_in_a_file_no_element_names_reaches_the_element_that_mentions_it(monkeypatch, tmp_path, capsys):
    z = "package shelf\n\nfunc Stray() int {\n\treturn 1\n}\n"
    where, base = scene(tmp_path, {"h.go": HANDLERS, "z.go": z})
    commit_files(where, {"h.go": HANDLERS.replace("return help(id)\n}", "return help(id) + Stray()\n}"), "z.go": z.replace("return 1", "return 2")})
    code, found, _ = affect(monkeypatch, tmp_path, sourced_book({"PutItem": ("h.go::Put",)}), where, base, capsys)
    assert vias(found) == [("Put", "PutItem", "direct"), ("Stray", "PutItem", "through Stray")]
    assert (code, found["uncovered"]) == (0, [])


IFACE = ("package shelf\n\ntype Repository interface {\n\tCreate(id string) error\n}\n\n"
         "func Use(r Repository) error {\n\treturn r.Get()\n}\n\n"
         "func (s *Service) Create(id string) error {\n\treturn nil\n}\n\n"
         "func Put() error {\n\treturn Use(nil)\n}\n")
HOLDS = ("package shelf\n\nconst Limit = 5\n\ntype Box struct {\n\tMax int `json:\"max\"`\n\tLimit int\n}\n\n"
         "func Make() Box {\n\treturn Box{}\n}\n\nfunc Cap() int {\n\treturn Limit\n}\n")


def test_an_interface_declaring_the_changed_method_name_does_not_pull_in_the_functions_that_mention_it(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"s.go": IFACE})
    commit_files(where, {"s.go": IFACE.replace("return nil", "return fmt.Errorf(id)")})
    book = sourced_book({"PutItem": ("s.go::Put",), "RestockItem": ("s.go::Use",), "RemoveItem": ("s.go::Service.Create",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert found["only"] == ["RemoveItem"]


def test_a_struct_mentioning_a_changed_constant_does_not_pull_in_its_users_but_a_function_does(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"b.go": HOLDS})
    commit_files(where, {"b.go": HOLDS.replace("Limit = 5", "Limit = 6")})
    book = sourced_book({"PutItem": ("b.go::Make",), "RemoveItem": ("b.go::Cap",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Limit", "RemoveItem", "through Limit")]


def test_a_changed_type_still_reaches_every_function_that_mentions_it(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"b.go": HOLDS})
    commit_files(where, {"b.go": HOLDS.replace("Max int", "Max int64")})
    book = sourced_book({"PutItem": ("b.go::Make",), "RemoveItem": ("b.go::Cap",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Box", "PutItem", "through Box")]


PYCLASS = ("def helper():\n    return 1\n\n\nclass Shelf:\n    def put(self):\n        return helper()\n\n\n"
           "def caller():\n    return put()\n\n\ndef other():\n    return 2\n")


def test_a_python_class_does_not_join_by_mention_but_its_method_and_the_methods_callers_do(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"s.py": PYCLASS})
    commit_files(where, {"s.py": PYCLASS.replace("return 1", "return 3")})
    book = sourced_book({"Drawer": ("s.py::Shelf",), "PutItem": ("s.py::put",), "RestockItem": ("s.py::caller",), "RemoveItem": ("s.py::other",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("helper", "PutItem", "through helper"), ("helper", "RestockItem", "through put")]


ROUTE = "export function load() {{\n\treturn actions();\n}}\n\nexport function actions() {{\n\treturn {n};\n}}\n"
BYSTANDER = "export function other() {\n\treturn actions();\n}\n"


def test_a_route_file_that_defines_the_name_binds_its_mentions_to_its_own_definition(monkeypatch, tmp_path, capsys):
    files = {"routes/a/page.ts": ROUTE.format(n=1), "routes/b/page.ts": ROUTE.format(n=1)}
    where, base = scene(tmp_path, files)
    commit_files(where, {"routes/a/page.ts": ROUTE.format(n=2)})
    book = sourced_book({"PutItem": ("routes/a/page.ts::load",), "RestockItem": ("routes/b/page.ts::load",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("actions", "PutItem", "through actions")]


def test_a_file_that_does_not_define_the_name_still_reaches_every_definition(monkeypatch, tmp_path, capsys):
    files = {"routes/a/page.ts": ROUTE.format(n=1), "routes/b/page.ts": ROUTE.format(n=1), "lib/o.ts": BYSTANDER}
    where, base = scene(tmp_path, files)
    commit_files(where, {"routes/a/page.ts": ROUTE.format(n=2)})
    book = sourced_book({"PutItem": ("routes/a/page.ts::load",), "RestockItem": ("routes/b/page.ts::load",), "RemoveItem": ("lib/o.ts::other",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert {c["element"] for c in found["chains"]} == {"PutItem", "RemoveItem"}
    commit_files(where, {"routes/b/page.ts": ROUTE.format(n=3)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert {c["element"] for c in found["chains"] if c["function"] == "actions"} == {"PutItem", "RestockItem", "RemoveItem"}


MAKER = "package shelf\n\nfunc Make() string {\n\treturn helper()\n}\n"
HELPER = "package shelf\n\nfunc helper() string {\n\treturn \"a\"\n}\n"


def test_a_go_package_binds_a_mention_to_the_definition_in_another_file_of_the_package(monkeypatch, tmp_path, capsys):
    where, base = scene(tmp_path, {"p/make.go": MAKER, "p/helper.go": HELPER})
    commit_files(where, {"p/helper.go": HELPER.replace('"a"', '"z"')})
    book = sourced_book({"PutItem": ("p/make.go::Make",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("helper", "PutItem", "through helper")]


def test_a_go_package_with_its_own_definition_does_not_reach_the_helper_of_another_package(monkeypatch, tmp_path, capsys):
    files = {"p/make.go": MAKER, "p/helper.go": HELPER, "q/make.go": MAKER.replace("shelf", "drawer"), "q/helper.go": HELPER.replace("shelf", "drawer")}
    where, base = scene(tmp_path, files)
    commit_files(where, {"p/helper.go": HELPER.replace('"a"', '"z"')})
    book = sourced_book({"PutItem": ("p/make.go::Make",), "RestockItem": ("q/make.go::Make",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("helper", "PutItem", "through helper")]


def test_a_method_name_mentioned_from_another_file_still_joins(monkeypatch, tmp_path, capsys):
    getter = "package shelf\n\nfunc (s *Service) Get() string {\n\treturn \"a\"\n}\n"
    user = "package drawer\n\nfunc Get() string {\n\treturn \"b\"\n}\n\nfunc Use(s *Service) string {\n\treturn s.Get()\n}\n"
    where, base = scene(tmp_path, {"a/get.go": getter, "b/use.go": user})
    commit_files(where, {"a/get.go": getter.replace('"a"', '"z"')})
    book = sourced_book({"PutItem": ("b/use.go::Use",)})
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert vias(found) == [("Service.Get", "PutItem", "through Service.Get")]
