import io
import unittest

import openpyxl

from core.db import Repo
from services import adjustment_service as adj
from services import alasan_service, analisis_service as an, jadwal_service, upload_service
from services import data_service as ds
from services.galat import GagalValidasi, TidakBerwenang
from summary.config import muat_default, muat_mapping
from summary.hitung import hitung_periode
from summary.laporan import turunkan
from summary.skema import buat_df
from tests.contoh_data import ALIAS_TES, PERIODE, cfg as buat_cfg, file_unggahan
from tests.fake_supabase import FakeKlien
from tests.test_laporan import ALIAS, P, d, lap, t

ADMIN = {"id": "adm", "nama": "David", "peran": "admin"}
TL1 = {"id": "tl1", "nama": "TL Jakarta 1", "peran": "tl"}
TL2 = {"id": "tl2", "nama": "Budi Santoso", "peran": "tl"}
TL3 = {"id": "tl3", "nama": "TL Outer Island", "peran": "tl"}


def jalankan(rows, extra=None, cfg=None, jadwal=None):
    turunan, _ = turunkan(lap(rows), ALIAS)
    if jadwal:                                              # {(nama, tanggal): shift}
        extra = {**(extra or {}), "jadwal_shift": buat_df("jadwal_shift", [
            {"id_manpower": n, "tanggal": tg, "shift": sh} for (n, tg), sh in jadwal.items()])}
    return hitung_periode({**turunan, **(extra or {})}, P, cfg or muat_default())


def baris(h, mp, komp, sub="total"):
    r = h.ringkasan
    return r[(r.id_manpower == mp) & (r.komponen == komp) & (r.sub_komponen == sub)].iloc[0]


class TestPromoPerProduk(unittest.TestCase):
    def test_nama_promo_beda_tulisan_tetap_cocok_bila_produk_sama(self):
        rows = [{"tanggal": d(5), "nama": "Ani", "toko": "INDOMARET X", "actual_call": 1, "check_in": t(8, 0)}]
        ref = buat_df("ref_promo_wajib", [
            {"account": "IDM", "promo": "IN STORE PROMO", "produk": "UM 200 ML", "tgl_awal": d(1), "tgl_akhir": d(30)},
            {"account": "IDM", "promo": "BIWEEKLY", "produk": "TK 300", "tgl_awal": d(1), "tgl_akhir": d(30)}])
        inp = buat_df("promo_own", [
            {"id_manpower": "Ani", "tanggal": d(5), "kode_toko": "Indomaret X", "promo": "INSTORE", "produk": "um 200 ml"},
            {"id_manpower": "Ani", "tanggal": d(5), "kode_toko": "Indomaret X", "promo": "PROMO LAIN", "produk": "PRODUK TAMBAHAN"}])
        p = baris(jalankan(rows, {"ref_promo_wajib": ref, "promo_own": inp}), "ANI", "promo")
        self.assertEqual((p.jumlah_seharusnya, p.jumlah_terinput), (2, 1))       # input ekstra tidak merugikan

    def test_hanya_account_di_jadwal_promo_yang_wajib(self):
        rows = [{"tanggal": d(5), "nama": "Ani", "toko": "TOKO HIDAYAH", "actual_call": 1, "check_in": t(8, 0)}]
        ref = buat_df("ref_promo_wajib", [{"account": "IDM", "promo": "X", "produk": "A", "tgl_awal": d(1), "tgl_akhir": d(30)}])
        p = baris(jalankan(rows, {"ref_promo_wajib": ref}), "ANI", "promo")
        self.assertFalse(p.berlaku)                                              # account tidak ada di jadwal -> tidak berlaku


class TestJamMasuk(unittest.TestCase):
    def test_jam_janggal_hanya_dicatat(self):
        rows = [{"tanggal": d(2), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(0, 4)},
                {"tanggal": d(3), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(5, 59)},
                {"tanggal": d(4), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(6, 0)}]
        h = jalankan(rows)
        det = h.detail[h.detail.jenis_temuan == "jam_masuk_janggal"]
        self.assertEqual(sorted(det.tanggal), [d(2), d(3)])                      # 06:00 tepat = normal
        a = baris(h, "ANI", "absensi", "keterlambatan")
        self.assertEqual((a.jumlah_seharusnya, a.jumlah_salah), (3, 0))          # tidak mengurangi skor
        self.assertTrue(any("jam normal" in w for w in h.peringatan))


