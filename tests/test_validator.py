import io
import unittest

import pandas as pd

from summary.config import muat_mapping
from summary.loader import baca_dan_validasi
from summary.skema import JENIS_UPLOAD, KOLOM
from summary.validator import terapkan_mapping
from services.upload_service import template_xlsx


class TestValidator(unittest.TestCase):
    def setUp(self):
        self.m = muat_mapping()

    def test_mapping_sinkron_dengan_skema(self):
        self.assertEqual({k: list(v) for k, v in self.m.items()}, {j: KOLOM[j] for j in JENIS_UPLOAD})

    def test_alias_header_dan_normalisasi(self):
        df = pd.DataFrame({"tgl": ["05-10-2026", "2026-10-06"], "REGIONAL": ["Jakarta 1", "Outer Island East"],
                           "spg md": ["Ade  Rahma", "Budi"], "Jabatan": ["md-mix", "SPG"], "Toko": ["indomaret a", "ALFAMART B"],
                           "Actual Call": [1, "0"], "check in": ["08:45", None]})
        h = terapkan_mapping(df, "laporan_call", self.m)
        self.assertTrue(h.ok, h.errors)
        self.assertEqual(list(h.df.nama), ["Ade Rahma", "Budi"])            # spasi ganda dirapikan
        self.assertEqual(list(h.df.jabatan), ["MD MIX", "SPG"])             # md-mix -> MD MIX
        self.assertEqual(h.df.tanggal[0].isoformat(), "2026-10-05")
        self.assertEqual(list(h.df.actual_call), [1.0, 0.0])
        self.assertEqual(h.df.check_in[0].minute, 45)

    def test_kolom_wajib_hilang(self):
        h = terapkan_mapping(pd.DataFrame({"SPG-MD": ["A"], "Toko": ["T"]}), "laporan_call", self.m)
        self.assertFalse(h.ok)
        self.assertTrue(any("Kolom wajib tidak ditemukan" in e and "Tanggal" in e for e in h.errors))

    def test_tanggal_salah_menyebut_nomor_baris(self):
        df = pd.DataFrame({"Tanggal": ["05-10-2026", "bukan tanggal"], "Regional": ["Jakarta 1"] * 2, "SPG-MD": ["A", "B"],
                           "Jabatan": ["SPG"] * 2, "Toko": ["T1", "T2"], "Actual Call": [1, 1]})
        h = terapkan_mapping(df, "laporan_call", self.m)
        self.assertTrue(any("baris 3" in e for e in h.errors))

    def test_tipe_manpower_tidak_dikenal(self):
        df = pd.DataFrame({"Tanggal": ["2026-10-05"], "Regional": ["Jakarta 1"], "SPG-MD": ["X"], "Jabatan": ["MD-MIX"],
                           "Toko": ["T1"], "Actual Call": [1]})
        self.assertTrue(terapkan_mapping(df, "laporan_call", self.m).ok)          # MD-MIX -> MD MIX
        df["Jabatan"] = ["Sales"]
        h = terapkan_mapping(df, "laporan_call", self.m)
        self.assertFalse(h.ok)
        self.assertTrue(any("nilai tidak dikenal" in e for e in h.errors))

    def test_baca_xlsx_dan_csv(self):
        df = pd.DataFrame({"Nama SPG-MD": ["Ade Rahma"], "Jabatan": ["md mix"], "Area": ["Depok"], "ID Outlet": ["OUT-1"],
                           "Nama Toko": ["indomaret a"], "Jumlah Salah": [2]})
        bio = io.BytesIO()
        df.to_excel(bio, index=False)
        bio.seek(0)
        h = baca_dan_validasi(bio, "price_facing", self.m, nama_file="pf.xlsx")
        self.assertTrue(h.ok, h.errors)
        self.assertEqual((h.df.id_manpower[0], h.df.kode_toko[0], h.df.id_outlet[0], h.df.jumlah_salah[0]),
                         ("ADE RAHMA", "INDOMARET A", "OUT-1", 2.0))
        csv = io.BytesIO("Nama SPG-MD;Nama Toko;Jumlah Salah\nAde;s1;2\n".encode())
        h2 = baca_dan_validasi(csv, "price_facing", self.m, nama_file="pf.csv")
        self.assertTrue(h2.ok, h2.errors)

    def test_file_rusak_pesan_jelas(self):
        h = baca_dan_validasi(io.BytesIO(b"bukan excel"), "laporan_call", self.m, nama_file="x.xlsx")
        self.assertFalse(h.ok)
        self.assertIn("tidak bisa dibaca", h.errors[0])

    def test_semua_template_bisa_dibaca_kembali(self):
        for jenis in JENIS_UPLOAD:
            h = baca_dan_validasi(io.BytesIO(template_xlsx(jenis, self.m)), jenis, self.m, nama_file=f"{jenis}.xlsx")
            self.assertFalse([e for e in h.errors if "Kolom wajib tidak ditemukan" in e], (jenis, h.errors))
            self.assertEqual(list(h.df.columns), KOLOM[jenis])

    def test_judul_kolom_template_tidak_ganda(self):
        import openpyxl
        for jenis in JENIS_UPLOAD:
            judul = [c.value for c in openpyxl.load_workbook(io.BytesIO(template_xlsx(jenis, self.m)))["Data"][1]]
            self.assertEqual(len(judul), len(set(judul)), (jenis, judul))

    def test_template_skp_lama_dengan_dua_nama_toko_tetap_terbaca(self):
        csv = b"ID SKP,Nama Toko,Nama Toko,Nama SPG-MD\nSKP1,Alfamart A,Alfamart A,Ani\n"
        h = baca_dan_validasi(io.BytesIO(csv), "list_skp", self.m, nama_file="skp.csv")
        self.assertEqual((h.errors, h.df["kode_toko"].tolist()), ([], ["ALFAMART A"]))

    def test_header_template_mengikuti_file_asli(self):
        def header(jenis):
            return list(baca_dan_validasi(io.BytesIO(template_xlsx(jenis, self.m)), jenis, self.m, "x.xlsx").df.columns)
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(template_xlsx("laporan_call", self.m)))
        self.assertEqual([c.value for c in wb["Data"][1]], ["Tanggal", "Regional", "Area", "SPG-MD", "Jabatan", "Toko",
                                                           "Actual Call", "Check In", "Check Out", "Durasi"])
        wb = openpyxl.load_workbook(io.BytesIO(template_xlsx("ref_pf_mandatory", self.m)))
        self.assertEqual([c.value for c in wb["Data"][1]], ["Nama SPG-MD", "Jabatan", "Area", "ID Outlet", "Nama Toko"])
        wb = openpyxl.load_workbook(io.BytesIO(template_xlsx("ref_promo_wajib", self.m)))
        self.assertEqual([c.value for c in wb["Data"][1]][:6], ["No", "Group/Account Toko", "Nama Promo", "Mekanisme Promo",
                                                               "Tgl Awal Promo", "Tgl Akhir Promo"])


if __name__ == "__main__":
    unittest.main()
