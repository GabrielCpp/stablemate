"""The flags an app's code reads: each LaunchDarkly evaluation in Go and TypeScript found with its key, place, part,
setting and the values compared, and those the book does not name."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from ostler.book.dependencies import Flag
from ostler.book.flaguses import flag_uses, lines, unnamed_flags

GO = '''package main

const flagKey = "show-detail"

func setup() { NewLDFlags(os.Getenv("LD_SDK_KEY"), os.Getenv("LD_BASE_URI")) }

func (f *Flags) on(user string) bool {
	v, err := f.client.StringVariation(flagKey, ldcontext.New(user), "off")
	if err != nil {
		return false
	}
	return v == "on"
}

func (f *Flags) banner(user string) bool {
	b, _ := f.client.StringVariation("new-banner", ldcontext.New(user), "hidden")
	return b == "shown" || b == "pinned"
}
'''
TS = '''const base = import.meta.env.VITE_LD_BASE_URI
export const dense = (client: any) => client.variation('dense-rows', 'off') === 'on'
'''


def app(tmp_path: Path) -> str:
    (tmp_path / "api").mkdir()
    (tmp_path / "web" / "src").mkdir(parents=True)
    (tmp_path / "api" / "flags.go").write_text(GO)
    (tmp_path / "api" / "flags_test.go").write_text('func t() { c.StringVariation("test-only", u, "x") }\n')
    (tmp_path / "web" / "src" / "flags.ts").write_text(TS)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    return str(tmp_path)


def test_each_evaluation_is_found_with_its_place_part_setting_and_values(tmp_path: Path) -> None:
    found = lines(flag_uses(app(tmp_path), lambda path: path.endswith("_test.go")))
    assert found == [
        "- show-detail: api/flags.go:8, part api, setting LD_BASE_URI, compared with off, on",
        "- new-banner: api/flags.go:16, part api, setting LD_BASE_URI, compared with hidden, shown, pinned",
        "- dense-rows: web/src/flags.ts:2, part web, setting VITE_LD_BASE_URI, compared with off, on"]


def test_only_the_keys_the_book_does_not_name_are_missing(tmp_path: Path) -> None:
    service = SimpleNamespace(app=SimpleNamespace(ignore=("*_test.go",)),
                              dependencies=(Flag("show-detail", ("on", "off")), Flag("dense-rows", ("on", "off"))))
    assert [use.key for use in unnamed_flags(cast(Any, service), app(tmp_path))] == ["new-banner"]
