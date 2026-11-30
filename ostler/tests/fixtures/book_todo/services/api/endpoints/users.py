"""The /users endpoint: the people a todo may be assigned to."""

from ostler.book import Answer, ApiKey, Bearer, Endpoint, Field, List, Object, Str

from ..model import actions
from .todos import NO_CREDENTIAL

PERSON = Object("Person", name=Field(Str(), does="the name a todo's assignee is written as"))


class ListUsers(Endpoint):
    method = "GET"
    path = "/users"
    auth = (Bearer(), ApiKey())
    answers = (Answer(200, List(PERSON, unordered="the app lists the roster in its own order"), "the roster"), NO_CREDENTIAL)
    source = ("app.py::users_handler",)
    does = "Lists the people a todo may be assigned to."
    carries = actions.TellPeople
