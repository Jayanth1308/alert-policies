# RPCEndpointDown (ticket)

**Meaning:** `eth_blockNumber` has failed on this endpoint for 2 minutes. The chain still has enough healthy endpoints, so this is a ticket.

1. Confirm the load balancer has taken it out of rotation (health check failing, no traffic).
2. Check the client process and host: `systemctl status`, disk space (full disks are the most common cause), memory, and recent restarts.
3. Check the client logs for database corruption or a crash loop after an upgrade.
4. Bring it back, let it catch up, and watch `RPCHeadLag` clear before returning it to the pool.

Latency, lag, error-ratio, peer and syncing alerts for this endpoint are inhibited while it is down.
