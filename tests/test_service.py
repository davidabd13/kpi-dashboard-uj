import unittest

from core.db import Repo
from services import adjustment_service as adj
from services import data_service as ds
from services import periode_service, upload_service
from services.galat import GagalValidasi, TidakBerwenang
from tests.contoh_data import ALIAS_TES, PERIODE, cfg as buat_cfg, file_unggahan
from tests.fake_supabase import FakeKlien

ADMIN = {"id": "adm", "nama": "David", "peran": "admin"}
TL1 = {"id": "tl1", "nama": "TL Jakarta 1", "peran": "tl"}
TL2 = {"id": "tl2", "nama": "TL Jakarta 2", "peran": "tl"}


class TestService(unittest.TestCase):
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
        # jam batas SPG yang sudah diatur TL sebelumnya
        self.k.tabel("manpower").append({"id_manpower": "M003", "nama": "M003", "tipe": "SPG", "tl_id": "tl3",
                                         "jam_batas_masuk": "10:00:00", "aktif": True})
        self.k.tabel("kategori_alasan").extend([
            {"kode": "sakit_izin_dokumen", "nama": "Sakit/izin berdokumen", "wajib_bukti": True},
            {"kode": "lainnya", "nama": "Lainnya", "wajib_bukti": False}])
        self.unggah()

    def unggah(self):
        hasil, tl_map = upload_service.hitung_pratinjau(self.repo, self.cfg, file_unggahan(), PERIODE, alias_cfg=ALIAS_TES)
        self.assertEqual(tl_map["Jakarta 2"], "tl2")           # TL dicocokkan lewat kolom Regional -> wilayah pengguna
        self.assertEqual(tl_map["Outer Island"], "tl3")
        info = [{"jenis": "absensi", "nama": "absensi.xlsx", "baris": 10}]
        return upload_service.simpan(self.repo, self.cfg, ADMIN, PERIODE, hasil, tl_map, info)

    def skor(self, mp):
        return next(r for r in self.k.tabel("skor_periode") if r["id_manpower"] == mp)

    def test_simpan_mengisi_tabel(self):
        self.assertEqual(len(self.k.tabel("manpower_periode")), 3)
        self.assertEqual(len(self.k.tabel("skor_periode")), 3)
        self.assertEqual(self.k.tabel("upload_log")[0]["jumlah_baris"], 10)
        self.assertAlmostEqual(self.skor("M002")["skor_akhir"], 20.62, delta=0.01)
        self.assertEqual(self.k.tabel("periode")[0]["status"], "terbuka")

    def test_tl_hanya_melihat_timnya(self):
        self.assertEqual(set(ds.tabel_skor(self.repo, PERIODE, TL1)["id_manpower"]), {"M001"})
        self.assertEqual(set(ds.tabel_skor(self.repo, PERIODE, TL2)["id_manpower"]), {"M002"})
        self.assertEqual(len(ds.tabel_skor(self.repo, PERIODE, ADMIN)), 3)
        with self.assertRaises(TidakBerwenang):
            ds.ringkasan_manpower(self.repo, PERIODE, "M002", TL1)
        with self.assertRaises(TidakBerwenang):
            ds.detail_temuan(self.repo, PERIODE, "M001", TL2)

    def test_validasi_pengajuan(self):
        with self.assertRaises(TidakBerwenang):
            adj.ajukan(self.repo, TL1, PERIODE, "M002", "absensi", "keterlambatan", 1, "lainnya", "x")
        with self.assertRaises(GagalValidasi):   # kategori wajib bukti tanpa link
            adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 1, "sakit_izin_dokumen", "sakit")
        with self.assertRaises(GagalValidasi):   # melebihi temuan (5 terlambat)
            adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 6, "lainnya", "x")
        with self.assertRaises(GagalValidasi):   # dokumentasi tidak berlaku untuk M002
            adj.ajukan(self.repo, TL2, PERIODE, "M002", "dokumentasi", "total", 1, "lainnya", "x")

    def test_setujui_dan_skor_akhir(self):
        id1 = adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 2, "lainnya", "sinyal buruk")
        self.assertEqual(self.skor("M002")["skor_akhir"], self.skor("M002")["skor_sistem"])   # belum disetujui
        with self.assertRaises(TidakBerwenang):
            adj.setujui(self.repo, self.cfg, TL2, [id1])
        adj.setujui(self.repo, self.cfg, ADMIN, [id1])
        self.assertAlmostEqual(self.skor("M002")["skor_akhir"], 28.125, delta=0.01)
        self.assertAlmostEqual(self.skor("M002")["skor_sistem"], 20.625, delta=0.01)          # skor sistem tak berubah
        a = self.k.tabel("adjustment")[0]
        self.assertEqual((a["status"], a["jumlah_sebelum"], a["jumlah_sesudah"]), ("disetujui", 5, 3))
        self.assertTrue(any(x["aksi"] == "setujui" for x in self.k.tabel("audit_log")))
        # sisa kapasitas berkurang: 5 - 2 = 3
        with self.assertRaises(GagalValidasi):
            adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 4, "lainnya", "x")

    def test_upload_ulang_tidak_menghapus_adjustment(self):
        id1 = adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "keterlambatan", 2, "lainnya", "sinyal")
        adj.setujui(self.repo, self.cfg, ADMIN, [id1])
        self.unggah()
        self.assertEqual(len(self.k.tabel("adjustment")), 1)
        self.assertAlmostEqual(self.skor("M002")["skor_akhir"], 28.125, delta=0.01)
        self.assertEqual(len(self.k.tabel("ringkasan_skor")), len({(r["id_manpower"], r["komponen"], r["sub_komponen"])
                                                                    for r in self.k.tabel("ringkasan_skor")}))

    def test_tolak_wajib_alasan_dan_batalkan(self):
        id1 = adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "izin", 1, "lainnya", "izin lisan")
        with self.assertRaises(GagalValidasi):
            adj.tolak(self.repo, ADMIN, [id1], "  ")
        adj.setujui(self.repo, self.cfg, ADMIN, [id1])
        self.assertAlmostEqual(self.skor("M002")["skor_akhir"], 20.625 + 3.125, delta=0.01)
        adj.batalkan(self.repo, self.cfg, ADMIN, id1, "salah input")
        self.assertAlmostEqual(self.skor("M002")["skor_akhir"], 20.625, delta=0.01)
        self.assertEqual(self.k.tabel("adjustment")[0]["status"], "dibatalkan")

    def test_closing_mengunci_periode(self):
        adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "izin", 1, "lainnya", "izin lisan")
        with self.assertRaises(GagalValidasi):
            periode_service.tutup_periode(self.repo, self.cfg, ADMIN, PERIODE)       # masih ada pengajuan
        n = periode_service.tutup_periode(self.repo, self.cfg, ADMIN, PERIODE, tolak_sisa=True)
        self.assertEqual(n, 1)
        self.assertEqual(self.k.tabel("periode")[0]["status"], "closing")
        with self.assertRaises(GagalValidasi):
            adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "izin", 1, "lainnya", "x")
        with self.assertRaises(GagalValidasi):
            self.unggah()


if __name__ == "__main__":
    unittest.main()
