import datetime as dt
import io
import unittest
from pathlib import Path

import openpyxl
from pptx import Presentation

from ekspor import absen
from ekspor.excel import buat_excel
from ekspor.ppt import buat_ppt
from services import adjustment_service as adj
from services import laporan_service
from services.galat import GagalValidasi
from tests.test_tambahan import ADMIN, TL1, TL2, Lingkungan
from tests.contoh_data import PERIODE

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template_monthly_review.pptx"
ALASAN = {"sakit_skd": {"nama": "Sakit dengan SKD", "jenis_absen": "SKD"}, "sakit": {"nama": "Sakit tanpa SKD", "jenis_absen": "S"},
          "izin": {"nama": "Izin", "jenis_absen": "I"}, "sistem": {"nama": "Kendala sistem", "jenis_absen": None}}


def hari(*tgl):
    return [{"tanggal": f"2026-10-{n:02d}", "jenis_temuan": "tanpa_info_itinerary", "kode_toko": None, "keterangan": "x"} for n in tgl]


class TestKlasifikasiAbsen(unittest.TestCase):
    def test_per_jenis_dengan_rincian(self):
        adjs = [{"id": 1, "komponen": "absensi", "sub_komponen": "izin", "status": "disetujui", "kategori_alasan": "sakit_skd",
                 "keterangan": "Rawat inap", "koreksi_jumlah": 2, "rincian": [{"tanggal": "2026-10-05"}, {"tanggal": "2026-10-06"}]},
                {"id": 2, "komponen": "absensi", "sub_komponen": "izin", "status": "disetujui", "kategori_alasan": "izin",
                 "keterangan": "Acara keluarga", "koreksi_jumlah": 1, "rincian": [{"tanggal": "2026-10-07"}]},
                {"id": 3, "komponen": "absensi", "sub_komponen": "izin", "status": "disetujui", "kategori_alasan": "sistem",
                 "keterangan": "Aplikasi error", "koreksi_jumlah": 1, "rincian": [{"tanggal": "2026-10-08"}]}]
        k = absen.klasifikasi(hari(5, 6, 7, 8, 9), adjs, ALASAN)
        self.assertEqual((k["skd"], k["s"], k["i"], k["lain"], k["a"], k["total"]), (2, 0, 1, 1, 1, 5))
        self.assertIn("Rawat inap", k["reason"])
        self.assertIn("Kendala sistem: 1 hari", k["reason"])
        self.assertIn("Tanpa keterangan: 1 hari", k["reason"])
        self.assertEqual(absen.keterangan_call(k), "SKD x2, I, Lainnya, A")

    def test_koreksi_jumlah_tanpa_rincian_dikenakan_ke_hari_terawal(self):
        adjs = [{"id": 1, "komponen": "absensi", "sub_komponen": "izin", "status": "disetujui", "kategori_alasan": "sakit",
                 "keterangan": "", "koreksi_jumlah": 2, "rincian": None}]
        k = absen.klasifikasi(hari(9, 5, 7), adjs, ALASAN)
        self.assertEqual((k["s"], k["a"], k["total"]), (2, 1, 3))

    def test_tidak_di_adjust_atau_belum_disetujui_menjadi_A(self):
        adjs = [{"id": 1, "komponen": "absensi", "sub_komponen": "izin", "status": "diajukan", "kategori_alasan": "izin",
                 "koreksi_jumlah": 1, "rincian": None}]
        k = absen.klasifikasi(hari(5, 6), adjs, ALASAN)
        self.assertEqual((k["i"], k["a"]), (0, 2))
        self.assertEqual(absen.klasifikasi([], [], ALASAN)["total"], 0)


