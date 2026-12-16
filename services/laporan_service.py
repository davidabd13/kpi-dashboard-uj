"""Data untuk export laporan (Excel dan PPT). Selalu dibatasi sesuai pengguna: TL hanya timnya."""
from __future__ import annotations

import re

import pandas as pd

from ekspor import absen
from services import analisis_service as an
from services import data_service as ds
from services.galat import GagalValidasi
from services.umum import hari_ini
from summary.util import batas_periode


def kumpulkan(repo, cfg: dict, periode: str, user: dict, tl_id: str | None = None, tim: str | None = None) -> dict:
    nama_tim = tim
    tim = ds.manpower_tim(repo, periode, user)
    if tim.empty:
        raise GagalValidasi(f"Belum ada data manpower untuk periode {periode}")
    if "tim" not in tim.columns:
        tim["tim"] = None
    if tl_id:
        tim = tim[tim["tl_id"] == tl_id]
        if tim.empty:
            raise GagalValidasi("Tidak ada manpower untuk TL yang dipilih pada periode ini")
    if nama_tim:
        tim = tim[tim["tim"] == nama_tim]
        if tim.empty:
            raise GagalValidasi(f"Tidak ada manpower pada tim {nama_tim}")
    ids = set(tim["id_manpower"])
    pengguna = {p["id"]: p for p in repo.semua("pengguna", kolom="id,nama,wilayah")}
    tim = tim.assign(tl_nama=tim["tl_id"].map(lambda x: (pengguna.get(x) or {}).get("nama", "-")))
    tim = tim.sort_values("nama").reset_index(drop=True)

    skor = ds.tabel_skor(repo, periode, user)
    skor = skor[skor["id_manpower"].isin(ids)]
    kes = an.kesalahan_long(repo, cfg, periode, user)
    kes = kes[kes["id_manpower"].isin(ids)]
    skor = an.dengan_sp(skor, kes)
    detail = ds.detail_scope(repo, periode, user)
    if len(detail):
        detail = detail[detail["id_manpower"].isin(ids)]
    visit = {r["id_manpower"]: r for r in repo.semua("ringkasan_skor", eq={"periode_id": periode, "komponen": "visit"}) if r["id_manpower"] in ids}
    adjs = [a for a in repo.semua("adjustment", eq={"periode_id": periode}, urut="id") if a["id_manpower"] in ids]
    alasan = {a["kode"]: a for a in repo.semua("kategori_alasan")}

    baris_call, baris_abs = [], []
    for m in tim.itertuples(index=False):
        hari = [] if not len(detail) else detail[(detail["id_manpower"] == m.id_manpower) & (detail["komponen"] == "absensi")
                                                 & (detail["jenis_temuan"].isin(absen.HARI_ABSEN))].to_dict("records")
        k = absen.klasifikasi(hari, [a for a in adjs if a["id_manpower"] == m.id_manpower and a["status"] == "disetujui"], alasan)
        v = visit.get(m.id_manpower) or {}
        baris_call.append({"id_manpower": m.id_manpower, "nama": m.nama, "tipe": m.tipe, "tl_nama": m.tl_nama,
                           "target": int(v.get("jumlah_seharusnya") or 0), "actual": int(v.get("jumlah_terinput") or 0),
                           "persen": v.get("persen"), "keterangan": absen.keterangan_call(k)})
        if k["total"]:
            baris_abs.append({"id_manpower": m.id_manpower, "nama": m.nama, "tipe": m.tipe, "tl_nama": m.tl_nama, **k})
    nama = dict(zip(tim["id_manpower"], tim["nama"]))
    df_adj = pd.DataFrame([{**a, "nama": nama.get(a["id_manpower"], a["id_manpower"])} for a in adjs])

    awal, akhir = batas_periode(periode)
    wilayah = "Semua TL"
    if nama_tim:
        wilayah = nama_tim
    elif tl_id and (pengguna.get(tl_id) or {}).get("wilayah"):
        wilayah = pengguna[tl_id]["wilayah"]
    elif user["peran"] == "tl":
        wilayah = user.get("wilayah") or (pengguna.get(user["id"]) or {}).get("wilayah") or "Tim saya"
    return {"periode": periode, "awal": awal, "akhir": akhir, "tanggal_cetak": hari_ini(), "wilayah": wilayah,
            "dibuat_oleh": user["nama"], "tim": tim, "skor": skor, "kes": kes, "per_komponen": an.per_komponen(kes),
            "per_manpower": an.per_manpower(kes), "target_call": pd.DataFrame(baris_call), "absensi": pd.DataFrame(baris_abs),
            "temuan": detail, "adjustment": df_adj}


def _ringkas_reason(teks: str | None, maks: int = 22) -> str:
    """Kolom Reason di template sempit (1,4 inci): 'Tanpa keterangan: 2 hari' -> 'A: 2 hari', teks panjang dipotong.
    Versi lengkap ada di Excel."""
    t = re.sub(r"Tanpa keterangan: (\d+) hari", r"A: \1 hari", (teks or "").strip())
    return t if len(t) <= maks else t[: maks - 1].rstrip() + "…"


def data_ppt(d: dict) -> dict:
    """Ubah hasil kumpulkan() ke struktur yang dipakai ekspor.ppt.buat_ppt()."""
    tim, call, ab = d["tim"], d["target_call"], d["absensi"]
    jabatan = ("SPG", "MD MOD", "MD MIX")
    kuota = {j: [["", str(r.area or "").upper(), str(r.nama).upper(), j, ""]
                 for r in tim[tim["tipe"] == j].itertuples(index=False)] for j in jabatan}
    target = {}
    for j in jabatan:
        sub = call[call["tipe"] == j] if len(call) else call
        target[j] = [[str(r.nama).upper(), j, str(r.target), str(r.actual),
                      f"{round(r.persen)}%" if r.persen == r.persen and r.persen is not None else "-", r.keterangan]
                     for r in sub.itertuples(index=False)]
    isi = lambda n: str(int(n)) if n else ""  # noqa: E731
    rows = [[r.nama, isi(r.skd), isi(r.s), isi(r.i), str(int(r.total)), _ringkas_reason(r.reason)] for r in ab.itertuples(index=False)] if len(ab) else []
    return {"wilayah": d["wilayah"], "awal": d["awal"], "akhir": d["akhir"], "tanggal_cetak": d["tanggal_cetak"],
            "total_team": len(tim), "kuota": kuota, "target_call": target,
            "absensi": {"rows": rows, "total_team": len(tim), "issue_orang": len(rows),
                        "total_hari": int(ab["total"].sum()) if len(ab) else 0}}
