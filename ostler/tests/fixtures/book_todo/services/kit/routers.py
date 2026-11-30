"""The kit server's own gateway: it hands the browser's calls under /api to the todo API, with the prefix taken off."""

from ostler.book import Route, Router


class Edge(Router):
    """The kit server answers the browser's /api calls by asking the todo API, which does not know the prefix."""

    host = "kit"
    routes = (Route("/api/**", to="api", drops="/api"),)
    source = ("kit/src/routes/api/users/+server.js",)


ALL = (Edge,)
