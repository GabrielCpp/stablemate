"""The messages a worker and groom exchange over the machine link, one JSON text frame each."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter
from workhorse.catalog import CatalogEntry

PROTOCOL = 1
CHUNK_BYTES = 256 * 1024
FRAME_MAX = 96 * 1024 * 1024

Signal = Literal["traces", "metrics", "logs"]
Verdict = Literal["ok", "retry", "skip", "gone"]


class Hello(BaseModel):
    """A worker's opening message: who it is, what it can run and which runs it still holds."""

    type: Literal["hello"] = "hello"
    protocol: int = PROTOCOL
    machine: str
    token: str
    workflows: list[CatalogEntry] = []
    runs: list[str] = []


class FileChunk(BaseModel):
    """One piece of a run file. ``last`` ends the file at this chunk."""

    type: Literal["file"] = "file"
    seq: int
    run_id: str
    path: str
    offset: int
    data: str
    last: bool


class Telemetry(BaseModel):
    """One OTLP export the run sent to its machine's worker, and the run folder it names there."""

    type: Literal["telemetry"] = "telemetry"
    seq: int
    run_id: str
    run_dir: str
    signal: Signal
    data: str


class Exited(BaseModel):
    """The run's process ended, and everything it wrote was sent before this."""

    type: Literal["exited"] = "exited"
    seq: int
    run_id: str
    exit_code: int | None
    ended_at: float


class Reply(BaseModel):
    """A worker's answer to one command."""

    type: Literal["reply"] = "reply"
    id: int
    ok: bool
    error: str = ""
    pid: int | None = None
    workflows: list[CatalogEntry] = []
    payload: dict[str, Any] = {}


class Welcome(BaseModel):
    """Groom accepted the worker."""

    type: Literal["welcome"] = "welcome"


class Refused(BaseModel):
    """Groom turned the worker away, for a reason a retry does not change."""

    type: Literal["refused"] = "refused"
    error: str


class Ack(BaseModel):
    """What groom did with one sent message: kept it, wants it again, cannot keep it, or no longer follows its run."""

    type: Literal["ack"] = "ack"
    seq: int
    verdict: Verdict


class Start(BaseModel):
    """Start one run. The same ``attempt`` sent twice starts it once."""

    type: Literal["start"] = "start"
    id: int
    run_id: str
    workflow: str
    launch_dir: str
    params: dict[str, Any] = {}
    attempt: float


class Stop(BaseModel):
    """Send one run Ctrl-C."""

    type: Literal["stop"] = "stop"
    id: int
    run_id: str


class ReadCatalog(BaseModel):
    """List the machine's installed workflows again."""

    type: Literal["read-catalog"] = "read-catalog"
    id: int


class Control(BaseModel):
    """Forward one workhorse control request to a run's control socket."""

    type: Literal["control"] = "control"
    id: int
    run_id: str
    request: dict[str, Any]


Sent = FileChunk | Telemetry | Exited
Command = Start | Stop | ReadCatalog | Control

FROM_WORKER: TypeAdapter[Hello | Sent | Reply] = TypeAdapter(
    Annotated[Hello | FileChunk | Telemetry | Exited | Reply, Field(discriminator="type")]
)
FROM_GROOM: TypeAdapter[Welcome | Refused | Ack | Command] = TypeAdapter(
    Annotated[Welcome | Refused | Ack | Start | Stop | ReadCatalog | Control, Field(discriminator="type")]
)
