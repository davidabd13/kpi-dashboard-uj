"""Komponen Absensi: keterlambatan + izin/ketidakhadiran tanpa keterangan."""
from __future__ import annotations

import datetime as dt

from . import rumus
from .konteks import Konteks, detail
from .util import ke_bool, ke_jam, kelas_status, teks


def _batas(k: Konteks, r) -> dt.time:
    if k.jam_batas is not None:                       # diatur di master (SPG: oleh TL)
        return k.jam_batas
    jadwal = ke_jam(getattr(r, "jam_jadwal", None))   # jam jadwal dari file absensi
    if jadwal is not None:
        return jadwal
    return ke_jam(k.cfg["jam_batas_default"].get(k.tipe, "09:00"))


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    cfg, rincian = k.cfg, []
    janggal_sebelum = ke_jam(cfg.get("jam_masuk_janggal_sebelum", "06:00")) or dt.time(6, 0)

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
        r = h["r"]
        batas, jam = _batas(k, r), ke_jam(getattr(r, "jam_masuk", None))
        if jam is not None and jam < janggal_sebelum:      # hanya catatan, tidak mengurangi skor
            rincian.append(detail(k, "absensi", "jam_masuk_janggal", tanggal=tgl,
                                  ket=f"Check-in pertama {jam:%H:%M}, di luar jam normal (sebelum {janggal_sebelum:%H:%M}); hanya catatan"))
        if jam is not None:
            telat = jam > batas
        else:
            telat = bool(ke_bool(getattr(r, "terlambat", None)))
        if telat:
            terlambat += 1
            ket = f"Masuk {jam:%H:%M} (batas {batas:%H:%M})" if jam else "Ditandai terlambat"
            rincian.append(detail(k, "absensi", "terlambat", tanggal=tgl, ket=ket))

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
