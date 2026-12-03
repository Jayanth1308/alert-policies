# RPCNodeSyncing (ticket)

**Meaning:** `eth_syncing` has not returned `false` for 10 minutes.

1. Keep the node out of the load balancer until it reports synced.
2. Watch `rpc_head_lag_blocks` fall. If it does not move, check peers and disk throughput.
3. A node that keeps falling back into syncing after restarts may need a fresh snapshot.

`RPCHeadLag` for this endpoint is inhibited while it is syncing.
