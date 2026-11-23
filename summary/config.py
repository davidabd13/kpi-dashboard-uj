"""Muat konfigurasi KPI dan pemetaan kolom."""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

FOLDER_CONFIG = Path(__file__).resolve().parent.parent / "config"


def _gabung(dasar: dict, timpa: dict) -> dict:
    hasil = copy.deepcopy(dasar)
    for k, v in (timpa or {}).items():
        if isinstance(v, dict) and isinstance(hasil.get(k), dict):
            hasil[k] = _gabung(hasil[k], v)
        else:
            hasil[k] = copy.deepcopy(v)
    return hasil


def _muat(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def muat_default(path: str | Path | None = None) -> dict:
    return _muat(Path(path) if path else FOLDER_CONFIG / "kpi_default.yaml")


def muat_mapping(path: str | Path | None = None) -> dict:
    return _muat(Path(path) if path else FOLDER_CONFIG / "column_mapping.yaml")


def muat_alias(path: str | Path | None = None) -> dict:
    """ACCOUNT -> [awalan nama toko]."""
    p = Path(path) if path else FOLDER_CONFIG / "account_alias.yaml"
    return _muat(p) if p.exists() else {}


def timpa_konfigurasi(cfg: dict, timpa: dict) -> dict:
    """Timpa konfigurasi default dengan pengaturan dari database."""
    return _gabung(cfg, timpa)


def konfigurasi_untuk(cfg: dict, tipe: str) -> dict:
    """Konfigurasi efektif untuk satu tipe manpower (MD MIX / MD MOD / SPG)."""
    dasar = {k: v for k, v in cfg.items() if k != "per_tipe"}
    return _gabung(dasar, (cfg.get("per_tipe") or {}).get(tipe, {}))
