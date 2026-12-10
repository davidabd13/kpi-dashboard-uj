"""Aturan keterlambatan berdasarkan shift: jadwal TL, tanpa jadwal, mobile, libur, rentang."""
import unittest

from summary.config import muat_default
from tests.test_laporan import d, lap, t
from tests.test_tambahan import baris, jalankan


def spg(*jam, toko=("T1",), nama="Sari", jabatan="SPG"):
    """Satu baris per hari; setiap hari mengunjungi semua toko pada `toko` (check-in sama)."""
    rows = []
    for i, j in enumerate(jam):
        for tk in toko:
            rows.append({"tanggal": d(2 + i), "nama": nama, "jabatan": jabatan, "toko": tk, "actual_call": 1, "check_in": j})
    return rows


def telat(rows, jadwal=None, cfg=None, nama="SARI"):
    h = jalankan(rows, jadwal=jadwal, cfg=cfg)
    return int(baris(h, nama, "absensi", "keterlambatan").jumlah_salah), h


def jenis(h, nama_jenis):
    return h.detail[h.detail.jenis_temuan == nama_jenis]


class TestJadwalShift(unittest.TestCase):
    def test_shift_pagi_batas_09(self):
        n, _ = telat(spg(t(8, 59), t(9, 0), t(9, 1)), jadwal={("SARI", d(i)): "pagi" for i in (2, 3, 4)})
        self.assertEqual(n, 1)                                                   # 09:00 tepat = belum terlambat

    def test_shift_siang_batas_1430_dan_datang_lebih_awal_tidak_masalah(self):
        n, _ = telat(spg(t(7, 0), t(12, 0), t(14, 30), t(14, 31)), jadwal={("SARI", d(i)): "siang" for i in (2, 3, 4, 5)})
        self.assertEqual(n, 1)                                                   # hanya 14:31 yang terlambat

    def test_shift_mobile_memakai_aturan_md(self):
        n, _ = telat(spg(t(8, 0), t(9, 5)), jadwal={("SARI", d(2)): "mobile", ("SARI", d(3)): "mobile"})
        self.assertEqual(n, 1)

    def test_libur_tidak_dinilai_dan_tidak_dihitung_tanpa_info(self):
        rows = spg(t(8, 0)) + [{"tanggal": d(3), "nama": "Sari", "jabatan": "SPG", "toko": "T1", "actual_call": 0}]
        n, h = telat(rows, jadwal={("SARI", d(3)): "libur"})
        iz = baris(h, "SARI", "absensi", "izin")
        self.assertEqual((iz.jumlah_salah, iz.jumlah_seharusnya), (0, 1))        # hari libur tidak ikut penyebut dan tidak ditandai
        _, h2 = telat(rows)
        self.assertEqual(baris(h2, "SARI", "absensi", "izin").jumlah_salah, 1)   # tanpa jadwal libur: ditandai tanpa info

    def test_jadwal_per_hari_bisa_berbeda(self):
        n, _ = telat(spg(t(13, 40), t(13, 40)), jadwal={("SARI", d(2)): "siang", ("SARI", d(3)): "pagi"})
        self.assertEqual(n, 1)                                                   # hari 1 siang (aman), hari 2 pagi (13:40 terlambat)


class TestTanpaJadwal(unittest.TestCase):
    def test_md_memakai_aturan_mobile(self):
        n, _ = telat(spg(t(8, 50), t(9, 10), nama="Ani", jabatan="MD MIX"), nama="ANI")
        self.assertEqual(n, 1)

    def test_spg_satu_toko_dinilai_dari_rentang(self):
        n, h = telat(spg(t(8, 50), t(13, 30), t(14, 40), t(10, 30)))
        self.assertEqual(n, 1)                                                   # hanya 14:40 melewati rentang siang
        pen = jenis(h, "jam_masuk_perlu_penjelasan")
        self.assertEqual(list(pen.tanggal), [d(5)])                              # 10:30 di antara rentang: perlu penjelasan, tidak kena poin

    def test_spg_dua_toko_memakai_aturan_mobile(self):
        n, h = telat(spg(t(13, 30), t(8, 50), toko=("T1", "T2")))
        self.assertEqual(n, 1)                                                   # 13:30 aman untuk stay, tetapi mobile batasnya 09:00
        self.assertFalse(len(jenis(h, "jam_masuk_perlu_penjelasan")))

    def test_jam_janggal_hanya_dicatat(self):
        n, h = telat(spg(t(5, 30), t(7, 0)))
        self.assertEqual(n, 0)
        self.assertEqual(list(jenis(h, "jam_masuk_janggal").tanggal), [d(2)])

    def test_standar_bisa_diubah_lewat_konfigurasi(self):
        cfg = muat_default()
        cfg["shift"]["siang"]["batas"] = "14:00"
        n, _ = telat(spg(t(14, 10)), jadwal={("SARI", d(2)): "siang"}, cfg=cfg)
        self.assertEqual(n, 1)

    def test_check_in_pertama_hari_itu_yang_dinilai(self):
        rows = [{"tanggal": d(2), "nama": "Sari", "jabatan": "SPG", "toko": "T1", "actual_call": 1, "check_in": t(8, 30)},
                {"tanggal": d(2), "nama": "Sari", "jabatan": "SPG", "toko": "T2", "actual_call": 1, "check_in": t(16, 0)}]
        n, _ = telat(rows)
        self.assertEqual(n, 0)                                                   # check-in pertama 08:30, bukan 16:00


if __name__ == "__main__":
    unittest.main()
