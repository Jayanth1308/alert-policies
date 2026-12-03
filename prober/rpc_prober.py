#!/usr/bin/env python3
"""JSON-RPC prober for EVM-style endpoints, exposed as Prometheus metrics.

Every interval, each endpoint gets three calls: eth_blockNumber, eth_syncing,
and net_peerCount. Head lag is measured against the best head seen for the
same chain in the same round, so a node that is "up" but serving stale blocks
still shows up.

    python prober/rpc_prober.py --targets deploy/prober/targets.yml --port 9105

Standard library plus PyYAML. No client keys are needed for public endpoints.
"""

from __future__ import annotations

import argparse
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

LOG = logging.getLogger("rpc_prober")
BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


@dataclass(frozen=True)
class Target:
    chain: str
    endpoint: str  # short label for dashboards and pages
    url: str


@dataclass
class ProbeResult:
    target: Target
    success: bool
    height: int | None = None
    syncing: bool | None = None
    peers: int | None = None
    durations: list[float] = field(default_factory=list)
    errors: int = 0


class RPCError(RuntimeError):
    pass


def load_targets(path: str | Path) -> list[Target]:
    data = yaml.safe_load(Path(path).read_text())
    targets = []
    for chain, endpoints in (data.get("chains") or {}).items():
        for item in endpoints:
            targets.append(Target(chain=chain, endpoint=item["name"], url=item["url"]))
    if not targets:
        raise SystemExit(f"{path}: no targets")
    return targets


