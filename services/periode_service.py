"""Closing periode: skor final dan adjustment dikunci."""
from __future__ import annotations

from services.galat import GagalValidasi
from services.skor_service import hitung_ulang_skor
from services.umum import catat_audit, sekarang, wajib_admin


def tutup_periode(repo, cfg: dict, admin: dict, periode: str, tolak_sisa: bool = False,
                  alasan_tolak: str = "Periode ditutup (closing)") -> int:
    """Tutup periode. Bila masih ada pengajuan 'diajukan', admin harus memilih menolak semuanya."""
    wajib_admin(admin)
    p = repo.semua("periode", eq={"id": periode})
    if not p:
        raise GagalValidasi("Periode tidak ditemukan")
    if p[0]["status"] == "closing":
        raise GagalValidasi("Periode sudah ditutup")
    menunggu = repo.semua("adjustment", eq={"periode_id": periode, "status": "diajukan"})
    if menunggu and not tolak_sisa:
        raise GagalValidasi(f"Masih ada {len(menunggu)} pengajuan yang belum diputuskan. "
                            "Putuskan dulu, atau pilih tolak otomatis saat closing.")
    for a in menunggu:
        repo.perbarui("adjustment", {"status": "ditolak", "alasan_penolakan": alasan_tolak,
                                     "diputuskan_oleh": admin["id"], "diputuskan_at": sekarang().isoformat()}, id=a["id"])
        catat_audit(repo, admin, "tolak", "adjustment", a["id"], alasan=alasan_tolak)
    hitung_ulang_skor(repo, cfg, periode)
    repo.perbarui("periode", {"status": "closing", "closed_at": sekarang().isoformat(), "closed_by": admin["id"],
                              "pengaturan_snapshot": cfg}, id=periode)
    catat_audit(repo, admin, "closing", "periode", periode, sesudah={"ditolak_otomatis": len(menunggu)})
    return len(menunggu)
