"""Komponen Absensi: keterlambatan (per toko stay atau mobile) + izin/ketidakhadiran tanpa keterangan.

Yang dinilai adalah check-in PERTAMA hari itu:
- Hari stay (hanya 1 toko di rencana call, semua jabatan): memakai rentang jam masuk toko itu (menu Jadwal Shift).
  Di dalam rentang pagi atau siang = normal; sebelum jam minimal = temuan tersendiri; selain itu = terlambat.
  Keduanya dihitung sampai di-adjust TL. Jam toko belum diisi = belum dinilai, hanya dicatat.
- Hari dengan 2 toko atau lebih, atau di toko bertanda 'bukan toko shift': terlambat bila melewati batas mobile
  (config `shift.mobile.batas`).
"""
from __future__ import annotations

import datetime as dt

from . import rumus
from .konteks import Konteks, detail
from .util import ke_bool, ke_jam, kelas_status, teks

BATAS_MOBILE = "09:00"


def batas_mobile(cfg: dict) -> dt.time:
    return ke_jam(((cfg.get("shift") or {}).get("mobile") or {}).get("batas")) or ke_jam(BATAS_MOBILE)


def rentang_toko(r: dict) -> list[tuple[str, dt.time, dt.time]]:
    """Shift yang jamnya lengkap pada satu baris jam_toko, urut pagi lalu siang: [("pagi", min, max), ...]."""
    hasil = []
    for shift in ("pagi", "siang"):
        awal, akhir = ke_jam(r.get(f"{shift}_min")), ke_jam(r.get(f"{shift}_max"))
        if awal and akhir:
            hasil.append((shift, awal, akhir))
    return hasil


def _nilai_stay(jam: dt.time, rentang: list, toko: str) -> tuple[str, str] | None:
    """(jenis temuan, keterangan) bila check-in di luar rentang jam toko; None bila normal."""
    if any(awal <= jam <= akhir for _, awal, akhir in rentang):
        return None
    jenis = "masuk_sebelum_jam_minimal" if jam < min(awal for _, awal, _ in rentang) else "terlambat"
    isi = ", ".join(f"{s} {a:%H:%M}-{b:%H:%M}" for s, a, b in rentang)
    sebab = "sebelum jam minimal" if jenis != "terlambat" else "di luar jam masuk"
    return jenis, f"Masuk {jam:%H:%M}, {sebab} {toko} ({isi})"


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    cfg, rincian = k.cfg, []
    janggal_sebelum = ke_jam(cfg.get("jam_masuk_janggal_sebelum", "06:00")) or dt.time(6, 0)
    batas = batas_mobile(cfg)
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
        toko = toko_per_hari.get(tgl, set())
        rentang = None
        if len(toko) == 1 and next(iter(toko)) not in k.toko_mobile:   # stay (toko 'bukan toko shift' = aturan mobile)
            nama_toko = next(iter(toko))
            rentang = k.jam_toko.get(nama_toko)
            if rentang:
                temuan = _nilai_stay(jam, rentang, nama_toko)
                if temuan:
                    terlambat += 1
                    rincian.append(detail(k, "absensi", temuan[0], kode_toko=nama_toko, tanggal=tgl, ket=temuan[1]))
            else:
                rincian.append(detail(k, "absensi", "jam_toko_belum_diisi", kode_toko=nama_toko, tanggal=tgl,
                                      ket=f"Masuk {jam:%H:%M}; jam masuk toko belum diisi di Jadwal Shift, belum dinilai"))
        elif jam > batas:
            terlambat += 1
            rincian.append(detail(k, "absensi", "terlambat", tanggal=tgl, ket=f"Masuk {jam:%H:%M} (batas {batas:%H:%M}, mobile)"))
        if not rentang and jam < janggal_sebelum:            # hanya catatan, tidak mengurangi skor
            rincian.append(detail(k, "absensi", "jam_masuk_janggal", tanggal=tgl,
                                  ket=f"Check-in pertama {jam:%H:%M}, di luar jam normal (sebelum {janggal_sebelum:%H:%M}); hanya catatan"))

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
        if tgl not in harian and tgl not in tgl_visit and tgl not in tanpa_ket:
            tanpa_ket[tgl] = ("tanpa_info_itinerary", "Ada di itinerary, tidak ada visit maupun absensi")
    for tgl in sorted(tanpa_ket):
        jenis, ket = tanpa_ket[tgl]
        rincian.append(detail(k, "absensi", jenis, tanggal=tgl, ket=ket))

    seharusnya = len(tgl_itin) or len(harian)
    n = len(tanpa_ket)
    baris = [
        rumus.hitung_baris("absensi", "keterlambatan", hari_hadir, hari_hadir, terlambat, cfg),
        rumus.hitung_baris("absensi", "izin", seharusnya, max(0, seharusnya - n), n, cfg),
    ]
    return baris, rincian
