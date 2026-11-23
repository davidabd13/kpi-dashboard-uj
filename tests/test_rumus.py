import unittest

from summary import rumus
from summary.scoring import gabung_skor, kategori
from tests.contoh_data import cfg


class TestRumus(unittest.TestCase):
    def test_keterlambatan_toleransi_dan_pengurangan(self):
        c = cfg()
        self.assertEqual(rumus.hitung_baris("absensi", "keterlambatan", 20, 20, 3, c)["skor"], 15)
        self.assertEqual(rumus.hitung_baris("absensi", "keterlambatan", 20, 20, 5, c)["skor"], 9)
        self.assertEqual(rumus.hitung_baris("absensi", "keterlambatan", 30, 30, 20, c)["skor"], 0)

    def test_izin_tanpa_keterangan(self):
        self.assertEqual(rumus.hitung_baris("absensi", "izin", 20, 17, 3, cfg())["skor"], 2.5)
        self.assertEqual(rumus.hitung_baris("absensi", "izin", 20, 10, 10, cfg())["skor"], 0)

    def test_batas_pencapaian_penuh_95_persen(self):
        b = rumus.hitung_baris("promo", "total", 20, 19, 0, cfg())
        self.assertEqual(b["persen"], 95.0)
        self.assertEqual(b["skor"], 20)
        self.assertAlmostEqual(rumus.hitung_baris("promo", "total", 20, 18, 0, cfg())["skor"], 18.0)

    def test_akurasi_batas_salah_20_persen(self):
        c = cfg()
        self.assertAlmostEqual(rumus.hitung_baris("price_facing", "akurasi", 28, 28, 3, c)["skor"], 10 * (1 - (3 / 28) / 0.2))
        self.assertEqual(rumus.hitung_baris("price_facing", "akurasi", 10, 10, 3, c)["skor"], 0)

    def test_gabung_skor_membagi_ulang_bobot(self):
        c = cfg()
        baris = [rumus.hitung_baris("absensi", "keterlambatan", 5, 5, 0, c),
                 rumus.hitung_baris("promo", "total", 0, 0, 0, c, berlaku=False)]
        total = gabung_skor(baris)
        self.assertAlmostEqual(total, 100.0)        # satu-satunya komponen berlaku jadi 100 poin
        self.assertFalse(baris[1]["berlaku"])

    def test_kategori(self):
        c = cfg()
        self.assertEqual([kategori(x, c) for x in (95, 85, 72, 50)],
                         ["Sangat baik", "Baik", "Cukup", "Perlu pembinaan"])


if __name__ == "__main__":
    unittest.main()
