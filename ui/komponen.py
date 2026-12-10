"""Komponen tampilan bersama: pilih periode, teks ringkas komponen, format angka."""
from __future__ import annotations

import streamlit as st

from ui import ingat

NAMA_KOMPONEN = {
    ("absensi", "keterlambatan"): "Absensi: Keterlambatan",
    ("absensi", "izin"): "Absensi: Izin/ketidakhadiran",
    ("price_facing", "kelengkapan"): "Price & Facing: Kelengkapan",
    ("price_facing", "akurasi"): "Price & Facing: Akurasi",
    ("dokumentasi", "total"): "Dokumentasi Sewa",
    ("promo", "total"): "Promo Own",
    ("expired", "total"): "Expired Date",
    ("visit", "total"): "Realisasi Visit (informasi)",
}
URUTAN_KATEGORI = ["Sangat baik", "Baik", "Cukup", "Perlu pembinaan"]


def label_manpower(id_manpower: str, nama: str) -> str:
    """Tampilan pilihan manpower. ID sekarang = nama SPG-MD huruf besar, jadi tidak perlu ditulis dua kali."""
    return nama if str(id_manpower).strip().upper() == str(nama).strip().upper() else f"{id_manpower} - {nama}"


def ringkas_rincian(rincian, maks: int = 4) -> str:
    """Ringkasan temuan yang dikoreksi, mis. 'HERO X; INDOMARET Y (2026-11-19) +2 lagi'."""
    if not isinstance(rincian, list) or not rincian:
        return ""
    bagian = []
    for r in rincian[:maks]:
        teks = r.get("kode_toko") or r.get("keterangan") or r.get("jenis_temuan") or "-"
        bagian.append(f"{teks} ({str(r['tanggal'])[:10]})" if r.get("tanggal") else str(teks))
    sisa = len(rincian) - maks
    return "; ".join(bagian) + (f" +{sisa} lagi" if sisa > 0 else "")


def label_temuan(t: dict) -> str:
    """Satu temuan sebagai teks pilihan dropdown."""
    return " | ".join(str(x)[:10] if i == 1 else str(x) for i, x in enumerate(
        [t.get("kode_toko") or "", t.get("tanggal") or "", t.get("keterangan") or ""]) if x)


def fmt(x, desimal: int = 1) -> str:
    """Format angka gaya Indonesia (koma desimal). Angka bulat tanpa desimal."""
    if x is None or x != x:
        return "-"
    x = float(x)
    teks = f"{x:.0f}" if x == int(x) else f"{x:.{desimal}f}"
    return teks.replace(".", ",")


def nama_komponen(r: dict) -> str:
    return NAMA_KOMPONEN.get((r["komponen"], r["sub_komponen"]), f"{r['komponen']} {r['sub_komponen']}")


def teks_ringkas(r: dict) -> str:
    """Jumlah + persentase, mis. '3 salah dari 28 = 10,7%'."""
    s, t, x, p = r["jumlah_seharusnya"] or 0, r["jumlah_terinput"] or 0, r["jumlah_salah"] or 0, r["persen"]
    pt = f" = {fmt(p)}%" if p is not None else ""
    kunci = (r["komponen"], r["sub_komponen"])
    if not r["berlaku"] and r["komponen"] != "visit":
        return "Tidak berlaku (bobot dibagi ke komponen lain)"
    if kunci == ("absensi", "keterlambatan"):
        return f"{fmt(x)} terlambat dari {fmt(s)} hari hadir{pt}"
    if kunci == ("absensi", "izin"):
        return f"{fmt(x)} hari tanpa keterangan dari {fmt(s)} hari kerja{pt}"
    if kunci == ("price_facing", "kelengkapan"):
        return f"{fmt(t)} terinput, {fmt(s - t)} tidak terinput dari {fmt(s)} toko mandatory{pt}"
    if kunci == ("price_facing", "akurasi"):
        return f"{fmt(x)} salah dari {fmt(s)}{pt}"
    if r["komponen"] == "visit":
        return f"{fmt(t)} terealisasi dari {fmt(s)} rencana{pt}"
    return f"{fmt(t)} terinput dari {fmt(s)}{pt}"


def pilih_periode(daftar: list[dict], key: str, hanya_terbuka: bool = False, label: str = "Periode") -> str | None:
    pilihan = [p["id"] for p in daftar if not hanya_terbuka or p["status"] == "terbuka"]
    if not pilihan:
        st.info("Belum ada data periode. Admin perlu mengunggah data terlebih dahulu di menu Update Data.")
        return None
    status = {p["id"]: p["status"] for p in daftar}
    return ingat.selectbox(label, pilihan, "periode", key,
                           format_func=lambda x: f"{x}  ({'ditutup' if status[x] == 'closing' else 'terbuka'})")
