"""Tanda SP (Surat Peringatan) per bulan: pelanggaran per komponen yang melewati batas toleransi.

Batas diatur admin di Pengaturan > Aturan skor (config `sp`). Pelanggaran dihitung dari angka SETELAH adjustment disetujui.
SP pada dasarnya hanya tanda; komponen dengan `hangus: true` (bawaan: promo) juga kehilangan seluruh nilainya bulan itu.
Izin/tanpa keterangan tidak memicu SP. Komponen yang tidak dinilai (file tidak diunggah / tidak ada kewajiban) tidak memicu SP.
"""
from __future__ import annotations

KOREKSI_SALAH = {("absensi", "keterlambatan"), ("absensi", "izin"), ("price_facing", "akurasi")}
ATURAN = {   # (komponen, sub) -> (kunci config, nama tampilan, satuan)
    ("absensi", "keterlambatan"): ("absensi_keterlambatan", "Terlambat", "kali"),
    ("price_facing", "kelengkapan"): ("price_facing_kelengkapan", "P&F tidak diinput", "toko"),
    ("price_facing", "akurasi"): ("price_facing_akurasi", "P&F salah", "item"),
    ("dokumentasi", "total"): ("dokumentasi", "Dokumentasi kurang", ""),
    ("promo", "total"): ("promo", "Promo tidak dikerjakan", "kali"),
    ("expired", "total"): ("expired", "Expired tidak diinput", "toko"),
}
BAWAAN = {"absensi_keterlambatan": {"aktif": True, "batas": 3, "hangus": False},
          "price_facing_kelengkapan": {"aktif": True, "batas": 0, "hangus": False},
          "price_facing_akurasi": {"aktif": True, "batas": 50, "hangus": False},
          "dokumentasi": {"aktif": True, "batas": 0, "hangus": False},
          "promo": {"aktif": True, "batas": 2, "hangus": True},
          "expired": {"aktif": True, "batas": 0, "hangus": False}}


def pelanggaran(komponen: str, sub: str, seharusnya, terinput, salah) -> float:
    """Jumlah salah/kurang satu sub-komponen (dasar SP dan total kesalahan)."""
    if (komponen, sub) in KOREKSI_SALAH:
        return float(salah or 0)
    return max(0.0, float(seharusnya or 0) - float(terinput or 0))


def aturan(cfg: dict, komponen: str, sub: str) -> dict | None:
    """Aturan SP efektif untuk satu sub-komponen, atau None bila tidak memicu SP."""
    if (komponen, sub) not in ATURAN:
        return None
    kunci = ATURAN[(komponen, sub)][0]
    a = {**BAWAAN[kunci], **((cfg.get("sp") or {}).get(kunci) or {})}
    return a if a.get("aktif", True) else None


def kena(cfg: dict, komponen: str, sub: str, jumlah: float) -> bool:
    a = aturan(cfg, komponen, sub)
    return a is not None and jumlah > float(a["batas"])


def daftar(rows: list[dict], cfg: dict) -> list[dict]:
    """Pelanggaran yang memicu SP dari baris ringkasan satu manpower (sudah setelah adjustment)."""
    hasil = []
    for r in rows:
        kunci = (r["komponen"], r["sub_komponen"])
        if not r.get("berlaku") or kunci not in ATURAN:
            continue
        n = pelanggaran(*kunci, r["jumlah_seharusnya"], r["jumlah_terinput"], r["jumlah_salah"])
        if kena(cfg, *kunci, n):
            a = aturan(cfg, *kunci)
            hasil.append({"komponen": kunci[0], "sub_komponen": kunci[1], "nama": ATURAN[kunci][1], "jumlah": n,
                          "batas": float(a["batas"]), "hangus": bool(a["hangus"])})
    return hasil


def teks(langgar: list[dict]) -> str:
    """'Promo tidak dikerjakan 5 (batas 2, nilai hangus); Expired tidak diinput 3 (batas 0)'."""
    return "; ".join(f"{x['nama']} {x['jumlah']:g} (batas {x['batas']:g}{', nilai hangus' if x['hangus'] else ''})" for x in langgar)
