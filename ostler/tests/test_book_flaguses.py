"""The flags an app's code reads: each LaunchDarkly evaluation in Go and TypeScript found with its key, place, part,
setting and the values compared, and those the book does not name."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from ostler.book.dependencies import Flag
from ostler.book.flaguses import flag_uses, lines, unnamed_flags, unresolved_calls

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
    service = SimpleNamespace(app=SimpleNamespace(ignore=("*_test.go",), roots=("api", "web")),
                              dependencies=(Flag("show-detail", ("on", "off")), Flag("dense-rows", ("on", "off"))))
    assert [use.key for use in unnamed_flags(cast(Any, service), app(tmp_path))] == ["new-banner"]



def test_a_flag_read_outside_the_books_roots_is_not_the_books(tmp_path: Path) -> None:
    service = SimpleNamespace(app=SimpleNamespace(ignore=("*_test.go",), roots=("web",)),
                              dependencies=(Flag("dense-rows", ("on", "off")),))
    assert [use.key for use in unnamed_flags(cast(Any, service), app(tmp_path))] == []


WRAPPER = '''package feature

type Feature string

const (
	RBAC Feature = "rbac-use-permissions"
)

func (c *Client) Enabled(ctx context.Context, feature Feature, tenant string) bool {
	return c.ldClient.BoolVariation(feature.key(), ctx, false)
}
'''
CALLER = '''package app

func (a *App) rbacOn(ctx context.Context, tenant string) bool {
	return a.Features.Enabled(ctx, feature.RBAC, tenant)
}
'''
PAGE = '''<script lang="ts">
	let rbac = $derived(isFeatureOn('rbac-use-permissions', page.data.features));
</script>
'''


def wrapped(tmp_path: Path) -> str:
    (tmp_path / "pkg" / "feature").mkdir(parents=True)
    (tmp_path / "cmd" / "user").mkdir(parents=True)
    (tmp_path / "web").mkdir()
    (tmp_path / "pkg" / "feature" / "client.go").write_text(WRAPPER)
    (tmp_path / "cmd" / "user" / "app.go").write_text(CALLER)
    (tmp_path / "web" / "UserProfile.svelte").write_text(PAGE)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    return str(tmp_path)


def test_a_flag_read_through_a_named_reader_is_found_where_the_reader_is_called(tmp_path: Path) -> None:
    found = flag_uses(wrapped(tmp_path), readers=("Features.Enabled", "isFeatureOn"))
    assert [(use.key, use.path) for use in found] == [
        ("rbac-use-permissions", "cmd/user/app.go"), ("rbac-use-permissions", "web/UserProfile.svelte")]


def test_an_evaluation_whose_key_is_a_variable_is_reported_until_a_reader_is_named(tmp_path: Path) -> None:
    root = wrapped(tmp_path)
    assert unresolved_calls(root) == ["pkg/feature/client.go:10: BoolVariation takes its key from feature.key()"]
    assert unresolved_calls(root, readers=("Features.Enabled",)) == []
