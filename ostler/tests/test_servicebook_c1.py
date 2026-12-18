"""Tests for format v1 C1: Condition, Validate, Record.state matrix, and bucketed case listings."""

from __future__ import annotations

from pathlib import Path

from ostler.servicebook import cases as cases_mod
from ostler.servicebook.cases import Reader, listing
from ostler.servicebook.loading import Library
from ostler.servicebook.routes import Routes
from ostler.servicebook.trust import collapse_notes, collapse_value_buckets


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def test_condition_validate_record_state_and_buckets(tmp_path: Path) -> None:
    root = _write(tmp_path, {
        "services/acme_c1/shared/__init__.py": "format = 1\n",
        "services/acme_c1/shared/actors.py": (
            "from ostler.book import Actor\n"
            "holder = Actor('holder')\n"
            "adjuster = Actor('adjuster')\n"
        ),
        "services/acme_c1/infra/service.py": (
            "from ostler.book import Service\n"
            "service = Service('infra', format=1, about='Infrastructure.', app='infra')\n"
        ),
        "services/acme_c1/infra/claims_table.py": (
            "from ostler.book import Resource\n"
            "class ClaimsTable(Resource):\n"
            "    '''Stores claims.'''\n"
            "    kind = 'table'\n"
            "    source = 'infra/db.tf::claims'\n"
        ),
        "services/acme_c1/claims/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('claims', format=1, about='Claims API.', app='claims',\n"
            "                  entries=(Entry('api', 'http', address='claims'),))\n"
        ),
        "services/acme_c1/claims/model/claim.py": (
            "from ostler.book import Field, Opaque, Record, State, States\n"
            "from services.acme_c1.infra.claims_table import ClaimsTable\n"
            "class Claim(Record):\n"
            "    '''An insurance claim.'''\n"
            "    id = Opaque()\n"
            "    title = Field(str, least=1, most=80)\n"
            "    policy = Field(str, least=3, most=20)\n"
            "    amount = Field(int, least=1, most=100000)\n"
            "    kind = Field(str, one_of=('auto', 'home'))\n"
            "    note = Field(str, required=False, most=200)\n"
            "    state = States('submitted', 'approved', 'denied')\n"
            "class StoredClaims(State):\n"
            "    '''All stored claims.'''\n"
            "    where = ClaimsTable\n"
            "    each = Claim\n"
            "    permitted = ('absent', 'kept')\n"
        ),
        "services/acme_c1/claims/submit.py": (
            "from ostler.book import Action, Answer, Condition, Endpoint, From, Gives, Unreachable, Unseen, Validate, Writes\n"
            "from services.acme_c1.shared.actors import adjuster, holder\n"
            "from services.acme_c1.claims.model.claim import Claim, StoredClaims\n"
            "class SubmitClaimAction(Action):\n"
            "    '''Creates a new claim after validating fields.'''\n"
            "    caller = Condition({\n"
            "        'holder': holder,\n"
            "        'adjuster': adjuster,\n"
            "        'forged': Unseen(why='forged jwt', kind='runtime', proven_in='claims/auth_test.py::test_forged'),\n"
            "        'corrupt': Unseen(why='corrupt db header', kind='runtime'),\n"
            "    }, code='claims/api.py::submit')\n"
            "    stored = From(StoredClaims, Unreachable, code='claims/store.py::save')\n"
            "    valid = Validate(\n"
            "        {'title': Claim.title, 'policy': Claim.policy, 'amount': Claim.amount, 'kind': Claim.kind, 'note': Claim.note},\n"
            "        refused=Gives('invalid'),\n"
            "        by_field={'amount': Gives('bad amount')},\n"
            "        code='claims/api.py::validate',\n"
            "    )\n"
            "    source = 'claims/api.py::submit'\n"
            "    def result(caller, stored):\n"
            "        if caller in ('forged', 'corrupt'):\n"
            "            return Gives('unauthorized')\n"
            "        if caller == 'adjuster':\n"
            "            return Gives('forbidden')\n"
            "        if stored == Unreachable:\n"
            "            return Gives('store down')\n"
            "        return Gives('created', id=Claim.id), Writes(StoredClaims, 'kept')\n"
            "class SubmitClaim(Endpoint):\n"
            "    '''Submits a new claim.'''\n"
            "    route = 'POST /claims'\n"
            "    by = holder\n"
            "    submitted = From(SubmitClaimAction)\n"
            "    source = 'claims/api.py::submit'\n"
            "    def result(submitted):\n"
            "        if submitted == 'unauthorized':\n"
            "            return Answer(401, 'unauthorized')\n"
            "        if submitted == 'forbidden':\n"
            "            return Answer(403, 'forbidden')\n"
            "        if submitted == 'invalid':\n"
            "            return Answer(422, 'invalid')\n"
            "        if submitted == 'bad amount':\n"
            "            return Answer(422, 'bad amount')\n"
            "        if submitted == 'store down':\n"
            "            return Answer(503, 'store down')\n"
            "        return Answer(201, id=submitted.id)\n"
        ),
        "services/acme_c1/claims/approve.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, Writes\n"
            "from services.acme_c1.shared.actors import adjuster\n"
            "from services.acme_c1.claims.model.claim import Claim, StoredClaims\n"
            "class ApproveAction(Action):\n"
            "    '''Approves a claim.'''\n"
            "    stored = From(StoredClaims, code='claims/store.py::get')\n"
            "    source = 'claims/api.py::approve'\n"
            "    def result(stored):\n"
            "        if stored == 'absent':\n"
            "            return Gives('missing')\n"
            "        return Gives('approved'), Writes(StoredClaims, 'kept')\n"
            "class ApproveClaim(Endpoint):\n"
            "    '''Approves an existing claim.'''\n"
            "    route = 'POST /claims/{id}/approve'\n"
            "    by = adjuster\n"
            "    takes = {'id': Claim.id}\n"
            "    done = From(ApproveAction)\n"
            "    source = 'claims/api.py::approve'\n"
            "    def result(done):\n"
            "        if done == 'missing':\n"
            "            return Answer(404, 'missing')\n"
            "        return Answer(200, status='approved')\n"
        ),
    })

    library = Library(root)
    reader = Reader(library)
    book = library.book("services.acme_c1.claims")
    routes = Routes(reader, ["services.acme_c1.claims"])

    submit = book.elements["SubmitClaim"]
    cases = reader.cases(submit)
    assert cases.total == 12
    assert len(cases.validation_rows) == 13
    assert any(v.field_name == "amount" and "422, bad amount" in v.outcome for v in cases.validation_rows)
    assert any(v.field_name == "title" and "422, invalid" in v.outcome for v in cases.validation_rows)

    untested = routes.untested(submit)
    playable_rows = [row for row, ok in cases_mod.tested(cases, untested, book.unseen) if ok]
    assert len(playable_rows) >= 2

    text = listing(cases, untested, unseen_entries=book.unseen)
    assert "Unseen (proven in claims/auth_test.py::test_forged)" in text
    assert "Unseen (proven nowhere)" in text
    assert "described, not tested directly" in text
    assert "field validation (one at a time against valid defaults)" in text

    approve = book.elements["ApproveClaim"]
    approve_cases = reader.cases(approve)
    state_keys = [k for k in approve_cases.varied if k == ("Claim", "state")]
    assert state_keys == [("Claim", "state")]
    state_idx = list(approve_cases.varied).index(("Claim", "state"))
    seen_states = {next(iter(r.values[state_idx])) for r in approve_cases.rows if len(r.values[state_idx]) == 1}
    assert seen_states == {"submitted", "approved", "denied"}


