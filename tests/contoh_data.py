"""Data contoh sintetis (bukan data asli) untuk tes. Periode 2026-10."""
import datetime as dt

from summary.config import muat_default
from summary.skema import buat_df

PERIODE = "2026-10"
JAM_TOKO_TES = [{"kode_toko": t_, "pagi_min": "06:00", "pagi_max": "11:00" if t_ == "S2" else "09:00", "siang_min": None, "siang_max": None}
                for t_ in ("S1", "S2", "S3", "S4")]


def d(n):
    return dt.date(2026, 10, n)


def t(h, m):
    return dt.time(h, m)


def data_contoh() -> dict:
    master = buat_df("master_manpower", [
        {"id_manpower": "M001", "nama": "Andi", "tipe": "MD MIX", "tl": "TL Jakarta 1", "area": "Jakarta", "aktif": True},
        {"id_manpower": "M002", "nama": "Budi", "tipe": "MD MOD", "tl": "TL Jakarta 2", "area": "Jakarta", "aktif": True},
        {"id_manpower": "M003", "nama": "Citra", "tipe": "SPG", "tl": "TL Outer Island", "area": "Medan",
         "aktif": True},
        {"id_manpower": "M004", "nama": "Dewi", "tipe": "SPG", "tl": "TL Outer Island", "area": "Medan", "aktif": False},
    ])
    absensi = buat_df("absensi", (
        [{"id_manpower": "M001", "tanggal": d(n), "status": "hadir", "jam_masuk": j}
         for n, j in ((5, t(8, 50)), (6, t(8, 50)), (7, t(9, 10)), (8, t(9, 20)))]
        + [{"id_manpower": "M002", "tanggal": d(n), "status": "hadir", "jam_masuk": t(9, 5)} for n in range(5, 10)]
        + [{"id_manpower": "M002", "tanggal": d(12), "status": "izin"}]
        + [{"id_manpower": "M003", "tanggal": d(n), "status": "hadir", "jam_masuk": j}
           for n, j in ((5, t(9, 55)), (6, t(10, 0)), (7, t(10, 1)))]
    ))
    itinerary = buat_df("itinerary", (
        [{"id_manpower": "M001", "tanggal": d(5), "kode_toko": "S1", "account": "ALFA"},
         {"id_manpower": "M001", "tanggal": d(6), "kode_toko": "S2", "account": "IDM"},
         {"id_manpower": "M001", "tanggal": d(7), "kode_toko": "S3", "account": "ALFA"},
         {"id_manpower": "M001", "tanggal": d(8), "kode_toko": "S4", "account": "IDM"}]
        + [{"id_manpower": "M002", "tanggal": d(n), "kode_toko": "S1", "account": "ALFA"} for n in (5, 6, 7, 8, 9, 12)]
        + [{"id_manpower": "M003", "tanggal": d(n), "kode_toko": "S2", "account": "IDM"} for n in (5, 6, 7)]
    ))
    visit = buat_df("realisasi_visit", (
        [{"id_manpower": "M001", "tanggal": d(5), "kode_toko": "S1", "account": "ALFA"},
         {"id_manpower": "M001", "tanggal": d(6), "kode_toko": "S2", "account": "IDM"},
         {"id_manpower": "M001", "tanggal": d(7), "kode_toko": "S3", "account": "ALFA"}]
        + [{"id_manpower": "M002", "tanggal": d(n), "kode_toko": "S1", "account": "ALFA"} for n in range(5, 10)]
        + [{"id_manpower": "M003", "tanggal": d(n), "kode_toko": "S2", "account": "IDM"} for n in (5, 6, 7)]
    ))
    pf = buat_df("price_facing", [
        {"id_manpower": "M001", "kode_toko": "S1", "jumlah_salah": 0, "jumlah_item": 10},
        {"id_manpower": "M001", "kode_toko": "S2", "jumlah_salah": 1, "jumlah_item": 10},
        {"id_manpower": "M003", "kode_toko": "S2", "jumlah_salah": 0, "jumlah_item": 5},
    ])
    dok = buat_df("dokumentasi_sewa", [
        {"id_manpower": "M001", "tanggal": d(5), "kode_toko": "S1", "jenis_display": "Gondola", "id_skp": "SKP1", "ada_foto": True},
        {"id_manpower": "M001", "tanggal": d(7), "kode_toko": "S3", "jenis_display": "Endcap", "id_skp": "SKP2", "ada_foto": True},
        {"id_manpower": "M001", "tanggal": d(7), "kode_toko": "S3", "jenis_display": "Endcap", "id_skp": "SKP2", "ada_foto": False},
    ])
    promo = buat_df("promo_own", [
        {"id_manpower": "M001", "tanggal": d(5), "kode_toko": "S1", "account": "ALFA", "promo": "P1", "status_input": "Sudah"},
        {"id_manpower": "M001", "tanggal": d(5), "kode_toko": "S1", "account": "ALFA", "promo": "P2", "status_input": "Sudah"},
        {"id_manpower": "M001", "tanggal": d(6), "kode_toko": "S2", "account": "IDM", "promo": "P3", "status_input": "Sudah"},
        {"id_manpower": "M001", "tanggal": d(7), "kode_toko": "S3", "account": "ALFA", "promo": "P1", "status_input": "Belum"},
    ] + [{"id_manpower": "M003", "tanggal": d(n), "kode_toko": "S2", "account": "IDM", "promo": "P3", "status_input": "Sudah"}
         for n in (5, 6, 7)])
    expired = buat_df("expired_date", [
        {"id_manpower": "M001", "tanggal": d(6), "kode_toko": "S1"},
        {"id_manpower": "M001", "tanggal": d(10), "kode_toko": "S1"},
        {"id_manpower": "M001", "tanggal": d(6), "kode_toko": "S2"},
        {"id_manpower": "M001", "tanggal": d(7), "kode_toko": "S3"},
        {"id_manpower": "M003", "tanggal": d(5), "kode_toko": "S2"},
    ])
    skp = buat_df("list_skp", [
        {"id_skp": "SKP1", "kode_toko": "S1", "id_manpower": "M001", "jenis_display": "Gondola", "min_dokumentasi": 1,
         "tanggal_mulai": dt.date(2026, 1, 1), "status": "Aktif"},
        {"id_skp": "SKP2", "kode_toko": "S3", "id_manpower": "M001", "jenis_display": "Endcap", "min_dokumentasi": 2, "status": "Aktif"},
        {"id_skp": "SKP3", "kode_toko": "S9", "id_manpower": "M001", "jenis_display": "Rak", "min_dokumentasi": 1, "status": "Aktif"},
        {"id_skp": "SKP4", "kode_toko": "S1", "id_manpower": "", "jenis_display": "Gondola", "min_dokumentasi": 1, "status": "Aktif"},
        {"id_skp": "SKP5", "kode_toko": "S2", "id_manpower": "M001", "jenis_display": "Rak", "min_dokumentasi": 1,
         "tanggal_selesai": dt.date(2026, 9, 30), "status": "Aktif"},
    ])
    ref_pf = buat_df("ref_pf_mandatory", [{"kode_toko": x} for x in ("S1", "S2", "S3", "S4", "S9")])
    ref_promo = buat_df("ref_promo_wajib", [
        {"account": "ALFA", "promo": "P1"}, {"account": "ALFA", "promo": "P2"}, {"account": "IDM", "promo": "P3"}])
    return {"master_manpower": master, "absensi": absensi, "itinerary": itinerary, "realisasi_visit": visit,
            "price_facing": pf, "dokumentasi_sewa": dok, "promo_own": promo, "expired_date": expired,
            "list_skp": skp, "ref_pf_mandatory": ref_pf, "ref_promo_wajib": ref_promo,
            "jam_toko": buat_df("jam_toko", JAM_TOKO_TES)}


