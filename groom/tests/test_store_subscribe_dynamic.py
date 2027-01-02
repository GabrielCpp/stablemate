from __future__ import annotations

from test_a11y_dynamic import _UNAVAILABLE, _live, close_live


def teardown_module(module=None) -> None:
    if module is None:
        close_live()


_INIT_SCRIPT = """
(() => {
  const realRaf = window.requestAnimationFrame.bind(window);
  let delayedFirst = false;
  window.requestAnimationFrame = (cb) => {
    if (!delayedFirst) {
      delayedFirst = true;
      return window.setTimeout(() => realRaf(cb), 80);
    }
    return realRaf(cb);
  };

  window.__initialStateReceived = false;
  const RealWS = window.WebSocket;
  window.WebSocket = function (...args) {
    const ws = new RealWS(...args);
    ws.addEventListener("message", (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg && msg.type === "state") {
          window.__initialStateReceived = true;
        }
      } catch (_err) {}
    });
    return ws;
  };
  window.WebSocket.prototype = RealWS.prototype;
})();
"""


def test_dashboard_renders_initial_socket_state_when_frame_arrives_before_first_paint():
    live = _live()
    assert live is not None, _UNAVAILABLE
    page = live.browser.new_page(viewport={"width": 1400, "height": 900})
    try:
        page.add_init_script(_INIT_SCRIPT)
        page.goto(live.url(), wait_until="load")
        page.wait_for_function("() => window.__initialStateReceived === true", timeout=10000)
        page.evaluate(
            "() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
        )
        rows = page.locator("#runs-list button.row").count()
        list_text = page.locator("#runs-list").inner_text()
        status_text = page.locator("#statusbar").inner_text()
        assert rows == 3, f"expected 3 rows after initial state frame, got {rows} ({list_text!r})"
        assert "Discovering containers" not in list_text
        assert "3 workers" in status_text, f"statusbar stayed stale: {status_text!r}"
    finally:
        page.close()
