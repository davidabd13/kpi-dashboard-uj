import unittest

from summary.adjustment_calc import terapkan_adjustment
from summary.config import konfigurasi_untuk
from summary.hitung import hitung_periode
from tests.contoh_data import PERIODE, cfg, data_contoh


class TestAdjustment(unittest.TestCase):
    def setUp(self):
        self.c = cfg()
        h = hitung_periode(data_contoh(), PERIODE, self.c)
        self.rows = h.ringkasan[h.ringkasan.id_manpower == "M002"].to_dict("records")
        self.cfg_tipe = konfigurasi_untuk(self.c, "MD MOD")
        self.asli = [dict(r) for r in self.rows]

    def test_koreksi_keterlambatan(self):
        baru, total, log = terapkan_adjustment(
            self.rows, [{"id": 1, "komponen": "absensi", "sub_komponen": "keterlambatan", "koreksi_jumlah": 2}], self.cfg_tipe)
        self.assertAlmostEqual(total, 28.125, places=2)          # 20.625 - 11.25 + 18.75
        self.assertEqual(log[0]["sebelum"]["jumlah"], 5)
        self.assertEqual(log[0]["sesudah"]["jumlah"], 3)
        self.assertEqual(self.rows, self.asli)                   # skor sistem tidak berubah

    def test_koreksi_dibatasi_jumlah_temuan(self):
        _, _, log = terapkan_adjustment(
            self.rows, [{"id": 1, "komponen": "absensi", "sub_komponen": "izin", "koreksi_jumlah": 4}], self.cfg_tipe)
        self.assertEqual(log[0]["koreksi_efektif"], 1)
        self.assertTrue(log[0]["dibatasi"])

    def test_dua_adjustment_berurutan(self):
        _, total, _ = terapkan_adjustment(self.rows, [
            {"id": 1, "komponen": "absensi", "sub_komponen": "keterlambatan", "koreksi_jumlah": 2},
            {"id": 2, "komponen": "absensi", "sub_komponen": "izin", "koreksi_jumlah": 1}], self.cfg_tipe)
        self.assertAlmostEqual(total, 31.25, places=2)

    def test_komponen_tidak_berlaku_dilewati(self):
        _, total, log = terapkan_adjustment(
            self.rows, [{"id": 1, "komponen": "dokumentasi", "sub_komponen": "total", "koreksi_jumlah": 1}], self.cfg_tipe)
        self.assertFalse(log[0]["diterapkan"])
        self.assertAlmostEqual(total, 20.625, places=2)


if __name__ == "__main__":
    unittest.main()
