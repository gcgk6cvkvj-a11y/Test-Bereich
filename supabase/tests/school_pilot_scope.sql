-- Staging policy smoke test. Run through an authorized operator.
-- Creates only synthetic fixtures and rolls back all changes on success.

begin;
do $$
declare
  a uuid:=gen_random_uuid(); b uuid:=gen_random_uuid(); ca uuid:=gen_random_uuid(); cb uuid:=gen_random_uuid();
  aa uuid:=gen_random_uuid(); ab uuid:=gen_random_uuid(); sa uuid; sb uuid;
  admin_a uuid:=gen_random_uuid(); trainer_a uuid:=gen_random_uuid(); trainer_a2 uuid:=gen_random_uuid();
  learner_a uuid:=gen_random_uuid(); peer_a uuid:=gen_random_uuid(); trainer_b uuid:=gen_random_uuid(); learner_b uuid:=gen_random_uuid();
  x uuid;
begin
 insert into auth.users(id,email,aud,role,created_at,updated_at)
 select i,i::text||'@school-fixture.invalid','authenticated','authenticated',now(),now()
 from unnest(array[admin_a,trainer_a,trainer_a2,learner_a,peer_a,trainer_b,learner_b]) i;
 insert into public.gc_pilot_schools(id,title) values (a,'QA Schul A'),(b,'QA Schul B');
 insert into public.gc_pilot_memberships(school_id,user_id,role,display_label) values
 (a,admin_a,'school_admin','QA Verwaltung A'),(a,trainer_a,'trainer','QA Kursleitung A'),
 (a,trainer_a2,'trainer','QA Ausbilder A2'),(a,learner_a,'learner','QA Lernender A'),
 (a,peer_a,'learner','QA Lernender A2'),(b,trainer_b,'trainer','QA Kursleitung B'),(b,learner_b,'learner','QA Lernender B');
 insert into public.gc_pilot_courses(id,school_id,title,created_by) values (ca,a,'QA Kurs A',trainer_a),(cb,b,'QA Kurs B',trainer_b);
 insert into public.gc_pilot_assignments(id,school_id,course_id,title,instructions,learner_id,created_by) values
 (aa,a,ca,'QA Aufgabe A','QA Text A',learner_a,trainer_a),(ab,b,cb,'QA Aufgabe B','QA Text B',learner_b,trainer_b);

 execute 'set local role authenticated';
 perform set_config('request.jwt.claim.sub', learner_a::text,true);
 if (select count(*) from public.gc_pilot_schools)<>1 or
    (select count(*) from public.gc_pilot_memberships)<>1 or
    (select count(*) from public.gc_pilot_courses)<>1 or
    (select count(*) from public.gc_pilot_assignments)<>1
 then raise exception 'learner_A scope'; end if;
 select public.gc_pilot_submit(a,ca,aa,'Antwort A','aufgabe.txt',decode('54657374','hex')) into sa;
 if (select count(*) from public.gc_pilot_submissions where id=sa)<>1
 or (select count(*) from public.gc_pilot_attachments where submission_id=sa and payload=decode('54657374','hex'))<>1
 then raise exception 'learner_A submission or attachment'; end if;
 begin
   insert into public.gc_pilot_courses(school_id,title) values(a,'should not create as learner');
   raise exception 'learner write role accepted';
 exception when insufficient_privilege then null; end;
 begin
   perform public.gc_pilot_submit(a,ca,aa,'should roll back','bad.exe',decode('54','hex'));
   raise exception 'invalid attachment accepted';
 exception when check_violation then null; end;
 if (select count(*) from public.gc_pilot_submissions)<>1 then raise exception 'file rejection left partial submission'; end if;

 perform set_config('request.jwt.claim.sub', learner_b::text,true);
 if (select count(*) from public.gc_pilot_schools)<>1 or
    (select count(*) from public.gc_pilot_assignments where school_id=a)<>0 or
    (select count(*) from public.gc_pilot_attachments where school_id=a)<>0 or
    (select count(*) from public.gc_pilot_submissions where school_id=a)<>0
 then raise exception 'learner_B scope'; end if;
 select public.gc_pilot_submit(b,cb,ab,'Antwort B','b.txt',decode('42','hex')) into sb;

 perform set_config('request.jwt.claim.sub', trainer_a::text,true);
 if (select count(*) from public.gc_pilot_schools)<>1 or
    (select count(*) from public.gc_pilot_courses where id=cb)<>0 or
    (select count(*) from public.gc_pilot_assignments where id=ab)<>0 or
    (select count(*) from public.gc_pilot_submissions where id=sb)<>0 or
    (select count(*) from public.gc_pilot_attachments where submission_id=sb)<>0 or
    (select count(*) from public.gc_pilot_attachments where submission_id=sa)<>1
 then raise exception 'trainer_A scope'; end if;
 insert into public.gc_pilot_courses(school_id,title) values(a,'Trainer-Kurs A');
 insert into public.gc_pilot_assignments(school_id,course_id,learner_id,title,instructions)
 values(a,ca,learner_a,'Trainer-Aufgabe A','Synthetische Anleitung');
 insert into public.gc_pilot_feedback(school_id,course_id,submission_id,decision,feedback)
 values(a,ca,sa,'revision','Bitte konkretisieren.');
 begin
  insert into public.gc_pilot_feedback(school_id,course_id,submission_id,decision,feedback)
  values(b,cb,sb,'accepted','Should be refused outside teaching scope.');
  raise exception 'foreign feedback write accepted';
 exception when insufficient_privilege then null; end;
 begin
  insert into public.gc_pilot_assignments(school_id,course_id,learner_id,title,instructions)
  values(a,ca,learner_b,'QA Nichtmitglied','Cross-school recipient must not qualify.');
  raise exception 'nonmember recipient accepted';
 exception when insufficient_privilege then null; end;

 perform set_config('request.jwt.claim.sub', trainer_b::text,true);
 insert into public.gc_pilot_feedback(school_id,course_id,submission_id,decision,feedback)
 values(b,cb,sb,'accepted','Eigene Schule B.');
 if (select count(*) from public.gc_pilot_feedback)<>1 or (select count(*) from public.gc_pilot_feedback where submission_id=sa)<>0
 then raise exception 'trainer_B feedback scope'; end if;

 perform set_config('request.jwt.claim.sub', learner_a::text,true);
 if (select count(*) from public.gc_pilot_feedback where submission_id=sa and feedback='Bitte konkretisieren.')<>1
 or (select count(*) from public.gc_pilot_feedback where submission_id=sb)<>0
 then raise exception 'learner_A private feedback scope'; end if;

 perform set_config('request.jwt.claim.sub', peer_a::text,true);
 if (select count(*) from public.gc_pilot_schools)<>1
 or (select count(*) from public.gc_pilot_courses)<>0
 or (select count(*) from public.gc_pilot_assignments)<>0 or (select count(*) from public.gc_pilot_submissions)<>0
 or (select count(*) from public.gc_pilot_feedback)<>0 or (select count(*) from public.gc_pilot_attachments)<>0
 then raise exception 'same school unassigned learner scope'; end if;

 perform set_config('request.jwt.claim.sub', trainer_a2::text,true);
 if (select count(*) from public.gc_pilot_courses)<>0
 or (select count(*) from public.gc_pilot_assignments)<>0 or (select count(*) from public.gc_pilot_submissions)<>0
 or (select count(*) from public.gc_pilot_feedback)<>0 or (select count(*) from public.gc_pilot_attachments)<>0
 then raise exception 'same school other trainer scope'; end if;

 perform set_config('request.jwt.claim.sub', admin_a::text,true);
 if (select count(*) from public.gc_pilot_schools)<>1
 or (select count(*) from public.gc_pilot_memberships)<>5
 or (select count(*) from public.gc_pilot_courses)<>2 or (select count(*) from public.gc_pilot_assignments)<>2
 or (select count(*) from public.gc_pilot_submissions)<>1 or (select count(*) from public.gc_pilot_feedback)<>1
 or (select count(*) from public.gc_pilot_attachments)<>1
 then raise exception 'school_admin export scope'; end if;
 begin
  insert into public.gc_pilot_memberships(school_id,user_id,role,display_label) values (b,admin_a,'school_admin','No self provisioning');
  raise exception 'self-provisioning accepted';
 exception when insufficient_privilege then null; end;

 execute 'reset role';
 delete from public.gc_pilot_schools where id=a;
 if exists(select from public.gc_pilot_memberships where school_id=a) or
    exists(select from public.gc_pilot_courses where school_id=a) or exists(select from public.gc_pilot_assignments where school_id=a)
 or exists(select from public.gc_pilot_submissions where school_id=a) or exists(select from public.gc_pilot_feedback where school_id=a)
 or exists(select from public.gc_pilot_attachments where school_id=a)
 or not exists(select from public.gc_pilot_feedback where school_id=b and submission_id=sb)
 then raise exception 'school deletion order not isolated'; end if;

 execute 'set local role anon';
 perform set_config('request.jwt.claim.sub','',true);
 begin
  perform id from public.gc_pilot_schools limit 1;
  raise exception 'anonymous select grant accepted';
 exception when insufficient_privilege then null; end;
 execute 'reset role';
end;
$$;
select 'OK: two schools, seven roles/users, course ownership, private responses/reviews/files, atomic upload rejection, school export scope, isolated synthetic purge, anonymous denial' as result;
rollback;