class TestLaporan(Lingkungan):
    def setUp(self):
        super().setUp()
        self.k.tabel("kategori_alasan").append({"kode": "izin", "nama": "Izin", "wajib_bukti": False, "aktif": True, "urutan": 3, "jenis_absen": "I"})
        # M002 punya 1 hari tanpa info (izin tanpa keterangan, tanggal 12): TL2 meng-adjust sebagai Izin
        self.temuan = adj.temuan_untuk_adjust(self.repo, TL2, PERIODE, "M002", "absensi", "izin")
        id1 = adj.ajukan(self.repo, TL2, PERIODE, "M002", "absensi", "izin", 1, "izin", "izin lisan", rincian=self.temuan[:1])
        adj.setujui(self.repo, self.cfg, ADMIN, [id1])

    def test_kumpulkan_dibatasi_menurut_pengguna(self):
        semua = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, ADMIN)
        self.assertEqual(set(semua["tim"]["id_manpower"]), {"M001", "M002", "M003"})
        self.assertEqual(semua["wilayah"], "Semua TL")
        satu = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, TL1)
        self.assertEqual(set(satu["tim"]["id_manpower"]), {"M001"})
        self.assertEqual(set(satu["target_call"]["id_manpower"]), {"M001"})
        self.assertEqual(set(satu["skor"]["id_manpower"]), {"M001"})
        pilih = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, ADMIN, tl_id="tl2")
        self.assertEqual(set(pilih["tim"]["id_manpower"]), {"M002"})
        self.assertEqual(pilih["wilayah"], "Jakarta 2")
        with self.assertRaises(GagalValidasi):
            laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, ADMIN, tl_id="tl-tidak-ada")
        with self.assertRaises(GagalValidasi):
            laporan_service.kumpulkan(self.repo, self.cfg, "2030-01", ADMIN)

    def test_target_call_dan_absensi(self):
        d = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, ADMIN)
        tc = d["target_call"].set_index("id_manpower")
        self.assertEqual((tc.loc["M001", "target"], tc.loc["M001", "actual"]), (4, 3))               # 4 rencana, 3 visit
        self.assertEqual(tc.loc["M001", "persen"], 75.0)
        ab = d["absensi"].set_index("id_manpower")
        self.assertEqual((ab.loc["M002", "i"], ab.loc["M002", "total"]), (1, 1))                    # hari kosong M002 = Izin
        self.assertEqual(tc.loc["M002", "keterangan"], "I")
        self.assertNotIn("M003", ab.index)

    def test_excel(self):
        d = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, ADMIN)
        wb = openpyxl.load_workbook(io.BytesIO(buat_excel(d)))
        self.assertEqual(wb.sheetnames, ["Info", "Ringkasan", "Per Komponen", "Kesalahan per Manpower", "Target Call", "Absensi", "Temuan Rinci", "Adjustment"])
        ws = wb["Ringkasan"]
        self.assertEqual([c.value for c in ws[1]][:3], ["Peringkat", "Nama", "Tipe"])
        self.assertEqual(ws.max_row, 4)                                                              # header + 3 manpower
        nilai = [r[6].value for r in ws.iter_rows(min_row=2)]
        self.assertEqual(nilai, sorted(nilai, reverse=True))                                         # urut skor akhir
        self.assertEqual(wb["Adjustment"].max_row, 2)
        self.assertEqual(wb["Target Call"]["D2"].value, 4)
        tl = openpyxl.load_workbook(io.BytesIO(buat_excel(laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, TL1))))
        self.assertEqual(tl["Ringkasan"].max_row, 2)                                                 # TL1 hanya timnya

    def test_ppt_dari_data_aplikasi(self):
        d = laporan_service.kumpulkan(self.repo, self.cfg, PERIODE, ADMIN, tl_id="tl2")
        dp = laporan_service.data_ppt(d)
        self.assertEqual((dp["total_team"], dp["absensi"]["issue_orang"], dp["absensi"]["total_hari"]), (1, 1, 1))
        self.assertEqual(dp["absensi"]["rows"][0][:5], ["M002", "", "", "1", "1"])
        self.assertEqual(dp["kuota"]["MD MOD"][0][1:4], ["JAKARTA", "M002", "MD MOD"])
        prs = Presentation(io.BytesIO(buat_ppt(dp, TEMPLATE)))
        self.assertEqual(len(prs.slides), 11)
        isi = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
        self.assertIn("KUOTA MANPOWER JAKARTA 2", isi)
        self.assertIn("Total Team : 1", isi)


