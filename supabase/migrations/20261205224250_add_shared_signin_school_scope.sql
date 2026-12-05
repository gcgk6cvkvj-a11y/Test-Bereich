
begin;
-- Explicit account routing is independent from enrollment; a past school-only
-- user does not become an ordinary account merely by losing their last school.
create table public.gc_pilot_account_routes (
 user_id uuid primary key references auth.users(id) on delete cascade,
 access_mode text not null check (access_mode in ('school','dual'))
);
alter table public.gc_pilot_account_routes enable row level security;
revoke all on table public.gc_pilot_account_routes from public,anon,authenticated;
grant select on table public.gc_pilot_account_routes to authenticated;
grant select,insert,update,delete on table public.gc_pilot_account_routes to service_role;
create policy gc_pilot_read_own_account_route on public.gc_pilot_account_routes for select to authenticated
 using (user_id=(select auth.uid()));
insert into public.gc_pilot_account_routes(user_id,access_mode)
 select distinct user_id,'school' from public.gc_pilot_memberships
 on conflict (user_id) do nothing;
create function gc_pilot_private.record_school_account() returns trigger
 language plpgsql set search_path = '' as $$
begin
 insert into public.gc_pilot_account_routes(user_id,access_mode) values(new.user_id,'school')
 on conflict (user_id) do nothing;
 return new;
end;
$$;
revoke all on function gc_pilot_private.record_school_account() from public,anon,authenticated;
create trigger gc_pilot_keep_school_route after insert or update of user_id on public.gc_pilot_memberships
 for each row execute function gc_pilot_private.record_school_account();
create function public.gc_pilot_route() returns text language sql stable security invoker
 set search_path = ''
as $$
 select case
  when ctx.uid is null then 'locked'
  when own_membership and explicit_mode='dual' then 'dual'
  when own_membership then 'school'
  when explicit_mode='school' then 'locked'
  else 'legacy'
 end
 from (select auth.uid() as uid) ctx
 cross join lateral (
  select exists (select 1 from public.gc_pilot_memberships m where m.user_id=ctx.uid) as own_membership,
    (select r.access_mode from public.gc_pilot_account_routes r where r.user_id=ctx.uid) as explicit_mode
 ) scope;
$$;
revoke all on function public.gc_pilot_route() from public,anon,authenticated;
grant execute on function public.gc_pilot_route() to authenticated;
notify pgrst,'reload schema';
commit;
