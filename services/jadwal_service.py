"""Rentang jam masuk per toko stay (menu Jadwal Shift), diisi TL untuk toko timnya atau admin untuk semua toko.

Daftar toko bertambah otomatis saat laporan call disimpan (catat_toko_stay). Perubahan jam baru berlaku pada perhitungan
berikutnya (admin mengunggah ulang laporan call). Aturan penilaiannya ada di summary/absensi.py.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from services.data_service import nama_pengguna
from services.galat import GagalValidasi, TidakBerwenang
from services.umum import catat_audit, sekarang
from summary.absensi import rentang_toko
from summary.skema import KOLOM
from summary.util import ke_jam, kosong, norm_besar, teks

JAM = ("pagi_min", "pagi_max", "siang_min", "siang_max")
STATUS = ("Terisi", "⚠️ Belum diisi", "Bukan toko shift")       # urutan tampil: yang belum diisi di bawah yang terisi
KOLOM_DAFTAR = ["tl_id", "tl_nama", "area", "kode_toko", *JAM, "bukan_shift", "terisi", "status"]


def _cek(user: dict) -> None:
    if user.get("peran") not in ("admin", "tl"):
        raise TidakBerwenang("Hanya TL dan admin yang dapat mengelola jadwal shift")


def _baca(repo, eq: dict | None = None) -> list[dict]:
    try:
        return repo.semua("jam_toko", eq=eq, urut="kode_toko")
    except Exception as e:  # noqa: BLE001
        pesan = str(e)
        if "jam_toko" in pesan and ("does not exist" in pesan or "Could not find" in pesan or "PGRST205" in pesan):
            raise GagalValidasi("Tabel jam_toko belum ada di database. Jalankan sql/010_jam_toko.sql di Supabase SQL Editor, "
                                "lalu coba lagi.") from e
        raise


def untuk_hitung(repo) -> pd.DataFrame:
    """Jam seluruh toko (dipakai perhitungan, tanpa pembatasan pengguna)."""
    return pd.DataFrame(_baca(repo), columns=KOLOM["jam_toko"])


def daftar(repo, user: dict) -> pd.DataFrame:
    """Toko yang boleh diatur pengguna. Toko yang jamnya belum diisi ada di bagian bawah."""
    _cek(user)
    baris = _baca(repo, {"tl_id": user["id"]} if user["peran"] == "tl" else None)
    nama = nama_pengguna(repo)
    df = pd.DataFrame([{**r, **{j: ke_jam(r.get(j)) for j in JAM}, "tl_nama": nama.get(r.get("tl_id"), "-"),
                        "area": teks(r.get("area")), "bukan_shift": r.get("bukan_shift") == True, "terisi": bool(rentang_toko(r))}  # noqa: E712
                       for r in baris], columns=KOLOM_DAFTAR)
    df["status"] = [STATUS[2] if b else STATUS[0] if t else STATUS[1] for b, t in zip(df["bukan_shift"], df["terisi"])]
    urut = df["status"].map({s: i for i, s in enumerate(STATUS)})
    return df.assign(_u=urut).sort_values(["_u", "tl_nama", "area", "kode_toko"]).drop(columns="_u").reset_index(drop=True)


def _jam_valid(toko: str, p: dict) -> dict:
    jam = {}
    for j in JAM:
        jam[j] = ke_jam(p.get(j))
        if jam[j] is None and not kosong(p.get(j)):
            raise GagalValidasi(f"{toko}: format jam '{teks(p[j])}' tidak valid (contoh 09:00)")
    for shift in ("pagi", "siang"):
        awal, akhir = jam[f"{shift}_min"], jam[f"{shift}_max"]
        if (awal is None) != (akhir is None):
            raise GagalValidasi(f"{toko}: jam minimal dan maksimal shift {shift} harus diisi dua-duanya, atau dikosongkan dua-duanya")
        if awal and awal >= akhir:
            raise GagalValidasi(f"{toko}: jam minimal shift {shift} harus lebih awal dari jam maksimalnya")
    if jam["pagi_max"] and jam["siang_min"] and jam["siang_min"] <= jam["pagi_max"]:
        raise GagalValidasi(f"{toko}: shift siang harus mulai setelah shift pagi berakhir")
    return {j: v.isoformat() if v else None for j, v in jam.items()}


def simpan(repo, user: dict, perubahan: list[dict]) -> int:
    """perubahan: [{kode_toko, pagi_min, pagi_max, siang_min, siang_max, bukan_shift?}]. Semua divalidasi dulu; bila satu salah,
    tidak ada yang disimpan. Semua jam kosong = kembali ke 'belum diisi'. bukan_shift=True = dinilai dengan batas mobile."""
    _cek(user)
    lama = {r["kode_toko"]: r for r in _baca(repo)}
    baris = []
    for p in perubahan:
        toko = norm_besar(p["kode_toko"])
        if toko not in lama:
            raise GagalValidasi(f"Toko {toko} tidak ada di daftar")
        if user["peran"] == "tl" and lama[toko].get("tl_id") != user["id"]:
            raise TidakBerwenang(f"{toko} bukan toko tim Anda")
        bukan = bool(p.get("bukan_shift", lama[toko].get("bukan_shift") == True))
        baris.append({"kode_toko": toko, **_jam_valid(toko, p), "bukan_shift": bukan,
                      "diubah_oleh": user["id"], "diubah_at": sekarang().isoformat()})
    if not baris:
        return 0
    try:
        repo.upsert("jam_toko", baris, "kode_toko")
    except Exception as e:  # noqa: BLE001
        if "bukan_shift" in str(e):
            raise GagalValidasi("Kolom bukan_shift belum ada di database. Jalankan sql/011_bukan_shift.sql di Supabase SQL Editor, "
                                "lalu coba lagi.") from e
        raise
    catat_audit(repo, user, "ubah_jam_toko", "jam_toko", None,
                sebelum=[{k: lama[b["kode_toko"]].get(k) for k in ("kode_toko", *JAM, "bukan_shift")} for b in baris],
                sesudah=[{k: b[k] for k in ("kode_toko", *JAM, "bukan_shift")} for b in baris])
    return len(baris)


def beda(lama: pd.DataFrame, baru: pd.DataFrame) -> list[dict]:
    """Baris yang jamnya berubah antara tabel lama dan hasil edit (urutan baris sama) -> siap simpan()."""
    hasil = []
    for a, b in zip(lama.to_dict("records"), baru.to_dict("records")):
        salah_ketik = any(ke_jam(b[j]) is None and not kosong(b[j]) for j in JAM)      # diteruskan agar simpan() memberi pesan
        ganti_tanda = bool(a.get("bukan_shift")) != bool(b.get("bukan_shift"))
        if salah_ketik or ganti_tanda or any(ke_jam(a[j]) != ke_jam(b[j]) for j in JAM):
            hasil.append({"kode_toko": a["kode_toko"], **{j: b[j] for j in JAM}, "bukan_shift": bool(b.get("bukan_shift"))})
    return hasil


def catat_toko_stay(repo, toko_stay: pd.DataFrame, tl_map: dict) -> list[str]:
    """Tambahkan toko stay temuan baru; toko yang sudah ada hanya diperbarui TL dan areanya. Jam tidak disentuh.
    Mengembalikan nama toko baru."""
    lama = {r["kode_toko"]: r for r in _baca(repo)}
    baris = [{"kode_toko": r.kode_toko, "tl_id": tl_map.get(r.tl), "area": r.area or None} for r in toko_stay.itertuples(index=False)]
    berubah = [b for b in baris if any(lama.get(b["kode_toko"], {}).get(k, "") != b[k] for k in ("tl_id", "area"))]
    if berubah:
        repo.upsert("jam_toko", berubah, "kode_toko")
    return [b["kode_toko"] for b in baris if b["kode_toko"] not in lama]


def perubahan_setelah_upload(repo, periode: str) -> str | None:
    """Waktu perubahan jam toko terakhir bila LEBIH BARU dari upload terakhir periode (skor belum memakai jam itu)."""
    p = repo.semua("periode", eq={"id": periode})
    if not p or p[0].get("status") == "closing":
        return None
    try:
        upload = dt.datetime.fromisoformat(str(p[0].get("upload_terakhir_at")))
        waktu = max(dt.datetime.fromisoformat(str(r["diubah_at"])) for r in _baca(repo) if r.get("diubah_at"))
        return waktu.isoformat() if waktu > upload else None
    except (ValueError, TypeError, GagalValidasi):           # belum pernah diisi, waktu tidak terbaca, atau tabel belum ada
        return None
