"""Tes untuk perbaikan 007: validasi tipe manpower, simpan atomik, batas adjustment tidak diperpanjang."""
import datetime as dt
import unittest
from pathlib import Path

from core.db import Repo
from services import upload_service
from services.galat import GagalValidasi
from tests.contoh_data import ALIAS_TES, PERIODE, cfg as buat_cfg, file_unggahan
from tests.fake_supabase import FakeKlien

ADMIN = {"id": "adm", "nama": "David", "peran": "admin"}
RACUN = Path(__file__).resolve().parent.parent / "sql" / "007_perbaikan.sql"


def _siapkan():
    k = FakeKlien()
    cfg = buat_cfg()
    cfg["proses"] = {"batas_adjustment_hari": 5, "retensi_detail_bulan": 6}
    k.tabel("pengguna").extend([
        {"id": "adm", "username": "david", "nama": "David", "peran": "admin"},
        {"id": "tl1", "username": "tl_jakarta1", "nama": "TL Jakarta 1", "peran": "tl", "wilayah": "Jakarta 1"},
        {"id": "tl2", "username": "tl_jakarta2", "nama": "Budi Santoso", "peran": "tl", "wilayah": "Jakarta 2"},
        {"id": "tl3", "username": "tl_outer", "nama": "TL Outer Island", "peran": "tl", "wilayah": "Outer Island"}])
    return k, Repo(k), cfg


def _pratinjau(repo, cfg, berkas=None):
    return upload_service.hitung_pratinjau(repo, cfg, berkas or file_unggahan(), PERIODE, alias_cfg=ALIAS_TES)


class TestValidasiTipe(unittest.TestCase):
    def test_jabatan_tidak_dikenal_ditolak_sebelum_simpan(self):
        _, repo, cfg = _siapkan()
        berkas = file_unggahan()
        df = berkas["laporan_call"].df
        df.loc[df["nama"] == "M001", "jabatan"] = "Supervisor"
        with self.assertRaises(GagalValidasi) as cm:
            _pratinjau(repo, cfg, berkas)
        self.assertIn("SUPERVISOR", str(cm.exception))
        self.assertIn("MD MIX", str(cm.exception))

    def test_jabatan_kosong_ditolak(self):
        _, repo, cfg = _siapkan()
        berkas = file_unggahan()
        df = berkas["laporan_call"].df
        df.loc[df["nama"] == "M002", "jabatan"] = None
        with self.assertRaises(GagalValidasi) as cm:
            _pratinjau(repo, cfg, berkas)
        self.assertIn("kosong", str(cm.exception))

    def test_jabatan_valid_lolos(self):
        _, repo, cfg = _siapkan()
        hasil, _ = _pratinjau(repo, cfg)
        self.assertEqual(set(hasil.manpower["tipe"]), {"MD MIX", "MD MOD", "SPG"})


class TestSimpanAtomik(unittest.TestCase):
    def test_gagal_di_database_tidak_mengubah_apa_pun(self):
        k, repo, cfg = _siapkan()
        hasil, tl_map = _pratinjau(repo, cfg)
        k.gagal_rpc["simpan_periode"] = "violates check constraint manpower_tipe_check"
        with self.assertRaises(GagalValidasi) as cm:
            upload_service.simpan(repo, cfg, ADMIN, PERIODE, hasil, tl_map, [])
        self.assertIn("tidak ada data yang berubah", str(cm.exception))
        for tabel in ("periode", "manpower", "manpower_periode", "ringkasan_skor", "detail_temuan",
                      "skor_periode", "upload_log", "audit_log"):
            self.assertEqual(k.tabel(tabel), [], f"{tabel} seharusnya kosong")

    def test_galat_di_tengah_fungsi_dikembalikan(self):
        """Tiruan SQL: bila galat di tengah transaksi, tabel kembali seperti semula."""
        k, repo, cfg = _siapkan()
        hasil, tl_map = _pratinjau(repo, cfg)
        upload_service.simpan(repo, cfg, ADMIN, PERIODE, hasil, tl_map, [])
        sebelum = {t: list(map(dict, k.tabel(t))) for t in ("manpower", "ringkasan_skor", "detail_temuan")}
        with self.assertRaises(Exception):
            k._simpan_periode(PERIODE, "2099-01-01", [{"id_manpower": "X", "tipe": "SPG"}],
                              [{"periode_id": PERIODE, "id_manpower": "X", "tipe": "SUPERVISOR"}], [], [])
        for t, isi in sebelum.items():
            self.assertEqual(k.tabel(t), isi)

    def test_fungsi_belum_dipasang_memberi_petunjuk_007(self):
        k, repo, cfg = _siapkan()
        hasil, tl_map = _pratinjau(repo, cfg)
        k.gagal_rpc["simpan_periode"] = "Could not find the function public.simpan_periode (PGRST202)"
        with self.assertRaises(GagalValidasi) as cm:
            upload_service.simpan(repo, cfg, ADMIN, PERIODE, hasil, tl_map, [])
        self.assertIn("007_perbaikan.sql", str(cm.exception))

    def test_periode_closing_ditolak(self):
        k, repo, cfg = _siapkan()
        hasil, tl_map = _pratinjau(repo, cfg)
        k.tabel("periode").append({"id": PERIODE, "status": "closing"})
        with self.assertRaises(GagalValidasi):
            upload_service.simpan(repo, cfg, ADMIN, PERIODE, hasil, tl_map, [])


class TestBatasAdjustment(unittest.TestCase):
    def test_upload_ulang_tidak_memperpanjang_batas(self):
        k, repo, cfg = _siapkan()
        hasil, tl_map = _pratinjau(repo, cfg)
        upload_service.simpan(repo, cfg, ADMIN, PERIODE, hasil, tl_map, [])
        batas_awal = k.tabel("periode")[0]["batas_adjustment"]
        self.assertEqual(batas_awal, (upload_service.hari_ini() + dt.timedelta(days=5)).isoformat())

        k.tabel("periode")[0]["batas_adjustment"] = "2020-01-05"      # anggap batas lama sudah lewat
        hasil, tl_map = _pratinjau(repo, cfg)
        upload_service.simpan(repo, cfg, ADMIN, PERIODE, hasil, tl_map, [])
        self.assertEqual(k.tabel("periode")[0]["batas_adjustment"], "2020-01-05")


class TestBerkasSQL(unittest.TestCase):
    """Pemeriksaan ringan atas file SQL (tanpa database): fungsi & hak akses ada."""

    def setUp(self):
        self.sql = RACUN.read_text(encoding="utf-8")

    def test_fungsi_dan_hak_akses(self):
        for kata in ("function simpan_periode", "function verifikasi_login", "security_invoker = true",
                     "from public, anon, authenticated", "to service_role"):
            self.assertIn(kata, self.sql)

    def test_reset_hitungan_login_saat_kunci_habis(self):
        self.assertIn("v.gagal_login := 0", self.sql)

    def test_kolom_rpc_sama_dengan_yang_dikirim_aplikasi(self):
        for kolom in ("p_periode", "p_batas", "p_manpower", "p_mp_periode", "p_ringkasan", "p_detail"):
            self.assertIn(kolom, self.sql)


if __name__ == "__main__":
    unittest.main()
