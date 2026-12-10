import datetime as dt
import unittest

import pandas as pd

from services import jadwal_service as js
from services import upload_service
from services.galat import GagalValidasi, TidakBerwenang
from summary.skema import buat_df
from tests.contoh_data import ALIAS_TES, PERIODE, file_unggahan
from tests.test_tambahan import ADMIN, TL1, TL2, TL3, Lingkungan


class TestJadwalService(Lingkungan):
    def test_daftar_manpower_menurut_peran_dan_filter(self):
        self.assertEqual(set(js.daftar_manpower(self.repo, TL3)["id_manpower"]), {"M003"})          # SPG tim TL3
        self.assertEqual(len(js.daftar_manpower(self.repo, TL1)), 0)                                  # tim TL1 hanya MD
        self.assertEqual(set(js.daftar_manpower(self.repo, TL1, termasuk_md=True)["id_manpower"]), {"M001"})
        self.assertEqual(set(js.daftar_manpower(self.repo, ADMIN, termasuk_md=True)["id_manpower"]), {"M001", "M002", "M003"})
        self.assertEqual(set(js.daftar_manpower(self.repo, ADMIN, termasuk_md=True, tl_id="tl2")["id_manpower"]), {"M002"})
        self.assertEqual(len(js.daftar_manpower(self.repo, ADMIN, termasuk_md=True, area=["Tidak Ada"])), 0)
        with self.assertRaises(TidakBerwenang):
            js.daftar_manpower(self.repo, {"id": "x", "peran": "manpower"})

    def test_simpan_ubah_hapus_dan_batas_akses(self):
        hasil = js.simpan(self.repo, TL3, [{"id_manpower": "m003", "tanggal": "2026-10-05", "shift": "Siang"},
                                           {"id_manpower": "M003", "tanggal": dt.date(2026, 10, 6), "shift": "pagi"}])
        self.assertEqual(hasil, {"disimpan": 2, "dihapus": 0})
        self.assertEqual(sorted((r["tanggal"], r["shift"]) for r in self.k.tabel("jadwal_shift")), [("2026-10-05", "siang"), ("2026-10-06", "pagi")])
        js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "libur"}])   # ubah
        js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": "2026-10-06", "shift": ""}])        # kosongkan
        self.assertEqual([(r["tanggal"], r["shift"]) for r in self.k.tabel("jadwal_shift")], [("2026-10-05", "libur")])
        with self.assertRaises(TidakBerwenang):                                                           # bukan timnya
            js.simpan(self.repo, TL1, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "pagi"}])
        with self.assertRaises(GagalValidasi):
            js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "malam"}])
        self.assertTrue(any(a["aksi"] == "ubah_jadwal_shift" for a in self.k.tabel("audit_log")))

    def test_ambil_hanya_milik_pengguna_dan_periode(self):
        js.simpan(self.repo, ADMIN, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "siang"},
                                     {"id_manpower": "M002", "tanggal": "2026-10-05", "shift": "pagi"},
                                     {"id_manpower": "M003", "tanggal": "2026-11-05", "shift": "siang"}])
        self.assertEqual(list(js.ambil(self.repo, TL3, "2026-10")["id_manpower"]), ["M003"])
        self.assertEqual(len(js.ambil(self.repo, ADMIN, "2026-10")), 2)
        self.assertEqual(len(js.ambil(self.repo, TL1, "2026-10")), 0)

    def test_impor_melewati_nama_asing_dan_tim_lain(self):
        df = buat_df("jadwal_shift", [
            {"id_manpower": "M003", "tanggal": dt.date(2026, 10, 5), "shift": "siang"},
            {"id_manpower": "M002", "tanggal": dt.date(2026, 10, 5), "shift": "pagi"},        # tim TL2
            {"id_manpower": "SIAPA", "tanggal": dt.date(2026, 10, 5), "shift": "pagi"}])      # tidak ada
        hasil, peringatan = js.impor(self.repo, TL3, df)
        self.assertEqual(hasil["disimpan"], 1)
        self.assertEqual(len(peringatan), 2)
        self.assertEqual({r["id_manpower"] for r in self.k.tabel("jadwal_shift")}, {"M003"})

    def test_peringatan_jadwal_berubah_setelah_upload(self):
        self.k.tabel("periode")[0]["upload_terakhir_at"] = "2026-10-01T00:00:00+00:00"
        self.assertIsNone(js.perubahan_setelah_upload(self.repo, PERIODE))                 # belum ada jadwal
        js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "siang"}])
        self.assertIsNotNone(js.perubahan_setelah_upload(self.repo, PERIODE))              # jadwal lebih baru dari upload
        self.k.tabel("periode")[0]["upload_terakhir_at"] = "2099-01-01T00:00:00+00:00"
        self.assertIsNone(js.perubahan_setelah_upload(self.repo, PERIODE))                 # upload ulang sesudah jadwal

    def test_grid_dan_beda_grid(self):
        js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": "2026-10-05", "shift": "siang"}])
        mp = js.daftar_manpower(self.repo, TL3)
        grid = js.buat_grid(PERIODE, mp, js.ambil(self.repo, TL3, PERIODE))
        self.assertEqual(len(grid.columns), 2 + 31)                                        # id, nama, 31 hari
        self.assertEqual(grid.loc[0, "05 Sen"], "Siang")
        baru = grid.copy()
        baru.loc[0, "06 Sel"] = "Pagi"
        baru.loc[0, "05 Sen"] = ""
        beda = js.beda_grid(PERIODE, grid, baru)
        self.assertEqual(sorted((b["tanggal"].day, b["shift"]) for b in beda), [(5, ""), (6, "pagi")])


class TestJadwalMempengaruhiSkor(Lingkungan):
    def hitung(self):
        hasil, _ = upload_service.hitung_pratinjau(self.repo, self.cfg, file_unggahan(), PERIODE, alias_cfg=ALIAS_TES)
        r = hasil.ringkasan
        return r[(r.id_manpower == "M003") & (r.sub_komponen == "keterlambatan")].iloc[0]

    def test_jadwal_dibaca_saat_perhitungan(self):
        self.assertEqual(self.hitung().jumlah_salah, 0)                                    # tanpa jadwal: 09:55/10:00/10:01 hanya perlu penjelasan
        js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": f"2026-10-{n:02d}", "shift": "pagi"} for n in (5, 6, 7)])
        self.assertEqual(self.hitung().jumlah_salah, 3)                                    # shift pagi: ketiganya melewati 09:00
        js.simpan(self.repo, TL3, [{"id_manpower": "M003", "tanggal": f"2026-10-{n:02d}", "shift": "siang"} for n in (5, 6, 7)])
        self.assertEqual(self.hitung().jumlah_salah, 0)                                    # shift siang: aman


if __name__ == "__main__":
    unittest.main()
