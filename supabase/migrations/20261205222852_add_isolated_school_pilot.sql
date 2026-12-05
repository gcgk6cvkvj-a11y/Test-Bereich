
begin;
create schema gc_pilot_private;
revoke all on schema gc_pilot_private from public, anon, authenticated;
grant usage on schema gc_pilot_private to authenticated;

create table public.gc_pilot_schools (
 id uuid primary key default gen_random_uuid(),
 title text not null check (char_length(btrim(title)) between 1 and 120),
 created_at timestamptz not null default now()
);
create table public.gc_pilot_memberships (
 school_id uuid not null references public.gc_pilot_schools(id) on delete cascade,
 user_id uuid not null references auth.users(id) on delete restrict,
 role text not null check (role in ('school_admin','trainer','learner')),
 display_label text not null check (char_length(btrim(display_label)) between 1 and 100),
 primary key (school_id,user_id)
);
create index gc_pilot_memberships_user_idx on public.gc_pilot_memberships(user_id,school_id);
create table public.gc_pilot_courses (
 id uuid primary key default gen_random_uuid(),
 school_id uuid not null references public.gc_pilot_schools(id) on delete cascade,
 title text not null check (char_length(btrim(title)) between 1 and 140),
 created_by uuid not null references auth.users(id) on delete restrict default auth.uid(),
 created_at timestamptz not null default now(),
 unique (school_id,id)
);
create table public.gc_pilot_assignments (
 id uuid primary key default gen_random_uuid(),
 school_id uuid not null,
 course_id uuid not null,
 learner_id uuid not null references auth.users(id) on delete restrict,
 title text not null check (char_length(btrim(title)) between 1 and 140),
 instructions text not null check (char_length(btrim(instructions)) between 1 and 6000),
 created_by uuid not null references auth.users(id) on delete restrict default auth.uid(),
 created_at timestamptz not null default now(),
 foreign key (school_id,course_id) references public.gc_pilot_courses(school_id,id) on delete cascade,
 unique (school_id,course_id,id)
);
create index gc_pilot_assignments_learner_idx on public.gc_pilot_assignments(school_id,learner_id,course_id);
create index gc_pilot_assignments_course_idx on public.gc_pilot_assignments(school_id,course_id,created_at);
create table public.gc_pilot_submissions (
 id uuid primary key default gen_random_uuid(),
 school_id uuid not null,
 course_id uuid not null,
 assignment_id uuid not null,
 response text not null check (char_length(btrim(response)) between 1 and 8000),
 learner_id uuid not null references auth.users(id) on delete restrict default auth.uid(),
 created_at timestamptz not null default now(),
 foreign key (school_id,course_id,assignment_id) references public.gc_pilot_assignments(school_id,course_id,id) on delete cascade,
 unique (school_id,course_id,id)
);
create index gc_pilot_submissions_assignment_idx on public.gc_pilot_submissions(school_id,course_id,assignment_id,created_at);
create table public.gc_pilot_feedback (
 school_id uuid not null,
 course_id uuid not null,
 submission_id uuid primary key,
 reviewer_id uuid not null references auth.users(id) on delete restrict default auth.uid(),
 decision text not null check (decision in ('accepted','revision')),
 feedback text not null check (char_length(btrim(feedback)) between 1 and 8000),
 created_at timestamptz not null default now(),
 foreign key (school_id,course_id,submission_id) references public.gc_pilot_submissions(school_id,course_id,id) on delete cascade
);
create index gc_pilot_feedback_scope_idx on public.gc_pilot_feedback(school_id,course_id);
-- Small pilot uploads live with the submission under its own row permissions.
-- Deliberately do not use or inherit any existing shared Storage bucket policy.
create table public.gc_pilot_attachments (
 school_id uuid not null,
 course_id uuid not null,
 submission_id uuid primary key,
 filename text not null check (char_length(btrim(filename)) between 1 and 120 and filename !~ '[/[:cntrl:]]' and position(chr(92) in filename)=0
  and lower(filename) ~ '\.(pdf|txt)$'),
 payload bytea not null check (octet_length(payload) between 1 and 1048576),
 foreign key (school_id,course_id,submission_id) references public.gc_pilot_submissions(school_id,course_id,id) on delete cascade
);
create index gc_pilot_attachments_scope_idx on public.gc_pilot_attachments(school_id,course_id);

