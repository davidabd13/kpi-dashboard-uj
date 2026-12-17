"""Kolom internal (kanonik) tiap jenis file. Dipakai validator, perhitungan, dan tes."""
from __future__ import annotations

import pandas as pd

KOLOM: dict[str, list[str]] = {
    # --- jenis yang DIUNGGAH admin ---
    "laporan_call": ["tanggal", "regional", "area", "nama", "jabatan", "toko", "actual_call",
                     "check_in", "check_out", "durasi"],
    # --- jenis TURUNAN dari laporan_call (master, itinerary, visit, absensi tidak diunggah terpisah) ---
    "master_manpower": ["id_manpower", "nama", "tipe", "tl", "area", "aktif", "jam_batas_masuk", "tim"],
    "absensi": ["id_manpower", "tanggal", "status", "jam_masuk", "jam_jadwal", "terlambat", "keterangan"],
    "itinerary": ["id_manpower", "tanggal", "kode_toko", "account"],
    "realisasi_visit": ["id_manpower", "tanggal", "kode_toko", "account", "jam_checkin", "jam_checkout"],
    "price_facing": ["id_manpower", "jabatan", "area", "id_outlet", "kode_toko", "jumlah_salah", "jumlah_item"],
    "dokumentasi_sewa": ["id_manpower", "tanggal", "kode_toko", "account", "jenis_display",
                         "id_skp", "ada_foto", "link_foto"],
    "promo_own": ["tanggal", "id_manpower", "kode_toko", "account", "promo", "produk", "status_input"],
    "expired_date": ["id_manpower", "tanggal", "kode_toko", "sku", "tanggal_expired", "qty"],
    "list_skp": ["id_skp", "kode_toko", "account", "area", "id_manpower", "jenis_display",
                 "jumlah_titik", "tanggal_mulai", "tanggal_selesai", "min_dokumentasi", "status"],
    # --- rentang jam masuk per toko stay: dari database (menu Jadwal Shift), tidak diunggah ---
    "jam_toko": ["kode_toko", "pagi_min", "pagi_max", "siang_min", "siang_max", "bukan_shift"],
    "ref_pf_mandatory": ["id_manpower", "jabatan", "area", "id_outlet", "kode_toko"],
    "ref_promo_wajib": ["nomor", "account", "promo", "mekanisme", "tgl_awal", "tgl_akhir", "produk", "brand",
                        "ukuran", "product_line"],
}
# Tipe manpower yang diterima database (check constraint pada tabel manpower)
TIPE_VALID = ("MD MIX", "MD MOD", "SPG")

JENIS_FILE = list(KOLOM)
JENIS_TURUNAN = ["master_manpower", "absensi", "itinerary", "realisasi_visit", "jam_toko"]
JENIS_UPLOAD = [j for j in KOLOM if j not in JENIS_TURUNAN]

# Judul tampilan tiap jenis file (untuk halaman Update Data)
JUDUL: dict[str, str] = {
    "laporan_call": "Laporan target call (itinerary + actual call)",
    "master_manpower": "Master manpower",
    "absensi": "Absensi",
    "itinerary": "Itinerary bulanan",
    "realisasi_visit": "Realisasi visit",
    "price_facing": "Price & facing (hasil admin)",
    "dokumentasi_sewa": "Dokumentasi sewa",
    "promo_own": "Promo own",
    "expired_date": "Expired date",
    "list_skp": "List SKP",
    "ref_pf_mandatory": "Referensi toko mandatory price & facing (per SPG-MD)",
    "ref_promo_wajib": "Master jadwal promo (per account & tanggal)",
}


def kosong_df(jenis: str) -> pd.DataFrame:
    return pd.DataFrame({k: pd.Series(dtype=object) for k in KOLOM[jenis]})


def buat_df(jenis: str, baris: list[dict]) -> pd.DataFrame:
    """Bangun DataFrame dari list dict; kolom yang tidak diisi dilengkapi None."""
    df = pd.DataFrame(baris)
    for k in KOLOM[jenis]:
        if k not in df.columns:
            df[k] = pd.Series([None] * len(df), dtype=object)
    return df[KOLOM[jenis]].reset_index(drop=True)
