"""Query baca data. Pembatasan hak akses (TL hanya timnya) ditegakkan DI SINI, bukan di UI."""
from __future__ import annotations

import pandas as pd

from services.galat import TidakBerwenang


def _cek_peran(user: dict) -> None:
    if user.get("peran") not in ("admin", "tl"):
        raise TidakBerwenang("Peran tidak dikenal")


def daftar_periode(repo) -> list[dict]:
    return sorted(repo.semua("periode"), key=lambda p: p["id"], reverse=True)


def nama_pengguna(repo) -> dict:
    return {p["id"]: p["nama"] for p in repo.semua("pengguna", kolom="id,nama")}


def manpower_tim(repo, periode: str, user: dict) -> pd.DataFrame:
    _cek_peran(user)
    eq = {"periode_id": periode}
    if user["peran"] == "tl":
        eq["tl_id"] = user["id"]
    return pd.DataFrame(repo.semua("manpower_periode", eq=eq))


def izin_manpower(repo, periode: str, id_manpower: str, user: dict) -> dict:
    """Pastikan manpower ada di periode dan (untuk TL) milik timnya. Mengembalikan baris manpower_periode."""
    _cek_peran(user)
    eq = {"periode_id": periode, "id_manpower": id_manpower}
    if user["peran"] == "tl":
        eq["tl_id"] = user["id"]
    baris = repo.semua("manpower_periode", eq=eq)
    if not baris:
        raise TidakBerwenang("Manpower tidak ditemukan di tim Anda")
    return baris[0]


def tabel_skor(repo, periode: str, user: dict) -> pd.DataFrame:
    """Satu baris per manpower: identitas + skor sistem/akhir + kategori."""
    mp = manpower_tim(repo, periode, user)
    if mp.empty:
        return pd.DataFrame(columns=["id_manpower", "nama", "tipe", "area", "tl_id", "tl_nama",
                                     "skor_sistem", "skor_akhir", "kategori"])
    skor = pd.DataFrame(repo.semua("skor_periode", eq={"periode_id": periode}))
    df = mp.merge(skor[["id_manpower", "skor_sistem", "skor_akhir", "kategori"]], on="id_manpower", how="left")
    df["tl_nama"] = df["tl_id"].map(nama_pengguna(repo)).fillna("-")
    return df[["id_manpower", "nama", "tipe", "area", "tl_id", "tl_nama", "skor_sistem", "skor_akhir", "kategori"]]


def ringkasan_manpower(repo, periode: str, id_manpower: str, user: dict) -> list[dict]:
    izin_manpower(repo, periode, id_manpower, user)
    return repo.semua("ringkasan_skor", eq={"periode_id": periode, "id_manpower": id_manpower}, urut="id")


def detail_temuan(repo, periode: str, id_manpower: str, user: dict) -> pd.DataFrame:
    izin_manpower(repo, periode, id_manpower, user)
    return pd.DataFrame(repo.semua("detail_temuan", eq={"periode_id": periode, "id_manpower": id_manpower}, urut="id"))


def adjustment_disetujui(repo, periode: str, id_manpower: str, user: dict) -> list[dict]:
    izin_manpower(repo, periode, id_manpower, user)
    return repo.semua("adjustment", eq={"periode_id": periode, "id_manpower": id_manpower, "status": "disetujui"}, urut="id")


def tren(repo, id_manpower: str, user: dict) -> pd.DataFrame:
    """Skor akhir per periode untuk satu manpower (hanya periode yang boleh dilihat pengguna)."""
    _cek_peran(user)
    eq = {"id_manpower": id_manpower}
    if user["peran"] == "tl":
        eq["tl_id"] = user["id"]
    boleh = {r["periode_id"] for r in repo.semua("manpower_periode", eq=eq)}
    skor = [r for r in repo.semua("skor_periode", eq={"id_manpower": id_manpower}) if r["periode_id"] in boleh]
    return pd.DataFrame(skor).sort_values("periode_id") if skor else pd.DataFrame(columns=["periode_id", "skor_akhir"])


def daftar_adjustment(repo, user: dict, periode: str | None = None, status: str | None = None) -> pd.DataFrame:
    _cek_peran(user)
    eq = {}
    if periode:
        eq["periode_id"] = periode
    if status:
        eq["status"] = status
    baris = repo.semua("adjustment", eq=eq, urut="id")
    if user["peran"] == "tl":
        boleh = {(r["periode_id"], r["id_manpower"])
                 for r in repo.semua("manpower_periode", eq={"tl_id": user["id"]})}
        baris = [b for b in baris if (b["periode_id"], b["id_manpower"]) in boleh]
    return pd.DataFrame(baris)


def monitoring_adjustment(repo, periode: str, user: dict) -> pd.DataFrame:
    """Jumlah dan persentase pengajuan per TL (khusus admin)."""
    from services.umum import wajib_admin
    wajib_admin(user)
    df = pd.DataFrame(repo.semua("v_monitoring_adjustment", eq={"periode_id": periode}))
    if not df.empty:
        df["tl_nama"] = df["tl_id"].map(nama_pengguna(repo)).fillna("-")
    return df


def spg_tim(repo, user: dict) -> pd.DataFrame:
    """Daftar SPG dalam tim TL beserta batas jam masuknya (dari master manpower)."""
    _cek_peran(user)
    eq = {"tipe": "SPG", "aktif": True}
    if user["peran"] == "tl":
        eq["tl_id"] = user["id"]
    return pd.DataFrame(repo.semua("manpower", kolom="id_manpower,nama,area,jam_batas_masuk,tl_id", eq=eq))


def detail_scope(repo, periode: str, user: dict) -> pd.DataFrame:
    """Semua temuan periode untuk manpower yang boleh dilihat pengguna (TL hanya timnya)."""
    tim = manpower_tim(repo, periode, user)
    if tim.empty:
        return pd.DataFrame()
    boleh = set(tim["id_manpower"])
    det = pd.DataFrame([d for d in repo.semua("detail_temuan", eq={"periode_id": periode}, urut="id")
                        if d["id_manpower"] in boleh])
    if det.empty:
        return det
    nama = dict(zip(tim["id_manpower"], tim["nama"]))
    det.insert(1, "nama", det["id_manpower"].map(nama))
    return det.drop(columns=[c for c in ("id", "data_tambahan") if c in det.columns])
