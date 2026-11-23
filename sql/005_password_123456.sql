-- =====================================================================
-- 005_password_123456.sql : Samakan password awal menjadi 123456 pada database yang SUDAH berjalan.
-- Jalankan di SQL Editor (aman dijalankan berulang). Instalasi baru tidak perlu file ini
-- karena 001/003/004 sudah memakai 123456.
-- =====================================================================

create or replace function ubah_password(p_user uuid, p_password_baru text)
returns void
language plpgsql security definer
set search_path = public, extensions as $$
begin
  if length(coalesce(p_password_baru, '')) < 5 then
    raise exception 'Password minimal 5 karakter';
  end if;
  if p_password_baru = '123456' then
    raise exception 'Password baru tidak boleh sama dengan password awal';
  end if;
  update pengguna
     set password_hash = crypt(p_password_baru, gen_salt('bf')),
         wajib_ganti_password = false
   where id = p_user;
end $$;

create or replace function reset_password_awal(p_user uuid)
returns void
language plpgsql security definer
set search_path = public, extensions as $$
begin
  update pengguna
     set password_hash = crypt('123456', gen_salt('bf')),
         wajib_ganti_password = true,
         gagal_login = 0,
         terkunci_sampai = null
   where id = p_user;
end $$;

create or replace function buat_pengguna(p_username text, p_nama text, p_peran text, p_wilayah text default null)
returns uuid
language plpgsql security definer
set search_path = public, extensions as $$
declare v_id uuid;
begin
  if p_peran not in ('admin', 'tl', 'manpower') then
    raise exception 'Peran tidak valid';
  end if;
  insert into pengguna (username, nama, peran, wilayah, password_hash)
  values (trim(p_username), trim(p_nama), p_peran, nullif(trim(p_wilayah), ''), crypt('123456', gen_salt('bf')))
  returning id into v_id;
  return v_id;
end $$;

revoke execute on function ubah_password(uuid, text), reset_password_awal(uuid),
                           buat_pengguna(text, text, text, text) from public, anon, authenticated;

-- Reset SEMUA akun yang ada ke 123456 dan buka kunci login
update pengguna
   set password_hash = extensions.crypt('123456', extensions.gen_salt('bf')),
       gagal_login = 0, terkunci_sampai = null, wajib_ganti_password = true;

-- Tes (harus mengembalikan 1 baris):
select * from verifikasi_login('david', '123456');

-- OPSIONAL: tanpa paksa ganti password saat login pertama (kurang aman untuk aplikasi publik):
-- update pengguna set wajib_ganti_password = false;
