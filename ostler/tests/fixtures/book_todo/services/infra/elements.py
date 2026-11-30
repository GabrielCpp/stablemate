"""What the platform holds for the todo product: the accounts, the bucket, the schedule, the runtimes and the front door."""

from ostler.book import Grant, Resource, Route, Router, Runtime, request


class ApiAccount(Resource):
    """The account the todo API runs as."""

    kind = "account"
    name = "acme-api-{stage}"
    source = ("app.py",)


class ReportReader(Resource):
    """The account that reads the reports."""

    kind = "account"
    name = "acme-reader-{stage}"
    source = ("app.py",)


class Uploads(Resource):
    """The bucket the todo API keeps uploads in."""

    kind = "bucket"
    name = "acme-uploads-{stage}"
    grants = (
        Grant(ApiAccount, "roles/storage.objectAdmin"),
        Grant(ReportReader, "roles/storage.objectViewer", within="reports/"),
    )
    source = ("app.py",)


class Nightly(Resource):
    """The schedule that lists the todos every night."""

    kind = "schedule"
    name = "acme-nightly-{stage}"
    sends = (request("GET", "/todos"),)
    to = "api"
    source = ("app.py",)


class TodoRuntime(Runtime):
    """Where the todo API runs."""

    host = "api"
    name = "acme-api-{stage}"
    runs_as = ApiAccount
    grants = (Grant("allUsers", "roles/run.invoker"),)
    reaches = (Uploads,)
    source = ("app.py",)


class DigestRuntime(Runtime):
    """Where the digest runs."""

    host = "digest"
    name = "acme-digest-{stage}"
    source = ("app.py",)


class Gateway(Router):
    """The front door hands the todo API its calls with the prefix taken off, and the digest its own."""

    host = "front"
    routes = (Route("/api/**", to="api", drops="/api"), Route("/digest/**", to="digest"))
    source = ("app.py",)


RESOURCES = (ApiAccount, ReportReader, Uploads, Nightly)
RUNTIMES = (TodoRuntime, DigestRuntime)
ROUTERS = (Gateway,)
