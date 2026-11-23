"""Total kesalahan per komponen dan per manpower (jumlah, bukan hanya persentase)."""
from __future__ import annotations

import pandas as pd

from services import data_service as ds
from summary.adjustment_calc import KOMPONEN_KOREKSI_SALAH, terapkan_adjustment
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
KOLOM_LONG = ["id_manpower", "nama", "tipe", "tl_nama", "label", "seharusnya", "kurang_sistem", "kurang_akhir", "berlaku"]


def kurang(r: dict) -> float:
    """Jumlah kekurangan/kesalahan satu baris ringkasan."""
    if (r["komponen"], r["sub_komponen"]) in KOMPONEN_KOREKSI_SALAH:
        return float(r["jumlah_salah"] or 0)
    return max(0.0, float(r["jumlah_seharusnya"] or 0) - float(r["jumlah_terinput"] or 0))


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
        akhir, _, _ = terapkan_adjustment(rows.get(idm, []), adjs.get(idm, []), konfigurasi_untuk(cfg, m["tipe"]))
        akhir = {(x["komponen"], x["sub_komponen"]): x for x in akhir}
        for r in rows.get(idm, []):
            kunci = (r["komponen"], r["sub_komponen"])
            if kunci not in LABEL:
                continue
            hasil.append({"id_manpower": idm, "nama": m["nama"], "tipe": m["tipe"],
                          "tl_nama": nama_tl.get(m.get("tl_id"), "-"), "label": LABEL[kunci],
                          "seharusnya": float(r["jumlah_seharusnya"] or 0), "kurang_sistem": kurang(r),
                          "kurang_akhir": kurang(akhir[kunci]), "berlaku": bool(r["berlaku"])})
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
