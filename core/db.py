"""Akses Supabase lewat kelas Repo. Tanpa import streamlit agar mudah dites."""
from __future__ import annotations

import datetime as dt
import math

import pandas as pd

UKURAN_HALAMAN = 1000   # batas baris per request PostgREST
UKURAN_POTONG = 500     # baris per insert


def ke_json(v):
    """Ubah nilai pandas/numpy/tanggal menjadi nilai yang aman dikirim sebagai JSON."""
    if v is None or v is pd.NaT or v is pd.NA:
        return None
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        v = v.item()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def baris_json(sumber) -> list[dict]:
    baris = sumber.to_dict("records") if isinstance(sumber, pd.DataFrame) else list(sumber)
    return [{k: ke_json(v) for k, v in r.items()} for r in baris]


class Repo:
    def __init__(self, klien):
        self.k = klien

    def semua(self, tabel: str, kolom: str = "*", eq: dict | None = None, dalam: dict | None = None,
              urut: str | None = None, rentang: dict | None = None) -> list[dict]:
        """Ambil SEMUA baris (menembus batas 1000 baris per request)."""
        hasil, awal = [], 0
        while True:
            q = self.k.table(tabel).select(kolom)
            for c, v in (eq or {}).items():
                q = q.eq(c, v)
            for c, vs in (dalam or {}).items():
                q = q.in_(c, list(vs))
            for c, (rendah, tinggi) in (rentang or {}).items():
                q = q.gte(c, rendah).lte(c, tinggi)
            if urut:
                q = q.order(urut)
            data = q.range(awal, awal + UKURAN_HALAMAN - 1).execute().data or []
            hasil += data
            if len(data) < UKURAN_HALAMAN:
                return hasil
            awal += UKURAN_HALAMAN

    def cek(self) -> bool:
        """Cek koneksi database (untuk indikator status di header)."""
        try:
            self.k.table("periode").select("id").limit(1).execute()
            return True
        except Exception:  # noqa: BLE001
            return False

    def sisip(self, tabel: str, baris) -> list[dict]:
        baris, keluar = baris_json(baris), []
        for i in range(0, len(baris), UKURAN_POTONG):
            keluar += self.k.table(tabel).insert(baris[i:i + UKURAN_POTONG]).execute().data or []
        return keluar

    def upsert(self, tabel: str, baris, kunci: str) -> None:
        baris = baris_json(baris)
        for i in range(0, len(baris), UKURAN_POTONG):
            self.k.table(tabel).upsert(baris[i:i + UKURAN_POTONG], on_conflict=kunci).execute()

    def perbarui(self, tabel: str, nilai: dict, **eq) -> None:
        q = self.k.table(tabel).update(baris_json([nilai])[0])
        for c, v in eq.items():
            q = q.eq(c, v)
        q.execute()

    def hapus(self, tabel: str, **eq) -> None:
        q = self.k.table(tabel).delete()
        for c, v in eq.items():
            q = q.eq(c, v)
        q.execute()

    def hapus_dalam(self, tabel: str, kolom: str, nilai: list, **eq) -> None:
        """Hapus baris dengan kolom bernilai salah satu dari `nilai` (dan sama dengan eq)."""
        if not nilai:
            return
        q = self.k.table(tabel).delete().in_(kolom, list(nilai))
        for c, v in eq.items():
            q = q.eq(c, v)
        q.execute()

    def rpc(self, nama: str, params: dict | None = None):
        return self.k.rpc(nama, params or {}).execute().data
