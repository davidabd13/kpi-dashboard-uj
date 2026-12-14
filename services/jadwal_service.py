"""Jadwal shift per SPG-MD per tanggal, diisi TL (atau admin).

Kode: pagi / siang / mobile (aturan MD) / libur. Dipakai saat menghitung keterlambatan (summary/absensi.py).
Perubahan jadwal baru berlaku pada perhitungan berikutnya (admin mengunggah ulang laporan call).
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from services.galat import GagalValidasi, TidakBerwenang
from services.umum import catat_audit, sekarang
from summary.util import batas_periode, ke_tanggal, norm_besar, teks

SHIFT = ("pagi", "siang", "mobile", "libur")
LABEL = {"pagi": "Pagi", "siang": "Siang", "mobile": "Mobile", "libur": "Libur", "": ""}
HARI3 = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
KOLOM_MP = ["id_manpower", "nama", "tipe", "area", "tim", "tl_id"]


def _cek(user: dict) -> None:
    if user.get("peran") not in ("admin", "tl"):
        raise TidakBerwenang("Hanya TL dan admin yang dapat mengelola jadwal shift")


def daftar_manpower(repo, user: dict, area: list | None = None, termasuk_md: bool = False, tl_id: str | None = None,
                    tim: list | None = None) -> pd.DataFrame:
    """Manpower aktif yang boleh dijadwalkan pengguna (TL: timnya; admin: semua atau satu TL)."""
    _cek(user)
    eq = {"aktif": True}
    if user["peran"] == "tl":
        eq["tl_id"] = user["id"]
    elif tl_id:
        eq["tl_id"] = tl_id
    df = pd.DataFrame(repo.semua("manpower", kolom=",".join(KOLOM_MP), eq=eq), columns=KOLOM_MP)
    if not termasuk_md:
        df = df[df["tipe"] == "SPG"]
    if area:
        df = df[df["area"].isin(area)]
    if tim:
        df = df[df["tim"].isin(tim)]
    return df.sort_values("nama").reset_index(drop=True)


def _ids_boleh(repo, user: dict) -> set:
    eq = {"aktif": True}
    if user["peran"] == "tl":
        eq["tl_id"] = user["id"]
    return {m["id_manpower"] for m in repo.semua("manpower", kolom="id_manpower", eq=eq)}


def _baris_periode(repo, periode: str) -> list[dict]:
    awal, akhir = batas_periode(periode)
    return repo.semua("jadwal_shift", rentang={"tanggal": (awal.isoformat(), akhir.isoformat())})


def untuk_hitung(repo, periode: str) -> pd.DataFrame:
    """Seluruh jadwal pada periode (dipakai perhitungan, tanpa pembatasan pengguna)."""
    return pd.DataFrame([{k: r.get(k) for k in ("id_manpower", "tanggal", "shift")} for r in _baris_periode(repo, periode)],
                        columns=["id_manpower", "tanggal", "shift"])


def ambil(repo, user: dict, periode: str) -> pd.DataFrame:
    """Jadwal periode untuk manpower yang boleh dilihat pengguna."""
    _cek(user)
    boleh = _ids_boleh(repo, user)
    df = untuk_hitung(repo, periode)
    df = df[df["id_manpower"].isin(boleh)].copy()
    df["tanggal"] = df["tanggal"].map(ke_tanggal)
    return df.reset_index(drop=True)


def simpan(repo, user: dict, perubahan: list[dict]) -> dict:
    """perubahan: [{id_manpower, tanggal, shift}] ; shift kosong/None = hapus jadwal hari itu."""
    _cek(user)
    boleh = _ids_boleh(repo, user)
    simpan_baris, hapus = {}, {}
    for p in perubahan:
        idm, tgl = norm_besar(p["id_manpower"]), ke_tanggal(p["tanggal"])
        sh = teks(p.get("shift")).lower()
        if idm not in boleh:
            raise TidakBerwenang(f"{teks(p['id_manpower'])} bukan anggota tim Anda")
        if tgl is None:
            raise GagalValidasi("Tanggal tidak valid")
        if sh and sh not in SHIFT:
            raise GagalValidasi(f"Shift '{sh}' tidak dikenal. Pilihan: {', '.join(SHIFT)}")
        if sh:
            simpan_baris[(idm, tgl)] = {"id_manpower": idm, "tanggal": tgl.isoformat(), "shift": sh,
                                        "diubah_oleh": user["id"], "diubah_at": sekarang().isoformat()}
        else:
            hapus.setdefault(idm, set()).add(tgl.isoformat())
    if simpan_baris:
        repo.upsert("jadwal_shift", list(simpan_baris.values()), "id_manpower,tanggal")
    for idm, tanggal in hapus.items():
        repo.hapus_dalam("jadwal_shift", "tanggal", sorted(tanggal), id_manpower=idm)
    if simpan_baris or hapus:
        catat_audit(repo, user, "ubah_jadwal_shift", "jadwal_shift", None,
                    sesudah={"disimpan": len(simpan_baris), "dihapus": sum(len(v) for v in hapus.values())})
    return {"disimpan": len(simpan_baris), "dihapus": sum(len(v) for v in hapus.values())}


def impor(repo, user: dict, df: pd.DataFrame) -> tuple[dict, list[str]]:
    """Impor dari file Excel (kolom kanonik jadwal_shift). Nama yang tidak dikenal atau bukan anggota tim dilewati."""
    _cek(user)
    boleh = _ids_boleh(repo, user)
    semua = {m["id_manpower"] for m in repo.semua("manpower", kolom="id_manpower")}
    perubahan, asing, lain_tim = [], set(), set()
    for r in df.itertuples(index=False):
        idm = norm_besar(r.id_manpower)
        if idm not in semua:
            asing.add(idm)
        elif idm not in boleh:
            lain_tim.add(idm)
        else:
            perubahan.append({"id_manpower": idm, "tanggal": r.tanggal, "shift": r.shift})
    peringatan = []
    if asing:
        peringatan.append(f"{len(asing)} nama tidak ditemukan di data manpower dan dilewati (contoh: {', '.join(sorted(asing)[:3])})")
    if lain_tim:
        peringatan.append(f"{len(lain_tim)} nama bukan anggota tim Anda dan dilewati (contoh: {', '.join(sorted(lain_tim)[:3])})")
    return simpan(repo, user, perubahan), peringatan


def perubahan_setelah_upload(repo, periode: str) -> str | None:
    """Waktu perubahan jadwal terakhir bila LEBIH BARU dari upload terakhir periode (artinya skor belum memakai jadwal itu)."""
    p = repo.semua("periode", eq={"id": periode})
    try:
        upload = dt.datetime.fromisoformat(str(p[0].get("upload_terakhir_at")))
    except (IndexError, ValueError, TypeError):
        return None
    waktu = []
    for r in _baris_periode(repo, periode):
        try:
            waktu.append(dt.datetime.fromisoformat(str(r.get("diubah_at"))))
        except ValueError:
            continue
    if not waktu or max(waktu).tzinfo != upload.tzinfo and (max(waktu).tzinfo is None) != (upload.tzinfo is None):
        return None
    return max(waktu).isoformat() if max(waktu) > upload else None


# ---------- grid (baris = manpower, kolom = tanggal) untuk tampilan ----------
def kolom_hari(periode: str) -> list[tuple[str, dt.date]]:
    awal, akhir = batas_periode(periode)
    return [(f"{d.day:02d} {HARI3[d.weekday()]}", d) for d in (awal + dt.timedelta(days=i) for i in range((akhir - awal).days + 1))]


def buat_grid(periode: str, manpower: pd.DataFrame, jadwal: pd.DataFrame) -> pd.DataFrame:
    peta = {(r.id_manpower, r.tanggal): r.shift for r in jadwal.itertuples(index=False)} if len(jadwal) else {}
    baris = []
    for m in manpower.itertuples(index=False):
        baris.append({"id_manpower": m.id_manpower, "Nama": m.nama, **{lbl: LABEL.get(peta.get((m.id_manpower, d), ""), "") for lbl, d in kolom_hari(periode)}})
    return pd.DataFrame(baris, columns=["id_manpower", "Nama"] + [lbl for lbl, _ in kolom_hari(periode)])


def beda_grid(periode: str, lama: pd.DataFrame, baru: pd.DataFrame) -> list[dict]:
    """Sel yang berubah antara grid lama dan baru -> daftar perubahan siap simpan()."""
    hasil = []
    for (_, a), (_, b) in zip(lama.iterrows(), baru.iterrows()):
        for lbl, d in kolom_hari(periode):
            if teks(a[lbl]) != teks(b[lbl]):
                hasil.append({"id_manpower": a["id_manpower"], "tanggal": d, "shift": teks(b[lbl]).lower()})
    return hasil
