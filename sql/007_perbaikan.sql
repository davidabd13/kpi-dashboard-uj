-- =====================================================================
-- 007_perbaikan.sql : Perbaikan bug (WAJIB dijalankan di database yang sudah berjalan)
-- Jalankan SETELAH 001-006. Aman dijalankan berulang SELAMA 009 belum dijalankan; sesudah 009 file ini
-- menolak berjalan, karena simpan_periode versi 007 tidak menyimpan kolom tim.
--   1. Login: hitungan gagal_login di-reset saat masa kunci habis
--   2. View monitoring dijalankan dengan hak pemanggil (security_invoker)
--   3. simpan_periode(): simpan hasil upload dalam SATU transaksi (semua atau tidak sama sekali)
-- =====================================================================
begin;

do $$
begin
  if exists (select 1 from information_schema.columns
              where table_schema = 'public' and table_name = 'manpower' and column_name = 'tim') then
    raise exception '009_tim_area.sql sudah dijalankan; 007 tidak perlu dan tidak boleh dijalankan lagi';
  end if;
end $$;

-- ---------------------------------------------------------------------
-- 1. LOGIN: setelah masa kunci 15 menit habis, hitungan salah mulai dari nol
--    (sebelumnya satu salah lagi langsung mengunci 15 menit berikutnya)
-- ---------------------------------------------------------------------
create or replace function verifikasi_login(p_username text, p_password text)
returns table (user_id uuid, nama_user text, peran_user text,
               wilayah_user text, wajib_ganti boolean)
language plpgsql security definer
set search_path = public, extensions as $$
declare
  v pengguna%rowtype;
begin
  select * into v from pengguna
   where lower(username) = lower(trim(p_username)) and aktif;
  if not found then
    return;
  end if;

  if v.terkunci_sampai is not null and v.terkunci_sampai > now() then
    return;                                   -- masih terkunci
  end if;
  if v.terkunci_sampai is not null then       -- masa kunci sudah habis: mulai dari nol
    update pengguna set gagal_login = 0, terkunci_sampai = null where id = v.id;
    v.gagal_login := 0;
  end if;

  if v.password_hash = crypt(p_password, v.password_hash) then
    update pengguna
       set gagal_login = 0, terkunci_sampai = null, login_terakhir = now()
     where pengguna.id = v.id;
    return query select v.id, v.nama, v.peran, v.wilayah, v.wajib_ganti_password;
  else
    update pengguna
       set gagal_login = pengguna.gagal_login + 1,
           terkunci_sampai = case when pengguna.gagal_login + 1 >= 5
                                  then now() + interval '15 minutes' else null end
     where pengguna.id = v.id;
  end if;
end $$;

revoke execute on function verifikasi_login(text, text) from public, anon, authenticated;
grant  execute on function verifikasi_login(text, text) to service_role;

-- ---------------------------------------------------------------------
-- 2. VIEW: jalankan dengan hak pemanggil, bukan pemilik (lolos linter Supabase)
--    Aplikasi memakai service_role (bypass RLS), jadi hasilnya tidak berubah.
-- ---------------------------------------------------------------------
alter view v_monitoring_adjustment set (security_invoker = true);

