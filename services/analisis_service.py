"""Total kesalahan per komponen dan per manpower (jumlah, bukan hanya persentase)."""
from __future__ import annotations

import pandas as pd

from services import data_service as ds
from summary.adjustment_calc import KOMPONEN_KOREKSI_SALAH, terapkan_adjustment
from summary import sp
from summary.config import konfigurasi_untuk

LABEL = {
    ("absensi", "keterlambatan"): "Terlambat (kali)",
    ("absensi", "izin"): "Hari tanpa keterangan",
    ("price_facing", "kelengkapan"): "P&F tidak diinput (toko)",
    ("price_facing", "akurasi"): "P&F salah",
    ("dokumentasi", "total"): "Dokumentasi kurang",
    ("promo", "total"): "Promo belum diinput",
    ("expired", "total"): "Expired belum diinput",
}
URUTAN_LABEL = list(LABEL.values())
KOLOM_LONG = ["id_manpower", "nama", "tipe", "tl_nama", "label", "seharusnya", "kurang_sistem", "kurang_akhir", "berlaku", "sp", "sp_teks"]


def kurang(r: dict) -> float:
    """Jumlah kekurangan/kesalahan satu baris ringkasan."""
    return sp.pelanggaran(r["komponen"], r["sub_komponen"], r["jumlah_seharusnya"], r["jumlah_terinput"], r["jumlah_salah"])


def kesalahan_long(repo, cfg: dict, periode: str, user: dict) -> pd.DataFrame:
    """Satu baris per manpower x sub-komponen: kekurangan menurut sistem dan setelah adjustment disetujui.
    Hanya manpower yang boleh dilihat pengguna (TL: timnya)."""
    tim = ds.manpower_tim(repo, periode, user)
    if tim.empty:
        return pd.DataFrame(columns=KOLOM_LONG)
    info = {r["id_manpower"]: r for r in tim.to_dict("records")}
    nama_tl = ds.nama_pengguna(repo)
    rows, adjs = {}, {}
    for r in repo.semua("ringkasan_skor", eq={"periode_id": periode}, urut="id"):
        if r["id_manpower"] in info:
            rows.setdefault(r["id_manpower"], []).append(r)
    for a in repo.semua("adjustment", eq={"periode_id": periode, "status": "disetujui"}, urut="id"):
        if a["id_manpower"] in info:
            adjs.setdefault(a["id_manpower"], []).append(a)
    hasil = []
    for idm, m in info.items():
        cfg_tipe = konfigurasi_untuk(cfg, m["tipe"])
        akhir, _, _ = terapkan_adjustment(rows.get(idm, []), adjs.get(idm, []), cfg_tipe)
        langgar = {(x["komponen"], x["sub_komponen"]): x for x in sp.daftar(akhir, cfg_tipe)}
        akhir = {(x["komponen"], x["sub_komponen"]): x for x in akhir}
        for r in rows.get(idm, []):
            kunci = (r["komponen"], r["sub_komponen"])
            if kunci not in LABEL:
                continue
            hasil.append({"id_manpower": idm, "nama": m["nama"], "tipe": m["tipe"],
                          "tl_nama": nama_tl.get(m.get("tl_id"), "-"), "label": LABEL[kunci],
                          "seharusnya": float(r["jumlah_seharusnya"] or 0), "kurang_sistem": kurang(r),
                          "kurang_akhir": kurang(akhir[kunci]), "berlaku": bool(r["berlaku"]),
                          "sp": kunci in langgar, "sp_teks": sp.teks([langgar[kunci]]) if kunci in langgar else ""})
    return pd.DataFrame(hasil, columns=KOLOM_LONG)


def per_komponen(df: pd.DataFrame) -> pd.DataFrame:
    """Total per komponen: seharusnya, salah (sistem), dikoreksi, salah (akhir), persen, jumlah manpower terdampak."""
    d = df[df["berlaku"]] if len(df) else df
    if d.empty:
        return pd.DataFrame()
    g = d.groupby("label").agg(seharusnya=("seharusnya", "sum"), kurang_sistem=("kurang_sistem", "sum"),
                               kurang_akhir=("kurang_akhir", "sum"),
                               terdampak=("kurang_akhir", lambda s: int((s > 0).sum())),
                               manpower=("id_manpower", "nunique")).reindex(URUTAN_LABEL).dropna(how="all").reset_index()
    g["dikoreksi"] = g["kurang_sistem"] - g["kurang_akhir"]
    g["persen"] = (100 * g["kurang_akhir"] / g["seharusnya"]).where(g["seharusnya"] > 0)
    return g[["label", "seharusnya", "kurang_sistem", "dikoreksi", "kurang_akhir", "persen", "terdampak", "manpower"]]


def per_manpower(df: pd.DataFrame) -> pd.DataFrame:
    """Tabel lebar: satu baris per manpower, kolom = jenis kesalahan (jumlah setelah adjustment), plus total.
    Komponen yang tidak berlaku untuk manpower itu dikosongkan ('-')."""
    if df.empty:
        return pd.DataFrame()
    d = df.assign(nilai=df["kurang_akhir"].where(df["berlaku"]))
    ident = d.drop_duplicates("id_manpower").set_index("id_manpower")[["nama", "tipe", "tl_nama"]]
    w = ident.join(d.pivot(index="id_manpower", columns="label", values="nilai")).reset_index()
    kolom = [c for c in URUTAN_LABEL if c in w.columns]
    w["Total"] = w[kolom].sum(axis=1, skipna=True)
    return w.sort_values(["Total", "nama"], ascending=[False, True]).reset_index(drop=True)[
        ["id_manpower", "nama", "tipe", "tl_nama", *kolom, "Total"]]


def tanda_sp(df: pd.DataFrame) -> pd.DataFrame:
    """Satu baris per manpower: sp (True/False) dan sp_teks (komponen yang dilanggar, jumlah, batas)."""
    if df.empty:
        return pd.DataFrame(columns=["id_manpower", "sp", "sp_teks"])
    g = df.groupby("id_manpower", sort=False)
    return pd.DataFrame({"sp": g["sp"].any(), "sp_teks": g["sp_teks"].agg(lambda s: "; ".join(x for x in s if x))}).reset_index()


def dengan_sp(skor: pd.DataFrame, kes: pd.DataFrame) -> pd.DataFrame:
    """Tambahkan kolom sp, sp_label ("SP" / "-"), dan sp_teks ke tabel per manpower."""
    t = tanda_sp(kes)
    hasil = skor.drop(columns=[c for c in ("sp", "sp_teks", "sp_label") if c in skor.columns]).merge(t, on="id_manpower", how="left")
    hasil["sp"] = hasil["sp"].astype("boolean").fillna(False).astype(bool)
    hasil["sp_teks"] = hasil["sp_teks"].fillna("")
    hasil["sp_label"] = hasil["sp"].map({True: "SP", False: "-"})
    return hasil
