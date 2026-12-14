"""Alur Update Data: validasi file -> hitung (pratinjau) -> simpan -> riwayat upload."""
from __future__ import annotations

import datetime as dt
import io

import pandas as pd

from services import jadwal_service
from services.galat import GagalValidasi
from services.skor_service import hitung_ulang_skor
from services.umum import catat_audit, hari_ini, sekarang, wajib_admin
from summary import laporan
from summary.config import muat_alias
from summary.hitung import HasilPeriode, hitung_periode
from summary.loader import baca_dan_validasi
from summary.skema import KOLOM, TIPE_VALID
from summary.util import ke_jam, norm_besar, teks
from summary.validator import HasilValidasi
from core.db import baris_json


def validasi_semua(file_map: dict, mapping: dict) -> dict[str, HasilValidasi]:
    """file_map: {jenis: file-like (punya .name)}. Hanya jenis yang diunggah yang diproses."""
    return {j: baca_dan_validasi(f, j, mapping, nama_file=getattr(f, "name", None))
            for j, f in file_map.items() if f is not None}


def _peta_tl(repo) -> dict:
    """nama/username TL (huruf kecil) -> id pengguna."""
    peta = {}
    for p in repo.semua("pengguna", eq={"peran": "tl"}):
        peta[p["nama"].strip().lower()] = p["id"]
        peta[p["username"].strip().lower()] = p["id"]
        wil = (p.get("wilayah") or "").strip().lower()
        if wil:                                   # TL dicocokkan lewat Regional: "Jakarta 1" / "TL Jakarta 1"
            peta[wil] = p["id"]
            peta["tl " + wil] = p["id"]
    return peta


def _wajib_tipe_valid(master: pd.DataFrame) -> None:
    """Tipe manpower (kolom Jabatan) harus MD MIX / MD MOD / SPG; database menolak nilai lain."""
    salah = master[~master["tipe"].map(norm_besar).isin(TIPE_VALID)]
    if salah.empty:
        return
    contoh = "; ".join(f"{teks(r.nama)} (jabatan: '{teks(r.tipe) or 'kosong'}')"
                       for r in salah.head(5).itertuples(index=False))
    sisa = f" dan {len(salah) - 5} lainnya" if len(salah) > 5 else ""
    raise GagalValidasi(f"{len(salah)} manpower punya jabatan yang tidak dikenal. Jabatan harus salah satu dari "
                        f"{', '.join(TIPE_VALID)}. Contoh: {contoh}{sisa}. Perbaiki kolom Jabatan pada file laporan call.")


def hitung_pratinjau(repo, cfg: dict, hasil_validasi: dict[str, HasilValidasi], periode: str, alias_cfg: dict | None = None) -> tuple[HasilPeriode, dict]:
    """Hitung skor dari file yang sudah divalidasi, TANPA menyimpan apa pun."""
    gagal = [e for h in hasil_validasi.values() for e in h.errors]
    if gagal:
        raise GagalValidasi("Perbaiki dulu error pada file:\n" + "\n".join(gagal))
    if "laporan_call" not in hasil_validasi:
        raise GagalValidasi("File laporan target call wajib diunggah")
    data = {j: h.df for j, h in hasil_validasi.items() if j != "laporan_call"}
    akun_ref = set(data["ref_promo_wajib"]["account"]) if "ref_promo_wajib" in data else set()
    turunan, info = laporan.turunkan(hasil_validasi["laporan_call"].df, muat_alias() if alias_cfg is None else alias_cfg, akun_ref,
                                     peta_area=cfg.get("peta_area"))
    data.update(turunan)                       # master manpower, itinerary, visit, absensi dari laporan call

    _wajib_tipe_valid(data["master_manpower"])

    master = data["master_manpower"].copy()
    master["jam_batas_masuk"] = None                      # standar jam masuk kini per toko (jam_toko), bukan per orang
    data["master_manpower"] = master
    data["jam_toko"] = jadwal_service.untuk_hitung(repo)   # rentang jam masuk toko stay yang diisi TL

    hasil = hitung_periode(data, periode, cfg)
    hasil.peringatan = info + hasil.peringatan
    per_tim = hasil.manpower["tim"].map(teks).value_counts()
    hasil.peringatan.insert(0, "Info jumlah manpower per tim: " + "; ".join(f"{t} = {n}" for t, n in per_tim.items()) +
                            f" (total {int(per_tim.sum())}). Bila tidak sesuai, atur di Pengaturan > Tim & Area.")
    peta = _peta_tl(repo)
    tl_map = {}
    for nama_tl in sorted(set(hasil.manpower["tl"].map(teks))):
        tl_map[nama_tl] = peta.get(nama_tl.lower())
        if tl_map[nama_tl] is None:
            hasil.peringatan.append(f"Regional '{nama_tl}' tidak cocok dengan wilayah/nama TL mana pun; manpower-nya hanya terlihat admin. "
                                    "Isi kolom wilayah pada pengguna TL (Pengaturan > Pengguna) agar sama dengan Regional")
    return hasil, tl_map