class Lingkungan(unittest.TestCase):
    def setUp(self):
        self.k = FakeKlien()
        self.repo = Repo(self.k)
        self.cfg = buat_cfg()
        self.cfg["proses"] = {"batas_adjustment_hari": 5, "retensi_detail_bulan": 6}
        self.k.tabel("pengguna").extend([
            {"id": "adm", "username": "david", "nama": "David", "peran": "admin"},
            {"id": "tl1", "username": "tl_jakarta1", "nama": "TL Jakarta 1", "peran": "tl", "wilayah": "Jakarta 1"},
            {"id": "tl2", "username": "tl_jakarta2", "nama": "Budi Santoso", "peran": "tl", "wilayah": "Jakarta 2"},
            {"id": "tl3", "username": "tl_outer", "nama": "TL Outer Island", "peran": "tl", "wilayah": "Outer Island"}])
        self.k.tabel("kategori_alasan").extend([
            {"kode": "sakit_izin_dokumen", "nama": "Sakit/izin berdokumen", "wajib_bukti": True, "aktif": True, "urutan": 1},
            {"kode": "lainnya", "nama": "Lainnya", "wajib_bukti": False, "aktif": True, "urutan": 2}])
        hasil, tl_map = upload_service.hitung_pratinjau(self.repo, self.cfg, file_unggahan(), PERIODE, alias_cfg=ALIAS_TES)
        upload_service.simpan(self.repo, self.cfg, ADMIN, PERIODE, hasil, tl_map, [])


class TestIsolasiTL(Lingkungan):
    """Login TL hanya boleh melihat dan mengubah data manpower di timnya."""

    def test_semua_pembacaan_dibatasi(self):
        adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 1, "lainnya", "sinyal")
        for tl, milik in ((TL1, {"M001"}), (TL2, {"M002"}), (TL3, {"M003"})):
            self.assertEqual(set(ds.manpower_tim(self.repo, PERIODE, tl)["id_manpower"]), milik)
            self.assertEqual(set(ds.tabel_skor(self.repo, PERIODE, tl)["id_manpower"]), milik)
            self.assertEqual(set(ds.detail_scope(self.repo, PERIODE, tl)["id_manpower"]) - milik, set())
            self.assertEqual(set(an.kesalahan_long(self.repo, self.cfg, PERIODE, tl)["id_manpower"]), milik)
            semua = ds.daftar_adjustment(self.repo, tl)
            self.assertEqual(set(semua["id_manpower"]) - milik if len(semua) else set(), set())
            lain = {"M001", "M002", "M003"} - milik
            for orang in lain:
                with self.assertRaises(TidakBerwenang):
                    ds.ringkasan_manpower(self.repo, PERIODE, orang, tl)
                with self.assertRaises(TidakBerwenang):
                    ds.detail_temuan(self.repo, PERIODE, orang, tl)
                with self.assertRaises(TidakBerwenang):
                    ds.adjustment_disetujui(self.repo, PERIODE, orang, tl)
                self.assertEqual(len(ds.tren(self.repo, orang, tl)), 0)
        self.assertEqual(len(ds.daftar_adjustment(self.repo, TL1)), 0)           # pengajuan TL2 tidak terlihat TL1
        self.assertEqual(len(ds.daftar_adjustment(self.repo, TL2)), 1)
        self.assertEqual(set(ds.tabel_skor(self.repo, PERIODE, ADMIN)["id_manpower"]), {"M001", "M002", "M003"})

    def test_aksi_tulis_dibatasi(self):
        with self.assertRaises(TidakBerwenang):
            adj.ajukan(self.repo, TL1, PERIODE, "M002", "absensi", "keterlambatan", 1, "lainnya", "x")
        with self.assertRaises(TidakBerwenang):
            adj.temuan_untuk_adjust(self.repo, TL1, PERIODE, "M002", "absensi", "keterlambatan")
        id2 = adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 1, "lainnya", "sinyal")
        with self.assertRaises(TidakBerwenang):
            adj.batalkan(self.repo, self.cfg, TL1, id2, "iseng")
        with self.assertRaises(TidakBerwenang):
            jadwal_service.simpan(self.repo, TL1, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "siang"}])   # SPG milik TL3
        jadwal_service.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "siang"}])
        self.assertEqual(self.k.tabel("jadwal_shift")[0]["shift"], "siang")
        self.assertEqual(len(jadwal_service.daftar_manpower(self.repo, TL1)), 0)
        self.assertEqual(set(jadwal_service.daftar_manpower(self.repo, TL3)["id_manpower"]), {"M003"})

    def test_peran_tidak_dikenal_ditolak(self):
        manpower = {"id": "x", "nama": "X", "peran": "manpower"}
        with self.assertRaises(TidakBerwenang):
            ds.tabel_skor(self.repo, PERIODE, manpower)
        with self.assertRaises(TidakBerwenang):
            adj.ajukan(self.repo, manpower, PERIODE, "M001", "absensi", "izin", 1, "lainnya", "x")


