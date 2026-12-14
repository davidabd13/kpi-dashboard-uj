"""Pengajuan, persetujuan, penolakan, dan pembatalan adjustment (koreksi jumlah)."""
from __future__ import annotations

import datetime as dt

from services import data_service
from services.galat import GagalValidasi, TidakBerwenang
from services.skor_service import hitung_ulang_skor
from services.umum import catat_audit, hari_ini, sekarang, wajib_admin
from summary.adjustment_calc import KOMPONEN_KOREKSI_SALAH, terapkan_adjustment
from summary.config import konfigurasi_untuk

AKTIF = ("diajukan", "disetujui")


def _periode(repo, periode: str) -> dict:
    p = repo.semua("periode", eq={"id": periode})
    if not p:
        raise GagalValidasi(f"Periode {periode} belum ada")
    return p[0]


def kapasitas(rows: list[dict], komponen: str, sub: str, sudah_diajukan: int = 0) -> tuple[dict | None, int]:
    """Sisa jumlah yang masih bisa dikoreksi untuk satu (komponen, sub)."""
    r = next((x for x in rows if x["komponen"] == komponen and x["sub_komponen"] == sub), None)
    if r is None or not r["berlaku"] or (r["bobot"] or 0) <= 0 or komponen == "visit":
        return None, 0
    if (komponen, sub) in KOMPONEN_KOREKSI_SALAH:
        total = r["jumlah_salah"]
    else:
        total = r["jumlah_seharusnya"] - r["jumlah_terinput"]
    return r, max(0, int(total) - sudah_diajukan)


# Jenis temuan yang dapat dikoreksi satu per satu (tiap temuan = 1 jumlah). Akurasi price & facing memakai jumlah.
# 'jam_masuk_janggal' dan 'jam_toko_belum_diisi' hanya catatan, tidak bisa di-adjust.
JENIS_PER_SUB = {
    ("absensi", "keterlambatan"): {"terlambat", "masuk_sebelum_jam_minimal"},
    ("absensi", "izin"): {"alpha", "izin_tanpa_keterangan", "tanpa_info_itinerary"},
    ("price_facing", "kelengkapan"): {"toko_tidak_diinput"},
    ("dokumentasi", "total"): {"dokumentasi_belum"},
    ("promo", "total"): {"promo_belum_input"},
    ("expired", "total"): {"expired_belum_input"},
}


def tanda(d: dict) -> tuple:
    """Identitas satu temuan (stabil walau detail_temuan dihitung ulang)."""
    return (str(d.get("jenis_temuan") or ""), str(d.get("kode_toko") or ""),
            str(d.get("tanggal") or "")[:10], str(d.get("keterangan") or ""))


def _rincian_aktif(adjustments: list[dict]) -> set:
    return {tanda(r) for a in adjustments if a["status"] in AKTIF for r in (a.get("rincian") or [])}


def temuan_untuk_adjust(repo, user: dict, periode: str, id_manpower: str, komponen: str, sub: str) -> list[dict]:
    """Temuan yang masih bisa dikoreksi (belum diajukan/disetujui). Kosong bila jenis ini dikoreksi dengan jumlah."""
    sah = JENIS_PER_SUB.get((komponen, sub))
    if not sah:
        return []
    data_service.izin_manpower(repo, periode, id_manpower, user)
    terpakai = _rincian_aktif(repo.semua("adjustment", eq={"periode_id": periode, "id_manpower": id_manpower,
                                                        "komponen": komponen, "sub_komponen": sub}))
    temuan = repo.semua("detail_temuan", eq={"periode_id": periode, "id_manpower": id_manpower, "komponen": komponen}, urut="id")
    return [{k: t.get(k) for k in ("jenis_temuan", "kode_toko", "tanggal", "keterangan")}
            for t in temuan if t["jenis_temuan"] in sah and tanda(t) not in terpakai]


