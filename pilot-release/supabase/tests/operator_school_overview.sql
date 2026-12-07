begin;
do $$
declare
  a uuid:=gen_random_uuid(); b uuid:=gen_random_uuid(); c uuid:=gen_random_uuid();
  ca uuid:=gen_random_uuid(); cb uuid:=gen_random_uuid();
  operator_id uuid:=gen_random_uuid(); admin_id uuid:=gen_random_uuid();
  trainer_id uuid:=gen_random_uuid(); learner_id uuid:=gen_random_uuid();
  result jsonb;
  record_a jsonb; record_b jsonb; record_c jsonb;
  day date:=(now() at time zone 'Europe/Berlin')::date;
begin
  insert into auth.users(id,email) select x,x||'@operator-fixture.invalid'
    from unnest(array[operator_id,admin_id,trainer_id,learner_id]) x;
  insert into gc_pilot_private.operators(user_id) values (operator_id);
  insert into public.gc_pilot_schools(id,title) values (a,'QA Aktiv'),(b,'QA Früher'),(c,'QA Eingerichtet');
  insert into public.gc_pilot_memberships(school_id,user_id,role,display_label) values
    (a,admin_id,'school_admin','Verwaltung QA'),(a,trainer_id,'trainer','Ausbilder QA'),(a,learner_id,'learner','Teilnehmer QA'),
    (b,learner_id,'learner','Teilnehmer QA');
  insert into public.gc_pilot_courses(id,school_id,title,created_by) values (ca,a,'Geheimer Kurstitel A',trainer_id),(cb,b,'Geheimer Kurstitel B',trainer_id);
  insert into public.gc_pilot_assignments(school_id,course_id,title,instructions,learner_id,created_by,created_at) values
    (a,ca,'Private Aufgabe','Private Anleitung',learner_id,trainer_id,(day-13)::timestamp at time zone 'Europe/Berlin'),
    (b,cb,'Private Aufgabe','Private Anleitung',learner_id,trainer_id,(day-14)::timestamp at time zone 'Europe/Berlin');
  execute 'set local role anon';
  begin
    perform public.gc_pilot_operator_school_overview();
    raise exception 'anon unexpectedly allowed';
  exception when insufficient_privilege then null; end;
  execute 'set local role authenticated';
  foreach admin_id in array array[admin_id,trainer_id,learner_id] loop
    perform set_config('request.jwt.claim.sub',admin_id::text,true);
    begin
      perform public.gc_pilot_operator_school_overview();
      raise exception 'school role unexpectedly allowed';
    exception when insufficient_privilege then null; end;
  end loop;
  perform set_config('request.jwt.claim.sub',operator_id::text,true);
  result:=public.gc_pilot_operator_school_overview();
  if jsonb_array_length(result)<>3 then raise exception 'operator must see three metadata records'; end if;
  select x into record_a from jsonb_array_elements(result) x where x->>'title'='QA Aktiv';
  select x into record_b from jsonb_array_elements(result) x where x->>'title'='QA Früher';
  select x into record_c from jsonb_array_elements(result) x where x->>'title'='QA Eingerichtet';
  if record_a is distinct from jsonb_build_object('title','QA Aktiv','courses',1,'active_recently',true,'last_day',day-13)
     or record_b is distinct from jsonb_build_object('title','QA Früher','courses',1,'active_recently',false,'last_day',day-14)
     or record_c is distinct from jsonb_build_object('title','QA Eingerichtet','courses',0,'active_recently',false,'last_day',null)
  then raise exception 'operator statuses or output columns incorrect'; end if;
  if (select count(*) from public.gc_pilot_schools)<>0 or
     (select count(*) from public.gc_pilot_memberships)<>0 or
     (select count(*) from public.gc_pilot_assignments)<>0 or
     (select count(*) from public.gc_pilot_submissions)<>0 or
     (select count(*) from public.gc_pilot_feedback)<>0
  then raise exception 'operator role bypasses ordinary data isolation'; end if;
  begin
    insert into gc_pilot_private.operators(user_id) values(trainer_id);
    raise exception 'operator listing unexpectedly writable';
  exception when insufficient_privilege then null; end;
  execute 'reset role';
  delete from gc_pilot_private.operators where user_id=operator_id;
  execute 'set local role authenticated';
  begin
    perform public.gc_pilot_operator_school_overview();
    raise exception 'removed operator unexpectedly allowed';
  exception when insufficient_privilege then null; end;
end;
$$;
rollback;