class TestRincianTemuan(Lingkungan):
    def temuan_s3(self):
        daftar = adj.temuan_untuk_adjust(self.repo, TL1, PERIODE, "M001", "price_facing", "kelengkapan")
        return [x for x in daftar if x["kode_toko"] == "S3"]

    def test_adjust_toko_tidak_dikerjakan(self):
        s3 = self.temuan_s3()
        self.assertEqual(len(s3), 1)                                             # S3 mandatory tapi tidak diinput
        id1 = adj.ajukan(self.repo, TL1, PERIODE, "M001", "price_facing", "kelengkapan", 99, "lainnya",
                         "toko sedang renovasi", rincian=s3)
        rec = next(a for a in self.k.tabel("adjustment") if a["id"] == id1)
        self.assertEqual((rec["koreksi_jumlah"], rec["rincian"][0]["kode_toko"]), (1, "S3"))   # jumlah = banyak temuan dipilih
        self.assertEqual(self.temuan_s3(), [])                                   # tidak bisa diajukan dua kali
        with self.assertRaises(GagalValidasi):
            adj.ajukan(self.repo, TL1, PERIODE, "M001", "price_facing", "kelengkapan", 1, "lainnya", "dobel", rincian=s3)
        sebelum = an.kesalahan_long(self.repo, self.cfg, PERIODE, TL1)
        kurang = lambda df: df[df.label == "P&F tidak diinput (toko)"].iloc[0]  # noqa: E731
        self.assertEqual((kurang(sebelum).kurang_sistem, kurang(sebelum).kurang_akhir), (1, 1))
        adj.setujui(self.repo, self.cfg, ADMIN, [id1])
        sesudah = an.kesalahan_long(self.repo, self.cfg, PERIODE, TL1)
        self.assertEqual((kurang(sesudah).kurang_sistem, kurang(sesudah).kurang_akhir), (1, 0))

    def test_validasi_rincian(self):
        with self.assertRaises(GagalValidasi):                                   # toko yang bukan temuan
            adj.ajukan(self.repo, TL1, PERIODE, "M001", "price_facing", "kelengkapan", 1, "lainnya", "x",
                       rincian=[{"jenis_temuan": "toko_tidak_diinput", "kode_toko": "S1", "tanggal": None,
                                 "keterangan": "Toko mandatory tidak ada di data price & facing"}])
        with self.assertRaises(GagalValidasi):                                   # akurasi dikoreksi dengan jumlah
            adj.ajukan(self.repo, TL1, PERIODE, "M001", "price_facing", "akurasi", 1, "lainnya", "x",
                       rincian=[{"jenis_temuan": "price_facing_salah", "kode_toko": "S2", "tanggal": None, "keterangan": "1 salah"}])
        self.assertEqual(adj.temuan_untuk_adjust(self.repo, TL1, PERIODE, "M001", "price_facing", "akurasi"), [])


class TestAlasan(Lingkungan):
    def test_tambah_nonaktifkan_dan_validasi(self):
        baris = alasan_service.daftar_alasan(self.repo)
        baris.append({"nama": "Toko renovasi / tutup", "wajib_bukti": False, "aktif": True})
        alasan_service.simpan_alasan(self.repo, ADMIN, baris)
        kode = {b["nama"]: b["kode"] for b in alasan_service.daftar_alasan(self.repo)}
        self.assertEqual(kode["Toko renovasi / tutup"], "toko_renovasi_tutup")
        adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "izin", 1, "toko_renovasi_tutup", "toko tutup")
        for b in baris:
            if b["kode"] == "lainnya" if "kode" in b else False:
                b["aktif"] = False
        alasan_service.simpan_alasan(self.repo, ADMIN, baris)
        self.assertNotIn("lainnya", [b["kode"] for b in alasan_service.daftar_alasan(self.repo, hanya_aktif=True)])
        with self.assertRaises(GagalValidasi):
            adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 1, "lainnya", "x")
        for b in baris:
            b["aktif"] = False
        with self.assertRaises(GagalValidasi):
            alasan_service.simpan_alasan(self.repo, ADMIN, baris)
        with self.assertRaises(TidakBerwenang):
            alasan_service.simpan_alasan(self.repo, TL1, baris)


