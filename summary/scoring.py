"""Gabung skor komponen: bobot dibagi ulang bila ada yang tidak berlaku, lalu kategori."""
from __future__ import annotations


def gabung_skor(baris: list[dict]) -> float:
    """Ubah skor mentah menjadi skor efektif (total 100). Mengubah `baris` di tempat.

    Komponen tidak berlaku (bobot 0 / tidak ada penyebut) dikeluarkan dan bobotnya
    dibagi proporsional ke komponen lain, bukan dihitung 0.
    """
    aktif = [b for b in baris if b["komponen"] != "visit" and b["berlaku"] and b["bobot"] > 0]
    total = sum(b["bobot"] for b in aktif)
    skala = 100.0 / total if total else 0.0
    ids = {id(b) for b in aktif}
    for b in baris:
        if id(b) in ids:
            b["skor"] *= skala
            b["bobot"] *= skala
        else:
            b["skor"], b["bobot"], b["berlaku"] = 0.0, 0.0, False
    return sum(b["skor"] for b in aktif)


def kategori(skor: float, cfg: dict) -> str:
    for k in sorted(cfg["kategori_skor"], key=lambda x: -x["min"]):
        if skor >= k["min"]:
            return k["nama"]
    return cfg["kategori_skor"][-1]["nama"]
