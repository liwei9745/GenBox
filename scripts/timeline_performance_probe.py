"""Local-only diagnostic harness; unchanged timeline assertion and synthetic inputs."""

import json
from pathlib import Path
import sys
import threading
import time

import psutil
import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

INSTALL = """() => {
  window.__timelineProbe = {fetches: [], clicks: [], frames: []};
  const probe = window.__timelineProbe, fetch = window.fetch;
  window.fetch = async function(input, options) {
    const path = new URL(typeof input === 'string' ? input : input.url, location.href).pathname;
    const entry = {start: performance.now(), kind: path.endsWith('/content') ? 'content' :
      /\\/assets\\/[^/]+$/.test(path) ? 'asset_metadata' : 'other'};
    probe.fetches.push(entry);
    try { return await fetch.call(this, input, options); }
    finally { entry.end = performance.now(); }
  };
  document.addEventListener('click', event => {
    const id = event.target.closest('button')?.id;
    if (['wbMoveRight', 'wbUndo', 'wbRedo'].includes(id)) {
      const entry = {id, start: performance.now()};
      probe.clicks.push(entry);
      queueMicrotask(() => entry.handlerEnd = performance.now());
    }
  }, true);
  let previous = performance.now();
  function frame(now) {
    probe.frames.push({at: now, delta: now - previous});
    previous = now;
    if (probe.active) requestAnimationFrame(frame);
  }
  probe.active = true; requestAnimationFrame(frame);
}"""


class Probe:
    def __init__(self, destination):
        self.destination = destination
        self.report = {
            "synthetic_only": True, "resources": [], "server_assets": [], "tests": [],
        }
        self.stop = threading.Event()

    def pytest_runtest_logstart(self, nodeid, location):
        self.report["tests"].append({"node": nodeid, "start": time.monotonic()})

    def pytest_runtest_logfinish(self, nodeid, location):
        self.report["tests"][-1]["end"] = time.monotonic()

    def sample(self):
        process = psutil.Process()
        while not self.stop.wait(.5):
            try:
                children = process.children(recursive=True)
                self.report["resources"].append({
                    "time": time.monotonic(), "system_cpu_percent": psutil.cpu_percent(),
                    "available_memory": psutil.virtual_memory().available,
                    "test_rss": process.memory_info().rss,
                    "child_count": len(children),
                    "child_rss": sum(p.memory_info().rss for p in children if p.is_running()),
                    "threads": process.num_threads(),
                })
            except psutil.Error:
                pass

    @pytest.fixture(autouse=True)
    def instrument(self, request, monkeypatch):
        if request.node.path.name != "test_video_workbench_timeline_performance.py":
            yield
            return
        from playwright.sync_api import Page
        from video_workbench.assets import AssetService

        evaluate, asset = Page.evaluate, AssetService.asset
        owner = self

        def timed_asset(service, *args, **kwargs):
            start = time.perf_counter()
            try:
                return asset(service, *args, **kwargs)
            finally:
                owner.report["server_assets"].append({
                    "start": start, "elapsed_ms": (time.perf_counter() - start) * 1000,
                })

        def measured(page, expression, arg=None):
            if isinstance(expression, str) and "const openSamples" in expression:
                evaluate(page, INSTALL)
                try:
                    result = evaluate(page, expression, arg)
                    owner.report["measurements"] = result
                    return result
                finally:
                    owner.report["browser"] = evaluate(page, """() => {
                        __timelineProbe.active = false; return __timelineProbe;
                    }""")
            return evaluate(page, expression, arg)

        monkeypatch.setattr(Page, "evaluate", measured)
        monkeypatch.setattr(AssetService, "asset", timed_asset)
        yield

    def pytest_sessionstart(self, session):
        self.report["started"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()

    def pytest_sessionfinish(self, session, exitstatus):
        self.stop.set()
        self.thread.join(2)
        self.report["ended"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        self.report["exit_code"] = int(exitstatus)
        self.destination.write_text(json.dumps(self.report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    destination = Path(sys.argv[1])
    destination.parent.mkdir(parents=True, exist_ok=True)
    raise SystemExit(pytest.main(sys.argv[2:], plugins=[Probe(destination)]))
