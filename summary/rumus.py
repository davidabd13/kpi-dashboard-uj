"""Rumus skor satu baris komponen. Dipakai perhitungan sistem DAN hitung ulang adjustment."""
from __future__ import annotations

from . import sp

KUNCI_BOBOT = {
    ("absensi", "keterlambatan"): "absensi_keterlambatan",
    ("absensi", "izin"): "absensi_izin",
    ("price_facing", "kelengkapan"): "price_facing_kelengkapan",
    ("price_facing", "akurasi"): "price_facing_akurasi",
    ("dokumentasi", "total"): "dokumentasi",
    ("promo", "total"): "promo",
    ("expired", "total"): "expired",
}


def pencapaian(rasio: float, batas: float) -> float:
    """Rasio >= batas (mis. 0,95) dianggap 100%."""
    return 1.0 if rasio >= batas - 1e-9 else max(0.0, rasio)


def _persen(a: float, b: float) -> float | None:
    return None if not b else round(100.0 * a / b, 2)


def hitung_baris(komponen: str, sub: str, seharusnya: float, terinput: float,
                 salah: float, cfg: dict, berlaku: bool = True) -> dict:
    """Hitung persen dan skor MENTAH (belum dinormalkan ke 100) satu sub-komponen."""
    bobot = float(cfg["bobot"].get(KUNCI_BOBOT[(komponen, sub)], 0) or 0)
    a = cfg["aturan"]
    seharusnya, terinput, salah = float(seharusnya or 0), float(terinput or 0), float(salah or 0)

    if komponen == "absensi" and sub == "keterlambatan":
        persen = _persen(salah, seharusnya)
        lebih = max(0.0, salah - a["toleransi_terlambat"])
        skor = max(0.0, bobot - a["pengurangan_per_terlambat"] * lebih)
    elif komponen == "absensi":
        persen = _persen(salah, seharusnya)
        skor = max(0.0, bobot - a["pengurangan_per_izin_tanpa_keterangan"] * salah)
    elif sub == "akurasi":
        rasio_salah = (salah / seharusnya) if seharusnya else 1.0
        persen = _persen(salah, seharusnya) if seharusnya else 100.0
        skor = bobot * max(0.0, 1.0 - rasio_salah / a["batas_salah_price_facing"])
    else:
        rasio = (terinput / seharusnya) if seharusnya else 0.0
        persen = _persen(terinput, seharusnya)
        skor = bobot * pencapaian(rasio, a["batas_pencapaian_penuh"])

    aktif = bool(berlaku) and bobot > 0
    a = sp.aturan(cfg, komponen, sub)
    if a and a.get("hangus") and sp.kena(cfg, komponen, sub, sp.pelanggaran(komponen, sub, seharusnya, terinput, salah)):
        skor = 0.0                                     # SP dengan nilai hangus (bawaan: promo melewati toleransi)
    return {
        "komponen": komponen, "sub_komponen": sub,
        "jumlah_seharusnya": seharusnya, "jumlah_terinput": terinput, "jumlah_salah": salah,
        "persen": persen, "skor": skor if aktif else 0.0, "bobot": bobot, "berlaku": aktif,
    }
