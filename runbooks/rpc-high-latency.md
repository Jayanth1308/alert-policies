# RPCHighLatency (ticket)

**Meaning:** p95 JSON-RPC latency for this endpoint is over the chain's threshold for 10 minutes.

1. Is it one endpoint or all of them? One endpoint points at its host (CPU steal, disk, noisy neighbour). All of them points at load or the upstream.
2. Check request volume on the load balancer. A traffic spike or a heavy method (`eth_getLogs` over wide ranges) shows up here first.
3. Check the client's cache and database metrics before scaling out.
