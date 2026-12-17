"""Write every published number to JSON so the report, README and dashboard quote one source."""
from __future__ import annotations

import json

import numpy as np

from pss import config


def _plain(value):
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if np.isnan(value) else round(float(value), 4)
    return value


def save_json(results: dict, name: str) -> None:
    config.RESULTS.mkdir(parents=True, exist_ok=True)
    (config.RESULTS / f"{name}.json").write_text(json.dumps(_plain(results), indent=2) + "\n")


def load_json(name: str) -> dict:
    return json.loads((config.RESULTS / f"{name}.json").read_text())
