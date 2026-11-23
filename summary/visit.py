"""Informasi realisasi visit terhadap itinerary (tidak masuk skor)."""
from __future__ import annotations

from .konteks import Konteks, detail


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    rencana = {(r.tanggal, r.kode_toko) for r in k.itinerary.itertuples(index=False)}
    nyata = {(r.tanggal, r.kode_toko) for r in k.visit.itertuples(index=False)}
    terealisasi = rencana & nyata
    persen = round(100.0 * len(terealisasi) / len(rencana), 2) if rencana else None
    baris = [{
        "komponen": "visit", "sub_komponen": "total",
        "jumlah_seharusnya": len(rencana), "jumlah_terinput": len(terealisasi),
        "jumlah_salah": len(rencana) - len(terealisasi), "persen": persen,
        "skor": 0.0, "bobot": 0.0, "berlaku": False,
    }]
    rincian = [detail(k, "visit", "tidak_ada_visit", kode_toko=t, tanggal=d, ket="Ada di itinerary, tidak ada realisasi visit")
               for d, t in sorted(rencana - nyata, key=lambda x: (x[0], x[1]))]
    return baris, rincian
