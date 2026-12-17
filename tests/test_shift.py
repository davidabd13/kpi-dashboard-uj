"""Keterlambatan: hari stay dinilai dari rentang jam toko; hari 2 toko atau lebih memakai batas mobile."""
import unittest

from summary.config import muat_default
from tests.test_laporan import d, lap, t
from tests.test_tambahan import baris, jalankan

DUA_SHIFT = {"T1": ("07:00", "09:00", "13:00", "14:30")}
PAGI = {"T1": ("07:00", "09:00", None, None)}
SIANG = {"T1": (None, None, "13:00", "14:30")}


def spg(*jam, toko=("T1",), nama="Sari", jabatan="SPG"):
    """Satu baris per hari; setiap hari merencanakan dan mengunjungi semua toko pada `toko` (check-in sama)."""
    return [{"tanggal": d(2 + i), "nama": nama, "jabatan": jabatan, "toko": tk, "actual_call": 1, "check_in": j}
            for i, j in enumerate(jam) for tk in toko]


def telat(rows, jam_toko=None, cfg=None, nama="SARI"):
    h = jalankan(rows, jam_toko=jam_toko, cfg=cfg)
    return int(baris(h, nama, "absensi", "keterlambatan").jumlah_salah), h


def tanggal(h, jenis):
    return list(h.detail[h.detail.jenis_temuan == jenis].tanggal)


class TestTokoStay(unittest.TestCase):
    def test_dua_shift(self):
        n, h = telat(spg(t(7, 0), t(9, 0), t(13, 0), t(14, 30), t(9, 1), t(12, 59), t(14, 31)), DUA_SHIFT)
        self.assertEqual(n, 3)                                                   # batas tepat = normal
        self.assertEqual(tanggal(h, "terlambat"), [d(6), d(7), d(8)])            # lewat pagi, di antara shift, lewat siang

    def test_sebelum_jam_minimal_jadi_temuan_terpisah_yang_dihitung(self):
        n, h = telat(spg(t(0, 5), t(6, 40), t(8, 0)), DUA_SHIFT)
        self.assertEqual(n, 2)
        self.assertEqual(tanggal(h, "masuk_sebelum_jam_minimal"), [d(2), d(3)])
        self.assertEqual(tanggal(h, "terlambat") + tanggal(h, "jam_masuk_janggal"), [])   # tidak dicatat dua kali

    def test_toko_dengan_satu_shift(self):
        self.assertEqual(telat(spg(t(8, 0), t(13, 30)), PAGI)[0], 1)
        n, h = telat(spg(t(13, 30), t(12, 50), t(15, 0)), SIANG)
        self.assertEqual((n, tanggal(h, "masuk_sebelum_jam_minimal"), tanggal(h, "terlambat")), (2, [d(3)], [d(4)]))

    def test_berlaku_juga_untuk_md(self):
        for jabatan in ("MD MOD", "MD MIX"):
            self.assertEqual(telat(spg(t(13, 30), jabatan=jabatan), DUA_SHIFT)[0], 0)      # siang aman walau lewat 09:00

    def test_jam_belum_diisi_tidak_dinilai_dan_diperingatkan(self):
        for jam in (None, {"T1": (None, None, None, None)}):
            n, h = telat(spg(t(11, 0)), jam)
            self.assertEqual(n, 0)
            self.assertEqual(tanggal(h, "jam_toko_belum_diisi"), [d(2)])
            self.assertTrue(any("1 toko stay belum diisi" in w and "T1" in w for w in h.peringatan))
        self.assertFalse(any("belum diisi" in w for w in telat(spg(t(8, 0)), PAGI)[1].peringatan))

    def test_stay_ditentukan_dari_rencana_bukan_kunjungan(self):
        rows = [{"tanggal": d(2), "nama": "Sari", "jabatan": "SPG", "toko": "T1", "actual_call": 1, "check_in": t(13, 30)},
                {"tanggal": d(2), "nama": "Sari", "jabatan": "SPG", "toko": "T2", "actual_call": 0}]
        n, h = telat(rows, DUA_SHIFT)
        self.assertEqual((n, len(h.toko_stay)), (1, 0))                          # rencana 2 toko = mobile, batas 09:00

    def test_daftar_toko_stay(self):
        rows = spg(t(8, 0), t(8, 0)) + spg(t(8, 0), toko=("T8", "T9"), nama="Ani", jabatan="MD MIX")
        _, h = telat(rows)
        self.assertEqual(h.toko_stay.to_dict("records"), [{"kode_toko": "T1", "tl": "Jakarta 1", "area": "Cibitung"}])

    def test_bukan_toko_shift_memakai_batas_mobile(self):
        n, h = telat(spg(t(8, 59), t(9, 30), t(13, 30)), {"T1": "bukan shift"})
        self.assertEqual((n, tanggal(h, "terlambat")), (2, [d(3), d(4)]))       # batas 09:00, bukan rentang toko
        self.assertEqual(tanggal(h, "jam_toko_belum_diisi"), [])
        self.assertFalse(any("belum diisi" in w for w in h.peringatan))


class TestMobile(unittest.TestCase):
    def test_dua_toko_memakai_batas_mobile(self):
        n, h = telat(spg(t(13, 30), t(9, 0), toko=("T1", "T2")), DUA_SHIFT)
        self.assertEqual((n, tanggal(h, "terlambat")), (1, [d(2)]))

    def test_batas_mobile_bisa_diubah(self):
        cfg = muat_default()
        cfg["shift"]["mobile"]["batas"] = "08:30"
        self.assertEqual(telat(spg(t(8, 45), toko=("T1", "T2")), cfg=cfg)[0], 1)

    def test_jam_janggal_hanya_dicatat(self):
        n, h = telat(spg(t(5, 30), t(7, 0), toko=("T1", "T2")))
        self.assertEqual((n, tanggal(h, "jam_masuk_janggal")), (0, [d(2)]))

    def test_check_in_pertama_hari_itu_yang_dinilai(self):
        rows = [{"tanggal": d(2), "nama": "Sari", "jabatan": "SPG", "toko": tk, "actual_call": 1, "check_in": j}
                for tk, j in (("T2", t(16, 0)), ("T1", t(8, 30)))]
        self.assertEqual(telat(rows)[0], 0)


if __name__ == "__main__":
    unittest.main()
