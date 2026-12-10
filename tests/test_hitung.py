import unittest

from summary.hitung import hitung_periode
from tests.contoh_data import PERIODE, cfg, data_contoh


class TestHitungPeriode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = hitung_periode(data_contoh(), PERIODE, cfg())
        cls.r = cls.h.ringkasan

    def baris(self, mp, komp, sub="total"):
        x = self.r[(self.r.id_manpower == mp) & (self.r.komponen == komp) & (self.r.sub_komponen == sub)]
        self.assertEqual(len(x), 1, f"{mp}/{komp}/{sub}")
        return x.iloc[0]

    def test_manpower_nonaktif_tidak_dihitung(self):
        self.assertNotIn("M004", set(self.r.id_manpower))

    def test_m001_komponen(self):
        a = self.baris("M001", "absensi", "keterlambatan")
        self.assertEqual((a.jumlah_salah, a.skor), (2, 15))             # 2 telat, dalam toleransi
        self.assertEqual(self.baris("M001", "absensi", "izin").skor, 10)  # hari 8 hadir tanpa visit = aman
        k = self.baris("M001", "price_facing", "kelengkapan")
        self.assertEqual((k.jumlah_seharusnya, k.jumlah_terinput), (3, 2))
        self.assertAlmostEqual(k.skor, 10.0, places=3)
        ak = self.baris("M001", "price_facing", "akurasi")
        self.assertEqual((ak.jumlah_seharusnya, ak.jumlah_salah, ak.persen), (20, 1, 5.0))
        self.assertAlmostEqual(ak.skor, 7.5, places=3)
        dk = self.baris("M001", "dokumentasi")
        self.assertEqual((dk.jumlah_seharusnya, dk.jumlah_terinput), (3, 2))   # SKP3, SKP4, SKP5 tidak dihitung
        self.assertAlmostEqual(dk.skor, 13.3333, places=3)
        p = self.baris("M001", "promo")
        self.assertEqual((p.jumlah_seharusnya, p.jumlah_terinput), (5, 3))
        self.assertAlmostEqual(p.skor, 12.0, places=3)
        e = self.baris("M001", "expired")
        self.assertEqual((e.jumlah_seharusnya, e.jumlah_terinput), (4, 3))
        self.assertAlmostEqual(e.skor, 7.5, places=3)
        v = self.baris("M001", "visit")
        self.assertEqual((v.jumlah_seharusnya, v.jumlah_terinput, v.persen), (4, 3, 75.0))

    def test_total_dan_kategori(self):
        s = self.h.skor_periode.set_index("id_manpower")
        self.assertAlmostEqual(s.loc["M001", "skor_sistem"], 75.33, places=2)
        self.assertEqual(s.loc["M001", "kategori"], "Cukup")
        self.assertAlmostEqual(s.loc["M003", "skor_sistem"], 100.0, places=2)
        self.assertEqual(s.loc["M003", "kategori"], "Sangat baik")

    def test_m002_redistribusi_dokumentasi_tidak_berlaku(self):
        dk = self.baris("M002", "dokumentasi")
        self.assertFalse(dk.berlaku)
        self.assertEqual(dk.bobot, 0)
        self.assertEqual(self.baris("M002", "absensi", "keterlambatan").jumlah_salah, 5)
        self.assertEqual(self.baris("M002", "absensi", "izin").jumlah_salah, 1)   # izin tanpa keterangan hari 12
        s = self.h.skor_periode.set_index("id_manpower")
        self.assertAlmostEqual(s.loc["M002", "skor_sistem"], 20.625, places=2)     # (9+7.5) x 100/80
        self.assertAlmostEqual(self.r[(self.r.id_manpower == "M002") & self.r.berlaku].bobot.sum(), 100.0, places=2)

    def test_spg_satu_toko_tanpa_jadwal_di_antara_rentang_hanya_perlu_penjelasan(self):
        a = self.baris("M003", "absensi", "keterlambatan")
        self.assertEqual(a.jumlah_salah, 0)                                      # 09:55 / 10:00 / 10:01 bukan pagi dan bukan siang
        det = self.h.detail[(self.h.detail.id_manpower == "M003") & (self.h.detail.jenis_temuan == "jam_masuk_perlu_penjelasan")]
        self.assertEqual(len(det), 3)

    def test_detail_temuan(self):
        det = self.h.detail
        self.assertTrue(((det.id_manpower == "M001") & (det.jenis_temuan == "tidak_ada_visit")
                         & (det.kode_toko == "S4")).any())
        self.assertTrue(((det.id_manpower == "M001") & (det.jenis_temuan == "toko_tidak_diinput")
                         & (det.kode_toko == "S3")).any())
        self.assertTrue(((det.id_manpower == "M002") & (det.jenis_temuan == "izin_tanpa_keterangan")).any())

    def test_baris_di_luar_periode_diabaikan(self):
        import datetime as dt
        data = data_contoh()
        ab = data["absensi"]
        ab.loc[len(ab)] = ["M001", dt.date(2026, 9, 30), "hadir", dt.time(9, 59), None, None, None]
        h = hitung_periode(data, PERIODE, cfg())
        self.assertTrue(any("di luar periode" in p for p in h.peringatan))


if __name__ == "__main__":
    unittest.main()
