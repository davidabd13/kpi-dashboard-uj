# Catatan Perbaikan

Paket ini adalah proyek lengkap yang sudah diperbaiki. Timpa isi repo Anda dengan folder ini.

## Langkah pemasangan (urut)
1. **Supabase > SQL Editor**: jalankan `sql/007_perbaikan.sql`. Aman diulang. Pastikan 001 sampai 006 sudah dijalankan.
2. **Timpa file kode** (daftar di bawah), commit, push ke GitHub. Streamlit Cloud akan deploy otomatis.
   Urutan penting: jalankan 007 DULU sebelum kode baru aktif, karena kode baru memanggil fungsi `simpan_periode`.
3. Cek di SQL Editor (semua kolom harus `true`):
   ```sql
   select
     exists(select 1 from pg_proc where proname = 'simpan_periode')                    as fungsi_simpan,
     exists(select 1 from information_schema.columns
             where table_name = 'adjustment' and column_name = 'rincian')              as kolom_rincian,
     (select bool_and(rowsecurity) from pg_tables where schemaname = 'public')         as rls_aktif,
     not has_table_privilege('anon', 'public.pengguna', 'select')                      as anon_terkunci,
     not has_function_privilege('anon', 'simpan_periode(text,date,jsonb,jsonb,jsonb,jsonb)', 'execute') as fungsi_tertutup;
   ```
4. Coba upload satu periode lewat menu Update Data, lalu Simpan.

## Bug yang diperbaiki
| # | Bug | Perbaikan | File |
|---|-----|-----------|------|
| 1 | Setelah masa kunci 15 menit habis, satu salah password langsung mengunci lagi | Hitungan `gagal_login` di-reset saat masa kunci habis | `sql/007`, `sql/001` |
| 2 | Jabatan selain MD MIX / MD MOD / SPG lolos pratinjau lalu error di database saat Simpan | Divalidasi di `hitung_pratinjau` dengan pesan berisi nama dan jabatan yang bermasalah | `services/upload_service.py`, `summary/skema.py` |
| 3 | Simpan tidak atomik: hapus lalu isi ulang, bisa meninggalkan periode kosong bila gagal | Fungsi SQL `simpan_periode` menyimpan semua tabel dalam satu transaksi; galat database dibungkus pesan yang jelas | `sql/007`, `services/upload_service.py` |
| 4 | ID manpower = nama, nama kembar tergabung | Tidak bisa diperbaiki dari sisi kode (file sumber tidak punya ID). Didokumentasikan di README | `README.md` |
| 5 | Upload ulang memperpanjang batas adjustment | Batas hanya ditetapkan pada upload pertama periode | `sql/007` (`simpan_periode`) |
| 6 | View `v_monitoring_adjustment` berjalan dengan hak pemilik | `security_invoker = true` | `sql/007`, `sql/001` |

## Perubahan perilaku yang perlu Anda ketahui
- Upload ulang tidak lagi membuka kembali tenggat adjustment (bug 5). Untuk memperpanjang secara sengaja, ubah
  `periode.batas_adjustment` langsung di Supabase Table Editor.
- Upload dengan jabatan tidak dikenal sekarang ditolak di tahap Validasi & hitung (bug 2), bukan saat Simpan.

## File yang berubah
- Baru: `sql/007_perbaikan.sql`, `tests/test_perbaikan.py`, `CATATAN_PERBAIKAN.md`
- Diubah: `sql/001_schema.sql`, `services/upload_service.py`, `summary/skema.py`, `tests/fake_supabase.py`, `README.md`

## Pengujian
`python -m unittest discover -s tests -t .` : 71 tes lulus (60 lama + 11 baru).
SQL di `007` BELUM diuji pada PostgreSQL sungguhan (tidak tersedia saat pembuatan); gunakan langkah no. 3 untuk memverifikasi.
