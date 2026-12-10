"""Komponen Dokumentasi sewa: 1x per bulan sesuai SKP aktif dan itinerary."""
from __future__ import annotations

from . import rumus
from .konteks import Konteks, detail
from .util import ke_angka, ke_bool, norm_promo, teks


def _valid(r) -> bool:
    return bool(ke_bool(getattr(r, "ada_foto", None))) or bool(teks(getattr(r, "link_foto", None)))


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    if not k.ada.get("dokumentasi_sewa", True):            # file dokumentasi tidak diunggah -> tidak dinilai
        return [rumus.hitung_baris("dokumentasi", "total", 0, 0, 0, k.cfg, False)], []
    itin_toko = {teks(x) for x in k.itinerary["kode_toko"]}
    docs = [r for r in k.dokumentasi.itertuples(index=False) if _valid(r)]
    seharusnya = terinput = 0
    rincian = []
    for s in k.skp.itertuples(index=False):
        toko = teks(s.kode_toko)
        if toko not in itin_toko:
            continue
        min_dok = ke_angka(getattr(s, "min_dokumentasi", None))
        min_dok = 1 if min_dok is None else int(min_dok)
        if min_dok <= 0:
            continue
        id_skp, jenis = teks(s.id_skp), norm_promo(getattr(s, "jenis_display", None))
        cocok = 0
        for d in docs:
            if teks(d.kode_toko) != toko:
                continue
            d_skp = teks(getattr(d, "id_skp", None))
            if (d_skp and d_skp == id_skp) or (not d_skp and norm_promo(getattr(d, "jenis_display", None)) == jenis):
                cocok += 1
        selesai = min(cocok, min_dok)
        seharusnya += min_dok
        terinput += selesai
        if selesai < min_dok:
            rincian.append(detail(k, "dokumentasi", "dokumentasi_belum", kode_toko=toko,
                                  ket=f"{teks(getattr(s, 'jenis_display', None)) or 'Display'} ({id_skp}): {selesai}/{min_dok}"))
    return [rumus.hitung_baris("dokumentasi", "total", seharusnya, terinput, 0, k.cfg, seharusnya > 0)], rincian
