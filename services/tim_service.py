"""Pengaturan tim oleh TL: batas jam masuk per SPG."""
from __future__ import annotations

from services.galat import GagalValidasi, TidakBerwenang
from services.umum import catat_audit, sekarang
from summary.util import ke_jam


def ubah_jam_batas(repo, user: dict, id_manpower: str, jam) -> None:
    if user["peran"] not in ("tl", "admin"):
        raise TidakBerwenang("Tidak berwenang")
    mp = repo.semua("manpower", eq={"id_manpower": id_manpower})
    if not mp:
        raise GagalValidasi("Manpower tidak ditemukan")
    if user["peran"] == "tl" and mp[0]["tl_id"] != user["id"]:
        raise TidakBerwenang("Manpower ini bukan anggota tim Anda")
    if mp[0]["tipe"] != "SPG":
        raise GagalValidasi("Batas jam hanya dapat diatur per orang untuk SPG; MD memakai 09:00 yang berlaku umum")
    baru = ke_jam(jam)
    if baru is None:
        raise GagalValidasi("Format jam tidak valid (contoh 09:30)")
    lama = mp[0]["jam_batas_masuk"]
    repo.perbarui("manpower", {"jam_batas_masuk": baru.isoformat(), "diubah_at": sekarang().isoformat()},
                  id_manpower=id_manpower)
    catat_audit(repo, user, "ubah_jam_batas", "manpower", id_manpower, sebelum={"jam": lama},
                sesudah={"jam": baru.isoformat()})
