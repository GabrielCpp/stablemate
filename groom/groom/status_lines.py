def verdict(row: dict, beat_age: float) -> str:
    kind = row["status"]
    if kind == "dead":
        return f"dead: no heartbeat for {int(beat_age)}s"
    if kind == "blocked":
        return (
            f"waiting on you ({row.get('wait_kind') or 'gate'} for "
            f"{int(row.get('wait_elapsed_s', 0) / 60)} min)"
        )
    if kind != "alive":
        return kind
    if row.get("turn_active"):
        return (
            f"running, active turn {int(row.get('turn_elapsed_s', 0) / 60)} min, "
            f"idle {int(row['turn_idle_s'])}s"
        )
    if row["node_elapsed_s"] > 900:
        return f"running, but in this node {int(row['node_elapsed_s'] / 60)} min"
    return "running"


def process_lines(row: dict, detail: bool) -> str:
    from groom import procs

    pid = row.get("pid")
    if not pid:
        return ""
    if row["status"] == "dead" and procs.alive(pid):
        return f"\n  pid     : {pid}  (still alive, may still spend; stop it with kill -9 {pid})"
    if detail and row["status"] in ("alive", "blocked"):
        return f"\n  pid     : {pid}\n  stop    : kill -INT {pid}"
    return ""


def socket_lines(row: dict) -> str:
    if "socket" not in row:
        return ""
    reply = row["socket"]
    if not reply:
        return "\n  socket  : the control socket gave no answer, so only the telemetry node is known"
    place = f"{reply['flow']}.{reply['state']}" if reply.get("flow") else reply["state"]
    return f"\n  state   : {place}  (control socket: the run's checkpointed state, a layer above the telemetry node)"


def question_lines(row: dict) -> str:
    if not row.get("question"):
        return ""
    answer = f'workhorse-{row["workflow"]} control --run {row["run_id"]} answer --text "<answer>"'
    return f"\n  question : {row['question']}\n  control  : {answer}"
