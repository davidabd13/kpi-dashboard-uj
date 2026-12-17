# Dashboard KPI Merchandiser (MD) & SPG

Aplikasi Streamlit + Supabase untuk mengolah file export bulanan menjadi skor KPI, menampilkan
scorecard, dan mengelola adjustment dari Team Leader. Aplikasi ini **tidak mengumpulkan data**; hanya
mengolah file yang diunggah admin.

## Tampilan
Menu di atas, header merek, kartu putih, dan tabel header gelap mengikuti gaya stock_app. Logo ada di
`assets/logo.png` (ganti file ini untuk mengubah logo; tanpa file ini tampil lencana "KPI"). Logo yang sama dipakai
sebagai ikon tab browser. Warna ada di `ui/tema.py`. Perlu Streamlit >= 1.46.

## Struktur
```
app.py                 login + menu per peran
halaman/               ringkasan, scorecard, tim_saya, jadwal_shift, adjustment, laporan, persetujuan, update_data, pengaturan
summary/               perhitungan skor (murni Python, tanpa Streamlit)
services/              logika aplikasi + pembatasan akses (TL hanya timnya)
core/                  koneksi Supabase, login, cache
ui/                    tema (warna/CSS di ui/tema.py), komponen tampilan, pengingat filter (ui/ingat.py)
ekspor/                pembuat Excel (excel.py), PPT dari template (ppt.py), klasifikasi absen (absen.py)
assets/                logo.png dan template_monthly_review.pptx (template PPT Blesscom)
config/                kpi_default.yaml (bobot & aturan), column_mapping.yaml (nama kolom file upload)
sql/                   001 skema, 002 keamanan, 003 seed, 004 tambahan, 005-006 (database lama), 007 perbaikan, 008 jadwal shift (lama), 009 tim & area, 010 jam toko, 011 bukan toko shift
tests/                 unit test (python -m unittest discover -s tests -t .)
.github/workflows/     keepalive.yml (anti auto-pause)
```

## Instalasi lokal
1. `python -m venv .venv && source .venv/bin/activate` (Windows: `.venv\Scripts\activate`)
2. `pip install -r requirements.txt`
3. Buat project Supabase, lalu di **SQL Editor** jalankan berurutan: `sql/001_schema.sql`, `002_keamanan.sql`,
   `003_seed.sql`, `004_tambahan.sql`, lalu **`007_perbaikan.sql`, `008_jadwal_shift.sql`, `009_tim_area.sql`, `010_jam_toko.sql`, dan `011_bukan_shift.sql` (wajib untuk semua instalasi)**.
   Database lama (sudah berjalan dari versi sebelumnya): jalankan juga `005_password_123456.sql` (fungsi password awal 123456; password yang ada tidak diubah)
   dan `006_rincian_adjustment.sql` (kolom rincian temuan pada adjustment) bila belum, lalu `007`, `008`, `009`, `010`, dan `011`.
   Setelah `009` dijalankan, jangan jalankan `007` lagi (file akan menolak dengan pesan galat).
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

## Aturan penilaian yang perlu diketahui
- **File input yang tidak diunggah = komponennya tidak dinilai** (bukan dihitung 0%), dan bobotnya dibagi ke komponen lain.
  Berlaku untuk hasil price & facing, dokumentasi sewa, input promo, dan expired date. Pratinjau menampilkan
  komponen yang tidak dinilai. File yang diunggah tetapi manpower tertentu tidak mengerjakan tetap dihitung 0.
- **Hari stay (hanya 1 toko di rencana call; SPG, MD MOD, MD MIX)** dinilai dari rentang jam masuk toko itu di menu **Jadwal Shift**
  (pagi min/max, siang min/max). Yang dinilai check-in PERTAMA hari itu: di luar rentang = terlambat; sebelum jam minimal = temuan
  yang perlu di-adjust. Toko yang jamnya belum diisi: keterlambatannya belum dinilai.
- **Daftar toko terisi otomatis** saat laporan call disimpan; toko temuan baru muncul di bawah untuk diisi TL/admin. Jam yang sudah
  diisi tidak berubah saat upload ulang. Toko yang terbaca stay tetapi bukan toko shift: centang **Bukan toko shift** (dinilai batas mobile).
