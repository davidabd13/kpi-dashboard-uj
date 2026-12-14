import datetime as dt
import unittest

from summary.config import muat_default
from summary.hitung import hitung_periode
from summary.laporan import account_toko, bangun_alias, turunkan, wilayah_dari_regional
from summary.skema import buat_df

P = "2026-11"
ALIAS = {"IDM": ["INDOMARET"], "SAT": ["ALFAMART"]}


def d(n):
    return dt.date(2026, 11, n)


def t(h, m, s=0):
    return dt.time(h, m, s)


def lap(rows):
    base = {"regional": "Jakarta 1", "area": "Cibitung", "jabatan": "MD MIX", "check_out": None, "durasi": None}
    return buat_df("laporan_call", [{**base, **r} for r in rows])


class TestWilayah(unittest.TestCase):
    def test_regional_ke_wilayah_tl(self):
        for masuk, harapan in (("Jakarta 1", "Jakarta 1"), ("JAKARTA 2", "Jakarta 2"), ("jakarta  2", "Jakarta 2"),
                               ("Outer Island", "Outer Island"), ("Outer Island East", "Outer Island"),
                               ("outer island west", "Outer Island"), ("Bali", "Bali")):
            self.assertEqual(wilayah_dari_regional(masuk), harapan)


class TestAccount(unittest.TestCase):
    def test_awalan_per_kata_dan_terpanjang_menang(self):
        a = bangun_alias(ALIAS, ["LION SUPERINDO", "LION"])
        self.assertEqual(account_toko("Indomaret Sudirman Raya", a), "IDM")
        self.assertEqual(account_toko("ALFAMART TRULLY", a), "SAT")
        self.assertEqual(account_toko("LION SUPERINDO MAMPANG", a), "LION SUPERINDO")
        self.assertEqual(account_toko("LIONEL STORE", a), "")           # bukan awalan satu kata utuh
        self.assertEqual(account_toko("TOKO HIDAYAH", a), "")


class TestTurunkan(unittest.TestCase):
    def setUp(self):
        self.lap = lap([
            # Ade: check-in tidak berurutan di file; jam masuk harus yang PALING AWAL
            {"tanggal": d(18), "nama": "Ade Rahma", "toko": "INDOMARET A", "actual_call": 1, "check_in": t(11, 0)},
            {"tanggal": d(18), "nama": "Ade Rahma", "toko": "ALFAMART B", "actual_call": 1, "check_in": t(8, 51, 32)},
            {"tanggal": d(18), "nama": "Ade Rahma", "toko": "TOKO C", "actual_call": 0},
            # Budi: satu hari tanpa satu pun call
            {"tanggal": d(18), "nama": "BUDI", "toko": "INDOMARET D", "actual_call": 0, "regional": "Outer Island West",
             "jabatan": "SPG"},
            # baris ganda + Actual Call 1 tanpa check-in
            {"tanggal": d(19), "nama": "ade  rahma", "toko": "indomaret a", "actual_call": 1, "check_in": None},
            {"tanggal": d(19), "nama": "Ade Rahma", "toko": "INDOMARET A", "actual_call": 0},
        ])
        self.r, self.w = turunkan(self.lap, ALIAS)

    def test_master_dan_tl_dari_regional(self):
        m = self.r["master_manpower"].set_index("id_manpower")
        self.assertEqual(set(m.index), {"ADE RAHMA", "BUDI"})
        self.assertEqual((m.loc["ADE RAHMA", "tl"], m.loc["BUDI", "tl"]), ("Jakarta 1", "Outer Island"))
        self.assertEqual((m.loc["BUDI", "tipe"], m.loc["ADE RAHMA", "nama"]), ("SPG", "Ade Rahma"))

    def test_itinerary_visit_dan_jam_masuk(self):
        self.assertEqual(len(self.r["itinerary"]), 6 - 1)                    # satu baris ganda digabung
        self.assertEqual(len(self.r["realisasi_visit"]), 3)                  # hanya Actual Call = 1
        ab = self.r["absensi"].set_index(["id_manpower", "tanggal"])
        self.assertEqual(ab.loc[("ADE RAHMA", d(18)), "jam_masuk"], t(8, 51, 32))   # check-in paling awal
        self.assertEqual(ab.loc[("ADE RAHMA", d(18)), "status"], "hadir")
        self.assertNotIn(("BUDI", d(18)), ab.index)                          # tanpa visit = tanpa baris absensi

    def test_account_dan_peringatan(self):
        it = self.r["itinerary"].set_index("kode_toko")
        self.assertEqual((it.loc["INDOMARET A", "account"].iloc[0], it.loc["ALFAMART B", "account"]), ("IDM", "SAT"))
        self.assertEqual(it.loc["TOKO C", "account"], "")
        teks = " | ".join(self.w)
        self.assertIn("baris ganda", teks)
        self.assertIn("belum terpetakan ke account", teks)
        self.assertIn("tanpa Check In", teks)