-- ---------------------------------------------------------------------
-- 3. SIMPAN PERIODE ATOMIK
--    Dipanggil dari upload_service.simpan(). Seluruh penulisan hasil upload
--    terjadi dalam satu transaksi: bila ada baris yang gagal, tidak ada yang berubah.
--    - batas_adjustment TIDAK diperpanjang bila periode sudah punya batas
--      (upload ulang tidak membuka kembali tenggat pengajuan).
--    - adjustment tidak disentuh.
-- ---------------------------------------------------------------------
create or replace function simpan_periode(
  p_periode     text,
  p_batas       date,
  p_manpower    jsonb,     -- master manpower terkini  -> tabel manpower (upsert)
  p_mp_periode  jsonb,     -- foto manpower periode    -> manpower_periode
  p_ringkasan   jsonb,     -- skor sistem per komponen -> ringkasan_skor
  p_detail      jsonb      -- detail temuan            -> detail_temuan
) returns void
language plpgsql security definer
set search_path = public as $$
begin
  if exists (select 1 from periode where id = p_periode and status = 'closing') then
    raise exception 'Periode % sudah ditutup; upload ulang tidak diizinkan', p_periode;
  end if;

  insert into periode (id, status, upload_terakhir_at, batas_adjustment)
  values (p_periode, 'terbuka', now(), p_batas)
  on conflict (id) do update
    set status             = 'terbuka',
        upload_terakhir_at = now(),
        batas_adjustment   = coalesce(periode.batas_adjustment, excluded.batas_adjustment);

  insert into manpower (id_manpower, nama, tipe, tl_id, area, jam_batas_masuk, aktif)
  select x.id_manpower, x.nama, x.tipe, x.tl_id, x.area,
         coalesce(x.jam_batas_masuk, time '09:00'), coalesce(x.aktif, true)
    from jsonb_to_recordset(coalesce(p_manpower, '[]'::jsonb))
         as x(id_manpower text, nama text, tipe text, tl_id uuid, area text,
              jam_batas_masuk time, aktif boolean)
  on conflict (id_manpower) do update
    set nama = excluded.nama, tipe = excluded.tipe, tl_id = excluded.tl_id,
        area = excluded.area, jam_batas_masuk = excluded.jam_batas_masuk,
        aktif = excluded.aktif, diubah_at = now();

  delete from manpower_periode where periode_id = p_periode;
  insert into manpower_periode (periode_id, id_manpower, nama, tipe, tl_id, area, jam_batas_masuk)
  select x.periode_id, x.id_manpower, x.nama, x.tipe, x.tl_id, x.area, x.jam_batas_masuk
    from jsonb_to_recordset(coalesce(p_mp_periode, '[]'::jsonb))
         as x(periode_id text, id_manpower text, nama text, tipe text, tl_id uuid,
              area text, jam_batas_masuk time);

  delete from ringkasan_skor where periode_id = p_periode;
  insert into ringkasan_skor (periode_id, id_manpower, komponen, sub_komponen, jumlah_seharusnya,
                              jumlah_terinput, jumlah_salah, persen, skor, bobot, berlaku)
  select x.periode_id, x.id_manpower, x.komponen, x.sub_komponen, x.jumlah_seharusnya,
         x.jumlah_terinput, x.jumlah_salah, x.persen,
         coalesce(x.skor, 0), coalesce(x.bobot, 0), coalesce(x.berlaku, true)
    from jsonb_to_recordset(coalesce(p_ringkasan, '[]'::jsonb))
         as x(periode_id text, id_manpower text, komponen text, sub_komponen text,
              jumlah_seharusnya numeric, jumlah_terinput numeric, jumlah_salah numeric,
              persen numeric, skor numeric, bobot numeric, berlaku boolean);

  delete from detail_temuan where periode_id = p_periode;
  insert into detail_temuan (periode_id, id_manpower, komponen, kode_toko, account,
                             tanggal, jenis_temuan, keterangan)
  select x.periode_id, x.id_manpower, x.komponen, x.kode_toko, x.account,
         x.tanggal, x.jenis_temuan, x.keterangan
    from jsonb_to_recordset(coalesce(p_detail, '[]'::jsonb))
         as x(periode_id text, id_manpower text, komponen text, kode_toko text, account text,
              tanggal date, jenis_temuan text, keterangan text);
end $$;

revoke execute on function simpan_periode(text, date, jsonb, jsonb, jsonb, jsonb)
  from public, anon, authenticated;
grant  execute on function simpan_periode(text, date, jsonb, jsonb, jsonb, jsonb)
  to service_role;

commit;

-- Cek (harus mengembalikan 1 baris, kolom ada_fungsi = true):
-- select exists(select 1 from pg_proc where proname = 'simpan_periode') as ada_fungsi;
