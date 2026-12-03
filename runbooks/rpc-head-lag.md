# RPCHeadLag (ticket)

**Meaning:** this endpoint is more blocks behind the best endpoint of the same chain than the chain's threshold (Ethereum 3 blocks ≈ 36 s, Arbitrum 120 blocks ≈ 30 s). It answers, but with stale state.

1. Take it out of the load balancer if it is not already. Stale reads are worse than fewer endpoints for most clients.
2. Compare peer count and disk I/O with a healthy node. Lag usually means slow disk, too few peers, or a node still catching up after restart.
3. If every endpoint on the chain lags against a public explorer too, it is the chain or the sequencer, not the node.

The lag is measured against the best endpoint in the same probe round, so one fast node can make the others look behind. That is intended.