def cfg():
    return muat_default()


ALIAS_TES = {"ALFA": ["S1", "S3"], "IDM": ["S2", "S4"]}   # awalan nama toko -> account (nama toko contoh: S1..S9)
REGIONAL_TES = {"M001": "Jakarta 1", "M002": "Jakarta 2", "M003": "Outer Island East"}


def laporan_contoh():
    """Susun file laporan target call dari frame contoh: satu baris per itinerary, Actual Call 1 bila ada visit,
    Check In = jam masuk hari itu."""
    d = data_contoh()
    info = {r.id_manpower: r for r in d["master_manpower"].itertuples()}
    visit = {(r.id_manpower, r.tanggal, r.kode_toko) for r in d["realisasi_visit"].itertuples()}
    masuk = {(r.id_manpower, r.tanggal): r.jam_masuk for r in d["absensi"].itertuples() if r.status == "hadir"}
    baris = []
    for r in d["itinerary"].itertuples():
        aktual = (r.id_manpower, r.tanggal, r.kode_toko) in visit
        baris.append({"tanggal": r.tanggal, "regional": REGIONAL_TES[r.id_manpower], "area": info[r.id_manpower].area,
                      "nama": r.id_manpower, "jabatan": info[r.id_manpower].tipe, "toko": r.kode_toko,
                      "actual_call": 1 if aktual else 0, "check_in": masuk.get((r.id_manpower, r.tanggal)) if aktual else None,
                      "check_out": None, "durasi": None})
    from summary.skema import buat_df
    return buat_df("laporan_call", baris)


def file_unggahan():
    """Kumpulan file yang diunggah admin (selain jenis turunan)."""
    from summary.skema import JENIS_UPLOAD
    from summary.validator import HasilValidasi
    d = data_contoh()
    u = {j: HasilValidasi(d[j]) for j in JENIS_UPLOAD if j in d}
    u["laporan_call"] = HasilValidasi(laporan_contoh())
    return u
