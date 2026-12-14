import unittest

from services import jadwal_service as js
from services import laporan_service
from services import konfigurasi
from services.galat import GagalValidasi
from summary.laporan import tim_dari_regional, turunkan, wilayah_dari_regional, wilayah_dari_tim
from tests.test_laporan import ALIAS, d, lap, t
from tests.test_tambahan import ADMIN, PERIODE, TL3, Lingkungan


class TestTim(unittest.TestCase):
    def test_tim_dari_regional(self):
        for masuk, tim in (("Jakarta 1", "Jakarta 1"), ("JAKARTA  2", "Jakarta 2"), ("Outer Island East", "Outer Island East"),
                           ("outer island - west", "Outer Island West"), ("Outer Island Timur", "Outer Island East"),
                           ("Outer Island", "Outer Island"), ("Bali", "Bali")):
            self.assertEqual(tim_dari_regional(masuk), tim)
        self.assertEqual(wilayah_dari_tim("Outer Island West"), "Outer Island")                  # East dan West = satu TL
        self.assertEqual(wilayah_dari_regional("Outer Island East"), "Outer Island")
        self.assertEqual(wilayah_dari_tim("Jakarta 1"), "Jakarta 1")

    def test_pemetaan_area_menimpa_regional(self):
        rows = [{"tanggal": d(2), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(8, 0), "regional": "Jakarta 2", "area": "Depok"},
                {"tanggal": d(2), "nama": "Budi", "toko": "T2", "actual_call": 1, "check_in": t(8, 0), "regional": "Jakarta 2", "area": "Bogor"},
                {"tanggal": d(2), "nama": "Cici", "toko": "T3", "actual_call": 1, "check_in": t(8, 0), "regional": "Outer Island", "area": "Makassar"},
                {"tanggal": d(2), "nama": "Dedi", "toko": "T4", "actual_call": 1, "check_in": t(8, 0), "regional": "Outer Island", "area": "Medan"}]
        hasil, _ = turunkan(lap(rows), ALIAS, peta_area={"depok": "Jakarta 1", "Makassar": "Outer Island East", "Medan": "Outer Island West"})
        m = hasil["master_manpower"].set_index("nama")
        self.assertEqual((m.loc["Ani", "tim"], m.loc["Ani", "tl"]), ("Jakarta 1", "Jakarta 1"))                 # area menimpa regional (tidak peka huruf)
        self.assertEqual((m.loc["Budi", "tim"], m.loc["Budi", "tl"]), ("Jakarta 2", "Jakarta 2"))               # tanpa pemetaan: ikut regional
        self.assertEqual((m.loc["Cici", "tim"], m.loc["Cici", "tl"]), ("Outer Island East", "Outer Island"))
        self.assertEqual((m.loc["Dedi", "tim"], m.loc["Dedi", "tl"]), ("Outer Island West", "Outer Island"))


class TestTimLayanan(Lingkungan):
    def setUp(self):
        super().setUp()
        for r in self.k.tabel("manpower_periode"):                      # satu TL (tl3) memegang dua tim: East (M003) dan West (M002)
            if r["id_manpower"] == "M002":
                r["tl_id"], r["tim"] = "tl3", "Outer Island West"
            if r["id_manpower"] == "M003":
                r["tim"] = "Outer Island East"
        for r in self.k.tabel("manpower"):
            if r["id_manpower"] == "M002":
                r["tl_id"], r["tim"] = "tl3", "Outer Island West"

    def test_info_jumlah_per_tim_saat_pratinjau(self):
        from services import upload_service
        from tests.contoh_data import ALIAS_TES, file_unggahan
        hasil, _ = upload_service.hitung_pratinjau(self.repo, self.cfg, file_unggahan(), PERIODE, alias_cfg=ALIAS_TES)
        self.assertTrue(hasil.peringatan[0].startswith("Info jumlah manpower per tim"))
        self.assertIn("Jakarta 1 = 1", hasil.peringatan[0])
        self.assertEqual(set(hasil.manpower["tim"]), {"Jakarta 1", "Jakarta 2", "Outer Island East"})

    def test_laporan_per_tim(self):
        semua = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, TL3)
        self.assertEqual(set(semua["tim"]["id_manpower"]), {"M002", "M003"})
        self.assertEqual(semua["wilayah"], "Outer Island")
        west = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, TL3, tim="Outer Island West")
        self.assertEqual(set(west["tim"]["id_manpower"]), {"M002"})
        self.assertEqual(west["wilayah"], "Outer Island West")                                       # judul PPT memakai nama tim
        self.assertEqual(set(west["skor"]["id_manpower"]), {"M002"})
        with self.assertRaises(GagalValidasi):
            laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, TL3, tim="Tim Lain")

    def test_filter_tim_pada_jadwal(self):
        self.assertEqual(set(js.daftar_manpower(self.repo, ADMIN, termasuk_md=True, tim=["Outer Island West"])["id_manpower"]), {"M002"})

    def test_pemetaan_area_tersimpan_di_konfigurasi(self):
        konfigurasi.simpan_pengaturan(self.repo, ADMIN, "peta_area", "semua", {"Depok": "Jakarta 1"})
        self.assertEqual(konfigurasi.muat_cfg(self.repo)["peta_area"], {"Depok": "Jakarta 1"})


if __name__ == "__main__":
    unittest.main()