class TestIntegrasiHitung(unittest.TestCase):
    def jalankan(self, rows, extra=None, cfg=None):
        turunan, _ = turunkan(lap(rows), ALIAS)
        data = {**turunan, **(extra or {})}
        return hitung_periode(data, P, cfg or muat_default())

    def baris(self, h, mp, komp, sub="total"):
        r = h.ringkasan
        return r[(r.id_manpower == mp) & (r.komponen == komp) & (r.sub_komponen == sub)].iloc[0]

    def test_jam_masuk_adalah_check_in_pertama_hari_itu(self):
        rows = []
        # hari 1: check-in pertama 08:55 (tepat waktu), toko kedua 14:00 -> TIDAK terlambat
        rows += [{"tanggal": d(2), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(14, 0)},
                 {"tanggal": d(2), "nama": "Ani", "toko": "T2", "actual_call": 1, "check_in": t(8, 55)}]
        # hari 2: check-in pertama 09:30 -> terlambat
        rows += [{"tanggal": d(3), "nama": "Ani", "toko": tk, "actual_call": 1, "check_in": t(9, 30)} for tk in ("T1", "T2")]
        # hari 3: persis 09:00:00 -> tidak terlambat
        rows += [{"tanggal": d(4), "nama": "Ani", "toko": tk, "actual_call": 1, "check_in": t(9, 0, 0)} for tk in ("T1", "T2")]
        h = self.jalankan(rows)
        a = self.baris(h, "ANI", "absensi", "keterlambatan")
        self.assertEqual((a.jumlah_seharusnya, a.jumlah_salah), (3, 1))

    def test_hari_tanpa_call_dihitung_tanpa_info_dan_bisa_diadjust(self):
        rows = [{"tanggal": d(2), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(8, 0)},
                {"tanggal": d(3), "nama": "Ani", "toko": "T1", "actual_call": 0},
                {"tanggal": d(3), "nama": "Ani", "toko": "T2", "actual_call": 0}]
        h = self.jalankan(rows)
        iz = self.baris(h, "ANI", "absensi", "izin")
        self.assertEqual((iz.jumlah_seharusnya, iz.jumlah_salah), (2, 1))
        self.assertAlmostEqual(iz.skor / iz.bobot, 0.75, places=4)          # 10 - 2,5 poin = 75% dari bobotnya (skor sudah dinormalkan ke 100)
        det = h.detail
        self.assertTrue(((det.jenis_temuan == "tanpa_info_itinerary") & (det.tanggal == d(3))).any())

    def test_price_facing_referensi_per_spg_md(self):
        rows = [{"tanggal": d(2), "nama": "Ani", "toko": "T1", "actual_call": 1, "check_in": t(8, 0)},
                {"tanggal": d(2), "nama": "Ani", "toko": "T2", "actual_call": 0},
                {"tanggal": d(2), "nama": "Budi", "toko": "T3", "actual_call": 1, "check_in": t(8, 0)}]
        ref = buat_df("ref_pf_mandatory", [
            {"id_manpower": "ani", "jabatan": "MD MIX", "area": "Cibitung", "id_outlet": "O1", "kode_toko": "t1"},
            {"id_manpower": "Ani", "kode_toko": "T2"},                      # tidak dikunjungi
            {"id_manpower": "Ani", "kode_toko": "T9"},                      # tidak ada di itinerary
            {"id_manpower": "Budi", "kode_toko": "T3"},
            {"id_manpower": "Siapa", "kode_toko": "TX"}])
        pf = buat_df("price_facing", [
            {"id_manpower": "ANI", "kode_toko": "T1", "jumlah_salah": 0, "jumlah_item": 10},
            {"id_manpower": "BUDI", "kode_toko": "T3", "jumlah_salah": 1, "jumlah_item": 5}])
        h = self.jalankan(rows, {"ref_pf_mandatory": ref, "price_facing": pf})
        k = self.baris(h, "ANI", "price_facing", "kelengkapan")
        self.assertEqual((k.jumlah_seharusnya, k.jumlah_terinput), (3, 1))       # semua toko milik Ani, dilihat dari referensi
        self.assertEqual(self.baris(h, "BUDI", "price_facing", "kelengkapan").jumlah_seharusnya, 1)
        self.assertEqual(self.baris(h, "BUDI", "price_facing", "akurasi").jumlah_salah, 1)
        teks = " | ".join(h.peringatan)
        self.assertIn("tidak ada di laporan call", teks)                         # nama SPG-MD 'SIAPA'
        self.assertIn("tidak ada di itinerary", teks)                            # toko T9

        cfg = muat_default()
        cfg["dasar_penyebut"]["price_facing"] = "visit"                          # opsi: hanya toko yang dikunjungi
        h2 = self.jalankan(rows, {"ref_pf_mandatory": ref, "price_facing": pf}, cfg)
        self.assertEqual(self.baris(h2, "ANI", "price_facing", "kelengkapan").jumlah_seharusnya, 1)

    def test_promo_berdasarkan_account_dan_rentang_tanggal(self):
        rows = [{"tanggal": d(n), "nama": "Ani", "toko": "INDOMARET X", "actual_call": 1, "check_in": t(8, 0)} for n in (4, 5, 10, 11)]
        ref = buat_df("ref_promo_wajib", [
            {"account": "IDM", "promo": "JSM ", "produk": "TK 300", "tgl_awal": d(5), "tgl_akhir": d(10)},    # inklusif
            {"account": "IDM", "promo": "Instore", "produk": "UM 1000", "tgl_awal": d(1), "tgl_akhir": d(30)},
            {"account": "SAT", "promo": "Lain", "produk": "X", "tgl_awal": d(1), "tgl_akhir": d(30)}])         # account lain
        # Ani menginput semua yang seharusnya pada tgl 5 saja, plus 'JSM' tanpa spasi ekor
        inp = buat_df("promo_own", [
            {"id_manpower": "Ani", "tanggal": d(5), "kode_toko": "INDOMARET X", "promo": "JSM", "produk": "TK 300", "status_input": "Sudah"},
            {"id_manpower": "Ani", "tanggal": d(5), "kode_toko": "INDOMARET X", "promo": "Instore", "produk": "UM 1000", "status_input": "Sudah"},
            {"id_manpower": "Ani", "tanggal": d(4), "kode_toko": "INDOMARET X", "promo": "Instore", "produk": "UM 1000", "status_input": "Belum"}])
        h = self.jalankan(rows, {"ref_promo_wajib": ref, "promo_own": inp})
        p = self.baris(h, "ANI", "promo")
        # tgl4: Instore | tgl5: JSM+Instore | tgl10: JSM+Instore | tgl11: Instore  -> 6 kewajiban, 2 terinput
        self.assertEqual((p.jumlah_seharusnya, p.jumlah_terinput), (6, 2))
        det = h.detail[h.detail.komponen == "promo"]
        self.assertEqual(len(det), 4)
        self.assertFalse(((det.tanggal == d(4)) & det.keterangan.str.contains("JSM")).any())    # belum berlaku tgl 4
        self.assertFalse(((det.tanggal == d(11)) & det.keterangan.str.contains("JSM")).any())   # sudah berakhir tgl 11

    def test_promo_tanpa_kolom_produk_cukup_nama_promo(self):
        rows = [{"tanggal": d(5), "nama": "Ani", "toko": "INDOMARET X", "actual_call": 1, "check_in": t(8, 0)}]
        ref = buat_df("ref_promo_wajib", [
            {"account": "IDM", "promo": "JSM", "produk": "A", "tgl_awal": d(1), "tgl_akhir": d(30)},
            {"account": "IDM", "promo": "JSM", "produk": "B", "tgl_awal": d(1), "tgl_akhir": d(30)}])
        inp = buat_df("promo_own", [{"id_manpower": "Ani", "tanggal": d(5), "kode_toko": "INDOMARET X", "promo": "jsm"}])
        p = self.baris(self.jalankan(rows, {"ref_promo_wajib": ref, "promo_own": inp}), "ANI", "promo")
        self.assertEqual((p.jumlah_seharusnya, p.jumlah_terinput), (1, 1))


if __name__ == "__main__":
    unittest.main()
