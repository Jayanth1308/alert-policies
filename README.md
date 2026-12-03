# Alert policies for multi-chain RPC

Per-chain alert thresholds, a JSON-RPC prober, and Alertmanager routing for a fleet of blockchain RPC endpoints, so the page goes to a real incident and names the endpoint that is failing.

> **About this repo.** This is a public, runnable example of how I approach RPC alerting. It is not the production configuration I run at work, which stays private. Endpoints in the demo are mock nodes, and nothing here reports real production numbers.

## The problem it solves

A fleet with several chains behind load balancers tends to start with one set of health checks for every chain. That fails in two ways:

- **One threshold, very different meanings.** "3 blocks behind" is about 36 seconds stale on Ethereum (12 s blocks) and under a second on Arbitrum (0.25 s blocks). The same number either pages all night on one chain or never fires on the other.
- **Every symptom pages.** When one node dies, its latency, lag, error-ratio, peer and syncing checks all fire too. When a whole chain degrades, every endpoint pages separately. On-call time goes to reading duplicates.

## How it works

```
mock or real RPC nodes ──JSON-RPC──▶ prober (:9105/metrics) ──▶ Prometheus ──rules──▶ Alertmanager ──▶ pager / tickets
                                                                     │
catalog/chains.yaml ──rpc_alerts.compile──▶ generated/*.rules.yml ───┘           Grafana "RPC fleet" dashboard
```

| Piece | What it does |
|---|---|
| [`catalog/chains.yaml`](catalog/chains.yaml) | One entry per chain: block time, head-lag threshold in blocks, p95 latency, error ratio, minimum peers, minimum healthy endpoints. |
| [`rpc_alerts/`](rpc_alerts/) | Validates the catalog (unknown keys, bad durations and out-of-range numbers fail CI) and compiles it into one Prometheus rule group per chain. |
| [`prober/rpc_prober.py`](prober/rpc_prober.py) | Calls `eth_blockNumber`, `eth_syncing` and `net_peerCount` on every endpoint, measures latency, and computes **head lag against the best endpoint of the same chain**, so a node that is up but serving stale blocks still shows. |
| [`deploy/alertmanager/alertmanager.yml`](deploy/alertmanager/alertmanager.yml) | Severity routing, grouping per chain, and inhibition rules. |
| [`runbooks/`](runbooks/) | One page per alert. Every rule links to its runbook. |
| [`deploy/grafana/dashboards/rpc-fleet.json`](deploy/grafana/dashboards/rpc-fleet.json) | Healthy endpoints, worst lag, firing alerts, and per-endpoint lag, latency, errors, peers and sync. |

### Where the noise goes

1. **Severity follows user impact.** Only `RPCChainCapacityLow` pages: the chain has fewer healthy endpoints than the load balancer needs. A single bad endpoint behind the balancer opens a ticket.
2. **Grouping.** One notification per chain and alert, not one per endpoint.
3. **Inhibition.** `RPCEndpointDown` suppresses that endpoint's latency, lag, error, peer and syncing alerts. `RPCNodeSyncing` suppresses its lag alert. A chain-level page suppresses that chain's endpoint tickets.

### Alerts

| Alert | Severity | Fires when |
|---|---|---|
| `RPCChainCapacityLow` | page | healthy endpoints < `min_healthy_endpoints` for 2m |
| `RPCEndpointDown` | ticket | probe failing for 2m |
| `RPCHeadLag` | ticket | blocks behind best endpoint > `max_head_lag_blocks` for 5m |
| `RPCHighLatency` | ticket | p95 latency > `latency_p95_seconds` for 10m |
| `RPCHighErrorRatio` | ticket | error ratio > `max_error_ratio` for 10m |
| `RPCNodeSyncing` | ticket | `eth_syncing` not false for 10m |
| `RPCLowPeers` | ticket | peers < `min_peers` for 15m (skipped when `min_peers` is 0) |

## Run the demo

Needs Docker.

```bash
docker compose up --build
```

- Grafana: http://localhost:3000, dashboard **RPC / RPC fleet**
- Prometheus: http://localhost:9090/alerts
- Alertmanager: http://localhost:9093
- Notifications: `docker compose logs -f alert-sink`

Break things and watch which receiver gets what:

```bash
# One Ethereum node falls 10 blocks behind: one ticket (RPCHeadLag) after 5 minutes.
curl -X POST 'localhost:8546/admin?lag_blocks=10'

# The same 10 blocks on Arbitrum is ~2.5 s. Nothing fires.
curl -X POST 'localhost:8646/admin?lag_blocks=10'

# Kill a second and third Ethereum node: the chain drops below 2 healthy endpoints and pages.
# The endpoint tickets for that chain are inhibited while the page fires.
curl -X POST 'localhost:8545/admin?down=1'
curl -X POST 'localhost:8547/admin?down=1'

# Recover
for p in 8545 8546 8547 8646; do curl -sX POST "localhost:$p/admin?down=0&lag_blocks=0" >/dev/null; done
```

To probe real endpoints instead, edit [`deploy/prober/targets.yml`](deploy/prober/targets.yml).

## Change a threshold

```bash
pip install -r requirements.txt
$EDITOR catalog/chains.yaml
python -m rpc_alerts.compile catalog/chains.yaml -o generated/rpc-alerts.rules.yml
python -m unittest discover -s tests -t .
```

CI fails if the generated rules are out of date with the catalog.

## Tests and CI

- **Python:** catalog validation, compiler output (scoping, severity, per-chain thresholds), and the prober against in-process mock nodes (healthy, lagging, syncing, down).
- **Rule unit tests** ([`tests/promtool/`](tests/promtool/rpc-alerts.test.yml)) with `promtool test rules`:
  - the same 10-block lag fires on Ethereum and not on Arbitrum;
  - one endpoint down opens a ticket and does not page;
  - two of three down pages;
  - a one-minute blip does not alert.
- **Config checks:** `promtool check rules`, `amtool check-config`, an `amtool config routes test` for each severity, and `docker compose build`.

## Adding a chain

Add an entry to `catalog/chains.yaml` with its block time. Set `max_head_lag_blocks` from how many seconds of staleness your clients can accept, not from another chain's number. Add its endpoints to `deploy/prober/targets.yml`, then regenerate.
