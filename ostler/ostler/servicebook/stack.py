"""The place a book is played in: the containers of one `stack.yml`, their own secrets, ports and data."""

from __future__ import annotations

import json
import os
import secrets
import shlex
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import yaml

from ostler.servicebook.certificate import certify
from ostler.servicebook.folders import Folders, folders_told
from ostler.servicebook.fresh import new_secret, ports_of
from ostler.servicebook.parts import Part, Seed
from ostler.servicebook.shell import Ran, run
from ostler.servicebook.standing import standing_in
from ostler.servicebook.waiting import patience, patiently
from ostler.servicebook.templates import StackError, Told, filled
from ostler.stack_detect import V1_SERVICE_KEYS

IMAGE = "python:3.12-slim"
OUTPUTS = "/stablemate/outputs.env"
WAIT_SECONDS = 120
PROGRAM_SECONDS = 120


@dataclass
class Stack:
    file: Path
    repositories: Mapping[str, Path]
    home: Path
    parts: dict[str, Part] = field(default_factory=dict)
    queues: dict[str, Any] = field(default_factory=dict)
    folders: Folders = field(default_factory=Folders)
    generates: tuple[str, ...] = ()
    accounts: dict[str, Any] = field(default_factory=dict)
    seeds: dict[str, Seed] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)
    ours: bool = False
    copy_dir: Path | None = None
    project_name: str | None = None
    _exec: dict[str, tuple[str, tuple[str, ...]] | None] = field(default_factory=dict, repr=False)

    @property
    def folder(self) -> Path:
        return self.file.parent

    @property
    def repository(self) -> str:
        return self.folder.parent.name

    @property
    def copy(self) -> Path:
        return self.copy_dir if self.copy_dir is not None else self.home / self.repository

    @property
    def project(self) -> str:
        return str(self.state["project"])

    @property
    def network(self) -> str:
        return f"{self.project}_default"

    @property
    def secret(self) -> dict[str, str]:
        return dict(self.state["secrets"])

    def output(self) -> dict[str, str]:
        file = self.copy / "outputs" / "outputs.env"
        lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
        return dict(line.split("=", 1) for line in lines if "=" in line)

    def addresses(self) -> dict[str, str]:
        return {p.address: f"{p.scheme}://{p.address}.localhost:{self.port(p)}" for p in self.parts.values() if p.address and p.address not in self.queues}

    def at(self, address: str) -> str:
        """Where an address of the stack answers. A vendor nobody starts has its own address on the web."""
        if "://" in address:
            return address
        return self.folders.placed(address, self.copy) if address in self.folders else self.addresses()[address]

    def port(self, part: Part) -> int:
        return int(self.state["ports"][part.name])

    def behind(self, address: str) -> Part:
        address = self.folders[address].of if address in self.folders else address
        for part in self.parts.values():
            if part.address == address or part.name == address:
                return part
        raise StackError(f"{self.file} has no service at the address {address}")

    def answering(self) -> list[Part]:
        return [part for part in self.parts.values() if part.address and part.address not in self.queues and not part.desktop]

    def definition(self, name: str) -> dict[str, Any]:
        told = yaml.safe_load((self.copy / "compose.yml").read_text(encoding="utf-8"))
        return dict(told["services"][name])

    def settings(self, name: str) -> dict[str, str]:
        return {key: str(value) for key, value in (self.definition(name).get("environment") or {}).items()}

    def up(self, *, wait_seconds: int = WAIT_SECONDS, refresh: bool = False) -> None:
        """Starts the copy, or joins one that runs. A refresh brings a running copy to the checkout and keeps its data."""
        if (self.copy / "state.json").is_file():
            self.state = json.loads((self.copy / "state.json").read_text(encoding="utf-8"))
            if not (self.state.get("ready") and self._runs()):
                self.down()
            elif not refresh:
                if lacking := [part.name for part in self.answering() if part.name not in self.state["ports"]]:
                    raise StackError(f"{self.project} runs without {', '.join(lacking)}, because the book it was started from does not name them: "
                                     "bring it to this book with `ostler env up`, or play on a copy of its own with `--copy NAME`")
                self.state["ports"] = ports_of(str(self.copy), [part.name for part in self.parts.values() if part.desktop], self.state["ports"])
                self._wait_for_answers(wait_seconds)
                return
        self.ours = not self.state
        self._prepare()
        first = [part for part in self.parts.values() if not part.program and not part.desktop and not self._waits_on_output(part)]
        self._render()
        self._compose("build", "--quiet", timeout=max(900, wait_seconds))
        self._compose("up", "--detach", "gate", *(part.name for part in first if not part.once), timeout=max(900, wait_seconds))
        for part in first:
            if part.once:
                self._once(part, wait_seconds=wait_seconds)
        self._render()
        self._compose("up", "--detach", "--remove-orphans", *(p.name for p in self.parts.values() if not (p.once or p.program or p.desktop)),
                      timeout=max(900, wait_seconds))
        self._wait_for_answers(wait_seconds)
        for part in self.parts.values():
            if part.once and part not in first:
                self._once(part, wait_seconds=wait_seconds)
        self.state["ready"] = True
        (self.copy / "state.json").write_text(json.dumps(self.state), encoding="utf-8")

    def _wait_for_answers(self, wait_seconds: int) -> None:
        for part in self.answering():
            self.wait(part, wait_seconds=wait_seconds)

    def down(self) -> None:
        """Takes the copy and its data away. Started again, it answers on the ports it had, so an image that holds an address is not built again."""
        if not self.state:
            file = self.copy / "state.json"
            if not file.is_file():
                return
            self.state = json.loads(file.read_text(encoding="utf-8"))
        left = run(["docker", "ps", "-aq", "--filter", f"network={self.network}"]).out.split()
        if left:
            run(["docker", "rm", "-f", "-v", *left])
        if (self.copy / "compose.yml").is_file():
            try:
                self._compose("down", "--volumes", "--remove-orphans", "--timeout", "1")
            except StackError:
                (self.copy / "compose.yml").write_text(yaml.safe_dump({"name": self.project, "services": {"gate": {"image": IMAGE}}}), encoding="utf-8")
                self._compose("down", "--volumes", "--remove-orphans", "--timeout", "1")
        run(["docker", "run", "--rm", "-v", f"{self.copy}:/copy", IMAGE, "sh", "-c", "rm -rf /copy/*"])
        shutil.rmtree(self.copy, ignore_errors=True)
        self.state = {}
        self._exec.clear()

    def restart(self, part: Part) -> None:
        self._compose("restart", "--timeout", "5", part.name)
        if part.address and part.address not in self.queues:
            self.wait(part)

    def stop(self, part: Part) -> None:
        self.cut(part) if part in self.answering() else self._compose("stop", "--timeout", "5", part.name)

    def end(self, part: Part) -> None:
        """Tells a service itself to stop, as a deployment does, and waits until it has ended."""
        self._compose("stop", "--timeout", "10", part.name)

    def start(self, part: Part) -> None:
        self.restore(part) if part in self.answering() else self._compose("up", "--detach", "--no-deps", "--wait", part.name)

    def cut(self, part: Part) -> None:
        self._gate("cut", part.name)

    def restore(self, part: Part) -> None:
        self._gate("restore", part.name)

    def calls(self, since: int = 0) -> list[dict[str, Any]]:
        return [{**call, "caller": self._called(call["caller"])} for call in self._gate("calls", str(since))]

    def wait(self, part: Part, *, wait_seconds: int = WAIT_SECONDS) -> None:
        for _ in patiently(patience(self.definition(part.name), wait_seconds)):
            if self._gate("answers", part.name, str(self.port(part)))["ok"]:
                return
            if self._stopped(part.name):
                raise StackError(f"{part.name} stopped before it answered: {self.said(part.name)}")
        raise StackError(f"{part.name} does not answer: {self.said(part.name)}")

    def _stopped(self, name: str) -> bool:
        told = run(["docker", "inspect", "--format", "{{.State.Status}}", f"{self.project}-{name}-1"])
        return told.out.strip() in ("exited", "dead")

    def said(self, name: str, *, lines: int = 20) -> str:
        told = run(["docker", "logs", "--tail", str(lines), f"{self.project}-{name}-1"])
        return (told.out + told.err).strip()

    def printed(self, name: str) -> Ran:
        """The whole log of a service, its two outputs apart."""
        return run(["docker", "logs", f"{self.project}-{name}-1"])

    def image(self, name: str) -> str:
        return str(self.definition(name)["image"])

    def program(self, name: str, words: Sequence[str], settings: Mapping[str, str], *, label: str) -> list[str]:
        """The docker command that runs a program as its stack service does, with these words and these settings."""
        told = self.definition(name)
        command = ["docker", "run", "--network", self.network, "--name", f"{self.project}-{name}-run-{label}"]
        for volume in told.get("volumes") or ():
            command += ["--volume", volume]
        for key, value in settings.items():
            command += ["--env", f"{key}={value}"]
        opens = told.get("entrypoint") or ()
        first, *rest = shlex.split(opens) if isinstance(opens, str) else [*opens] or [""]
        return [*command, *(("--entrypoint", first) if first else ()), self.image(name), *rest, *words]

    def _exec_container(self, name: str) -> tuple[str, tuple[str, ...]] | None:
        if name in self._exec:
            return self._exec[name]
        told = self.definition(name)
        container = f"{self.project}-{name}-exec-{secrets.token_hex(4)}"
        start = ["docker", "run", "--detach", "--network", self.network, "--name", container]
        for volume in told.get("volumes") or ():
            start += ["--volume", volume]
        start += ["--entrypoint", "sh", self.image(name), "-c", "trap 'exit 0' TERM; while :; do sleep 60; done"]
        try:
            started = run(start, timeout=PROGRAM_SECONDS)
        except subprocess.TimeoutExpired as late:
            run(["docker", "rm", "-f", "-v", container])
            raise StackError(f"{name} had not started after {PROGRAM_SECONDS} seconds") from late
        if not started or started.code:
            run(["docker", "rm", "-f", "-v", container])
            self._exec[name] = None
            return None
        opens = told.get("entrypoint") or ()
        if opens:
            entry = tuple(shlex.split(opens) if isinstance(opens, str) else opens)
        else:
            inspected = run(["docker", "image", "inspect", "--format", "{{json .Config.Entrypoint}}", self.image(name)])
            parsed = json.loads(inspected.out) if inspected and not inspected.code and inspected.out.strip() else None
            entry = tuple(parsed) if isinstance(parsed, list) else ()
        self._exec[name] = (container, entry)
        return self._exec[name]

    def run(self, name: str, words: Sequence[str], settings: Mapping[str, str], *, text: str = "") -> Ran:
        """Runs a program to its end, with `text` on its standard input."""
        reused = self._exec_container(name)
        if reused is not None and (reused[1] or words):
            container, entry = reused
            command = ["docker", "exec", *(["--interactive"] if text else [])]
            for key, value in settings.items():
                command += ["--env", f"{key}={value}"]
            command += [container, *entry, *words]
            try:
                return run(command, timeout=PROGRAM_SECONDS, text=text or None)
            except subprocess.TimeoutExpired as late:
                self._exec.pop(name, None)
                run(["docker", "rm", "-f", "-v", container])
                raise StackError(f"{shlex.join(words)} had not ended after {PROGRAM_SECONDS} seconds") from late
        label = secrets.token_hex(4)
        command = self.program(name, words, settings, label=label)
        try:
            return run([*command[:2], "--rm", *(["--interactive"] if text else []), *command[2:]], timeout=PROGRAM_SECONDS, text=text or None)
        except subprocess.TimeoutExpired as late:
            run(["docker", "rm", "-f", "-v", f"{self.project}-{name}-run-{label}"])
            raise StackError(f"{shlex.join(words)} had not ended after {PROGRAM_SECONDS} seconds") from late

    def prepare(self, job: str, settings: Mapping[str, str]) -> Ran:
        """Runs a seed job with its own command and the settings a journey gives it. A job that fails stops the journey."""
        ran = self.run(job, tuple(self.definition(job).get("command") or ()), {**self.settings(job), **settings})
        if ran.code:
            raise StackError(f"the seed job {job} failed: {(ran.out + ran.err).strip()}")
        return ran

    def opens(self, name: str, words: Sequence[str], settings: Mapping[str, str], *, seconds: float) -> Ran | None:
        """Starts a program that is expected to keep running. Gives what it said when it stops within `seconds`."""
        label = secrets.token_hex(4)
        command = self.program(name, words, settings, label=label)
        container = f"{self.project}-{name}-run-{label}"
        run([*command[:2], "--detach", *command[2:]])
        try:
            code = run(["docker", "wait", container], timeout=seconds).out.strip()
            told = run(["docker", "logs", container])
            return Ran(int(code), told.out, told.err)
        except subprocess.TimeoutExpired:
            return None
        finally:
            run(["docker", "rm", "-f", "-v", container])

    def _called(self, container: str) -> str:
        inside = container.removeprefix(f"{self.project}-")
        if inside == container:
            return ""
        return next((name for name in sorted(self.parts, key=len, reverse=True) if inside.startswith(f"{name}-")), "")

    def _prepare(self) -> None:
        for made in (*(self.copy / name for name in ("outputs", "data", "gate")), *self.folders.inside(self.copy)):
            made.mkdir(parents=True, exist_ok=True)
        kept = self.state
        self.state = {
            "project": kept.get("project") or self.project_name or f"{self.repository}-{secrets.token_hex(3)}",
            "secrets": {name: new_secret() for name in self.generates} | kept.get("secrets", {}),
            "ports": ports_of(str(self.copy), (*self.parts, "gate"), kept.get("ports", {})),
            "ready": kept.get("ready", False),
        }
        (self.copy / "state.json").write_text(json.dumps(self.state), encoding="utf-8")
        (self.copy / "secrets.env").write_text(
            "".join(f"{name}={value}\n" for name, value in self.secret.items()), encoding="utf-8"
        )
        os.chmod(self.copy / "secrets.env", 0o600)
        os.chmod(self.copy / "state.json", 0o600)
        (self.copy / "outputs" / "outputs.env").touch()
        routes = [{"service": p.name, "scheme": p.scheme, "port": self.port(p)} for p in self.answering()]
        (self.copy / "gate" / "routes.json").write_text(json.dumps(routes), encoding="utf-8")
        shutil.copy(Path(__file__).with_name("gate.py"), self.copy / "gate" / "gate.py")
        hosts = [f"{part.address}.localhost" for part in self.answering() if part.scheme == "https"]
        if wrong := certify(self.copy / "gate", hosts, IMAGE):
            raise StackError(f"no certificate for the stack: {wrong}")

    def _waits_on_output(self, part: Part) -> bool:
        return any(self.parts[need].outputs for need in part.needs if need in self.parts)

    def _values(self, part: Part | None) -> dict[str, Any]:
        return {
            **({"repo": str(self.repositories[self.repository])} if self.repository in self.repositories else {}),
            "repos": {name: str(path) for name, path in self.repositories.items()},
            "dir": str(self.copy),
            "certificate": str(self.copy / "gate" / "cert.pem"),
            "address": self.addresses(),
            "output": Told(self.output()),
            "secret": self.secret,
            "port": self.port(part) if part and part.address else "",
        }

    def _render(self) -> None:
        for file in sorted(self.folder.rglob("*.j2")):
            inside = file.relative_to(self.folder)
            if inside.parts[0] != "services":
                target = self.copy / inside.with_suffix("")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(filled(file, self._values(None), self.repository), encoding="utf-8")
        services: dict[str, Any] = {"gate": self._gate_service()}
        for part in (each for each in self.parts.values() if not each.desktop):
            told = self.launch(part.name)
            if "build" in told:
                told["image"] = f"{self.project}-{part.name}:stablemate"
                told["pull_policy"] = "never"
            services[part.name] = told
        (self.copy / "compose.yml").write_text(
            yaml.safe_dump({"name": self.project, "services": services}, sort_keys=False), encoding="utf-8"
        )

    def launch(self, name: str) -> dict[str, Any]:
        """What the template of one service gives: a container's definition, or what a desktop app launches with."""
        part = self.parts[name]
        file = self.folder / part.define
        if part.stands_in_for and not file.is_file():
            return standing_in(IMAGE, self.port(part))
        if not file.is_file():
            raise StackError(f"{self.file}: {part.name} has no definition at {part.define}")
        return dict(yaml.safe_load(filled(file, self._values(part), self.repository)) or {})

    def _gate_service(self) -> dict[str, Any]:
        ports = [f"127.0.0.1:{self.port(part)}:{self.port(part)}" for part in self.answering()]
        return {
            "image": IMAGE,
            "command": ["python", "-u", "/gate/gate.py", "/gate"],
            "volumes": [f"{self.copy / 'gate'}:/gate:ro"],
            "ports": [f"127.0.0.1:{self.state['ports']['gate']}:9", *ports],
            "networks": {"default": {"aliases": [f"{part.address}.localhost" for part in self.answering()]}},
        }

    def _once(self, part: Part, *, wait_seconds: int = WAIT_SECONDS) -> None:
        for need in part.needs:
            if self.parts[need].address:
                self.wait(self.parts[need], wait_seconds=wait_seconds)
        command = [
            "run", "--rm", "--no-deps", "-T", "-e", f"STABLEMATE_OUTPUTS={OUTPUTS}",
            "-v", f"{self.copy / 'outputs'}:/stablemate", part.name,
        ]
        self._compose(*command, timeout=max(900, wait_seconds))
        missing = [name for name in part.outputs if name not in self.output()]
        if missing:
            raise StackError(f"{part.name} did not give {', '.join(missing)}")

    def _runs(self) -> bool:
        """Docker's own word on the gate. A gate too busy to answer still runs, and a copy that does not run is thrown away."""
        told = run(["docker", "ps", "-q", "--filter", f"name=^{self.project}-gate-1$"])
        if told.code:
            raise StackError(f"docker does not say if {self.project} runs: {told.err.strip()}")
        return bool(told.out.strip())

    def _gate(self, *words: str, wait_seconds: float = 30.0) -> Any:
        for _ in patiently(wait_seconds):
            try:
                with urlopen(f"http://127.0.0.1:{self.state['ports']['gate']}/{'/'.join(words)}", timeout=min(30.0, max(2.0, wait_seconds))) as told:
                    return json.load(told)
            except (ConnectionError, TimeoutError):
                continue
            except OSError as error:
                if not isinstance(getattr(error, "reason", None), ConnectionError):
                    raise
        raise StackError("the gate of the stack does not answer")

    def _compose(self, *words: str, timeout: float = 900) -> str:
        done = run(["docker", "compose", "-f", str(self.copy / "compose.yml"), *words], timeout=timeout)
        if done.code:
            raise StackError(f"docker compose {words[0]} failed:\n{(done.err + done.out).strip()[-2000:]}")
        return done.out


