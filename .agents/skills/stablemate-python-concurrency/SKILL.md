---
name: stablemate-python-concurrency
description: "Python concurrency: asyncio, threads or processes, TaskGroup, Semaphore limits, asyncio.timeout, cancellation, to_thread for blocking calls, queues and shutdown. Load when writing async code, a fan-out, a worker, a thread or a process pool, or when an event loop stalls."
metadata:
  name: python-concurrency
  generated_by: farrier
  source: library/skills/stacks/python/python-concurrency/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-concurrency/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards]
---

# Concurrency

Who owns a task, a lock and a queue is [concurrency-ownership](~/.agents/skills/concurrency-ownership/SKILL.md). This skill states the Python form.

## Which tool

| The work | Use |
|---|---|
| Many waits on the network or a database | `asyncio` with an async client |
| One blocking library call inside async code | `asyncio.to_thread` |
| A few blocking calls in a synchronous program | `ThreadPoolExecutor` in a `with` block |
| CPU work in Python code | `ProcessPoolExecutor` |
| CPU work in numpy or another library that releases the GIL | threads |
| One thing at a time | plain synchronous code |

- Keep a program synchronous until two waits overlap. A port that is `async` makes every caller `async`.
- Call `asyncio.run` once, in the host's `main`. Below it, take the loop from `asyncio.get_running_loop()` when an API asks for one.

## Fan out with a limit

```python
async def check(self, urls: Iterable[str]) -> dict[str, int | None]:
    slots = asyncio.Semaphore(self.limit)

    async def one(url: str) -> int | None:
        async with slots:
            try:
                async with asyncio.timeout(self.timeout):
                    return await self.probe.status(url)
            except (TimeoutError, ProbeError):
                return None

    async with asyncio.TaskGroup() as group:
        running = {url: group.create_task(one(url)) for url in urls}
    return {url: task.result() for url, task in running.items()}
```

- Start tasks in an `asyncio.TaskGroup`. The block waits for every task, and one failure cancels the others.
- Catch inside the task the failures that belong to one item. What escapes ends the whole group.
- Bound the fan-out with a `Semaphore` made in the same function, and make its limit a setting.
- Take the semaphore outside the timeout. A task that waits its turn then keeps its full time.
- Read `task.result()` after the block. Inside it the task may still run.

## Timeouts and cancellation

- Wrap each wait on another system in `async with asyncio.timeout(seconds)`. It raises `TimeoutError`.
- Cancellation arrives as `asyncio.CancelledError` at an `await`. Clean up in `finally` or `async with` and let it rise. It is a `BaseException`, so `except Exception` leaves it alone.
- Keep an `await` in a `finally` short. The program waits for it during shutdown.
- Cancel a task you own, then await it. The task has ended only when the await returns.

## Blocking calls

- Inside `async def`, call the async form or wrap the blocking one: `await asyncio.to_thread(path.read_text, encoding="utf-8")`. One blocking call stops every request on the loop.
- A thread that `to_thread` started runs to its end even after a cancel. Give the blocking call its own timeout.
- Run the tests with `PYTHONASYNCIODEBUG=1` to find a stall. asyncio then logs each step that held the loop for over 100 ms.

## Threads and processes

```python
with ThreadPoolExecutor(max_workers=4) as pool:
    pages = list(pool.map(read_page, paths))
```

- Read every result, through `map` or `future.result()`. An exception in a worker stays silent until then.
- Guard shared state with one `Lock` on the object that owns the state, or hand it over through a `queue.Queue`.
- Signal a thread with a `threading.Event`, and wait with a timeout.
- Pass `mp_context=multiprocessing.get_context("spawn")` to a process pool. A forked child of a program with threads can deadlock.
- Send a process module-level functions and picklable values. A lambda or an open connection does not cross.

## Queues and shutdown

- Give every `Queue` a `maxsize`. A producer that outruns its consumer then waits.
- Start the workers of a queue in a `TaskGroup` that the host's lifespan owns.
- Leave SIGINT and SIGTERM to the host. `uvicorn` ends the lifespan on either, and `asyncio.run` cancels the main task on SIGINT.

## Tests

- Hold a fake at an `asyncio.Event` to fix the order, and release it from the test.
- Assert the limit by the highest number of calls that ran together.

[stablemate-python-testing](../stablemate-python-testing/SKILL.md) shows the held fake.

## Closing check

The repository's lint selects ruff `ASYNC` and `RUF006`, and it runs once with the other checks. Run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
