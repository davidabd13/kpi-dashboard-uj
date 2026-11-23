-- =====================================================================
-- 004_tambahan.sql : Fungsi tambahan untuk menu Pengaturan > Pengguna
-- Jalankan SETELAH 001-003.
-- =====================================================================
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

-- Hak eksekusi dicabut dari role publik (aturan default dari 002 sudah berlaku; ini untuk memastikan)
revoke execute on function buat_pengguna(text, text, text, text) from public, anon, authenticated;
