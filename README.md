# Dashboard KPI Merchandiser (MD) & SPG

Aplikasi Streamlit + Supabase untuk mengolah file export bulanan menjadi skor KPI, menampilkan
scorecard, dan mengelola adjustment dari Team Leader. Aplikasi ini **tidak mengumpulkan data**; hanya
mengolah file yang diunggah admin.

## Tampilan
Menu di atas, header merek, kartu putih, dan tabel header gelap mengikuti gaya stock_app. Letakkan logo di
`assets/logo.png` (opsional; tanpa file ini tampil lencana "KPI"). Warna ada di `ui/tema.py`. Perlu Streamlit >= 1.46.

## Struktur
```
app.py                 login + menu per peran
halaman/               ringkasan, scorecard, tim_saya, adjustment, persetujuan, update_data, pengaturan
summary/               perhitungan skor (murni Python, tanpa Streamlit)
services/              logika aplikasi + pembatasan akses (TL hanya timnya)
core/                  koneksi Supabase, login, cache
ui/                    tema (warna/CSS di ui/tema.py) dan komponen tampilan
config/                kpi_default.yaml (bobot & aturan), column_mapping.yaml (nama kolom file upload)
sql/                   001 skema, 002 keamanan, 003 seed, 004 tambahan, 005-006 (database lama), 007 perbaikan
tests/                 unit test (python -m unittest discover -s tests -t .)
.github/workflows/     keepalive.yml (anti auto-pause)
```

## Instalasi lokal
1. `python -m venv .venv && source .venv/bin/activate` (Windows: `.venv\Scripts\activate`)
2. `pip install -r requirements.txt`
3. Buat project Supabase, lalu di **SQL Editor** jalankan berurutan: `sql/001_schema.sql`, `002_keamanan.sql`,
   `003_seed.sql`, `004_tambahan.sql`, lalu **`007_perbaikan.sql` (wajib untuk semua instalasi)**.
   Database lama (sudah berjalan dari versi sebelumnya): jalankan juga `005_password_123456.sql` (password awal 123456)
   dan `006_rincian_adjustment.sql` (kolom rincian temuan pada adjustment) bila belum, lalu `007_perbaikan.sql`.
4. Salin `.streamlit/secrets.toml.example` menjadi `.streamlit/secrets.toml`, isi URL dan **service_role key**
   (Project Settings > API). Jangan commit file ini.
5. Jalankan: `streamlit run app.py`
6. Login pertama: pengguna `david` / password `123456` (wajib diganti saat login pertama). Ubah username/nama TL di tabel `pengguna`
   (atau menu Pengaturan > Pengguna) agar sama dengan nama TL di file master manpower.

## Deploy (Streamlit Community Cloud)
1. Push repo ke GitHub (publik boleh; `secrets.toml` sudah di `.gitignore`).
2. share.streamlit.io > New app > pilih repo, file `app.py`.
3. Settings > Secrets: tempel isi `secrets.toml` (blok `[supabase]`).
4. Anti auto-pause: isi secret repo `SUPABASE_URL` dan `SUPABASE_ANON_KEY` agar `keepalive.yml` berjalan.
   Risiko: GitHub menonaktifkan workflow terjadwal pada repo yang tidak ada aktivitas 60 hari; jika itu terjadi dan
   project pause, data tetap aman tetapi aplikasi mati sampai project di-restore. Ekspor/backup berkala disarankan.

## File yang diunggah (Update Data)
| File | Isi | Dipakai untuk |
|---|---|---|
| Laporan target call | Tanggal, Regional, Area, SPG-MD, Jabatan, Toko, Actual Call, Check In, Check Out, Durasi | Master manpower, TL (dari Regional), itinerary, realisasi visit, dan jam masuk (= Check In paling awal tiap hari) |
| Referensi toko price & facing | Nama SPG-MD, Jabatan, Area, ID Outlet, Nama Toko | Toko mandatory per SPG-MD |
| Hasil price & facing (admin) | Nama SPG-MD, Jabatan, Area, ID Outlet, Nama Toko, Jumlah Salah, (Jumlah Item) | Kelengkapan dan akurasi |
| Master jadwal promo | No, Group/Account Toko, Nama Promo, Mekanisme Promo, Tgl Awal, Tgl Akhir, PRODUK, BRAND, ACTUAL SIZE, PRODUCT LINE | Promo wajib per account dan tanggal visit |
| Promo own (laporan aktivitas promo MD) | Tanggal, SPG-MD, Nama Toko, Account, Nama Promo, Varian (kolom lain di file diabaikan, jadi boleh diunggah apa adanya) | Promo yang sudah diinput; dicocokkan per tanggal + toko + produk (Varian) |
| Dokumentasi sewa, Expired date, List SKP | lihat tombol Template di menu Update Data | Komponen masing-masing |

Nama SPG-MD dan nama toko dicocokkan tanpa memperhatikan huruf besar/kecil dan spasi ganda. Pemetaan nama toko ke
account promo ada di `config/account_alias.yaml` (mis. Indomaret = IDM, Alfamart = SAT).

## Adjustment oleh TL
- Alasan dipilih dari dropdown (diatur admin di Pengaturan > Alasan adjustment) dan TL wajib menulis keterangan bebas.
- Untuk temuan per toko/tanggal (toko tidak diinput, terlambat, tanpa keterangan, dokumentasi, promo, expired) TL memilih
  temuan yang dikoreksi satu per satu (mis. toko renovasi/tutup/SO). Temuan yang sama tidak bisa diajukan dua kali.
- Jam masuk di luar jam normal (sebelum 06:00) hanya dicatat, tidak mengurangi skor dan tidak perlu di-adjust.

## Alur bulanan
Menu **Update Data**: pilih periode, unggah file (gunakan tombol Template untuk format kolom), Validasi & hitung,
periksa pratinjau, Simpan. TL mengajukan adjustment sampai batas waktu; admin menyetujui/menolak; lalu **Closing**.

## Catatan keamanan
- Password disimpan sebagai hash bcrypt; akun terkunci 15 menit setelah 5x salah; password awal `123456` wajib diganti.
- Semua tabel ditutup untuk akses publik (RLS tanpa policy). Aplikasi memakai service role key dari secrets,
  dan pembatasan TL ditegakkan di `services/data_service.py`.
- Sesi login hilang bila halaman di-refresh (login ulang).
- Akun terkunci 15 menit setelah 5x salah; setelah masa kunci habis hitungan salah dimulai dari nol lagi.

## Batasan yang diketahui
- **ID manpower = nama (huruf besar).** File laporan call tidak punya kolom ID, jadi dua orang dengan nama persis sama
  akan dianggap satu orang. Bila ada nama kembar, bedakan penulisannya di file (mis. tambah inisial atau area).
- **Simpan hasil upload bersifat atomik** (fungsi SQL `simpan_periode`): bila gagal, tidak ada data yang berubah.
  Seluruh hasil dikirim dalam satu permintaan; untuk periode dengan puluhan ribu baris temuan, pantau ukuran permintaan.
- **Batas adjustment tidak diperpanjang oleh upload ulang.** Batas ditetapkan pada upload pertama periode
  (hari upload + `batas_adjustment_hari`). Untuk membukanya lagi, ubah kolom `batas_adjustment` pada tabel `periode`.
- **Jabatan harus MD MIX, MD MOD, atau SPG.** Jabatan lain ditolak saat Validasi & hitung dengan daftar nama yang bermasalah.
