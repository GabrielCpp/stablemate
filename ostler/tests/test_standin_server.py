from __future__ import annotations

import base64
import http.client
import json
import os
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from ostler.standin import server

from standin_client import call

FLAGS = [{"key": "checkout", "values": ["on", "off"]}, {"key": "banner", "values": ["a", "b", "c"]}]
FIXTURE = Path(__file__).parent / "fixtures" / "standin_go"
class Client:
    def __init__(self, port: int) -> None:
        self.port = port

    def call(self, method: str, path: str, body: object = None) -> tuple[int, Any]:
        status, _, answer = call(self.port, method, path, body)
        return status, answer


@pytest.fixture
def standin() -> Iterator[Client]:
    instance = server.make_server(FLAGS)
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield Client(instance.server_address[1])
    instance.shutdown()
    instance.server_close()
    thread.join()


def feature(key: str, user: str, value: str, kind: str = "feature") -> dict:
    return {"kind": kind, "creationDate": 1, "key": key, "version": 2,
            "context": {"kind": "user", "key": user}, "variation": 0, "value": value,
            "default": "default"}


def test_put_returns_the_value_it_replaced(standin: Client) -> None:
    assert standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"}) == (200, {"before": None})
    assert standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "off"}) == (200, {"before": "on"})


def test_get_names_the_user_value_and_the_new_user_value(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/banner/users/ann", {"value": "a"})
    assert standin.call("GET", "/admin/flags/banner/users/ann") == (200, {"value": "a", "new_user": "c"})
    assert standin.call("GET", "/admin/flags/banner/users/bob") == (200, {"value": None, "new_user": "c"})


def test_delete_forgets_the_user(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
    assert standin.call("DELETE", "/admin/flags/checkout/users/ann") == (204, None)
    assert standin.call("GET", "/admin/flags/checkout/users/ann")[1] == {"value": None, "new_user": "off"}


def test_a_user_key_is_url_decoded(standin: Client) -> None:
    user = "ann@example.com/x y"
    standin.call("PUT", f"/admin/flags/checkout/users/{quote(user, safe='')}", {"value": "on"})
    _, found = standin.call("GET", "/parts/api/sdk/latest-all")
    assert found["flags"]["checkout"]["targets"] == [{"values": [user], "variation": 0}]


def test_an_unknown_flag_is_404_on_every_verb(standin: Client) -> None:
    for method, body in (("PUT", {"value": "on"}), ("GET", None), ("DELETE", None)):
        assert standin.call(method, "/admin/flags/nope/users/ann", body) == (404, {"error": "no flag nope"})


def test_a_value_outside_the_flag_values_is_400(standin: Client) -> None:
    status, _ = standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "maybe"})
    assert status == 400
    assert standin.call("GET", "/admin/flags/checkout/users/ann")[1]["value"] is None


def test_health_answers_200(standin: Client) -> None:
    assert standin.call("GET", "/admin/health")[0] == 200