class TestPptHalamanLanjutan(unittest.TestCase):
    @staticmethod
    def data(n_spg, n_mod, n_mix, n_abs):
        nama = lambda p, i: f"{p} {i:02d}"  # noqa: E731
        return {"wilayah": "Outer Island", "awal": dt.date(2026, 11, 1), "akhir": dt.date(2026, 11, 30), "tanggal_cetak": dt.date(2026, 12, 4),
                "total_team": n_spg + n_mod + n_mix,
                "kuota": {"SPG": [["", "MAKASSAR", nama("SPG", i), "SPG", ""] for i in range(n_spg)],
                          "MD MOD": [["", "DEPOK", nama("MOD", i), "MD MOD", ""] for i in range(n_mod)],
                          "MD MIX": [["", "BOGOR", nama("MIX", i), "MD MIX", ""] for i in range(n_mix)]},
                "target_call": {"SPG": [[nama("SPG", i), "SPG", "27", "25", "93%", ""] for i in range(n_spg)],
                                "MD MOD": [[nama("MOD", i), "MD MOD", "80", "78", "98%", ""] for i in range(n_mod)],
                                "MD MIX": [[nama("MIX", i), "MD MIX", "420", "400", "95%", ""] for i in range(n_mix)]},
                "absensi": {"rows": [[nama("ABS", i), "", "1", "", "1", "A: 1 hari"] for i in range(n_abs)],
                            "total_team": n_spg + n_mod + n_mix, "issue_orang": n_abs, "total_hari": n_abs}}

    @staticmethod
    def tabel(prs, nomor_slide):
        return [(sh.name, [[c.text for c in r.cells] for r in list(sh.table.rows)[1:]]) for sh in prs.slides[nomor_slide].shapes if sh.has_table]

    def test_muat_satu_slide_selama_di_bawah_kapasitas(self):
        prs = Presentation(io.BytesIO(buat_ppt(self.data(24, 20, 10, 28), TEMPLATE)))
        self.assertEqual(len(prs.slides), 11)                                                        # tidak ada slide tambahan
        kuota = self.tabel(prs, 3)
        self.assertEqual([len(rows) for _, rows in kuota], [24, 20, 10])
        for s in (3, 5):
            for sh in prs.slides[s].shapes:
                if sh.has_table:
                    self.assertLessEqual(sh.top + sh.height, 10.95 * 914400 + 1)                       # tidak keluar slide

    def test_baru_dipecah_jika_melebihi_kapasitas(self):
        prs = Presentation(io.BytesIO(buat_ppt(self.data(40, 20, 10, 30), TEMPLATE)))
        self.assertEqual(len(prs.slides), 14)                                                        # Kuota, Target Call, Absensi masing2 +1
        kuota = [self.tabel(prs, i) for i in (3, 4)]
        spg = [k[0] for k in kuota]
        self.assertEqual(sum(len(rows) for _, rows in spg), 40)
        self.assertEqual(spg[1][1][0][0], str(len(spg[0][1]) + 1))                                   # penomoran lanjut antar halaman
        teks = lambda i: " ".join(sh.text_frame.text for sh in prs.slides[i].shapes if sh.has_text_frame)  # noqa: E731
        self.assertIn("Vaccant", teks(3))
        self.assertNotIn("Vaccant", teks(4))
        self.assertIn("(2/2)", teks(4))
        absen_slides = [i for i in range(len(prs.slides)) if "Issue Absensi" in teks(i)]
        self.assertEqual(len(absen_slides), 2)
        self.assertIn("lanjutan 2/2", teks(absen_slides[1]))

    def test_tabel_tanpa_data_dihapus_bersama_labelnya(self):
        prs = Presentation(io.BytesIO(buat_ppt(self.data(5, 0, 0, 0), TEMPLATE)))
        self.assertEqual(len(prs.slides), 11)
        kuota = " ".join(sh.text_frame.text for sh in prs.slides[3].shapes if sh.has_text_frame)
        self.assertIn("Manpower SPG", kuota)
        self.assertNotIn("Manpower MD MOD", kuota)
        self.assertNotIn("Manpower MD MIX", kuota)
        self.assertEqual(len(self.tabel(prs, 3)), 1)
        absensi = self.tabel(prs, 5)
        self.assertEqual(absensi[0][1][0][0], "Tidak ada issue absensi")

    def test_slide_pembatas_tidak_berubah(self):
        asli = Presentation(str(TEMPLATE))
        baru = Presentation(io.BytesIO(buat_ppt(self.data(3, 3, 3, 3), TEMPLATE)))
        for i in (0, 1, 2, 4, 6, 8, 9, 10):
            ta = " ".join(sh.text_frame.text for sh in asli.slides[i].shapes if sh.has_text_frame)
            tb = " ".join(sh.text_frame.text for sh in baru.slides[i].shapes if sh.has_text_frame)
            if i == 0:
                self.assertIn("4 Desember 2026", tb)
            else:
                self.assertEqual(ta, tb, f"slide {i + 1} berubah")                                   # Activity Own & Comp, Key Issue = kosong seperti template


if __name__ == "__main__":
    unittest.main()
