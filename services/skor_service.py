"""Hitung ulang skor akhir (skor sistem + adjustment disetujui) dan simpan ke skor_periode."""
from __future__ import annotations

from collections import defaultdict

from services.umum import sekarang
from summary.adjustment_calc import terapkan_adjustment
from summary.config import konfigurasi_untuk
from summary.scoring import kategori


def total_sistem(rows: list[dict]) -> float:
    return sum(r["skor"] or 0 for r in rows if r["berlaku"] and (r["bobot"] or 0) > 0 and r["komponen"] != "visit")


def hitung_ulang_skor(repo, cfg: dict, periode: str) -> list[str]:
    """Hitung ulang semua manpower di periode. Mengembalikan catatan bila ada adjustment yang
    dibatasi atau tidak berlaku lagi (mis. setelah upload ulang)."""
    rows = defaultdict(list)
    for r in repo.semua("ringkasan_skor", eq={"periode_id": periode}, urut="id"):
        rows[r["id_manpower"]].append(r)
    adjs = defaultdict(list)
    for a in repo.semua("adjustment", eq={"periode_id": periode, "status": "disetujui"}, urut="id"):
        adjs[a["id_manpower"]].append(a)

    hasil, catatan = [], []
    for mp in repo.semua("manpower_periode", eq={"periode_id": periode}):
        idm, cfg_tipe = mp["id_manpower"], konfigurasi_untuk(cfg, mp["tipe"])
        _, akhir, log = terapkan_adjustment(rows[idm], adjs[idm], cfg_tipe)
        for entri in log:
            if not entri["diterapkan"]:
                catatan.append(f"{mp['nama']}: adjustment #{entri['id']} tidak berlaku lagi ({entri['catatan']})")
            elif entri["dibatasi"]:
                catatan.append(f"{mp['nama']}: adjustment #{entri['id']} dibatasi menjadi {entri['koreksi_efektif']} "
                               f"karena temuan sistem berubah")
        hasil.append({"periode_id": periode, "id_manpower": idm, "skor_sistem": round(total_sistem(rows[idm]), 2),
                      "skor_akhir": round(akhir, 2), "kategori": kategori(akhir, cfg_tipe),
                      "dihitung_at": sekarang().isoformat()})
    repo.hapus("skor_periode", periode_id=periode)
    repo.sisip("skor_periode", hasil)
    return catatan
