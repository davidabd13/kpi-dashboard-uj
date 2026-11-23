"""Fungsi bantu: normalisasi teks, tanggal, jam, angka, boolean."""
from __future__ import annotations

import calendar
import datetime as dt
import re

import pandas as pd

_BENAR = {"y", "ya", "yes", "1", "true", "ada", "aktif", "sudah", "benar", "terinput", "input", "done", "ok"}
_SALAH = {"n", "tidak", "no", "0", "false", "belum", "nonaktif", "non aktif", "tidak aktif", "salah", "tidak ada"}


def kosong(v) -> bool:
    if v is None:
        return True
    try:
        if pd.isna(v):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(v, str) and v.strip() == ""


def teks(v) -> str:
    """Teks rapi: spasi dirapikan; angka bulat dari Excel (123.0) jadi '123'."""
    if kosong(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return re.sub(r"\s+", " ", str(v)).strip()


def norm_besar(v) -> str:
    return teks(v).upper()


def norm_promo(v) -> str:
    return teks(v).lower()


def ke_tanggal(v) -> dt.date | None:
    if kosong(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.date()
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 20000 < v < 80000:  # serial tanggal Excel
            return dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
        return None
    s = str(v).strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if not m:
            return None
        d, mo, y = map(int, m.groups())
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def ke_jam(v) -> dt.time | None:
    if kosong(v):
        return None
    if isinstance(v, pd.Timestamp) or isinstance(v, dt.datetime):
        return v.time().replace(microsecond=0)
    if isinstance(v, dt.time):
        return v.replace(microsecond=0)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 0 <= v < 1:  # pecahan hari Excel
            det = int(round(v * 86400)) % 86400
            return dt.time(det // 3600, (det % 3600) // 60, det % 60)
        return None
    m = re.match(r"^(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?", str(v).strip())
    if not m:
        return None
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if h > 23 or mi > 59 or s > 59:
        return None
    return dt.time(h, mi, s)


def ke_angka(v) -> float | None:
    if kosong(v):
        return None
    if isinstance(v, bool):
        return None
    try:
        return float(str(v).strip().replace(",", "."))
    except ValueError:
        return None


def ke_bool(v) -> bool | None:
    if kosong(v):
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in _BENAR:
        return True
    if s in _SALAH:
        return False
    return None


def batas_periode(periode: str) -> tuple[dt.date, dt.date]:
    """'2026-10' -> (2026-10-01, 2026-10-31)."""
    y, m = map(int, periode.split("-"))
    return dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1])


def kelas_status(v, cfg: dict) -> str:
    """Kelompokkan status absensi: hadir/izin/sakit/cuti/alpha, selain itu 'lain'."""
    s = teks(v).lower()
    for kelas, daftar in cfg["status"].items():
        if s in [x.lower() for x in daftar]:
            return kelas
    return "lain"
