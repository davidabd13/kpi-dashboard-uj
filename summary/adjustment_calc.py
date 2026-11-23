"""Hitung ulang skor setelah adjustment disetujui. Skor sistem tidak pernah diubah;
fungsi ini hanya membuat salinan hasil koreksi jumlah."""
from __future__ import annotations

from . import rumus

KOMPONEN_KOREKSI_SALAH = {("absensi", "keterlambatan"), ("absensi", "izin"), ("price_facing", "akurasi")}


def _foto(r: dict) -> dict:
    return {"jumlah": r["jumlah_salah"] if (r["komponen"], r["sub_komponen"]) in KOMPONEN_KOREKSI_SALAH else r["jumlah_terinput"],
            "persen": r["persen"], "skor": r["skor"]}


def terapkan_adjustment(rows: list[dict], adjustments: list[dict], cfg_tipe: dict) -> tuple[list[dict], float, list[dict]]:
    """rows: baris ringkasan_skor (dict) satu manpower, `skor`/`bobot` sudah efektif.
    adjustments: yang berstatus disetujui (komponen, sub_komponen, koreksi_jumlah, id).
    Hasil: (baris baru, skor akhir, log sebelum/sesudah per adjustment)."""
    state = {(r["komponen"], r["sub_komponen"]): dict(r) for r in rows}
    log = []
    for adj in sorted(adjustments, key=lambda a: a.get("id", 0)):
        kunci = (adj["komponen"], adj.get("sub_komponen", "total"))
        r = state.get(kunci)
        if r is None or not r["berlaku"] or r["bobot"] <= 0:
            log.append({"id": adj.get("id"), "diterapkan": False, "catatan": "Komponen tidak berlaku untuk manpower ini"})
            continue
        dasar = float(cfg_tipe["bobot"][rumus.KUNCI_BOBOT[kunci]])
        skala = r["bobot"] / dasar
        sebelum = _foto(r)
        koreksi = int(adj["koreksi_jumlah"])
        if kunci in KOMPONEN_KOREKSI_SALAH:
            efektif = min(koreksi, r["jumlah_salah"])
            r["jumlah_salah"] -= efektif
            if kunci == ("absensi", "izin"):
                r["jumlah_terinput"] = max(0.0, r["jumlah_seharusnya"] - r["jumlah_salah"])
        else:
            efektif = min(koreksi, r["jumlah_seharusnya"] - r["jumlah_terinput"])
            r["jumlah_terinput"] += efektif
        baru = rumus.hitung_baris(kunci[0], kunci[1], r["jumlah_seharusnya"], r["jumlah_terinput"],
                                  r["jumlah_salah"], cfg_tipe, True)
        r["persen"], r["skor"] = baru["persen"], baru["skor"] * skala
        log.append({"id": adj.get("id"), "diterapkan": True, "koreksi_efektif": efektif,
                    "dibatasi": efektif < koreksi, "sebelum": sebelum, "sesudah": _foto(r)})
    skor_akhir = sum(r["skor"] for r in state.values() if r["berlaku"] and r["bobot"] > 0 and r["komponen"] != "visit")
    return list(state.values()), skor_akhir, log
