-- Test-Bereich: remember which version of private feedback the learner opened.
-- Existing comments remain visible without a "new" marker.
ALTER TABLE public.course_submission_feedback ADD COLUMN gc_learner_revision uuid;

CREATE FUNCTION public.gc_assign_learner_feedback_revision()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    NEW.gc_learner_revision := pg_catalog.gen_random_uuid();
  ELSIF NEW.feedback IS DISTINCT FROM OLD.feedback THEN
    NEW.gc_learner_revision := pg_catalog.gen_random_uuid();
  ELSE
    NEW.gc_learner_revision := OLD.gc_learner_revision;
  END IF;
  RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION public.gc_assign_learner_feedback_revision() FROM PUBLIC, anon, authenticated;
CREATE TRIGGER gc_assign_learner_feedback_revision
BEFORE INSERT OR UPDATE ON public.course_submission_feedback
FOR EACH ROW EXECUTE FUNCTION public.gc_assign_learner_feedback_revision();

CREATE TABLE public.course_feedback_reads (
  viewer_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  submission_id uuid NOT NULL REFERENCES public.course_submission_feedback(submission_id) ON DELETE CASCADE,
  feedback_revision uuid NOT NULL,
  PRIMARY KEY (viewer_id, submission_id, feedback_revision)
);
CREATE INDEX course_feedback_reads_submission_idx ON public.course_feedback_reads(submission_id);
ALTER TABLE public.course_feedback_reads ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.course_feedback_reads FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON TABLE public.course_feedback_reads TO authenticated;
CREATE POLICY gc_feedback_reads_self ON public.course_feedback_reads
FOR SELECT TO authenticated USING (viewer_id = (SELECT auth.uid()));
CREATE POLICY gc_feedback_reads_visible_revision ON public.course_feedback_reads
FOR INSERT TO authenticated WITH CHECK (
  viewer_id = (SELECT auth.uid()) AND EXISTS (
    SELECT 1 FROM public.course_submissions s
      JOIN public.course_materials m ON m.id=s.material_id AND m.is_homework
      JOIN public.course_submission_feedback f ON f.submission_id=s.id
    WHERE s.id=course_feedback_reads.submission_id
      AND f.gc_learner_revision=course_feedback_reads.feedback_revision
      AND lower(s.user_email)=(SELECT public.ba_email())
      AND public.ba_course_member(m.course_id) AND NOT public.ba_course_trainer(m.course_id)
  )
);

CREATE FUNCTION public.gc_my_unread_homework_feedback(p_page integer DEFAULT 1)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
WITH me AS MATERIALIZED (
  SELECT auth.uid() AS viewer_id, public.ba_email() AS email
), entries AS MATERIALIZED (
  SELECT s.id AS submission_id, m.id AS material_id, c.id AS course_id,
         c.name AS course_name, m.title, f.updated_at
  FROM me
  JOIN public.course_submissions s ON lower(s.user_email)=me.email
  JOIN public.course_submission_feedback f ON f.submission_id=s.id AND f.gc_learner_revision IS NOT NULL
  JOIN public.course_materials m ON m.id=s.material_id AND m.is_homework
  JOIN public.courses c ON c.id=m.course_id
  WHERE me.viewer_id IS NOT NULL AND public.ba_course_member(c.id) AND NOT public.ba_course_trainer(c.id)
    AND NOT EXISTS (
      SELECT 1 FROM public.course_feedback_reads r
      WHERE r.viewer_id=me.viewer_id AND r.submission_id=s.id AND r.feedback_revision=f.gc_learner_revision
    )
), visible AS (
  SELECT * FROM entries ORDER BY updated_at DESC, submission_id
  LIMIT 6 OFFSET ((greatest(coalesce(p_page,1),1)::bigint-1)*6)
)
SELECT jsonb_build_object('total',(SELECT count(*) FROM entries),
 'items',coalesce((SELECT jsonb_agg(to_jsonb(v) ORDER BY v.updated_at DESC, v.submission_id) FROM visible v),'[]'::jsonb));
$$;
REVOKE ALL ON FUNCTION public.gc_my_unread_homework_feedback(integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.gc_my_unread_homework_feedback(integer) TO authenticated;

CREATE FUNCTION public.gc_mark_homework_feedback_read(p_submission_id uuid, p_feedback_revision uuid)
RETURNS boolean LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
BEGIN
  IF auth.uid() IS NULL OR public.ba_email() IS NULL OR p_feedback_revision IS NULL THEN RETURN false; END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.course_submissions s
      JOIN public.course_materials m ON m.id=s.material_id AND m.is_homework
      JOIN public.course_submission_feedback f ON f.submission_id=s.id
    WHERE s.id=p_submission_id AND f.gc_learner_revision=p_feedback_revision
      AND lower(s.user_email)=public.ba_email()
      AND public.ba_course_member(m.course_id) AND NOT public.ba_course_trainer(m.course_id)
  ) THEN RETURN false; END IF;
  INSERT INTO public.course_feedback_reads(viewer_id,submission_id,feedback_revision)
    VALUES (auth.uid(),p_submission_id,p_feedback_revision) ON CONFLICT DO NOTHING;
  RETURN true;
END;
$$;
REVOKE ALL ON FUNCTION public.gc_mark_homework_feedback_read(uuid, uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.gc_mark_homework_feedback_read(uuid, uuid) TO authenticated;
