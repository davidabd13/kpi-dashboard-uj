"""Turunkan master manpower, itinerary, realisasi visit, dan absensi dari SATU file laporan target call.

Aturan:
- Satu baris = satu toko yang direncanakan (itinerary). Actual Call = 1 berarti dikunjungi (realisasi visit).
- Jam masuk satu hari = Check In PALING AWAL dari visit hari itu (dasar penilaian keterlambatan).
- Hari tanpa satu pun visit tidak membuat baris absensi; hari itu terdeteksi sebagai "tanpa info" pada komponen izin
  dan bisa di-adjust TL bila beralasan.
- TL ditentukan dari kolom Regional (Jakarta 1 / Jakarta 2 / Outer Island*).
- ID manpower = nama SPG-MD (huruf besar, spasi dirapikan); kode toko = nama toko dengan cara yang sama.
"""
from __future__ import annotations

import re

import pandas as pd

from .skema import buat_df
from .util import ke_angka, ke_jam, norm_besar, teks


def wilayah_dari_regional(regional) -> str:
    """'Jakarta 1' -> 'Jakarta 1'; 'Outer Island East'/'West' -> 'Outer Island'; lainnya apa adanya."""
    s = teks(regional)
    low = s.lower()
    if re.search(r"jakarta\s*1\b", low):
        return "Jakarta 1"
    if re.search(r"jakarta\s*2\b", low):
        return "Jakarta 2"
    if low.startswith("outer island"):
        return "Outer Island"
    return s


def bangun_alias(alias_cfg: dict | None, akun_ref=()) -> list[tuple[str, str]]:
    """Daftar (awalan, account) terurut dari awalan terpanjang. Nama account otomatis menjadi awalan."""
    pasangan = {}
    for akun in akun_ref:
        if teks(akun):
            pasangan[norm_besar(akun)] = norm_besar(akun)
    for akun, daftar in (alias_cfg or {}).items():
        a = norm_besar(akun)
        pasangan[a] = a
        for awalan in daftar or []:
            pasangan[norm_besar(awalan)] = a
    return sorted(pasangan.items(), key=lambda x: -len(x[0]))


def account_toko(nama_toko: str, alias: list[tuple[str, str]]) -> str:
    s = norm_besar(nama_toko)
    for awalan, akun in alias:
        if s == awalan or s.startswith(awalan + " "):
            return akun
    return ""


def turunkan(laporan: pd.DataFrame, alias_cfg: dict | None = None, akun_ref=()) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """laporan: DataFrame kolom kanonik 'laporan_call'. Mengembalikan (4 DataFrame turunan, peringatan)."""
    peringatan: list[str] = []
    d = laporan.copy().reset_index(drop=True)
    d["id"] = d["nama"].map(norm_besar)
    d["toko_n"] = d["toko"].map(norm_besar)
    d["aktual"] = d["actual_call"].map(lambda v: (ke_angka(v) or 0) >= 1)
    d = d[(d["id"] != "") & (d["toko_n"] != "")]

    # Duplikat (orang, tanggal, toko): simpan yang aktual lebih dulu
    sebelum = len(d)
    d = d.sort_values("aktual", ascending=False, kind="stable").drop_duplicates(["id", "tanggal", "toko_n"]).sort_index()
    if len(d) < sebelum:
        peringatan.append(f"{sebelum - len(d)} baris ganda (orang + tanggal + toko sama) digabung")

    # Master manpower
    master, tidak_konsisten = [], 0
    for idm, g in d.groupby("id", sort=False):
        pilih = lambda kolom: g[kolom].map(teks).replace("", pd.NA).dropna().mode()  # noqa: E731
        jab, reg, area = pilih("jabatan"), pilih("regional"), pilih("area")
        if g["jabatan"].nunique() > 1 or g["regional"].nunique() > 1 or g["area"].nunique() > 1:
            tidak_konsisten += 1
        master.append({"id_manpower": idm, "nama": teks(g["nama"].iloc[0]),
                       "tipe": norm_besar(jab.iloc[0]) if len(jab) else "",
                       "tl": wilayah_dari_regional(reg.iloc[0]) if len(reg) else "",
                       "area": teks(area.iloc[0]) if len(area) else "", "aktif": True})
    if tidak_konsisten:
        peringatan.append(f"{tidak_konsisten} manpower punya jabatan/regional/area yang berbeda antar baris; "
                          "dipakai nilai yang paling sering muncul")

    # Account dari awalan nama toko
    alias = bangun_alias(alias_cfg, akun_ref)
    d["account"] = d["toko_n"].map(lambda s: account_toko(s, alias))
    tanpa = d[d["account"] == ""]
    if len(tanpa):
        awal = tanpa["toko_n"].str.split().str[0].value_counts().head(5)
        peringatan.append(f"{len(tanpa)} baris ({100 * len(tanpa) / len(d):.0f}%) belum terpetakan ke account promo "
                          f"(tidak ada kewajiban promo untuk toko ini). Awalan terbanyak: "
                          + ", ".join(f"{k} ({v})" for k, v in awal.items())
                          + ". Tambahkan di config/account_alias.yaml bila perlu.")

    itinerary = buat_df("itinerary", [{"id_manpower": r.id, "tanggal": r.tanggal, "kode_toko": r.toko_n, "account": r.account}
                                      for r in d.itertuples()])
    aktual = d[d["aktual"]]
    visit = buat_df("realisasi_visit", [{"id_manpower": r.id, "tanggal": r.tanggal, "kode_toko": r.toko_n, "account": r.account,
                                         "jam_checkin": ke_jam(r.check_in), "jam_checkout": ke_jam(r.check_out)}
                                        for r in aktual.itertuples()])
    tanpa_ci = int(sum(ke_jam(v) is None for v in aktual["check_in"]))
    if tanpa_ci:
        peringatan.append(f"{tanpa_ci} baris Actual Call = 1 tanpa Check In; tidak dipakai menentukan jam masuk")

    # Absensi turunan: jam masuk = check-in paling awal per orang per hari
    absen = []
    for (idm, tgl), g in aktual.groupby(["id", "tanggal"], sort=False):
        jam = [j for j in (ke_jam(v) for v in g["check_in"]) if j is not None]
        absen.append({"id_manpower": idm, "tanggal": tgl, "status": "hadir", "jam_masuk": min(jam) if jam else None})
    return {"master_manpower": buat_df("master_manpower", master), "itinerary": itinerary,
            "realisasi_visit": visit, "absensi": buat_df("absensi", absen)}, peringatan