def simpan(repo, cfg: dict, admin: dict, periode: str, hasil: HasilPeriode, tl_map: dict, info_file: list[dict]) -> list[str]:
    """Simpan hasil ke database. Skor sistem periode ini ditimpa; adjustment TIDAK disentuh."""
    wajib_admin(admin)
    ada = repo.semua("periode", eq={"id": periode})
    if ada and ada[0]["status"] == "closing":
        raise GagalValidasi(f"Periode {periode} sudah ditutup; upload ulang tidak diizinkan")
    batas = hari_ini() + dt.timedelta(days=int(cfg["proses"]["batas_adjustment_hari"]))

    mp = hasil.manpower.copy()
    mp["tl_id"] = mp["tl"].map(lambda x: tl_map.get(teks(x)))
    master = mp[["id_manpower", "nama", "tipe", "tl_id", "area", "tim", "jam_batas_masuk"]].assign(aktif=True)

    # Satu panggilan = satu transaksi di database: semua tabel terisi, atau tidak ada yang berubah.
    # Batas adjustment periode yang sudah ada tidak diperpanjang oleh upload ulang (diatur di fungsi SQL).
    try:
        repo.rpc("simpan_periode", {
            "p_periode": periode,
            "p_batas": batas.isoformat(),
            "p_manpower": baris_json(master),
            "p_mp_periode": baris_json(mp[["periode_id", "id_manpower", "nama", "tipe", "tl_id", "area", "tim", "jam_batas_masuk"]]),
            "p_ringkasan": baris_json(hasil.ringkasan),
            "p_detail": baris_json(hasil.detail),
        })
    except Exception as e:  # noqa: BLE001  (galat dari database; tidak ada data yang berubah)
        pesan = str(e)
        if "simpan_periode" in pesan and ("does not exist" in pesan or "Could not find" in pesan or "PGRST202" in pesan):
            raise GagalValidasi("Fungsi simpan_periode belum ada di database. Jalankan sql/009_tim_area.sql "
                                "di Supabase SQL Editor, lalu coba lagi.") from e
        raise GagalValidasi(f"Gagal menyimpan ke database; tidak ada data yang berubah. Detail: {pesan[:300]}") from e

    catatan = hitung_ulang_skor(repo, cfg, periode)       # sekaligus menerapkan adjustment disetujui yang sudah ada
    baru = jadwal_service.catat_toko_stay(repo, hasil.toko_stay, tl_map)
    if baru:
        catatan.append(f"{len(baru)} toko stay baru ditambahkan ke Jadwal Shift. Isi jam masuknya, lalu unggah ulang laporan call "
                       f"(contoh: {', '.join(baru[:3])})")
    for f in info_file:
        repo.sisip("upload_log", [{"periode_id": periode, "jenis_file": f["jenis"], "nama_file": f["nama"],
                                   "jumlah_baris": f["baris"], "diupload_oleh": admin["id"]}])
    catat_audit(repo, admin, "upload_data", "periode", periode,
                sesudah={"manpower": len(mp), "file": [f["jenis"] for f in info_file]})
    repo.rpc("bersihkan_detail_lama", {"p_bulan": int(cfg["proses"]["retensi_detail_bulan"])})
    return catatan


def riwayat_upload(repo, periode: str | None = None) -> pd.DataFrame:
    df = pd.DataFrame(repo.semua("upload_log", eq={"periode_id": periode} if periode else None, urut="id"))
    if df.empty:
        return df
    nama = {p["id"]: p["nama"] for p in repo.semua("pengguna", kolom="id,nama")}
    df["diupload_oleh"] = df["diupload_oleh"].map(nama)
    return df.sort_values("id", ascending=False)


def template_xlsx(jenis: str, mapping: dict) -> bytes:
    """Template xlsx kosong + lembar petunjuk kolom, agar format file admin seragam."""
    spec = mapping[jenis]
    kolom = [s["header"][0] for s in spec.values() if s.get("di_template", True)]
    petunjuk = pd.DataFrame([{"Kolom": s["header"][0], "Wajib ada": "Ya" if s.get("wajib") else "Tidak",
                              "Tipe": s.get("tipe", "teks"), "Nama lain yang diterima": ", ".join(s["header"][1:]),
                              "Catatan": "" if s.get("di_template", True) else "Opsional, tidak perlu diisi"}
                             for s in spec.values()])
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as w:
        pd.DataFrame(columns=kolom).to_excel(w, sheet_name="Data", index=False)
        petunjuk.to_excel(w, sheet_name="Petunjuk", index=False)
    return bio.getvalue()
