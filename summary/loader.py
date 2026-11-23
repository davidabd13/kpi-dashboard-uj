"""Baca file xlsx/csv yang diupload admin, lalu validasi."""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd

from .validator import HasilValidasi, terapkan_mapping


def baca_tabel(sumber, nama_file: str | None = None, sheet=0) -> pd.DataFrame:
    """Baca xlsx/xls/csv dari path atau file-like (mis. UploadedFile Streamlit). Semua nilai dibaca mentah."""
    nama = (nama_file or getattr(sumber, "name", None) or (str(sumber) if isinstance(sumber, (str, Path)) else "")).lower()
    isi = (sumber.getvalue() if hasattr(sumber, "getvalue") else sumber.read()) \
        if hasattr(sumber, "read") else Path(sumber).read_bytes()
    if nama.endswith(".csv"):
        try:
            teks_csv = isi.decode("utf-8-sig")
        except UnicodeDecodeError:
            teks_csv = isi.decode("latin-1")
        return pd.read_csv(io.StringIO(teks_csv), dtype=str, keep_default_na=False, sep=None, engine="python")
    return pd.read_excel(io.BytesIO(isi), sheet_name=sheet, dtype=object, engine="openpyxl")


def baca_dan_validasi(sumber, jenis: str, mapping: dict, nama_file: str | None = None, sheet=0) -> HasilValidasi:
    try:
        mentah = baca_tabel(sumber, nama_file, sheet)
    except Exception as e:  # noqa: BLE001 - tampilkan pesan yang jelas ke admin
        return HasilValidasi(pd.DataFrame(), [f"[{jenis}] File tidak bisa dibaca: {e}"])
    return terapkan_mapping(mentah, jenis, mapping)