class TestAnalisis(Lingkungan):
    def test_total_per_komponen_dan_per_manpower(self):
        df = an.kesalahan_long(self.repo, self.cfg, PERIODE, ADMIN)
        pk = an.per_komponen(df).set_index("label")
        db = [r for r in self.k.tabel("ringkasan_skor") if (r["komponen"], r["sub_komponen"]) == ("absensi", "keterlambatan")]
        self.assertEqual(pk.loc["Terlambat (kali)", "kurang_sistem"], sum(r["jumlah_salah"] for r in db))
        id1 = adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 2, "lainnya", "sinyal")
        adj.setujui(self.repo, self.cfg, ADMIN, [id1])
        pk2 = an.per_komponen(an.kesalahan_long(self.repo, self.cfg, PERIODE, ADMIN)).set_index("label")
        self.assertEqual(pk2.loc["Terlambat (kali)", "dikoreksi"], 2)
        self.assertEqual(pk2.loc["Terlambat (kali)", "kurang_akhir"], pk.loc["Terlambat (kali)", "kurang_sistem"] - 2)
        wide = an.per_manpower(an.kesalahan_long(self.repo, self.cfg, PERIODE, ADMIN))
        self.assertEqual(len(wide), 3)
        self.assertIn("Total", wide.columns)
        self.assertTrue(wide[wide.id_manpower == "M002"]["Dokumentasi kurang"].isna().all())   # tidak berlaku -> kosong
        self.assertEqual(list(wide["Total"]), sorted(wide["Total"], reverse=True))
        self.assertEqual(len(an.per_manpower(an.kesalahan_long(self.repo, self.cfg, PERIODE, TL1))), 1)


class TestTemplatePromo(unittest.TestCase):
    def test_template_promo_own_enam_kolom_mengikuti_file_md(self):
        wb = openpyxl.load_workbook(io.BytesIO(upload_service.template_xlsx("promo_own", muat_mapping())))
        self.assertEqual([c.value for c in wb["Data"][1]], ["Tanggal", "SPG-MD", "Nama Toko", "Account", "Nama Promo", "Varian"])


if __name__ == "__main__":
    unittest.main()


class TestFileInputTidakAda(unittest.TestCase):
    ROWS = [{"tanggal": d(2), "nama": "Ani", "toko": "INDOMARET X", "actual_call": 1, "check_in": t(8, 0)}]

    def test_komponen_tanpa_file_tidak_dinilai_bukan_nol(self):
        h = jalankan(self.ROWS)
        for komp, sub in (("expired", "total"), ("promo", "total"), ("dokumentasi", "total"),
                          ("price_facing", "kelengkapan"), ("price_facing", "akurasi")):
            self.assertFalse(baris(h, "ANI", komp, sub).berlaku, komp)
        self.assertFalse(h.detail.jenis_temuan.isin(["expired_belum_input", "promo_belum_input"]).any())   # tanpa temuan palsu
        self.assertAlmostEqual(h.skor_periode.iloc[0].skor_sistem, 100.0, places=1)    # hanya absensi yang dinilai, dan sempurna
        self.assertTrue(any("tidak dinilai" in w for w in h.peringatan))

    def test_file_ada_tetapi_manpower_tidak_mengerjakan_tetap_nol(self):
        expired = buat_df("expired_date", [{"id_manpower": "Budi", "tanggal": d(2), "kode_toko": "T9"}])
        h = jalankan(self.ROWS, {"expired_date": expired})
        e = baris(h, "ANI", "expired")
        self.assertTrue(e.berlaku)
        self.assertEqual((e.jumlah_seharusnya, e.jumlah_terinput), (1, 0))
        self.assertLess(h.skor_periode.iloc[0].skor_sistem, 100)
