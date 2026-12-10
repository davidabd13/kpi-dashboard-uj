"""Komponen Promo own: semua promo yang berlaku pada account & tanggal visit harus diinput.

Promo wajib untuk satu visit = baris jadwal promo milik account toko tsb yang tanggal visitnya berada di antara
Tgl Awal dan Tgl Akhir (inklusif). Kunci pencocokan = tanggal + toko + PRODUK (kolom Varian); nama promo tidak dipakai
karena penulisannya di aplikasi MD bisa berbeda dari master ("INSTORE" vs "IN STORE PROMO"). Bila file input tidak
punya kolom produk, kunci pencocokan memakai nama promo.
"""
from __future__ import annotations

from . import rumus
from .konteks import Konteks, baris_dasar, detail
from .util import norm_promo, teks


def _terisi(status, cfg) -> bool:
    s = teks(status).lower()
    return s == "" or s not in [x.lower() for x in cfg["status_input_belum"]]


def _berlaku(p: dict, tanggal) -> bool:
    return (p["awal"] is None or p["awal"] <= tanggal) and (p["akhir"] is None or tanggal <= p["akhir"])


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    if not k.ada.get("promo_own", True):                   # file input promo tidak diunggah -> tidak dinilai
        return [rumus.hitung_baris("promo", "total", 0, 0, 0, k.cfg, False)], []
    pakai_produk = "produk" in k.promo.columns and any(teks(x) for x in k.promo["produk"])

    def kunci_item(promo, produk) -> str:
        return (norm_promo(produk) or norm_promo(promo)) if pakai_produk else norm_promo(promo)

    seharusnya_set: dict = {}                          # (tanggal, toko, kunci) -> {label}
    for r in baris_dasar(k, "promo").itertuples(index=False):
        akun = teks(getattr(r, "account", None)).upper() or k.akun(r.kode_toko)
        for p in k.promo_wajib.get(akun, []):
            if _berlaku(p, r.tanggal):
                label = p["promo"] + (f" - {p['produk']}" if p.get("produk") else "")
                seharusnya_set.setdefault((r.tanggal, teks(r.kode_toko), kunci_item(p["promo"], p.get("produk"))), set()).add(label)

    selesai = {(r.tanggal, teks(r.kode_toko), kunci_item(r.promo, getattr(r, "produk", None)))
               for r in k.promo.itertuples(index=False) if _terisi(getattr(r, "status_input", None), k.cfg)}
    terinput = set(seharusnya_set) & selesai
    rincian = [detail(k, "promo", "promo_belum_input", kode_toko=t, tanggal=d, ket=" | ".join(sorted(seharusnya_set[(d, t, kc)])))
               for (d, t, kc) in sorted(set(seharusnya_set) - terinput, key=lambda x: (x[0], x[1], x[2]))]
    return [rumus.hitung_baris("promo", "total", len(seharusnya_set), len(terinput), 0, k.cfg,
                               len(seharusnya_set) > 0)], rincian
