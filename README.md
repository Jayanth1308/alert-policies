# Alert policies

Prometheus alert rules generated per service. The edge API and the worker do not share a threshold. A page names the service that is actually failing.

`policies/catalog.yaml` is the source. `compile.py` writes the rules.

```bash
python policies/compile.py policies/catalog.yaml
python -m unittest discover -s policies
```

Load the rendered rules into Prometheus next to the existing scrape config. Error ratio and p95 latency each wait out their `for` window before they open a ticket.
