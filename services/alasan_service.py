"""Pengaturan daftar alasan adjustment (dropdown untuk TL)."""
from __future__ import annotations

import re

from services.galat import GagalValidasi
from services.umum import catat_audit, wajib_admin


def daftar_alasan(repo, hanya_aktif: bool = False) -> list[dict]:
    baris = repo.semua("kategori_alasan", urut="urutan")
    return [b for b in baris if b.get("aktif", True)] if hanya_aktif else baris


def _slug(nama: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", nama.lower()).strip("_") or "alasan"


def simpan_alasan(repo, admin: dict, baris: list[dict]) -> int:
    """baris: [{kode (boleh kosong untuk baru), nama, wajib_bukti, aktif, urutan}]. Alasan tidak dihapus (sudah dipakai
    pengajuan); nonaktifkan saja agar hilang dari dropdown TL."""
    wajib_admin(admin)
    lama = {b["kode"]: b for b in repo.semua("kategori_alasan")}
    dipakai, hasil = set(lama), []
    for i, b in enumerate(baris, start=1):
        nama = str(b.get("nama") or "").strip()
        if not nama:
            continue
        kode = str(b.get("kode") or "").strip()
        if not kode:
            dasar = _slug(nama)
            kode, n = dasar, 2
            while kode in dipakai:
                kode, n = f"{dasar}_{n}", n + 1
        dipakai.add(kode)
        jenis = str(b.get("jenis_absen") or "").strip().upper() or None
        if jenis not in (None, "SKD", "S", "I"):
            raise GagalValidasi(f"Jenis absen '{jenis}' tidak dikenal. Pilihan: SKD, S, I (atau kosong)")
        hasil.append({"kode": kode, "nama": nama, "wajib_bukti": bool(b.get("wajib_bukti")),
                      "aktif": bool(b.get("aktif", True)), "urutan": int(b.get("urutan") or i), "jenis_absen": jenis})
    if not hasil:
        raise GagalValidasi("Minimal harus ada satu alasan")
    if not any(h["aktif"] for h in hasil):
        raise GagalValidasi("Minimal satu alasan harus aktif agar TL bisa memilih")
    repo.upsert("kategori_alasan", hasil, "kode")
    catat_audit(repo, admin, "ubah_alasan_adjustment", "kategori_alasan", None,
                sebelum=[{k: lama[h["kode"]].get(k) for k in ("kode", "nama", "wajib_bukti", "aktif")} for h in hasil if h["kode"] in lama],
                sesudah=hasil)
    return len(hasil)
