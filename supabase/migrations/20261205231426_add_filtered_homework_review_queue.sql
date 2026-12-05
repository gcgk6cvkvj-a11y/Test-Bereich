-- Additive, read-only queue projection. The original unfiltered endpoint is unchanged.
create function public.gc_homework_review_queue_filtered(
  p_page integer default 1,
  p_course_id uuid default null,
  p_state text default 'all'
) returns jsonb
language sql stable security invoker
set search_path = ''
as $function$
with managed as materialized (
  select c.id,c.name
  from public.courses c
  where (select auth.uid()) is not null and (select public.ba_email()) is not null
    and (select public.ba_trainer()) and public.ba_course_trainer(c.id)
), waiting as materialized (
  select s.id,s.material_id,m.course_id,c.name as course_name,m.title,
         s.user_email,s.created_at,s.resubmitted_at
  from managed c
  join public.course_materials m on m.course_id=c.id and m.is_homework
  join public.course_submissions s on s.material_id=m.id
  where s.status in ('eingereicht','submitted')
), filtered as materialized (
  select *
  from waiting
  where (p_course_id is null or course_id=p_course_id)
    and (coalesce(p_state,'all')='all'
      or (p_state='new' and resubmitted_at is null)
      or (p_state='resubmitted' and resubmitted_at is not null))
), page_rows as (
  select *
  from filtered
  order by coalesce(resubmitted_at,created_at),id
  limit 8 offset ((greatest(coalesce(p_page,1),1)::bigint-1)*8)
)
select jsonb_build_object(
  'total',(select count(*) from filtered),
  'resubmitted',(select count(*) from filtered where resubmitted_at is not null),
  'unfiltered_total',(select count(*) from waiting),
  'courses',coalesce((select jsonb_agg(jsonb_build_object('id',id,'name',name) order by lower(name),id)
                      from managed),'[]'::jsonb),
  'items',coalesce((select jsonb_agg(to_jsonb(p) order by coalesce(p.resubmitted_at,p.created_at),p.id)
                    from page_rows p),'[]'::jsonb)
);
$function$;
revoke all on function public.gc_homework_review_queue_filtered(integer,uuid,text) from public, anon, authenticated;
grant execute on function public.gc_homework_review_queue_filtered(integer,uuid,text) to authenticated;
