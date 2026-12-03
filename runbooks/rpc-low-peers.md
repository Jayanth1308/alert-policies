# RPCLowPeers (ticket)

**Meaning:** `net_peerCount` is below the chain's floor for 15 minutes. Low peers usually come before head lag.

1. Check the P2P port is reachable (firewall rules, security groups, NAT).
2. Check the client's max-peers setting and bootnodes after config changes.
3. Chains whose nodes follow a sequencer report few peers by design. For those, `min_peers` is 0 and this alert is not generated.
