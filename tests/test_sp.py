import unittest

from summary import rumus, sp
from summary.adjustment_calc import terapkan_adjustment
from summary.config import konfigurasi_untuk
from summary.scoring import gabung_skor
from tests.contoh_data import cfg as buat_cfg


def baris(komponen, sub, seharusnya, terinput, salah, c, berlaku=True):
    return rumus.hitung_baris(komponen, sub, seharusnya, terinput, salah, c, berlaku)


class TestSP(unittest.TestCase):
    def setUp(self):
        self.c = konfigurasi_untuk(buat_cfg(), "SPG")

    def test_batas_bawaan_lebih_dari(self):
        for (k, s, aman, kena) in (("absensi", "keterlambatan", 3, 4), ("promo", "total", 2, 3), ("price_facing", "akurasi", 50, 51),
                                   ("price_facing", "kelengkapan", 0, 1), ("dokumentasi", "total", 0, 1), ("expired", "total", 0, 1)):
            with self.subTest(k=k, s=s):
                self.assertFalse(sp.kena(self.c, k, s, aman))
                self.assertTrue(sp.kena(self.c, k, s, kena))
        self.assertFalse(sp.kena(self.c, "absensi", "izin", 99))                         # tanpa keterangan tidak memicu SP

    def test_daftar_dan_teks(self):
        rows = [baris("promo", "total", 20, 17, 0, self.c), baris("expired", "total", 5, 4, 0, self.c),
                baris("absensi", "keterlambatan", 20, 20, 3, self.c), baris("dokumentasi", "total", 0, 0, 0, self.c, berlaku=False)]
        langgar = sp.daftar(rows, self.c)
        self.assertEqual([x["komponen"] for x in langgar], ["promo", "expired"])
        self.assertEqual(sp.teks(langgar), "Promo tidak dikerjakan 3 (batas 2, nilai hangus); Expired tidak diinput 1 (batas 0)")

    def test_promo_hangus_lewat_batas(self):
        self.assertGreater(baris("promo", "total", 100, 98, 0, self.c)["skor"], 0)       # 2 terlewat: aman, 98% = nilai penuh
        self.assertEqual(baris("promo", "total", 100, 97, 0, self.c)["skor"], 0)         # 3 terlewat: hangus
        self.assertGreater(baris("expired", "total", 10, 9, 0, self.c)["skor"], 0)       # expired SP hanya tanda

    def test_batas_dan_hangus_bisa_diatur(self):
        c = {**self.c, "sp": {"promo": {"batas": 5}, "expired": {"hangus": True}, "dokumentasi": {"aktif": False}}}
        self.assertGreater(baris("promo", "total", 100, 96, 0, c)["skor"], 0)
        self.assertEqual(baris("expired", "total", 10, 9, 0, c)["skor"], 0)
        self.assertFalse(sp.kena(c, "dokumentasi", "total", 3))

    def test_adjustment_mengembalikan_nilai_dan_menghapus_sp(self):
        rows = [baris("promo", "total", 100, 96, 0, self.c), baris("expired", "total", 10, 10, 0, self.c)]
        gabung_skor(rows)
        rows = [{**r, "id": i} for i, r in enumerate(rows)]
        self.assertEqual(rows[0]["skor"], 0)
        akhir, skor, _ = terapkan_adjustment(rows, [{"id": 1, "komponen": "promo", "sub_komponen": "total", "koreksi_jumlah": 2}], self.c)
        promo = next(r for r in akhir if r["komponen"] == "promo")
        self.assertGreater(promo["skor"], 0)                                             # 4 -> 2 terlewat: tidak hangus lagi
        self.assertEqual(sp.daftar(akhir, self.c), [])


if __name__ == "__main__":
    unittest.main()


class TestSPLayanan(unittest.TestCase):
    def test_tanda_sp_per_manpower_dan_excel(self):
        import io
        import openpyxl
        from ekspor.excel import buat_excel
        from services import analisis_service as an, laporan_service
        from tests.test_tambahan import ADMIN, Lingkungan
        from tests.contoh_data import PERIODE

        class L(Lingkungan):
            def runTest(self):
                pass
        env = L()
        env.setUp()
        kes = an.kesalahan_long(env.repo, env.cfg, PERIODE, ADMIN)
        t = an.tanda_sp(kes).set_index("id_manpower")
        self.assertTrue(t.loc["M001", "sp"])                                             # M001: expired, promo, dokumentasi kurang
        self.assertIn("Expired tidak diinput 1 (batas 0)", t.loc["M001", "sp_teks"])
        d = laporan_service.kumpulkan(env.repo, env.cfg, PERIODE, ADMIN)
        ws = openpyxl.load_workbook(io.BytesIO(buat_excel(d)))["Ringkasan"]
        judul = [c.value for c in ws[1]]
        self.assertIn("SP", judul)
        nilai = {r[judul.index("Nama")]: r[judul.index("SP")] for r in ws.iter_rows(min_row=2, values_only=True)}
        self.assertEqual(nilai["M001"], "SP")

    def test_peringatan_kunjungan_tanpa_target_promo(self):
        from summary.skema import buat_df
        from tests.test_laporan import d, t
        from tests.test_tambahan import jalankan
        rows = [{"tanggal": d(5), "nama": "Ani", "toko": "TOKO HIDAYAH", "actual_call": 1, "check_in": t(8, 0)}]
        ref = buat_df("ref_promo_wajib", [{"account": "IDM", "promo": "X", "produk": "A", "tgl_awal": d(1), "tgl_akhir": d(30)}])
        inp = buat_df("promo_own", [{"id_manpower": "Budi", "tanggal": d(5), "kode_toko": "X", "promo": "X", "produk": "A"}])
        h = jalankan(rows, {"ref_promo_wajib": ref, "promo_own": inp})
        self.assertTrue(any("tidak punya target promo" in w and "ANI" in w for w in h.peringatan))