create function gc_pilot_private.school_role(target uuid) returns text
language sql stable security definer set search_path = ''
as $$
 select m.role from public.gc_pilot_memberships m
 where m.school_id=target and m.user_id=(select auth.uid())
$$;
create function gc_pilot_private.teaches(target uuid, course uuid) returns boolean
language sql stable security definer set search_path = ''
as $$
 select exists (select 1 from public.gc_pilot_courses c
 where c.id=course and c.school_id=target
   and (gc_pilot_private.school_role(target)='school_admin'
     or (gc_pilot_private.school_role(target)='trainer' and c.created_by=(select auth.uid()))))
$$;
revoke all on function gc_pilot_private.school_role(uuid), gc_pilot_private.teaches(uuid,uuid) from public, anon, authenticated;
grant execute on function gc_pilot_private.school_role(uuid), gc_pilot_private.teaches(uuid,uuid) to authenticated;

alter table public.gc_pilot_schools enable row level security;
alter table public.gc_pilot_memberships enable row level security;
alter table public.gc_pilot_courses enable row level security;
alter table public.gc_pilot_assignments enable row level security;
alter table public.gc_pilot_submissions enable row level security;
alter table public.gc_pilot_feedback enable row level security;
alter table public.gc_pilot_attachments enable row level security;

revoke all on table public.gc_pilot_schools,public.gc_pilot_memberships,public.gc_pilot_courses,
 public.gc_pilot_assignments,public.gc_pilot_submissions,public.gc_pilot_feedback,public.gc_pilot_attachments from public,anon,authenticated;
grant select on table public.gc_pilot_schools,public.gc_pilot_memberships,public.gc_pilot_courses,
 public.gc_pilot_assignments,public.gc_pilot_submissions,public.gc_pilot_feedback,public.gc_pilot_attachments to authenticated;
grant insert (school_id,title) on public.gc_pilot_courses to authenticated;
grant insert (school_id,course_id,learner_id,title,instructions) on public.gc_pilot_assignments to authenticated;
grant insert (id,school_id,course_id,assignment_id,response) on public.gc_pilot_submissions to authenticated;
grant insert (school_id,course_id,submission_id,decision,feedback) on public.gc_pilot_feedback to authenticated;
grant insert (school_id,course_id,submission_id,filename,payload) on public.gc_pilot_attachments to authenticated;

create policy gc_pilot_read_schools on public.gc_pilot_schools for select to authenticated
 using (gc_pilot_private.school_role(id) is not null);
create policy gc_pilot_read_memberships on public.gc_pilot_memberships for select to authenticated
 using (user_id=(select auth.uid()) or gc_pilot_private.school_role(school_id)='school_admin'
 or (role='learner' and gc_pilot_private.school_role(school_id)='trainer'));
create policy gc_pilot_read_courses on public.gc_pilot_courses for select to authenticated
 using (gc_pilot_private.teaches(school_id,id)
 or (gc_pilot_private.school_role(school_id)='learner' and exists (
 select 1 from public.gc_pilot_assignments a where a.school_id=gc_pilot_courses.school_id
 and a.course_id=gc_pilot_courses.id and a.learner_id=(select auth.uid()))));
create policy gc_pilot_create_course on public.gc_pilot_courses for insert to authenticated
 with check (created_by=(select auth.uid()) and gc_pilot_private.school_role(school_id) in ('school_admin','trainer'));

create policy gc_pilot_read_assignments on public.gc_pilot_assignments for select to authenticated
 using (gc_pilot_private.teaches(school_id,course_id)
 or (learner_id=(select auth.uid()) and gc_pilot_private.school_role(school_id)='learner'));
