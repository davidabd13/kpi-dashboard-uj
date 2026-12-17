import datetime as dt
import unittest

from services import adjustment_service as adj
from services import jadwal_service as js
from services import upload_service
from services.galat import GagalValidasi, TidakBerwenang
from tests.contoh_data import ALIAS_TES, PERIODE, file_unggahan
from tests.test_tambahan import ADMIN, TL1, TL2, TL3, Lingkungan


def jam(toko, *nilai):
    return {"kode_toko": toko, **dict(zip(js.JAM, nilai))}


class TestJamToko(Lingkungan):
    def unggah(self):
        hasil, tl_map = upload_service.hitung_pratinjau(self.repo, self.cfg, file_unggahan(), PERIODE, alias_cfg=ALIAS_TES)
        catatan = upload_service.simpan(self.repo, self.cfg, ADMIN, PERIODE, hasil, tl_map, [])
        return hasil, catatan

    def baris(self, toko):
        return next(r for r in self.k.tabel("jam_toko") if r["kode_toko"] == toko)

    def test_toko_stay_dicatat_saat_upload_disimpan(self):
        self.k.tabel("jam_toko").clear()
        _, catatan = self.unggah()
        self.assertEqual({r["kode_toko"] for r in self.k.tabel("jam_toko")}, {"S1", "S2", "S3", "S4"})
        self.assertEqual((self.baris("S4")["tl_id"], self.baris("S4")["area"]), ("tl1", "Jakarta"))
        self.assertTrue(any("4 toko stay baru" in c for c in catatan))
        self.assertFalse(any("toko stay baru" in c for c in self.unggah()[1]))             # unggah ulang: tidak ada yang baru

    def test_unggah_ulang_tidak_menghapus_jam(self):
        js.simpan(self.repo, ADMIN, [jam("S4", "07:00", "08:00")])
        self.unggah()
        self.assertEqual((self.baris("S4")["pagi_min"], self.baris("S4")["pagi_max"]), ("07:00:00", "08:00:00"))

    def test_daftar_menurut_peran_dan_yang_belum_diisi_di_bawah(self):
        js.simpan(self.repo, ADMIN, [jam("S3")])
        self.assertEqual(js.daftar(self.repo, ADMIN)["kode_toko"].tolist()[-1], "S3")
        for tl in (TL1, TL2, TL3):
            self.assertEqual(set(js.daftar(self.repo, tl)["tl_id"]) - {tl["id"]}, set())
        self.assertIn("S4", set(js.daftar(self.repo, TL1)["kode_toko"]))
        with self.assertRaises(TidakBerwenang):
            js.daftar(self.repo, {"id": "x", "peran": "manpower"})

    def test_simpan_dan_batas_akses(self):
        self.assertEqual(js.simpan(self.repo, TL1, [jam("s4", dt.time(7, 0), "09:00", "13.00", "14:30")]), 1)
        self.assertEqual([self.baris("S4")[j] for j in js.JAM], ["07:00:00", "09:00:00", "13:00:00", "14:30:00"])
        log = [a for a in self.k.tabel("audit_log") if a["aksi"] == "ubah_jam_toko"]
        self.assertEqual((log[0]["nilai_sebelum"][0]["pagi_min"], log[0]["nilai_sesudah"][0]["pagi_min"]), ("06:00", "07:00:00"))
        with self.assertRaises(TidakBerwenang):
            js.simpan(self.repo, TL3, [jam("S4", "07:00", "09:00")])

    def test_bukan_toko_shift(self):
        js.simpan(self.repo, TL1, [{**jam("S4"), "bukan_shift": True}])
        self.assertTrue(self.baris("S4")["bukan_shift"])
        daftar = js.daftar(self.repo, ADMIN)
        self.assertEqual((daftar["kode_toko"].iloc[-1], daftar["status"].iloc[-1]), ("S4", "Bukan toko shift"))
        self.unggah()                                                                       # unggah ulang: tetap bukan shift, tidak muncul lagi sebagai baru
        self.assertTrue(self.baris("S4")["bukan_shift"])
        lama = js.daftar(self.repo, ADMIN)
        baru = lama.copy()
        baru.loc[baru["kode_toko"] == "S4", "bukan_shift"] = False                          # dibatalkan lewat tabel
        self.assertEqual([(b["kode_toko"], b["bukan_shift"]) for b in js.beda(lama, baru)], [("S4", False)])
        js.simpan(self.repo, ADMIN, js.beda(lama, baru))
        self.assertFalse(self.baris("S4")["bukan_shift"])

    def test_kolom_bukan_shift_belum_ada_memberi_petunjuk_sql(self):
        asli = self.k.table

        def table(nama):
            q = asli(nama)
            if nama == "jam_toko":
                jalan = q.execute

                def execute():
                    if q.op == "upsert" and any("bukan_shift" in r for r in q.payload):
                        raise RuntimeError("Could not find the 'bukan_shift' column of 'jam_toko' in the schema cache")
                    return jalan()
                q.execute = execute
            return q
        self.k.table = table
        with self.assertRaisesRegex(GagalValidasi, "011_bukan_shift.sql"):
            js.simpan(self.repo, ADMIN, [jam("S4", "07:00", "09:00")])

    def test_jam_tidak_valid_ditolak_dan_tidak_ada_yang_tersimpan(self):
        for salah in (("07:00", None), (None, None, "13:00", None), ("09:00", "07:00"), ("jam 7", "09:00"), ("07:00", "13:30", "13:00", "14:30")):
            with self.subTest(salah=salah), self.assertRaises(GagalValidasi):
                js.simpan(self.repo, ADMIN, [jam("S1", "05:00", "05:30"), jam("S4", *salah)])
        self.assertEqual(self.baris("S1")["pagi_min"], "06:00")
        with self.assertRaises(GagalValidasi):
            js.simpan(self.repo, ADMIN, [jam("TIDAK ADA", "07:00", "09:00")])

    def test_beda_hanya_baris_yang_berubah(self):
        lama = js.daftar(self.repo, ADMIN)
        baru = lama.copy()
        self.assertEqual(js.beda(lama, baru), [])
        baru.loc[1, "pagi_max"] = dt.time(10, 0)
        self.assertEqual([(b["kode_toko"], b["pagi_max"]) for b in js.beda(lama, baru)], [(lama.loc[1, "kode_toko"], dt.time(10, 0))])
        baru.loc[1, "pagi_max"] = "jam sepuluh"                                             # salah ketik tidak diabaikan diam-diam
        with self.assertRaisesRegex(GagalValidasi, "jam sepuluh"):
            js.simpan(self.repo, ADMIN, js.beda(lama, baru))

    def test_jam_toko_mengubah_skor_dan_temuannya_bisa_di_adjust(self):
        js.simpan(self.repo, ADMIN, [jam("S2", "09:58", "10:00")])                          # M003: 09:55, 10:00, 10:01
        self.unggah()
        temuan = adj.temuan_untuk_adjust(self.repo, TL3, PERIODE, "M003", "absensi", "keterlambatan")
        self.assertEqual([x["jenis_temuan"] for x in temuan], ["masuk_sebelum_jam_minimal", "terlambat"])
        id_adj = adj.ajukan(self.repo, TL3, PERIODE, "M003", "absensi", "keterlambatan", 1, "lainnya", "buka toko", rincian=temuan[:1])
        adj.setujui(self.repo, self.cfg, ADMIN, [id_adj])
        a = next(x for x in self.k.tabel("adjustment") if x["id"] == id_adj)
        self.assertEqual((a["jumlah_sebelum"], a["jumlah_sesudah"]), (2, 1))

    def test_peringatan_jam_berubah_setelah_upload(self):
        p = self.k.tabel("periode")[0]
        p["upload_terakhir_at"] = "2026-10-01T00:00:00+00:00"
        self.assertIsNone(js.perubahan_setelah_upload(self.repo, PERIODE))
        js.simpan(self.repo, ADMIN, [jam("S4", "07:00", "09:00")])
        self.assertIsNotNone(js.perubahan_setelah_upload(self.repo, PERIODE))
        p["upload_terakhir_at"] = "2099-01-01T00:00:00+00:00"
        self.assertIsNone(js.perubahan_setelah_upload(self.repo, PERIODE))

    def test_tabel_belum_dibuat_memberi_petunjuk_sql(self):
        asli = self.repo.semua

        def semua(tabel, *a, **k):
            if tabel == "jam_toko":
                raise RuntimeError("PGRST205 Could not find the table 'public.jam_toko' in the schema cache")
            return asli(tabel, *a, **k)
        self.repo.semua = semua
        with self.assertRaisesRegex(GagalValidasi, "010_jam_toko.sql"):
            self.unggah()


if __name__ == "__main__":
    unittest.main()