def read_stack(
    file: Path, repositories: Mapping[str, Path], home: Path, *,
    copy_dir: Path | None = None, project_name: str | None = None,
) -> Stack:
    told = yaml.safe_load(file.read_text(encoding="utf-8"))
    seeds: dict[str, Seed] = {}
    for name, body in (told.get("seeds") or {}).items():
        if not isinstance(body, Mapping) or not str(body.get("why") or "").strip():
            raise StackError(f"{file}: seed job {name} must state a non-empty `why`")
        seeds[name] = Seed(name, str(body["why"]).strip(), str(body.get("about") or ""), str(body.get("define") or ""))
    stack = Stack(file, repositories, home, queues=told.get("queues") or {}, folders=folders_told(told), generates=tuple(told.get("generates") or ()),
                  accounts=dict(told.get("accounts") or {}), seeds=seeds, copy_dir=copy_dir, project_name=project_name)
    stack.parts.update({name: Part(name, seed.why, seed.define or f"services/{name}.yml.j2", program=True) for name, seed in seeds.items()})
    for name, body in told["services"].items():
        if unread := sorted(set(body) - V1_SERVICE_KEYS):
            raise StackError(f"{file}: service `{name}`: `{unread[0]}` is not a service key ({', '.join(sorted(V1_SERVICE_KEYS))})")
        stack.parts[name] = Part(name, body["about"], body.get("define", f"services/{name}.yml.j2"), body.get("address"),
                                 body.get("scheme", "http"), bool(body.get("once")), bool(body.get("program")),
                                 bool(body.get("desktop") or body.get("mobile")), tuple(body.get("needs") or ()), tuple(body.get("outputs") or ()),
                                 body.get("forwards") or {}, tuple(body.get("serves") or ()), tuple(body.get("keeps") or ()),
                                 tuple(body.get("stands_in_for") or ()), tuple(body.get("coverage") or ()), tuple(body.get("works_out") or ()), tuple(body.get("signs_in") or ()))
    return stack
