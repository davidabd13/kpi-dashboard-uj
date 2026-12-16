"""Pembuat tabel HTML bergaya stock_app (header gelap, baris selang-seling, badge). Tanpa import streamlit.

Semua nilai sel di-escape: nama/keterangan berasal dari file upload dan tidak dipercaya.
"""
from __future__ import annotations

import datetime as dt
import html
import math

import pandas as pd

KATEGORI_WARNA = {"Sangat baik": "hijau", "Baik": "biru", "Cukup": "kuning", "Perlu pembinaan": "merah"}
STATUS_WARNA = {"diajukan": "kuning", "disetujui": "hijau", "ditolak": "merah", "dibatalkan": "abu",
                "terbuka": "hijau", "closing": "abu", "OK": "hijau", "Ada error": "merah", "SP": "merah", "-": "abu"}


def K(key: str, judul: str, tipe: str = "teks", **opsi) -> dict:
    """Definisi kolom tabel. tipe: teks | panjang | angka | merah | skor | kategori | status | pill | link | tgl | bool."""
    return {"key": key, "judul": judul, "tipe": tipe, **opsi}


def esc(v) -> str:
    return html.escape(str(v)).replace("$", "&#36;")


def kosong(v) -> bool:
    if v is None or v is pd.NaT or v is pd.NA:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return isinstance(v, str) and v.strip() == ""


def fmt_ribuan(x, desimal: int = 0) -> str:
    """10530187 -> '10.530.187'; 12.5 (1 desimal) -> '12,5' (gaya Indonesia)."""
    teks = f"{float(x):,.{desimal}f}"
    return teks.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def tag(warna: str, isi) -> str:
    return f'<span class="tag t-{warna}">{esc(isi)}</span>'


def _skor(v) -> str:
    n = float(v)
    warna = "hijau" if n >= 80 else "kuning" if n >= 70 else "merah"
    return (f'<span class="bar"><span class="t-{warna}-bg" style="width:{max(0.0, min(100.0, n)):.0f}%"></span></span>'
            f'<b class="skor-angka">{esc(fmt_ribuan(n, 1))}</b>')


def _sel(v, tipe: str, opsi: dict) -> tuple[str, str]:
    """Mengembalikan (kelas css sel, isi html)."""
    if kosong(v):
        return "", "-"
    if tipe == "angka":
        return "num", esc(fmt_ribuan(v, opsi.get("desimal", 0)))
    if tipe == "merah":
        return "num", f'<span class="merah-tebal">{esc(fmt_ribuan(v, opsi.get("desimal", 0)))}</span>'
    if tipe == "kurang":                       # jumlah kekurangan/kesalahan: merah tebal bila > 0
        n = float(v)
        return "num", (f'<span class="merah-tebal">{esc(fmt_ribuan(n))}</span>' if n > 0
                       else f'<span class="nol">{esc(fmt_ribuan(n))}</span>')
    if tipe == "skor":
        return "skor", _skor(v)
    if tipe == "kategori":
        return "", tag(KATEGORI_WARNA.get(str(v), "abu"), v)
    if tipe == "status":
        return "", tag(STATUS_WARNA.get(str(v), "abu"), str(v).capitalize() if str(v).islower() else v)
    if tipe == "pill":
        return "", tag("outline", v)
    if tipe == "bool":
        return "", "Ya" if bool(v) else "Tidak"
    if tipe == "tgl":
        return "", esc(v.isoformat()[:10] if isinstance(v, (dt.date, dt.datetime)) else str(v)[:10])
    if tipe == "link":
        url = str(v).strip()
        if url.lower().startswith(("http://", "https://")):
            return "", f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">Buka</a>'
        return "", esc(url)
    if tipe == "panjang":
        return "panjang", esc(v)
    return "", esc(v)


def tabel_html(df: pd.DataFrame, kolom: list[dict], tinggi: int = 420, maks_baris: int = 500) -> str:
    if df is None or len(df) == 0:
        return '<div class="tbl-kosong">Tidak ada data untuk ditampilkan</div>'
    total, df = len(df), df.head(maks_baris)
    kepala = "".join(f'<th class="{"num" if k["tipe"] in ("angka", "merah", "kurang") else ""}">{esc(k["judul"])}</th>' for k in kolom)
    baris = []
    for rec in df.to_dict("records"):
        sel = []
        for k in kolom:
            kelas, isi = _sel(rec.get(k["key"]), k["tipe"], k)
            sel.append(f'<td class="{kelas}">{isi}</td>')
        baris.append("<tr>" + "".join(sel) + "</tr>")
    cap = (f'<div class="tbl-cap">Menampilkan {maks_baris:,} dari {total:,} baris.</div>'.replace(",", ".")
           if total > maks_baris else "")
    return (f'<div class="tbl-wrap" style="max-height:{int(tinggi)}px"><table class="tbl"><thead><tr>{kepala}</tr></thead>'
            f'<tbody>{"".join(baris)}</tbody></table></div>{cap}')
