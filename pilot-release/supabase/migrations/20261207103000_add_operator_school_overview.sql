begin;
-- Provision a separate operator identity out of band. School roles never imply this role.
create table gc_pilot_private.operators (
  user_id uuid primary key references auth.users(id) on delete cascade
);
alter table gc_pilot_private.operators enable row level security;
revoke all on table gc_pilot_private.operators from public, anon, authenticated;

create function public.gc_pilot_operator_school_overview()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare today date := (pg_catalog.now() at time zone 'Europe/Berlin')::date;
begin
  if (select auth.uid()) is null or not exists (
    select 1 from gc_pilot_private.operators o where o.user_id = (select auth.uid())
  ) then
    raise exception 'Schulübersicht nur für Betreiberkonten.' using errcode = '42501';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
      'title', s.title,
      'courses', (select count(*) from public.gc_pilot_courses c where c.school_id=s.id),
      'active_recently', coalesce(activity.last_day between today-13 and today, false),
      'last_day', activity.last_day
    ) order by s.title, s.id)
    from public.gc_pilot_schools s
    cross join lateral (
      select (greatest(
        (select max(a.created_at) from public.gc_pilot_assignments a where a.school_id=s.id),
        (select max(r.created_at) from public.gc_pilot_submissions r where r.school_id=s.id),
        (select max(f.created_at) from public.gc_pilot_feedback f where f.school_id=s.id)
      ) at time zone 'Europe/Berlin')::date as last_day
    ) activity
  ), '[]'::jsonb);
end;
$$;
revoke all on function public.gc_pilot_operator_school_overview() from public, anon, authenticated;
grant execute on function public.gc_pilot_operator_school_overview() to authenticated;
notify pgrst,'reload schema';
commit;