def ajukan(repo, user: dict, periode: str, id_manpower: str, komponen: str, sub: str,
           koreksi: int, kategori_alasan: str, keterangan: str, link_bukti: str | None = None,
           rincian: list[dict] | None = None) -> int:
    """Ajukan koreksi. Bila `rincian` (daftar temuan: toko/tanggal) diberikan, jumlah koreksi = banyak temuan
    yang dipilih; bila tidak, memakai jumlah `koreksi`."""
    if user["peran"] not in ("tl", "admin"):
        raise TidakBerwenang("Hanya TL yang dapat mengajukan adjustment")
    data_service.izin_manpower(repo, periode, id_manpower, user)           # TL hanya untuk timnya
    p = _periode(repo, periode)
    if p["status"] != "terbuka":
        raise GagalValidasi("Periode sudah ditutup (closing); adjustment tidak dapat diajukan")
    batas = p.get("batas_adjustment")
    if batas and hari_ini() > dt.date.fromisoformat(batas[:10]):
        raise GagalValidasi(f"Batas pengajuan adjustment ({batas[:10]}) sudah lewat")

    kat = repo.semua("kategori_alasan", eq={"kode": kategori_alasan})
    if not kat or not kat[0].get("aktif", True):
        raise GagalValidasi("Kategori alasan tidak dikenal atau sudah dinonaktifkan")
    if not (keterangan or "").strip():
        raise GagalValidasi("Keterangan wajib diisi")
    if kat[0]["wajib_bukti"] and not (link_bukti or "").strip():
        raise GagalValidasi(f"Kategori '{kat[0]['nama']}' wajib melampirkan link bukti")

    aktif = repo.semua("adjustment", eq={"periode_id": periode, "id_manpower": id_manpower,
                                         "komponen": komponen, "sub_komponen": sub})
    rincian_simpan = None
    if rincian:
        sah = JENIS_PER_SUB.get((komponen, sub))
        if not sah:
            raise GagalValidasi("Komponen ini dikoreksi dengan jumlah, bukan per temuan")
        pilih = [tanda(r) for r in rincian]
        if len(set(pilih)) != len(pilih):
            raise GagalValidasi("Ada temuan yang dipilih dua kali")
        ada = {tanda(t) for t in repo.semua("detail_temuan", eq={"periode_id": periode, "id_manpower": id_manpower,
                                                                  "komponen": komponen}) if t["jenis_temuan"] in sah}
        if [t for t in pilih if t not in ada]:
            raise GagalValidasi("Ada temuan yang dipilih tidak ditemukan pada data periode ini")
        if [t for t in pilih if t in _rincian_aktif(aktif)]:
            raise GagalValidasi("Ada temuan yang sudah pernah diajukan/disetujui di adjustment lain")
        koreksi = len(pilih)
        rincian_simpan = [dict(zip(("jenis_temuan", "kode_toko", "tanggal", "keterangan"), t)) for t in pilih]
    if int(koreksi) < 1:
        raise GagalValidasi("Jumlah koreksi minimal 1")

    rows = repo.semua("ringkasan_skor", eq={"periode_id": periode, "id_manpower": id_manpower}, urut="id")
    terpakai = sum(a["koreksi_jumlah"] for a in aktif if a["status"] in AKTIF)
    baris, sisa = kapasitas(rows, komponen, sub, terpakai)
    if baris is None:
        raise GagalValidasi("Komponen ini tidak berlaku untuk manpower tersebut")
    if int(koreksi) > sisa:
        raise GagalValidasi(f"Koreksi melebihi temuan sistem. Sisa yang dapat dikoreksi: {sisa}")

    baru = repo.sisip("adjustment", [{
        "periode_id": periode, "id_manpower": id_manpower, "komponen": komponen, "sub_komponen": sub,
        "koreksi_jumlah": int(koreksi), "kategori_alasan": kategori_alasan, "keterangan": keterangan.strip(),
        "link_bukti": (link_bukti or "").strip() or None, "status": "diajukan", "diajukan_oleh": user["id"],
        "rincian": rincian_simpan}])[0]
    catat_audit(repo, user, "ajukan", "adjustment", baru["id"], sesudah={
        "id_manpower": id_manpower, "komponen": komponen, "sub": sub, "koreksi": int(koreksi),
        "rincian": rincian_simpan}, alasan=keterangan)
    return baru["id"]