- **Hari dengan 2 toko atau lebih (mobile):** terlambat bila check-in pertama melewati 09:00 (Pengaturan > Jam masuk mobile).
- **Perubahan jam baru berlaku setelah laporan call diunggah ulang** (admin). Halaman Jadwal Shift dan Update Data menampilkan
  peringatan bila jam diubah setelah upload terakhir.
- Check-in pertama sebelum 06:00 hanya dicatat (tidak mengurangi skor), kecuali hari stay di toko yang jamnya sudah diisi.

## Tanda SP (Surat Peringatan) per bulan
- SP bila pelanggaran **setelah adjustment disetujui** LEBIH DARI batas. Bawaan: terlambat > 3 kali, P&F tidak diinput > 0 toko,
  P&F salah > 50 item, dokumentasi kurang > 0, promo tidak dikerjakan > 2 kali, expired tidak diinput > 0 toko. Tanpa keterangan tidak memicu SP.
- SP hanya tanda, kecuali komponen yang dicentang "Nilai hangus" (bawaan: promo): nilainya menjadi 0 bulan itu. Adjustment yang
  menurunkan pelanggaran sampai batas mengembalikan nilainya.
- Komponen yang tidak dinilai (file tidak diunggah / tidak ada kewajiban) tidak memicu SP. Atur di Pengaturan > Aturan skor.
- Tanda SP tampil di Dashboard, Tim Saya, Scorecard, dan export Excel (sheet Ringkasan).

## Laporan & export
Menu **Laporan**: (1) **Excel** ringkasan (skor, total kesalahan per komponen dan per manpower, target call, absensi, temuan rinci, adjustment);
(2) **PPT Monthly Review** memakai template di `assets/template_monthly_review.pptx` (Kuota Manpower, Absensi, Target Call terisi otomatis;
Activity Own & Comp dan Key Issue tetap slide kosong untuk diisi TL). Tabel yang melebihi kapasitas template dipecah ke slide lanjutan.
TL hanya mendapat timnya; admin memilih TL. Jenis absen pada PPT: SKD / S / I diambil dari alasan adjustment yang disetujui (atur "Jenis absen"
di Pengaturan > Alasan adjustment); hari tanpa keterangan atau tidak di-adjust dihitung A. Untuk mengganti template, timpa file template
(nama tabel dan label di slide dikenali dari isinya, jadi jangan mengubah teks label seperti "Manpower SPG" atau "Target Call SPG").

## Adjustment oleh TL
- Alasan dipilih dari dropdown (diatur admin di Pengaturan > Alasan adjustment) dan TL wajib menulis keterangan bebas.
- Untuk temuan per toko/tanggal (toko tidak diinput, terlambat, tanpa keterangan, dokumentasi, promo, expired) TL memilih
  temuan yang dikoreksi satu per satu (mis. toko renovasi/tutup/SO). Temuan yang sama tidak bisa diajukan dua kali.
- Masuk sebelum jam minimal toko stay adalah temuan keterlambatan tersendiri; dihitung sampai adjustment-nya disetujui.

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


## Tim, Area, dan PPT (tambahan)
- Jalankan `sql/009_tim_area.sql` setelah 008 (kolom `tim` pada manpower).
- Pengaturan > **Tim & Area**: petakan Area -> Tim (mis. "Outer Island East" / "Outer Island West"). Pemetaan ini menimpa Regional dari laporan call. Setelah mengubahnya, upload ulang laporan call.
- Tim "Outer Island East/West" tetap dikelola satu TL (wilayah Outer Island); filter Tim tersedia di Dashboard, Scorecard, Tim Saya, Jadwal Shift, dan Laporan.
- PPT Monthly Review: tabel menyesuaikan tinggi baris dan ukuran huruf agar muat dalam SATU slide. Slide lanjutan baru dibuat jika melebihi kapasitas (Kuota SPG/MOD 26, MIX 22; Target Call SPG/MOD 24, MIX 14; Absensi 28 baris).
