# Jadwal Shift: rentang jam masuk per toko stay

**Tujuan.** TL tidak lagi mengisi jadwal per orang per tanggal. Jam masuk diatur sekali per toko dan boleh berbeda antar toko.

**Aturan**
- Hari *stay* = orang itu hanya punya 1 toko di rencana call hari itu (SPG, MD MOD, MD MIX).
- Toko stay masuk otomatis ke tabel `jam_toko` saat hasil upload disimpan. Kolom halaman: TL, Area, Nama Outlet,
  pagi min/max, siang min/max, status. Tanpa ID Outlet (laporan call tidak memilikinya).
- Yang dinilai check-in pertama hari itu. Di dalam salah satu rentang = normal. Setelah rentang atau di antara dua rentang
  = terlambat. Sebelum jam minimal = temuan `masuk_sebelum_jam_minimal`. Keduanya dihitung sampai di-adjust TL.
- Toko yang jamnya belum diisi: keterlambatannya belum dinilai, muncul peringatan, dan baris tampil paling bawah.
- Hari 2 toko atau lebih: batas mobile (bawaan 09:00, di Pengaturan).
- TL hanya melihat dan mengubah toko timnya; admin semua. Perubahan dicatat di audit log.
- Perubahan jam berlaku setelah laporan call diunggah ulang.

**Dihapus.** Grid harian, isi cepat, impor Excel, shift Libur, dan standar pagi/siang umum. Tabel lama `jadwal_shift` dibiarkan
di database tetapi tidak dibaca lagi.

**Pilihan lain yang tidak diambil**
- Rentang per orang: harus diisi ulang setiap orang pindah toko.
- Tetap per tanggal dengan jam bebas: tidak mengurangi pekerjaan TL.
