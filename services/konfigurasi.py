"""Gabungkan konfigurasi default (YAML) dengan pengaturan dari tabel pengaturan_kpi."""
from __future__ import annotations

from summary.config import muat_default, timpa_konfigurasi

PROSES_DEFAULT = {"batas_adjustment_hari": 5, "retensi_detail_bulan": 6}


def muat_cfg(repo) -> dict:
    cfg = muat_default()
    cfg["proses"] = dict(PROSES_DEFAULT)
    for r in repo.semua("pengaturan_kpi"):
        if r["peran"] == "semua":
            cfg = timpa_konfigurasi(cfg, {r["kunci"]: r["nilai"]})
        else:
            cfg = timpa_konfigurasi(cfg, {"per_tipe": {r["peran"]: {r["kunci"]: r["nilai"]}}})
    return cfg


def simpan_pengaturan(repo, user: dict, kunci: str, peran: str, nilai) -> None:
    from services.umum import catat_audit, sekarang, wajib_admin
    wajib_admin(user)
    lama = repo.semua("pengaturan_kpi", eq={"kunci": kunci, "peran": peran})
    repo.upsert("pengaturan_kpi", [{"kunci": kunci, "peran": peran, "nilai": nilai,
                                    "diubah_at": sekarang().isoformat(), "diubah_oleh": user["id"]}], "kunci,peran")
    catat_audit(repo, user, "ubah_pengaturan", "pengaturan_kpi", f"{kunci}/{peran}",
                sebelum=lama[0]["nilai"] if lama else None, sesudah=nilai)
