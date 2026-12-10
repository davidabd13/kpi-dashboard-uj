"""Komponen Absensi: keterlambatan (standar per shift) + izin/ketidakhadiran tanpa keterangan.

Standar jam masuk (config `shift`, bisa diubah di menu Pengaturan):
- Jadwal shift hari itu diisi TL: pagi / siang / mobile / libur. Terlambat bila check-in PERTAMA hari itu melewati
  batas shift. Datang lebih awal dari rentang tidak masalah (sebelum 06:00 hanya dicatat sebagai jam janggal).
- Tanpa jadwal: MD memakai aturan mobile. SPG dengan 2 toko atau lebih pada hari itu memakai aturan mobile.
  SPG 1 toko (stay): sampai batas pagi = normal; di rentang siang = normal; lewat batas siang = terlambat; di antaranya
  tidak bisa dipastikan shift-nya, hanya dicatat "perlu penjelasan" (isi jadwal shift agar dinilai tegas).
- Libur: tidak dinilai terlambat, dan hari itu tidak dihitung "tanpa info".
"""
from __future__ import annotations

import datetime as dt

from . import rumus
from .konteks import Konteks, detail
from .util import ke_bool, ke_jam, kelas_status, teks

STANDAR_DEFAULT = {
    "pagi": {"awal": "06:00", "batas": "09:00"},
    "siang": {"awal": "13:00", "batas": "14:30"},
    "mobile": {"awal": "06:00", "batas": "09:00"},
}


def standar_shift(cfg: dict) -> dict:
    """{'pagi': {'awal': time, 'batas': time}, ...} dari config (nilai yang kosong memakai bawaan)."""
    hasil = {}
    for nama, dasar in STANDAR_DEFAULT.items():
        isi = {**dasar, **((cfg.get("shift") or {}).get(nama) or {})}
        hasil[nama] = {"awal": ke_jam(isi["awal"]) or ke_jam(dasar["awal"]), "batas": ke_jam(isi["batas"]) or ke_jam(dasar["batas"])}
    return hasil


def _menilai(k: Konteks, std: dict, shift: str | None, jam: dt.time, n_toko: int) -> tuple[bool, str, dt.time | None]:
    """(terlambat, keterangan, batas). batas None = tidak dinilai / perlu penjelasan."""
    if shift == "libur":
        return False, "", None
    if shift in ("pagi", "siang", "mobile"):
        batas = std[shift]["batas"]
        return jam > batas, f"shift {shift}", batas
    if k.tipe != "SPG" or n_toko >= 2:                       # MD, atau SPG yang keliling toko = aturan mobile
        batas = std["mobile"]["batas"]
        return jam > batas, "aturan MD/mobile", batas
    pagi, siang = std["pagi"], std["siang"]                  # SPG 1 toko tanpa jadwal
    if jam <= pagi["batas"] or siang["awal"] <= jam <= siang["batas"]:
        return False, "", None
    if jam > siang["batas"]:
        return True, "SPG tanpa jadwal, lewat rentang siang", siang["batas"]
    return False, "PENJELASAN", None


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    cfg, rincian = k.cfg, []
    janggal_sebelum = ke_jam(cfg.get("jam_masuk_janggal_sebelum", "06:00")) or dt.time(6, 0)
    std = standar_shift(cfg)
    toko_per_hari: dict = {}
    for r in k.itinerary.itertuples(index=False):
        toko_per_hari.setdefault(r.tanggal, set()).add(teks(r.kode_toko))

    # Satu baris per tanggal: utamakan status hadir, lalu jam masuk paling awal.
    harian: dict = {}
    for r in k.absensi.itertuples(index=False):
        kelas = kelas_status(r.status, cfg)
        jam = ke_jam(getattr(r, "jam_masuk", None)) or dt.time(23, 59, 59)
        kunci = (0 if kelas == "hadir" else 1, jam)
        if r.tanggal not in harian or kunci < harian[r.tanggal]["kunci"]:
            harian[r.tanggal] = {"kunci": kunci, "kelas": kelas, "r": r}

    # --- Keterlambatan ---
    hari_hadir = terlambat = 0
    for tgl in sorted(harian):
        h = harian[tgl]
        if h["kelas"] != "hadir":
            continue
        hari_hadir += 1
        r, jam = h["r"], ke_jam(getattr(h["r"], "jam_masuk", None))
        if jam is None:                                      # tanpa jam masuk: pakai penanda terlambat bila ada
            if ke_bool(getattr(r, "terlambat", None)):
                terlambat += 1
                rincian.append(detail(k, "absensi", "terlambat", tanggal=tgl, ket="Ditandai terlambat"))
            continue
        if jam < janggal_sebelum:                            # hanya catatan, tidak mengurangi skor
            rincian.append(detail(k, "absensi", "jam_masuk_janggal", tanggal=tgl,
                                  ket=f"Check-in pertama {jam:%H:%M}, di luar jam normal (sebelum {janggal_sebelum:%H:%M}); hanya catatan"))
        telat, ket, batas = _menilai(k, std, k.jadwal.get(tgl), jam, len(toko_per_hari.get(tgl, ())))
        if telat:
            terlambat += 1
            rincian.append(detail(k, "absensi", "terlambat", tanggal=tgl, ket=f"Masuk {jam:%H:%M} (batas {batas:%H:%M}, {ket})"))
        elif ket == "PENJELASAN":
            rincian.append(detail(k, "absensi", "jam_masuk_perlu_penjelasan", tanggal=tgl, ket=(
                f"Masuk {jam:%H:%M}, di luar rentang pagi (sampai {std['pagi']['batas']:%H:%M}) dan siang "
                f"({std['siang']['awal']:%H:%M}-{std['siang']['batas']:%H:%M}); isi jadwal shift agar dinilai tegas")))

    # --- Izin / ketidakhadiran tanpa keterangan ---
    tgl_itin = set(k.itinerary["tanggal"])
    tgl_visit = set(k.visit["tanggal"])
    tanpa_ket: dict = {}
    for tgl, h in harian.items():
        ket = teks(getattr(h["r"], "keterangan", None))
        if h["kelas"] == "alpha":
            tanpa_ket[tgl] = ("alpha", "Alpha")
        elif h["kelas"] == "izin" and not ket:
            tanpa_ket[tgl] = ("izin_tanpa_keterangan", "Izin tanpa keterangan")
    for tgl in tgl_itin:
        if k.jadwal.get(tgl) == "libur":                     # libur menurut jadwal shift: tidak wajib ada visit
            continue
        if tgl not in harian and tgl not in tgl_visit and tgl not in tanpa_ket:
            tanpa_ket[tgl] = ("tanpa_info_itinerary", "Ada di itinerary, tidak ada visit maupun absensi")
    for tgl in sorted(tanpa_ket):
        jenis, ket = tanpa_ket[tgl]
        rincian.append(detail(k, "absensi", jenis, tanggal=tgl, ket=ket))

    seharusnya = len({t for t in tgl_itin if k.jadwal.get(t) != "libur"}) or len(harian)
    n = len(tanpa_ket)
    baris = [
        rumus.hitung_baris("absensi", "keterlambatan", hari_hadir, hari_hadir, terlambat, cfg),
        rumus.hitung_baris("absensi", "izin", seharusnya, max(0, seharusnya - n), n, cfg),
    ]
    return baris, rincian
