#!/usr/bin/env python3
"""Compile a service catalog into Prometheus alert rules.

A shared threshold across services is how a page becomes noise.
Each service keeps its own error ratio and latency.
"""

from __future__ import annotations

import sys
from pathlib import Path


def load_catalog(text: str) -> list[dict]:
    services: list[dict] = []
    current: dict | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("- name:"):
            current = {"name": line.split(":", 1)[1].strip()}
            services.append(current)
            continue
        if not current or ":" not in line or line.startswith("services:"):
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        if key in {"error_ratio", "latency_p95_seconds"}:
            current[key] = float(value)
        else:
            current[key] = value
    return services


def rules_for(services: list[dict]) -> str:
    blocks = [
        "groups:",
        "  - name: service-policies",
        "    rules:",
    ]
    for service in services:
        name = service["name"]
        ratio = service["error_ratio"]
        latency = service["latency_p95_seconds"]
        pending = service["for"]
        blocks.append(
            f"""      - alert: HighErrorRatio
        expr: |
          sum(rate(http_requests_total{{service="{name}",status=~"5.."}}[5m]))
          /
          sum(rate(http_requests_total{{service="{name}"}}[5m]))
          > {ratio}
        for: {pending}
        labels:
          severity: ticket
          service: {name}
        annotations:
          summary: {name} error ratio is above {ratio}
      - alert: HighLatency
        expr: |
          histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{service="{name}"}}[5m])))
          > {latency}
        for: {pending}
        labels:
          severity: ticket
          service: {name}
        annotations:
          summary: {name} p95 latency is above {latency}s"""
        )
    return "\n".join(blocks) + "\n"


def main() -> None:
    services = load_catalog(Path(sys.argv[1]).read_text())
    sys.stdout.write(rules_for(services))


if __name__ == "__main__":
    main()
