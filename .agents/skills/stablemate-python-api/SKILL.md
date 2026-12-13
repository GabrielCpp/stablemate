---
name: stablemate-python-api
description: "Python HTTP API with Litestar 2: app factory, controllers, NamedDependency and FromPath markers, Pydantic wire types, problem+json, lifespan, auth middleware, OpenAPI. Load when adding or changing a route, handler, error mapping or middleware, or on a Litestar deprecation warning."
metadata:
  name: python-api
  generated_by: farrier
  source: library/skills/stacks/python/python-api/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-api/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards]
---

# HTTP API

The resource, status code and error contract is [http-design](~/.agents/skills/http-design/SKILL.md). This skill states how Litestar 2 delivers it.

## Layout

```text
src/tally/api/
  app.py        create_app(services)
  main.py       config, logging, uvicorn
  compose.py    the composition root
  config.py     Config from the environment
  problems.py   domain errors to problem+json
  cursor.py     the page cursor, to and from text
  auth.py       the authentication middleware
  routes/
    tasks.py    one controller per resource
```

## App factory

```python
Services = Callable[[], AbstractAsyncContextManager[TaskService]]


@get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


def create_app(services: Services) -> Litestar:
    @asynccontextmanager
    async def lifespan(app: Litestar) -> AsyncGenerator[None]:
        async with services() as tasks:
            app.state.tasks = tasks
            yield

    def tasks(state: State) -> TaskService:
        return state.tasks

    return Litestar(
        route_handlers=[healthz, TaskController],
        dependencies={"tasks": Provide(tasks, sync_to_thread=False)},
        lifespan=[lifespan],
        plugins=[problem_details],
        logging_config=None,
        openapi_config=OpenAPIConfig(title="Tally", version="1.0.0"),
    )
```

- Build the whole app in `create_app(services)`. `main` passes the composed services, and a test passes services built over fakes.
- Open every resource in the `lifespan`. The pool then belongs to the event loop that uses it, and it closes on shutdown.
- Register each service under `dependencies` with `Provide`. Set `sync_to_thread=False` for a provider that returns at once.
- Set `logging_config=None`, so Litestar leaves the logging that `main` configured.
- Create no app at import. A module-level `app = create_app(...)` reads the environment in every test that imports it.

## Handlers

```python
class TaskController(Controller):
    path = "/tasks"
    tags = ("tasks",)

    @post(responses=refusals(400, 422))
    async def create(
        self, data: JSONBody[CreateTask], tasks: NamedDependency[TaskService]
    ) -> Response[TaskBody]:
        task = await tasks.add(data.title)
        return Response(TaskBody.of(task), headers={"Location": f"/tasks/{task.id}"})

    @get("/{task_id:uuid}", responses=refusals(404))
    async def show(self, task_id: FromPath[UUID], tasks: NamedDependency[TaskService]) -> TaskBody:
        return TaskBody.of(await tasks.get(TaskId(task_id)))
```

- A handler reads the request, calls one service method and maps the result. A rule about the data belongs in the service.
- Mark where every argument comes from: `JSONBody[T]`, `FromPath[T]`, `FromQuery[T]`, `FromHeader[T]` and `NamedDependency[T]`. Litestar 3 drops the form that infers it.
- Constrain a value with `Annotated[int, QueryParameter(ge=1, le=100)]`. The limit then appears in the OpenAPI schema.
- Type a path id in the route, `/{task_id:uuid}`. A malformed id then matches no route and gets the same 404 as an unknown one.
- Answer a create with 201 and a `Location` header. A `@delete` handler that returns `None` answers 204.
- Write handlers as `async def`. Give a handler that must call blocking code `sync_to_thread=True` and a plain `def`.
- Import every type of a handler signature at run time. One under `if TYPE_CHECKING:` fails when the app starts.

## Wire types

```python
class CreateTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str


class TaskBody(BaseModel):
    id: str
    title: str
    done: bool
    created_at: datetime

    @classmethod
    def of(cls, task: Task) -> Self:
        return cls(
            id=str(task.id), title=str(task.title), done=task.done, created_at=task.created_at
        )
```

- Declare the request and response models in the route module and convert with `of`. The JSON contract then changes only when this file changes.
- Set `extra="forbid"` on every request body. A misspelled field becomes a 400 and not a silent default.
- Keep request fields as plain strings and numbers. The service parses them into domain values and owns the message.
- Return a typed model and never the domain object or a database row. A new column would become public.
- Return a collection as an object with `items` and `next_cursor`. The cursor is opaque text, and [references/app.md](references/app.md) shows its encoding.

## Errors

```python
def _not_found(error: TaskNotFoundError) -> ProblemDetailsException:
    return ProblemDetailsException(status_code=404, title="Task not found", detail=str(error))


def _unexpected(error: Exception) -> ProblemDetailsException:
    logger.error("request failed", exc_info=error)
    return ProblemDetailsException(status_code=500, title="Internal error", detail="Unexpected")


problem_details = ProblemDetailsPlugin(
    ProblemDetailsConfig(
        enable_for_all_http_exceptions=True,
        exception_to_problem_detail_map={
            TaskNotFoundError: _not_found,
            InvalidTitleError: _invalid_title,
            Exception: _unexpected,
        },
    )
)
```

- Map each domain error once, in `problems.py`. Handlers hold no `try`, and raise Litestar's `HTTPException` family only for a fault of the request itself.
- Set `enable_for_all_http_exceptions=True`. Litestar's own 400, 401, 404 and 405 then share the problem shape.
- Map `Exception` too. Log it there once and send no cause to the client.
- List the refusals of a route with `responses=refusals(404)`. Litestar documents its default error shape otherwise, which this API never sends.
- Litestar answers a body that fails validation with 400. The service's own refusal of a value is 422.

## Authentication

- Subclass `AbstractAuthenticationMiddleware` and return the caller as `AuthenticationResult.user`. Register it with `DefineMiddleware`.
- Open a route with `exclude_from_auth_key` and a flag on the handler, such as `@get("/healthz", public=True)`. A new route is then closed by default.
- Compare secrets with `hmac.compare_digest` on bytes.
- Pass the caller to the service as an argument, and let the service decide what that caller may do.

## Main

```python
def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    config = Config.from_env(os.environ)
    app = create_app(partial(compose, config.database_url))
    uvicorn.run(app, host=config.host, port=config.port, log_config=None)
```

- Pass `log_config=None` to uvicorn, so its lines use the same format.
- Scale with one process per container. With several workers, pass uvicorn an import string and `factory=True`.
- Run migrations as a step of the deploy and not in the `lifespan`. Two starting instances would race.

The full modules, the cursor, the middleware and the problem schema are in [references/app.md](references/app.md). Copy it when starting an API.

## Closing check

```bash
uv run pytest tests/api_test.py
```

Every new route has a test for its success status and for each problem status it can return. [stablemate-python-testing](../stablemate-python-testing/SKILL.md) shows the harness. `filterwarnings = ["error"]` in the project file turns a Litestar deprecation into a failure. Then run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