create policy gc_pilot_create_assignment on public.gc_pilot_assignments for insert to authenticated
 with check (created_by=(select auth.uid()) and gc_pilot_private.teaches(school_id,course_id)
 and exists (select 1 from public.gc_pilot_memberships m
   where m.school_id=gc_pilot_assignments.school_id and m.user_id=gc_pilot_assignments.learner_id and m.role='learner'));

create policy gc_pilot_read_submissions on public.gc_pilot_submissions for select to authenticated
 using (gc_pilot_private.teaches(school_id,course_id)
 or (learner_id=(select auth.uid()) and gc_pilot_private.school_role(school_id)='learner'));
create policy gc_pilot_create_submission on public.gc_pilot_submissions for insert to authenticated
 with check (learner_id=(select auth.uid()) and gc_pilot_private.school_role(school_id)='learner'
 and exists (select 1 from public.gc_pilot_assignments a where a.id=gc_pilot_submissions.assignment_id
 and a.course_id=gc_pilot_submissions.course_id and a.school_id=gc_pilot_submissions.school_id and a.learner_id=(select auth.uid())));

create policy gc_pilot_read_feedback on public.gc_pilot_feedback for select to authenticated
 using (gc_pilot_private.teaches(school_id,course_id)
 or (gc_pilot_private.school_role(school_id)='learner' and exists (
 select 1 from public.gc_pilot_submissions s where s.id=gc_pilot_feedback.submission_id
 and s.school_id=gc_pilot_feedback.school_id and s.course_id=gc_pilot_feedback.course_id and s.learner_id=(select auth.uid()))));
create policy gc_pilot_add_feedback on public.gc_pilot_feedback for insert to authenticated
 with check (reviewer_id=(select auth.uid()) and gc_pilot_private.teaches(school_id,course_id));

create policy gc_pilot_read_attachments on public.gc_pilot_attachments for select to authenticated
 using (gc_pilot_private.teaches(school_id,course_id)
 or (gc_pilot_private.school_role(school_id)='learner' and exists (
 select 1 from public.gc_pilot_submissions s where s.id=gc_pilot_attachments.submission_id
 and s.school_id=gc_pilot_attachments.school_id and s.course_id=gc_pilot_attachments.course_id and s.learner_id=(select auth.uid()))));
create policy gc_pilot_add_attachment on public.gc_pilot_attachments for insert to authenticated
 with check (gc_pilot_private.school_role(school_id)='learner' and exists (
 select 1 from public.gc_pilot_submissions s where s.id=gc_pilot_attachments.submission_id
 and s.school_id=gc_pilot_attachments.school_id and s.course_id=gc_pilot_attachments.course_id and s.learner_id=(select auth.uid())));

-- Commit a learner's text and optional file together, not as two client writes.
create function public.gc_pilot_submit(
 p_school uuid, p_course uuid, p_assignment uuid, p_response text, p_filename text default null, p_payload bytea default null
) returns uuid language plpgsql security invoker set search_path = '' as $$
declare submission uuid := gen_random_uuid();
begin
 if (p_filename is null) <> (p_payload is null) then
   raise exception 'Dateiname und Dateiinhalte sind gemeinsam erforderlich.' using errcode='22023';
 end if;
 insert into public.gc_pilot_submissions (id,school_id,course_id,assignment_id,response)
 values (submission,p_school,p_course,p_assignment,p_response);
 if p_payload is not null then
   insert into public.gc_pilot_attachments (school_id,course_id,submission_id,filename,payload)
   values (p_school,p_course,submission,p_filename,p_payload);
 end if;
 return submission;
end;
$$;
revoke all on function public.gc_pilot_submit(uuid,uuid,uuid,text,text,bytea) from public,anon,authenticated;
grant execute on function public.gc_pilot_submit(uuid,uuid,uuid,text,text,bytea) to authenticated;
notify pgrst,'reload schema';
commit;