def setujui(repo, cfg: dict, admin: dict, ids: list[int]) -> list[str]:
    """Setujui banyak adjustment sekaligus. Mengembalikan catatan/peringatan."""
    wajib_admin(admin)
    terpilih = [a for a in repo.semua("adjustment", dalam={"id": ids}) if a["status"] == "diajukan"]
    if not terpilih:
        raise GagalValidasi("Tidak ada pengajuan berstatus 'diajukan' pada pilihan Anda")
    catatan, periode_terdampak = [], set()
    for idm_periode in sorted({(a["periode_id"], a["id_manpower"]) for a in terpilih}):
        periode, idm = idm_periode
        if _periode(repo, periode)["status"] != "terbuka":
            raise GagalValidasi(f"Periode {periode} sudah ditutup")
        mp = data_service.izin_manpower(repo, periode, idm, admin)
        cfg_tipe = konfigurasi_untuk(cfg, mp["tipe"])
        rows = repo.semua("ringkasan_skor", eq={"periode_id": periode, "id_manpower": idm}, urut="id")
        disetujui = repo.semua("adjustment", eq={"periode_id": periode, "id_manpower": idm, "status": "disetujui"}, urut="id")
        for a in sorted((x for x in terpilih if (x["periode_id"], x["id_manpower"]) == idm_periode), key=lambda x: x["id"]):
            _, _, log = terapkan_adjustment(rows, disetujui + [a], cfg_tipe)
            entri = log[-1]
            if not entri["diterapkan"]:
                catatan.append(f"#{a['id']} dilewati: {entri['catatan']}")
                continue
            if entri["dibatasi"]:
                catatan.append(f"#{a['id']} dibatasi menjadi {entri['koreksi_efektif']} (koreksi diajukan {a['koreksi_jumlah']})")
            s, b = entri["sebelum"], entri["sesudah"]
            repo.perbarui("adjustment", {
                "status": "disetujui", "diputuskan_oleh": admin["id"], "diputuskan_at": sekarang().isoformat(),
                "jumlah_sebelum": s["jumlah"], "jumlah_sesudah": b["jumlah"], "persen_sebelum": s["persen"],
                "persen_sesudah": b["persen"], "skor_sebelum": round(s["skor"], 4), "skor_sesudah": round(b["skor"], 4)},
                id=a["id"])
            catat_audit(repo, admin, "setujui", "adjustment", a["id"], sebelum=s, sesudah=b)
            disetujui.append(a)
            periode_terdampak.add(periode)
    for p in periode_terdampak:
        hitung_ulang_skor(repo, cfg, p)
    return catatan


def tolak(repo, admin: dict, ids: list[int], alasan: str) -> int:
    wajib_admin(admin)
    if not (alasan or "").strip():
        raise GagalValidasi("Alasan penolakan wajib diisi")
    n = 0
    for a in repo.semua("adjustment", dalam={"id": ids}):
        if a["status"] != "diajukan":
            continue
        repo.perbarui("adjustment", {"status": "ditolak", "alasan_penolakan": alasan.strip(),
                                     "diputuskan_oleh": admin["id"], "diputuskan_at": sekarang().isoformat()}, id=a["id"])
        catat_audit(repo, admin, "tolak", "adjustment", a["id"], alasan=alasan.strip())
        n += 1
    return n


def batalkan(repo, cfg: dict, user: dict, id_adj: int, alasan: str) -> None:
    """Pembatalan = status 'dibatalkan' + catatan audit baru (data lama tidak dihapus)."""
    a = repo.semua("adjustment", eq={"id": id_adj})
    if not a:
        raise GagalValidasi("Pengajuan tidak ditemukan")
    a = a[0]
    if not (alasan or "").strip():
        raise GagalValidasi("Alasan pembatalan wajib diisi")
    if _periode(repo, a["periode_id"])["status"] != "terbuka":
        raise GagalValidasi("Periode sudah ditutup")
    if user["peran"] == "tl":
        data_service.izin_manpower(repo, a["periode_id"], a["id_manpower"], user)
        if a["diajukan_oleh"] != user["id"] or a["status"] != "diajukan":
            raise TidakBerwenang("TL hanya dapat membatalkan pengajuannya sendiri yang masih berstatus diajukan")
    elif user["peran"] != "admin":
        raise TidakBerwenang("Tidak berwenang")
    if a["status"] not in AKTIF:
        raise GagalValidasi("Hanya pengajuan berstatus diajukan/disetujui yang dapat dibatalkan")
    repo.perbarui("adjustment", {"status": "dibatalkan"}, id=id_adj)
    catat_audit(repo, user, "batalkan", "adjustment", id_adj, sebelum={"status": a["status"]},
                sesudah={"status": "dibatalkan"}, alasan=alasan.strip())
    if a["status"] == "disetujui":
        hitung_ulang_skor(repo, cfg, a["periode_id"])
