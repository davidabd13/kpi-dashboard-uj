"""Komponen Expired date: semua toko yang dicover wajib diinput minimal 1x per bulan."""
from __future__ import annotations

from . import rumus
from .konteks import Konteks, detail, toko_dasar
from .util import teks


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    if not k.ada.get("expired_date", True):                # file expired date tidak diunggah -> tidak dinilai
        return [rumus.hitung_baris("expired", "total", 0, 0, 0, k.cfg, False)], []
    wajib = toko_dasar(k, "expired")
    ada = {teks(x) for x in k.expired["kode_toko"]} & wajib
    rincian = [detail(k, "expired", "expired_belum_input", kode_toko=t, ket="Belum ada input expired date bulan ini")
               for t in sorted(wajib - ada)]
    return [rumus.hitung_baris("expired", "total", len(wajib), len(ada), 0, k.cfg, len(wajib) > 0)], rincian
