"""Data satu manpower yang dipakai semua modul komponen."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import pandas as pd

from .util import teks


@dataclass
class Konteks:
    id_manpower: str
    tipe: str
    periode: str
    cfg: dict
    absensi: pd.DataFrame
    itinerary: pd.DataFrame
    visit: pd.DataFrame
    price_facing: pd.DataFrame
    dokumentasi: pd.DataFrame
    promo: pd.DataFrame
    expired: pd.DataFrame
    skp: pd.DataFrame
    pf_orang: set = field(default_factory=set)        # toko mandatory price & facing milik manpower ini (dari referensi per SPG-MD)
    pf_global: set = field(default_factory=set)       # toko mandatory tanpa nama manpower (berlaku untuk semua)
    promo_wajib: dict = field(default_factory=dict)   # ACCOUNT -> [{"promo","produk","awal","akhir"}]
    akun_toko: dict = field(default_factory=dict)     # KODE_TOKO -> ACCOUNT
    jam_toko: dict = field(default_factory=dict)      # KODE_TOKO -> rentang jam masuk toko stay (absensi.rentang_toko)
    toko_mobile: set = field(default_factory=set)     # toko bertanda 'bukan toko shift': dinilai dengan batas mobile
    ada: dict = field(default_factory=dict)           # file input yang diunggah: price_facing, dokumentasi_sewa, promo_own, expired_date

    def akun(self, kode_toko: str) -> str:
        return self.akun_toko.get(kode_toko, "")


def toko_dari(k: Konteks, basis: str) -> set:
    df = k.itinerary if basis == "itinerary" else k.visit
    return {teks(x) for x in df["kode_toko"] if teks(x)}


def toko_dasar(k: Konteks, komponen: str) -> set:
    """Kumpulan toko yang menjadi dasar penyebut komponen (visit atau itinerary)."""
    basis = k.cfg.get("dasar_penyebut", {}).get(komponen, "visit")
    df = k.visit if basis == "visit" else k.itinerary
    return {teks(x) for x in df["kode_toko"] if teks(x)}


def baris_dasar(k: Konteks, komponen: str) -> pd.DataFrame:
    basis = k.cfg.get("dasar_penyebut", {}).get(komponen, "visit")
    return k.visit if basis == "visit" else k.itinerary


def detail(k: Konteks, komponen: str, jenis: str, kode_toko: str = "", tanggal=None, ket: str = "") -> dict:
    return {
        "id_manpower": k.id_manpower, "komponen": komponen, "kode_toko": kode_toko or None,
        "account": k.akun(kode_toko) or None, "tanggal": tanggal, "jenis_temuan": jenis, "keterangan": ket or None,
    }
