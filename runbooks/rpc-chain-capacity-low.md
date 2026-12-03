# RPCChainCapacityLow (page)

**Meaning:** fewer healthy RPC endpoints for this chain than `min_healthy_endpoints`. Users of the load balancer are getting errors or timeouts now.

**First five minutes**
1. Open the **RPC fleet** dashboard, filter to the chain. Which endpoints are down, and since when?
2. If the endpoints share a provider or region, check that provider's status page before touching nodes.
3. Restore capacity first: bring a standby node into the pool or shift traffic to a healthy region. Diagnose after.

**Then**
- Work the individual `RPCEndpointDown` tickets (they are inhibited while this page fires, so check Alertmanager directly).
- If several nodes fell behind at once, suspect the upstream: a chain halt, a hard fork the client version does not support, or a shared peer set.

**Close out:** write down what dropped capacity and how long it took to restore. If the floor was hit by planned maintenance, the maintenance plan needs a capacity check.