def test_from_collapse_avoids_downstream_explosion(tmp_path: Path) -> None:
    root = _write(tmp_path, {
        "services/acme_c1b/shared/__init__.py": "format = 1\n",
        "services/acme_c1b/backend/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('backend', format=1, about='Backend.', app='backend',\n"
            "                  entries=(Entry('api', 'http', address='backend'),))\n"
        ),
        "services/acme_c1b/backend/create.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, OneOf\n"
            "class CreateAction(Action):\n"
            "    '''Validates and creates.'''\n"
            "    a = OneOf('ok', 'bad_a', alone='caller', code='b.py::a')\n"
            "    b = OneOf('ok', 'bad_b', alone='caller', code='b.py::b')\n"
            "    c = OneOf('ok', 'bad_c', alone='caller', code='b.py::c')\n"
            "    source = 'b.py::create'\n"
            "    def result(a, b, c):\n"
            "        if a != 'ok' or b != 'ok' or c != 'ok':\n"
            "            return Gives('invalid')\n"
            "        return Gives('created')\n"
            "class CreateItem(Endpoint):\n"
            "    '''Creates item.'''\n"
            "    route = 'POST /items'\n"
            "    made = From(CreateAction)\n"
            "    source = 'b.py::create'\n"
            "    def result(made):\n"
            "        if made == 'invalid':\n"
            "            return Answer(422, 'invalid', name='Invalid')\n"
            "        return Answer(201, 'created', name='Created')\n"
        ),
        "services/acme_c1b/gateway/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('gateway', format=1, about='Gateway.', app='gateway',\n"
            "                  entries=(Entry('api', 'http', address='gateway'),))\n"
        ),
        "services/acme_c1b/gateway/proxy.py": (
            "from ostler.book import Answer, Endpoint, From, Unreachable\n"
            "from services.acme_c1b.backend.create import CreateItem\n"
            "class ProxyCreate(Endpoint):\n"
            "    '''Forwards create.'''\n"
            "    route = 'POST /proxy/items'\n"
            "    downstream = From(\n"
            "        CreateItem,\n"
            "        Unreachable,\n"
            "        collapse={'ok': ('Created',), 'invalid': ('Invalid',), 'down': (Unreachable,)},\n"
            "        code='g.py::proxy',\n"
            "    )\n"
            "    source = 'g.py::proxy'\n"
            "    def result(downstream):\n"
            "        if downstream == 'down':\n"
            "            return Answer(502, 'down')\n"
            "        if downstream == 'invalid':\n"
            "            return Answer(422, 'invalid')\n"
            "        return Answer(201, 'ok')\n"
        ),
    })

    library = Library(root)
    reader = Reader(library)
    gw = library.book("services.acme_c1b.gateway")
    routes = Routes(reader, ["services.acme_c1b.backend", "services.acme_c1b.gateway"])
    proxy = gw.elements["ProxyCreate"]
    cases = reader.cases(proxy)
    assert cases.total == 3
    buckets = collapse_value_buckets(reader, proxy, routes)
    assert buckets[("ProxyCreate", "downstream"), "down"] == ("outage", None)
    notes = collapse_notes(reader, proxy)
    assert any("backend.CreateItem" in n for n in notes)
    text = listing(cases, routes.untested(proxy), value_buckets=buckets, notes=notes)
    assert "described, not tested directly" in text
    assert "502, down" in text
