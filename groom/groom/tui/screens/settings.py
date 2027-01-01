from __future__ import annotations

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Select, Static, Switch

from groom.tui.clean import clean
from groom.tui.link import Frame, Link, LinkError
from groom.tui.screens.panel import Panel

ENDPOINT = "/api/settings/attend"
LOADING_TEXT = "Loading settings…"
LABEL = "Attend parked and dead runs"
DEFAULT_PROFILE_LABEL = "Default"


class SettingsScreen(Panel):
    DEFAULT_CSS = """
    SettingsScreen #settings-panel { height: auto; padding: 1 2; }
    SettingsScreen Horizontal { height: auto; }
    SettingsScreen #settings-label { padding: 1 1; width: auto; }
    SettingsScreen #settings-note { padding: 1 2; height: auto; }
    SettingsScreen #settings-panel Static { height: auto; margin-top: 1; }
    SettingsScreen #settings-panel Horizontal Static { margin-top: 0; }
    SettingsScreen .settings-controls { height: auto; margin-top: 1; }
    SettingsScreen .settings-field { height: auto; width: 1fr; padding-right: 2; }
    SettingsScreen .settings-field Select { width: 100%; }
    """

    def __init__(self, link: Link) -> None:
        super().__init__()
        self.link = link
        self.value: Frame | None = None
        self.saving = False

    def compose(self) -> ComposeResult:
        yield Static(Text(LOADING_TEXT, style="dim"), id="settings-note")
        with Vertical(id="settings-panel"):
            with Horizontal():
                yield Switch(id="settings-switch")
                yield Static(LABEL, id="settings-label")
            yield Static(id="settings-mode")
            yield Static(id="settings-why")
            yield Static(id="settings-source")
            with Horizontal(classes="settings-controls"):
                with Vertical(classes="settings-field"):
                    yield Static("Harness", id="settings-cli-label")
                    yield Select[str]([("claude", "claude")], allow_blank=False, id="settings-cli")
                    yield Static(id="settings-cli-source")
                with Vertical(classes="settings-field"):
                    yield Static("Profile", id="settings-profile-label")
                    yield Select[str]([(DEFAULT_PROFILE_LABEL, "")], allow_blank=False, id="settings-profile")
                    yield Static(id="settings-profile-source")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#settings-panel").display = False
        self.run_worker(self._load(), exit_on_error=False)

    async def _load(self) -> None:
        try:
            self.value = await self.link.get(ENDPOINT)
        except LinkError as exc:
            self.query_one("#settings-note", Static).update(Text(f"Could not load settings: {clean(exc)}"))
            return
        self.query_one("#settings-note", Static).update("")
        self._show()
        self.query_one("#settings-panel").display = True
        self.query_one(Switch).focus()

    def _profiles_for(self, cli: str) -> list[str]:
        value = self.value or {}
        raw = (value.get("profiles") or {}).get(cli) or []
        return [clean(item) for item in raw if clean(item)]

    def _show(self) -> None:
        value = self.value or {}
        mode = clean(value.get("mode"))
        cli = clean(value.get("cli")) or "claude"
        profile = clean(value.get("profile"))
        sources = value.get("sources") or {}

        switch = self.query_one(Switch)
        cli_select = self.query_one("#settings-cli", Select)
        profile_select = self.query_one("#settings-profile", Select)

        raw_clis = value.get("clis") or []
        clis = [clean(item) for item in raw_clis if clean(item)]
        if cli not in clis:
            clis = [cli, *clis]
        cli_profiles = self._profiles_for(cli)
        if profile and profile not in cli_profiles:
            cli_profiles = [profile, *cli_profiles]

        if not self.saving:
            with (
                switch.prevent(Switch.Changed),
                cli_select.prevent(Select.Changed),
                profile_select.prevent(Select.Changed),
            ):
                switch.value = mode != "off"
                cli_select.set_options([(item, item) for item in clis])
                cli_select.value = cli
                profile_select.set_options(
                    [(DEFAULT_PROFILE_LABEL, ""), *((item, item) for item in cli_profiles)]
                )
                profile_select.value = profile

        switch.disabled = self.saving
        cli_select.disabled = self.saving
        profile_select.disabled = self.saving

        self.query_one("#settings-mode", Static).update(Text(mode + (" · saving…" if self.saving else "")))
        profile_note = f" (profile {profile})" if profile else ""
        self.query_one("#settings-why", Static).update(Text(
            f"headless mode spawns {cli}{profile_note} and owns the process. "
            "session mode only publishes the job for a terminal you already have open. "
            "Turning this off leaves every stopped run for you."
        ))
        source = clean(sources.get("mode")) or "default"
        extra = ". The config is not carrying this key." if source == "environment" else ""
        self.query_one("#settings-source", Static).update(Text(f"value from {source}{extra}", style="dim"))

        cli_source = clean(sources.get("cli")) or "default"
        cli_extra = ". Overridden by environment." if cli_source == "environment" else ""
        self.query_one("#settings-cli-source", Static).update(
            Text(f"harness from {cli_source}{cli_extra}", style="dim")
        )
        profile_source = clean(sources.get("profile")) or "default"
        profile_extra = ". Overridden by environment." if profile_source == "environment" else ""
        self.query_one("#settings-profile-source", Static).update(
            Text(f"profile from {profile_source}{profile_extra}", style="dim")
        )

    @on(Switch.Changed)
    def _toggled(self, event: Switch.Changed) -> None:
        event.stop()
        if self.value is None or self.saving or not self.query_one("#settings-panel").display:
            return
        self.run_worker(self._save({"enabled": event.value}, focus_id="#settings-switch"), exit_on_error=False)

    def _select_value(self, event: Select.Changed, *, allow_empty: bool = False) -> str | None:
        event.stop()
        if (
            self.value is None
            or self.saving
            or not self.query_one("#settings-panel").display
            or not isinstance(event.value, str)
            or (not allow_empty and not event.value)
            or event.value != event.select.value
        ):
            return None
        return event.value

    @on(Select.Changed, "#settings-cli")
    def _cli_changed(self, event: Select.Changed) -> None:
        next_cli = self._select_value(event)
        if next_cli is None or self.value is None:
            return
        if next_cli == (clean(self.value.get("cli")) or "claude"):
            return
        current_profile = clean(self.value.get("profile"))
        allowed = self._profiles_for(next_cli)
        next_profile = current_profile if current_profile in allowed else ""
        self.run_worker(
            self._save({"cli": next_cli, "profile": next_profile}, focus_id="#settings-cli"),
            exit_on_error=False,
        )

    @on(Select.Changed, "#settings-profile")
    def _profile_changed(self, event: Select.Changed) -> None:
        next_profile = self._select_value(event, allow_empty=True)
        if next_profile is None or self.value is None:
            return
        if next_profile == clean(self.value.get("profile")):
            return
        current_cli = clean(self.value.get("cli")) or "claude"
        self.run_worker(
            self._save({"cli": current_cli, "profile": next_profile}, focus_id="#settings-profile"),
            exit_on_error=False,
        )

    async def _save(self, payload: dict[str, object], *, focus_id: str) -> None:
        self.saving = True
        self._show()
        try:
            self.value = await self.link.post(ENDPOINT, payload)
        except LinkError as exc:
            self.app.notify(
                f"groom did not accept the setting: {clean(exc)}", title="groom", severity="error", markup=False
            )
        self.saving = False
        self._show()
        self.query_one(focus_id).focus()
