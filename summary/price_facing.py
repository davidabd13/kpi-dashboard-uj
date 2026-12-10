"""Komponen Price & facing: kelengkapan toko mandatory + akurasi (jumlah salah dari admin)."""
from __future__ import annotations

from . import rumus
from .konteks import Konteks, detail, toko_dari
from .util import ke_angka, teks


def hitung(k: Konteks) -> tuple[list[dict], list[dict]]:
    if not k.ada.get("price_facing", True):                # file hasil price & facing tidak diunggah -> tidak dinilai
        return [rumus.hitung_baris("price_facing", "kelengkapan", 0, 0, 0, k.cfg, False),
                rumus.hitung_baris("price_facing", "akurasi", 0, 0, 0, k.cfg, False)], []
    # Referensi per SPG-MD: dasar "referensi" = semua toko milik manpower; selain itu dibatasi ke toko yang
    # direncanakan/dikunjungi. Referensi tanpa nama (global) selalu dibatasi ke toko yang dikunjungi/direncanakan.
    basis = k.cfg.get("dasar_penyebut", {}).get("price_facing", "visit")
    dasar = toko_dari(k, "itinerary" if basis == "itinerary" else "visit")
    wajib = (set(k.pf_orang) if basis == "referensi" else set(k.pf_orang) & dasar) | (set(k.pf_global) & dasar)
    diinput: dict[str, list] = {}                      # toko -> [salah, item]
    for r in k.price_facing.itertuples(index=False):
        t = teks(r.kode_toko)
        if t not in wajib:
            continue
        s = diinput.setdefault(t, [0.0, None])
        s[0] += ke_angka(r.jumlah_salah) or 0.0
        item = ke_angka(getattr(r, "jumlah_item", None))
        if item is not None:
            s[1] = (s[1] or 0.0) + item

    rincian = [detail(k, "price_facing", "toko_tidak_diinput", kode_toko=t,
                      ket="Toko mandatory tidak ada di data price & facing")
               for t in sorted(wajib - set(diinput))]

    ada_item = bool(diinput) and all(v[1] is not None for v in diinput.values())
    if ada_item:
        penyebut, salah = sum(v[1] for v in diinput.values()), sum(v[0] for v in diinput.values())
    else:                                              # tanpa jumlah item: hitung per toko
        penyebut, salah = len(diinput), sum(1 for v in diinput.values() if v[0] > 0)
    for t in sorted(diinput):
        if diinput[t][0] > 0:
            ket = f"{diinput[t][0]:g} salah" + (f" dari {diinput[t][1]:g} item" if ada_item else "")
            rincian.append(detail(k, "price_facing", "price_facing_salah", kode_toko=t, ket=ket))

    berlaku = len(wajib) > 0
    baris = [
        rumus.hitung_baris("price_facing", "kelengkapan", len(wajib), len(diinput), 0, k.cfg, berlaku),
        rumus.hitung_baris("price_facing", "akurasi", penyebut, penyebut, salah, k.cfg, berlaku),
    ]
    return baris, rincian