def test_polling_config_has_a_target_per_user_and_falls_through_to_the_new_user_value(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/banner/users/ann", {"value": "a"})
    standin.call("PUT", "/admin/flags/banner/users/bob", {"value": "a"})
    standin.call("PUT", "/admin/flags/banner/users/cy", {"value": "b"})
    status, body = standin.call("GET", "/parts/api/sdk/latest-all")
    flag = body["flags"]["banner"]
    assert status == 200 and body["segments"] == {}
    assert flag["variations"] == ["a", "b", "c"]
    assert flag["fallthrough"] == {"variation": 2}
    assert flag["offVariation"] == 2
    assert flag["on"] is True and flag["trackEvents"] is True and flag["clientSide"] is True
    assert flag["targets"] == [{"values": ["ann", "bob"], "variation": 0},
                               {"values": ["cy"], "variation": 1}]


def test_the_version_grows_with_each_change(standin: Client) -> None:
    def version() -> int:
        return standin.call("GET", "/parts/api/sdk/latest-all")[1]["flags"]["checkout"]["version"]

    first = version()
    standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
    second = version()
    standin.call("DELETE", "/admin/flags/checkout/users/ann")
    assert first < second < version()


def test_latest_flags_returns_the_flag_map(standin: Client) -> None:
    status, body = standin.call("GET", "/parts/api/sdk/latest-flags")
    assert status == 200 and set(body) == {"checkout", "banner"}


def test_a_bulk_post_records_each_feature_read_with_its_part(standin: Client) -> None:
    mark = standin.call("GET", "/admin/mark")[1]["seq"]
    batch = [
        {"kind": "index", "creationDate": 1, "context": {"kind": "user", "key": "ann"}},
        feature("checkout", "ann", "off"),
        feature("banner", "bob", "c", kind="debug"),
        {"kind": "summary", "startDate": 1, "endDate": 2, "features": {}},
        feature("unknown", "ann", "x"),
    ]
    assert standin.call("POST", "/parts/api/bulk", batch)[0] == 202
    reads = standin.call("GET", f"/admin/reads?since={mark}")[1]
    assert [(r["flag"], r["user"], r["part"], r["value"]) for r in reads] == [
        ("checkout", "ann", "api", "off"), ("banner", "bob", "api", "c")]
    assert [r["seq"] for r in reads] == [mark + 1, mark + 2]


def test_a_page_on_another_origin_may_read_the_date_the_sdk_syncs_its_clock_to(standin: Client) -> None:
    status, headers, _ = call(standin.port, "POST", "/parts/web/events/bulk", [])
    assert status == 202 and "date" in headers
    assert "Date" in headers.get("access-control-expose-headers", "").split(", ")


def test_reads_since_a_mark_skips_what_came_before(standin: Client) -> None:
    standin.call("POST", "/parts/api/bulk", [feature("checkout", "ann", "off")])
    mark = standin.call("GET", "/admin/mark")[1]["seq"]
    standin.call("POST", "/parts/web/events/bulk/env1", [feature("checkout", "bob", "on")])
    reads = standin.call("GET", f"/admin/reads?since={mark}")[1]
    assert [(r["user"], r["part"]) for r in reads] == [("bob", "web")]
    assert len(standin.call("GET", "/admin/reads?since=0")[1]) == 2


def test_a_context_keys_event_names_the_user(standin: Client) -> None:
    event = {"kind": "feature", "key": "checkout", "value": "on", "contextKeys": {"user": "dee"}}
    standin.call("POST", "/parts/api/bulk", [event])
    assert standin.call("GET", "/admin/reads?since=0")[1][0]["user"] == "dee"


def test_client_evalx_returns_the_user_value_for_a_base64url_context(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/banner/users/ann", {"value": "a"})
    context = base64.urlsafe_b64encode(json.dumps({"kind": "user", "key": "ann"}).encode()).decode().rstrip("=")
    status, body = standin.call("GET", f"/parts/web/sdk/evalx/env1/contexts/{context}")
    assert status == 200
    assert body["banner"]["value"] == "a" and body["banner"]["variation"] == 0
    assert body["banner"]["trackEvents"] is True and isinstance(body["banner"]["version"], int)
    assert body["checkout"]["value"] == "off"


def test_client_report_returns_the_user_value(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
    status, body = standin.call("REPORT", "/parts/web/sdk/evalx/env1/context", {"kind": "user", "key": "ann"})
    assert status == 200 and body["checkout"]["value"] == "on"


def test_the_client_sdk_finds_no_goals_and_its_diagnostics_are_taken(standin: Client) -> None:
    assert standin.call("GET", "/parts/web/sdk/goals/env-local") == (200, [])
    assert standin.call("POST", "/parts/web/events/diagnostic/env-local", {"kind": "diagnostic"}) == (202, None)


def open_stream(standin: Client, part: str = "api") -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
    connection = http.client.HTTPConnection("127.0.0.1", standin.port, timeout=10)
    connection.request("GET", f"/parts/{part}/all")
    return connection, connection.getresponse()


def next_frame(response: http.client.HTTPResponse) -> tuple[str, Any]:
    lines = []
    while True:
        line = response.readline().decode().rstrip("\n")
        if line == "" and lines:
            break
        lines.append(line)
    if lines == [":"]:
        return "heartbeat", None
    event = next(item[7:] for item in lines if item.startswith("event: "))
    data = next(item[6:] for item in lines if item.startswith("data: "))
    return event, json.loads(data)


def test_a_stream_opens_with_every_flag_then_patches_each_change(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/banner/users/ann", {"value": "a"})
    connection, response = open_stream(standin)
    assert response.status == 200 and response.getheader("Content-Type") == "text/event-stream"
    event, data = next_frame(response)
    assert event == "put" and data["path"] == "/" and data["data"]["segments"] == {}
    assert data["data"]["flags"]["banner"]["targets"] == [{"values": ["ann"], "variation": 0}]
    before = data["data"]["flags"]["checkout"]["version"]
    standin.call("PUT", "/admin/flags/checkout/users/bob", {"value": "on"})
    event, data = next_frame(response)
    assert event == "patch" and data["path"] == "/flags/checkout"
    assert data["data"]["version"] > before
    assert data["data"]["targets"] == [{"values": ["bob"], "variation": 0}]
    standin.call("DELETE", "/admin/flags/checkout/users/bob")
    event, data = next_frame(response)
    assert event == "patch" and data["data"]["targets"] == []
    connection.close()


def open_client_stream(standin: Client, user: str, part: str = "web") -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
    context = base64.urlsafe_b64encode(json.dumps({"kind": "user", "key": user}).encode()).decode().rstrip("=")
    connection = http.client.HTTPConnection("127.0.0.1", standin.port, timeout=10)
    connection.request("GET", f"/parts/{part}/eval/env-local/{context}")
    return connection, connection.getresponse()


def test_a_client_stream_opens_with_the_user_values_then_patches_each_change_as_that_user_reads_it(standin: Client) -> None:
    connection, response = open_client_stream(standin, "ann")
    assert response.status == 200 and response.getheader("Content-Type") == "text/event-stream"
    event, data = next_frame(response)
    assert event == "put" and data["checkout"]["value"] == "off" and data["banner"]["value"] == "c"
    standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
    event, data = next_frame(response)
    assert event == "patch" and data["key"] == "checkout" and data["value"] == "on" and data["variation"] == 0
    standin.call("PUT", "/admin/flags/checkout/users/bob", {"value": "on"})
    event, data = next_frame(response)
    assert data["key"] == "checkout" and data["value"] == "on"
    standin.call("DELETE", "/admin/flags/checkout/users/ann")
    event, data = next_frame(response)
    assert data["value"] == "off"
    connection.close()


def test_a_put_that_changes_nothing_sends_no_patch(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/checkout/users/bob", {"value": "on"})
    connection, response = open_stream(standin)
    next_frame(response)
    standin.call("PUT", "/admin/flags/checkout/users/bob", {"value": "on"})
    standin.call("PUT", "/admin/flags/banner/users/bob", {"value": "b"})
    event, data = next_frame(response)
    assert data["path"] == "/flags/banner"
    connection.close()


def test_an_idle_stream_sends_a_comment_heartbeat(standin: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "HEARTBEAT_SECONDS", 0.2)
    connection, response = open_stream(standin)
    next_frame(response)
    assert next_frame(response)[0] == "heartbeat"
    connection.close()


@pytest.mark.skipif(os.environ.get("OSTLER_SLOW") != "1" or not shutil.which("go"),
                    reason="set OSTLER_SLOW=1 with go installed")
def test_the_go_server_sdk_streams_a_change_to_the_running_client(standin: Client) -> None:
    base = f"http://127.0.0.1:{standin.port}/parts/api"
    process = subprocess.Popen(["go", "run", ".", "stream", base, "checkout", "ann"], cwd=FIXTURE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "off"
        started = time.monotonic()
        standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
        assert process.stdout.readline().strip() == "on"
        elapsed = time.monotonic() - started
        print(f"PUT to new value: {elapsed:.3f}s")
        assert elapsed < 2
    finally:
        process.communicate(timeout=60)
    assert process.returncode == 0


@pytest.mark.skipif(os.environ.get("OSTLER_SLOW") != "1" or not shutil.which("go"),
                    reason="set OSTLER_SLOW=1 with go installed")
def test_the_go_server_sdk_polls_the_flags_and_its_read_is_recorded(standin: Client) -> None:
    standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
    base = f"http://127.0.0.1:{standin.port}/parts/api"
    done = subprocess.run(["go", "run", ".", "poll", base, "checkout", "ann"], cwd=FIXTURE,
                          capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stderr + done.stdout
    assert done.stdout.strip() == "on"
    reads = standin.call("GET", "/admin/reads?since=0")[1]
    assert [(r["flag"], r["user"], r["part"], r["value"]) for r in reads] == [
        ("checkout", "ann", "api", "on")]


JS_FIXTURE = Path(__file__).parent / "fixtures" / "standin_js"
JS_CLIENT = """async ([base, key]) => {
  const client = LDClient.initialize("env-local", {kind: "user", key: "ann"},
    {baseUrl: base, streamUrl: base, eventsUrl: base, streaming: true, flushInterval: 200});
  await client.waitForInitialization(10);
  window.seen = [client.variation(key, "default")];
  client.on("change:" + key, () => window.seen.push(client.variation(key, "default")));
  await client.flush();
  return window.seen[0];
}"""


@pytest.mark.skipif(os.environ.get("OSTLER_SLOW") != "1" or not shutil.which("npm"),
                    reason="set OSTLER_SLOW=1 with npm installed")
def test_the_js_client_sdk_streams_a_change_to_the_page_and_its_read_is_recorded(standin: Client) -> None:
    from playwright.sync_api import sync_playwright

    subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=JS_FIXTURE, check=True,
                   capture_output=True, timeout=300)
    bundle = JS_FIXTURE / "node_modules" / "launchdarkly-js-client-sdk" / "dist" / "ldclient.min.js"
    base = f"http://127.0.0.1:{standin.port}/parts/web"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        seen: list[Any] = []
        page.on("response", lambda response: seen.append(response))
        page.add_script_tag(path=str(bundle))
        assert page.evaluate(JS_CLIENT, [base, "checkout"]) == "off"
        standin.call("PUT", "/admin/flags/checkout/users/ann", {"value": "on"})
        page.wait_for_function("window.seen.length === 2", timeout=5000)
        assert page.evaluate("window.seen") == ["off", "on"]
        assert not [r for r in seen if r.status >= 400], seen
        browser.close()
    reads = standin.call("GET", "/admin/reads?since=0")[1]
    assert ("checkout", "ann", "web", "off") in [(r["flag"], r["user"], r["part"], r["value"]) for r in reads]
