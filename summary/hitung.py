"""Orkestrator: hitung skor seluruh manpower untuk satu periode."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import absensi, dokumentasi, expired, price_facing, promo_own, scoring, visit
from .config import konfigurasi_untuk
from .konteks import Konteks
from .skema import KOLOM, kosong_df
from .util import batas_periode, ke_jam, ke_tanggal, norm_besar, teks

KOLOM_TANGGAL = ("tanggal", "tanggal_mulai", "tanggal_selesai", "tanggal_expired", "tgl_awal", "tgl_akhir")
KOLOM_HASIL = ["periode_id", "id_manpower", "komponen", "sub_komponen", "jumlah_seharusnya",
               "jumlah_terinput", "jumlah_salah", "persen", "skor", "bobot", "berlaku"]


@dataclass
class HasilPeriode:
    ringkasan: pd.DataFrame      # -> tabel ringkasan_skor
    skor_periode: pd.DataFrame   # -> tabel skor_periode (+ nama, tipe, tl, area untuk tampilan)
    detail: pd.DataFrame         # -> tabel detail_temuan
    manpower: pd.DataFrame       # -> tabel manpower_periode
    peringatan: list[str]
    toko_stay: pd.DataFrame      # -> tabel jam_toko (kode_toko, tl, area)


def _normalisasi(df: pd.DataFrame, jenis: str) -> pd.DataFrame:
    df = df.copy()
    for k in KOLOM[jenis]:
        if k not in df.columns:
            df[k] = None
    if "id_manpower" in df.columns:
        df["id_manpower"] = df["id_manpower"].map(norm_besar)   # nama SPG-MD tidak peka huruf besar/kecil
    if "id_skp" in df.columns:
        df["id_skp"] = df["id_skp"].map(teks)
    for c in ("kode_toko", "account"):
        if c in df.columns:
            df[c] = df[c].map(norm_besar)
    for c in KOLOM_TANGGAL:
        if c in df.columns:
            df[c] = df[c].map(ke_tanggal)
    return df.reset_index(drop=True)


def _per_mp(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    return {k: g.reset_index(drop=True) for k, g in df.groupby("id_manpower", sort=False)}


def _toko_stay(itinerary: pd.DataFrame, master: pd.DataFrame) -> pd.DataFrame:
    """Toko yang pernah menjadi satu-satunya toko seseorang dalam sehari, dengan TL dan area yang paling sering."""
    kolom = ["kode_toko", "tl", "area"]
    d = itinerary.merge(master[["id_manpower", "tl", "area"]], on="id_manpower") if len(itinerary) else itinerary
    if d.empty:
        return pd.DataFrame(columns=kolom)
    d = d[d.groupby(["id_manpower", "tanggal"])["kode_toko"].transform("nunique") == 1]
    baris = [{"kode_toko": toko, **{k: g[k].map(teks).mode().iloc[0] for k in ("tl", "area")}} for toko, g in d.groupby("kode_toko")]
    return pd.DataFrame(baris, columns=kolom)


def hitung_periode(data: dict[str, pd.DataFrame], periode: str, cfg: dict) -> HasilPeriode:
    awal, akhir = batas_periode(periode)
    peringatan: list[str] = []

    def ambil(jenis: str, wajib: bool = False) -> pd.DataFrame:
        df = data.get(jenis)
        if df is None or df.empty:
            if wajib:
                raise ValueError(f"File {jenis} belum diunggah atau kosong")
            peringatan.append(f"File '{jenis}' tidak diunggah/kosong; komponen terkait tidak dinilai dan bobotnya dibagi ke komponen lain")
            return kosong_df(jenis)
        return _normalisasi(df, jenis)

    master = ambil("master_manpower", wajib=True)
    master["tipe"] = master["tipe"].map(lambda x: teks(x).upper())
    master = master[master["aktif"].map(lambda x: x is None or x is True or pd.isna(x))].reset_index(drop=True)

    d = {j: ambil(j) for j in ("absensi", "itinerary", "realisasi_visit", "price_facing", "dokumentasi_sewa",
                               "promo_own", "expired_date", "list_skp", "ref_pf_mandatory", "ref_promo_wajib")}

    # Saring baris di luar bulan periode
    for jenis in ("absensi", "itinerary", "realisasi_visit", "dokumentasi_sewa", "promo_own", "expired_date"):
        df = d[jenis]
        if df.empty:
            continue
        dalam = df["tanggal"].map(lambda t: t is not None and awal <= t <= akhir)
        if (~dalam).any():
            peringatan.append(f"{int((~dalam).sum())} baris '{jenis}' di luar periode {periode} diabaikan")
        d[jenis] = df[dalam].reset_index(drop=True)

    # Rentang jam masuk per toko stay (menu Jadwal Shift); toko yang jamnya kosong tidak ikut
    jam_df = data.get("jam_toko")
    jam_rows = [] if jam_df is None or jam_df.empty else _normalisasi(jam_df, "jam_toko").to_dict("records")
    toko_mobile = {r["kode_toko"] for r in jam_rows if r.get("bukan_shift") == True}  # noqa: E712 (juga numpy bool)
    jam_toko = {r["kode_toko"]: rentang for r in jam_rows if r["kode_toko"] not in toko_mobile and (rentang := absensi.rentang_toko(r))}
    toko_stay = _toko_stay(d["itinerary"], master)
    belum = sorted(set(toko_stay["kode_toko"]) - set(jam_toko) - toko_mobile)
    if belum:
        peringatan.append(f"{len(belum)} toko stay belum diisi jam masuknya; keterlambatan di toko itu belum dinilai. "
                          f"Simpan hasil ini, isi di menu Jadwal Shift, lalu unggah ulang laporan call (contoh: {', '.join(belum[:3])})")

    # File input yang tidak ada = komponennya TIDAK DINILAI (bukan dihitung 0%)
    ada = {j: not d[j].empty for j in ("price_facing", "dokumentasi_sewa", "promo_own", "expired_date")}

    # SKP aktif pada periode dan punya PIC
    skp = d["list_skp"]
    if not skp.empty:
        aktif = skp.apply(lambda r: (r["tanggal_mulai"] is None or r["tanggal_mulai"] <= akhir)
                          and (r["tanggal_selesai"] is None or r["tanggal_selesai"] >= awal)
                          and teks(r["status"]).lower() not in ("nonaktif", "non aktif", "tidak aktif", "selesai", "stop"),
                          axis=1)
        skp = skp[aktif & (skp["id_manpower"] != "")].reset_index(drop=True)
    d["list_skp"] = skp

    ref_pf = d["ref_pf_mandatory"]
    pf_global = set(ref_pf.loc[ref_pf["id_manpower"] == "", "kode_toko"]) - {""}
    pf_orang = {k_: set(g["kode_toko"]) - {""} for k_, g in ref_pf[ref_pf["id_manpower"] != ""].groupby("id_manpower")}
    promo_wajib: dict[str, list] = {}
    for r in d["ref_promo_wajib"].itertuples(index=False):
        if r.account and teks(r.promo):
            baru = {"promo": teks(r.promo), "produk": teks(r.produk), "awal": r.tgl_awal, "akhir": r.tgl_akhir}
            if baru not in promo_wajib.setdefault(r.account, []):
                promo_wajib[r.account].append(baru)

    id_master = set(master["id_manpower"])
    for jenis in ("absensi", "itinerary", "realisasi_visit", "price_facing", "dokumentasi_sewa", "promo_own", "expired_date"):
        asing = sorted(set(d[jenis]["id_manpower"]) - id_master) if not d[jenis].empty else []
        if asing:
            peringatan.append(f"{len(asing)} ID manpower di '{jenis}' tidak ada di master aktif "
                              f"(contoh: {', '.join(asing[:3])}); datanya diabaikan")

    nama_ref = set(pf_orang) - id_master
    if nama_ref:
        peringatan.append(f"{len(nama_ref)} nama SPG-MD di referensi price & facing tidak ada di laporan call "
                          f"(contoh: {', '.join(sorted(nama_ref)[:3])}); periksa penulisan nama")
    grup = {j: _per_mp(df) for j, df in d.items() if j in
            ("absensi", "itinerary", "realisasi_visit", "price_facing", "dokumentasi_sewa", "promo_own",
             "expired_date", "list_skp")}

    def sub(jenis: str, mp: str) -> pd.DataFrame:
        return grup[jenis].get(mp, d[jenis].iloc[0:0])

    baris_semua, detail_semua, skor_rows, peringatan_pf = [], [], [], []
    for m in master.itertuples(index=False):
        cfg_mp = konfigurasi_untuk(cfg, m.tipe)
        akun_toko = {}
        for jenis in ("itinerary", "realisasi_visit"):
            for r in sub(jenis, m.id_manpower).itertuples(index=False):
                if r.account:
                    akun_toko.setdefault(r.kode_toko, r.account)
        k = Konteks(
            id_manpower=m.id_manpower, tipe=m.tipe, periode=periode,
            cfg=cfg_mp, absensi=sub("absensi", m.id_manpower), itinerary=sub("itinerary", m.id_manpower),
            visit=sub("realisasi_visit", m.id_manpower), price_facing=sub("price_facing", m.id_manpower),
            dokumentasi=sub("dokumentasi_sewa", m.id_manpower), promo=sub("promo_own", m.id_manpower),
            expired=sub("expired_date", m.id_manpower), skp=sub("list_skp", m.id_manpower),
            pf_orang=pf_orang.get(m.id_manpower, set()), pf_global=pf_global, promo_wajib=promo_wajib, akun_toko=akun_toko, ada=ada,
            jam_toko=jam_toko, toko_mobile=toko_mobile,
        )
        tdk = k.pf_orang - {teks(x) for x in k.itinerary["kode_toko"]}
        if tdk:
            peringatan_pf.append((m.nama, len(tdk), len(k.pf_orang), sorted(tdk)[0]))
        baris = []
        for modul in (absensi, price_facing, dokumentasi, promo_own, expired, visit):
            b, rinci = modul.hitung(k)
            baris += b
            detail_semua += rinci
        total = scoring.gabung_skor(baris)
        for b in baris:
            b.update({"periode_id": periode, "id_manpower": m.id_manpower})
        baris_semua += baris
        skor_rows.append({"periode_id": periode, "id_manpower": m.id_manpower, "nama": m.nama, "tipe": m.tipe,
                          "tl": m.tl, "tim": teks(m.tim) or teks(m.tl), "area": m.area, "skor_sistem": round(total, 2), "skor_akhir": round(total, 2),
                          "kategori": scoring.kategori(total, cfg_mp)})

    rs = pd.DataFrame(baris_semua)
    if len(rs):
        dikunjungi = set(d["realisasi_visit"]["id_manpower"])
        for komp, judul, sebab in (("promo", "promo", "toko tidak terpetakan ke account di jadwal promo, atau jadwal promo tidak mencakup tanggal kunjungan"),
                                   ("dokumentasi", "dokumentasi sewa", "tidak ada SKP aktif di toko yang dikunjungi")):
            if not ada.get("promo_own" if komp == "promo" else "dokumentasi_sewa"):
                continue
            nol = sorted(set(rs[(rs.komponen == komp) & ~rs.berlaku.astype(bool)].id_manpower) & dikunjungi)
            if nol:
                peringatan.append(f"{len(nol)} manpower punya kunjungan tetapi tidak punya target {judul} ({sebab}); komponen itu tidak "
                                  f"dinilai dan tidak memicu SP. Periksa bila seharusnya ada (contoh: {', '.join(nol[:3])})")
    if peringatan_pf:
        total = sum(x[1] for x in peringatan_pf)
        contoh = "; ".join(f"{n}: '{t}'" for n, _, _, t in peringatan_pf[:2])
        peringatan.append(f"{total} toko mandatory price & facing ({len(peringatan_pf)} manpower) tidak ada di itinerary bulan ini; "
                          f"periksa penulisan nama toko. Contoh: {contoh}")
    n_janggal = sum(1 for x in detail_semua if x["jenis_temuan"] == "jam_masuk_janggal")
    if n_janggal:
        peringatan.append(f"{n_janggal} orang-hari punya jam masuk di luar jam normal (sebelum "
                          f"{cfg.get('jam_masuk_janggal_sebelum', '06:00')}); hanya dicatat sebagai catatan, tidak mengurangi skor")
    ringkasan = pd.DataFrame(baris_semua, columns=KOLOM_HASIL)
    for c in ("skor", "bobot"):
        ringkasan[c] = ringkasan[c].round(4)
    kolom_detail = ["periode_id", "id_manpower", "komponen", "kode_toko", "account", "tanggal", "jenis_temuan", "keterangan"]
    detail_df = pd.DataFrame(detail_semua, columns=kolom_detail[1:]).assign(periode_id=periode)[kolom_detail]
    mp_df = master.assign(periode_id=periode)[["periode_id", "id_manpower", "nama", "tipe", "tl", "tim", "area", "jam_batas_masuk"]]
    return HasilPeriode(ringkasan, pd.DataFrame(skor_rows), detail_df, mp_df, peringatan, toko_stay)
