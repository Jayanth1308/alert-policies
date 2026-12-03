# RPCHighErrorRatio (ticket)

**Meaning:** more than the chain's error ratio of JSON-RPC calls to this endpoint returned an error or timed out over 10 minutes.

1. Read the error messages in the client logs. Rate limiting, "header not found", and timeouts have different fixes.
2. If errors line up with high latency, treat it as a latency problem first.
3. If the client was upgraded recently, compare with an endpoint still on the old version.
