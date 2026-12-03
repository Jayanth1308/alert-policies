"""Load and validate the chain catalog.

Validation fails loudly: a typo in a threshold should break CI, not silently
ship a rule that never fires.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

DURATION = re.compile(r"^\d+[smh]$")
NAME = re.compile(r"^[a-z][a-z0-9-]*$")

DEFAULT_KEYS = {
    "probe_window",
    "endpoint_down_for",
    "latency_for",
    "error_ratio_for",
    "peers_for",
    "syncing_for",
}

CHAIN_KEYS = {
    "name",
    "block_time_seconds",
    "max_head_lag_blocks",
    "head_lag_for",
    "latency_p95_seconds",
    "max_error_ratio",
    "min_peers",
    "min_healthy_endpoints",
}


class CatalogError(ValueError):
    """The catalog is invalid."""


@dataclass(frozen=True)
class Chain:
    name: str
    block_time_seconds: float
    max_head_lag_blocks: int
    head_lag_for: str
    latency_p95_seconds: float
    max_error_ratio: float
    min_peers: int
    min_healthy_endpoints: int

    @property
    def max_head_lag_seconds(self) -> float:
        return self.max_head_lag_blocks * self.block_time_seconds


@dataclass(frozen=True)
class Catalog:
    probe_window: str
    endpoint_down_for: str
    latency_for: str
    error_ratio_for: str
    peers_for: str
    syncing_for: str
    chains: tuple[Chain, ...]


def _duration(value: object, where: str) -> str:
    if not isinstance(value, str) or not DURATION.match(value):
        raise CatalogError(f"{where}: expected a duration like 5m, got {value!r}")
    return value


def _number(value: object, where: str, *, minimum: float = 0, maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CatalogError(f"{where}: expected a number, got {value!r}")
    if value < minimum or (maximum is not None and value > maximum):
        bounds = f">= {minimum}" if maximum is None else f"between {minimum} and {maximum}"
        raise CatalogError(f"{where}: must be {bounds}, got {value}")
    return float(value)


def _chain(raw: dict, index: int) -> Chain:
    where = f"chains[{index}]"
    if not isinstance(raw, dict):
        raise CatalogError(f"{where}: expected a mapping")
    unknown = set(raw) - CHAIN_KEYS
    missing = CHAIN_KEYS - set(raw)
    if unknown:
        raise CatalogError(f"{where}: unknown keys {sorted(unknown)}")
    if missing:
        raise CatalogError(f"{where}: missing keys {sorted(missing)}")
    name = raw["name"]
    if not isinstance(name, str) or not NAME.match(name):
        raise CatalogError(f"{where}.name: expected a lowercase name, got {name!r}")
    where = f"chain {name}"
    return Chain(
        name=name,
        block_time_seconds=_number(raw["block_time_seconds"], f"{where}.block_time_seconds", minimum=0.01),
        max_head_lag_blocks=int(_number(raw["max_head_lag_blocks"], f"{where}.max_head_lag_blocks", minimum=1)),
        head_lag_for=_duration(raw["head_lag_for"], f"{where}.head_lag_for"),
        latency_p95_seconds=_number(raw["latency_p95_seconds"], f"{where}.latency_p95_seconds", minimum=0.001),
        max_error_ratio=_number(raw["max_error_ratio"], f"{where}.max_error_ratio", minimum=0.0001, maximum=1),
        min_peers=int(_number(raw["min_peers"], f"{where}.min_peers")),
        min_healthy_endpoints=int(_number(raw["min_healthy_endpoints"], f"{where}.min_healthy_endpoints", minimum=1)),
    )


def parse(data: object) -> Catalog:
    if not isinstance(data, dict):
        raise CatalogError("catalog: expected a mapping with 'defaults' and 'chains'")
    defaults = data.get("defaults") or {}
    if set(defaults) != DEFAULT_KEYS:
        raise CatalogError(f"defaults: expected exactly {sorted(DEFAULT_KEYS)}")
    raw_chains = data.get("chains")
    if not isinstance(raw_chains, list) or not raw_chains:
        raise CatalogError("chains: expected a non-empty list")
    chains = tuple(_chain(raw, i) for i, raw in enumerate(raw_chains))
    names = [chain.name for chain in chains]
    if len(names) != len(set(names)):
        raise CatalogError(f"chains: duplicate names in {names}")
    return Catalog(
        chains=chains,
        **{key: _duration(defaults[key], f"defaults.{key}") for key in sorted(DEFAULT_KEYS)},
    )


def load(path: str | Path) -> Catalog:
    return parse(yaml.safe_load(Path(path).read_text()))