def call(url: str, method: str, timeout: float) -> tuple[object, float]:
    """One JSON-RPC call. Returns (result, seconds)."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": []}).encode()
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as exc:
        raise RPCError(f"{method}: {exc}") from exc
    elapsed = time.perf_counter() - started
    if "error" in payload:
        raise RPCError(f"{method}: {payload['error']}")
    return payload.get("result"), elapsed


def probe(target: Target, timeout: float) -> ProbeResult:
    result = ProbeResult(target=target, success=False)
    try:
        height, seconds = call(target.url, "eth_blockNumber", timeout)
        result.durations.append(seconds)
        result.height = int(str(height), 16)
    except (RPCError, ValueError) as exc:
        result.errors += 1
        LOG.warning("%s/%s head check failed: %s", target.chain, target.endpoint, exc)
        return result

    for method in ("eth_syncing", "net_peerCount"):
        try:
            value, seconds = call(target.url, method, timeout)
            result.durations.append(seconds)
        except RPCError as exc:
            result.errors += 1
            LOG.warning("%s/%s %s failed: %s", target.chain, target.endpoint, method, exc)
            continue
        if method == "eth_syncing":
            result.syncing = value not in (False, None)
        else:
            try:
                result.peers = int(str(value), 16)
            except ValueError:
                result.errors += 1

    result.success = True
    return result


def head_lag(results: list[ProbeResult]) -> dict[Target, int]:
    """Blocks behind the best head of the same chain, for endpoints that answered."""
    best: dict[str, int] = {}
    for r in results:
        if r.height is not None:
            best[r.target.chain] = max(best.get(r.target.chain, r.height), r.height)
    return {r.target: best[r.target.chain] - r.height for r in results if r.height is not None}


class Metrics:
    """Thread-safe metric store rendered in Prometheus text format."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gauges: dict[tuple[str, Target], float] = {}
        self._requests: dict[tuple[Target, str], int] = {}
        self._buckets: dict[Target, list[int]] = {}
        self._sum: dict[Target, float] = {}
        self._count: dict[Target, int] = {}

    def record_round(self, results: list[ProbeResult]) -> None:
        lags = head_lag(results)
        with self._lock:
            for r in results:
                t = r.target
                self._gauges[("rpc_probe_success", t)] = 1.0 if r.success else 0.0
                # Drop stale values so a dead endpoint does not keep reporting its last height.
                for name in ("rpc_block_height", "rpc_head_lag_blocks", "rpc_syncing", "rpc_peer_count"):
                    self._gauges.pop((name, t), None)
                if r.height is not None:
                    self._gauges[("rpc_block_height", t)] = r.height
                    self._gauges[("rpc_head_lag_blocks", t)] = lags[t]
                if r.syncing is not None:
                    self._gauges[("rpc_syncing", t)] = 1.0 if r.syncing else 0.0
                if r.peers is not None:
                    self._gauges[("rpc_peer_count", t)] = r.peers
                ok = len(r.durations)
                self._requests[(t, "ok")] = self._requests.get((t, "ok"), 0) + ok
                self._requests[(t, "error")] = self._requests.get((t, "error"), 0) + r.errors
                buckets = self._buckets.setdefault(t, [0] * (len(BUCKETS) + 1))
                for seconds in r.durations:
                    for i, bound in enumerate(BUCKETS):
                        if seconds <= bound:
                            buckets[i] += 1
                    buckets[-1] += 1
                    self._sum[t] = self._sum.get(t, 0.0) + seconds
                    self._count[t] = self._count.get(t, 0) + 1

    def render(self) -> str:
        help_text = {
            "rpc_probe_success": "1 if eth_blockNumber answered in the last round.",
            "rpc_block_height": "Latest block reported by the endpoint.",
            "rpc_head_lag_blocks": "Blocks behind the best head seen for the same chain.",
            "rpc_syncing": "1 if eth_syncing is not false.",
            "rpc_peer_count": "net_peerCount.",
        }
        lines: list[str] = []
        with self._lock:
            for name, text in help_text.items():
                lines += [f"# HELP {name} {text}", f"# TYPE {name} gauge"]
                for (metric, t), value in sorted(self._gauges.items(), key=lambda kv: (kv[0][1].chain, kv[0][1].endpoint)):
                    if metric == name:
                        lines.append(f"{name}{{{_labels(t)}}} {value:g}")
            lines += ["# HELP rpc_requests_total JSON-RPC calls by result.", "# TYPE rpc_requests_total counter"]
            for (t, outcome), count in sorted(self._requests.items(), key=lambda kv: (kv[0][0].chain, kv[0][0].endpoint, kv[0][1])):
                lines.append(f'rpc_requests_total{{{_labels(t)},result="{outcome}"}} {count}')
            lines += ["# HELP rpc_request_duration_seconds JSON-RPC call latency.", "# TYPE rpc_request_duration_seconds histogram"]
            for t, buckets in sorted(self._buckets.items(), key=lambda kv: (kv[0].chain, kv[0].endpoint)):
                for bound, count in zip((*BUCKETS, "+Inf"), buckets, strict=True):
                    le = bound if isinstance(bound, str) else f"{bound:g}"
                    lines.append(f'rpc_request_duration_seconds_bucket{{{_labels(t)},le="{le}"}} {count}')
                lines.append(f"rpc_request_duration_seconds_sum{{{_labels(t)}}} {self._sum.get(t, 0.0):.6f}")
                lines.append(f"rpc_request_duration_seconds_count{{{_labels(t)}}} {self._count.get(t, 0)}")
        return "\n".join(lines) + "\n"


def _labels(t: Target) -> str:
    return f'chain="{t.chain}",endpoint="{t.endpoint}"'


def run_round(targets: list[Target], metrics: Metrics, timeout: float) -> list[ProbeResult]:
    with ThreadPoolExecutor(max_workers=min(16, len(targets))) as pool:
        results = list(pool.map(lambda t: probe(t, timeout), targets))
    metrics.record_round(results)
    return results


def serve(metrics: Metrics, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/metrics":
                body, status = metrics.render().encode(), 200
                content_type = "text/plain; version=0.0.4"
            elif self.path == "/healthz":
                body, status, content_type = b"ok\n", 200, "text/plain"
            else:
                body, status, content_type = b"not found\n", 404, "text/plain"
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="JSON-RPC prober")
    parser.add_argument("--targets", default="deploy/prober/targets.yml")
    parser.add_argument("--port", type=int, default=9105)
    parser.add_argument("--interval", type=float, default=15.0)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    targets = load_targets(args.targets)
    metrics = Metrics()
    serve(metrics, args.port)
    LOG.info("probing %d endpoints every %ss, metrics on :%d", len(targets), args.interval, args.port)
    while True:
        started = time.monotonic()
        run_round(targets, metrics, args.timeout)
        time.sleep(max(0.0, args.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
