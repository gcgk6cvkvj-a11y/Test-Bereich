SET LOCAL lock_timeout='4s';

CREATE TABLE public.course_submission_feedback (
  submission_id uuid PRIMARY KEY REFERENCES public.course_submissions(id) ON DELETE CASCADE,
  feedback text NOT NULL CHECK (char_length(feedback) <= 2000 AND feedback ~ '[^[:space:]]'),
  updated_at timestamptz NOT NULL DEFAULT statement_timestamp()
);
ALTER TABLE public.course_submission_feedback ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.course_submission_feedback FROM PUBLIC, anon, authenticated;
GRANT SELECT, DELETE ON TABLE public.course_submission_feedback TO authenticated;
GRANT INSERT (submission_id,feedback), UPDATE (feedback) ON TABLE public.course_submission_feedback TO authenticated;

CREATE POLICY gc_feedback_read ON public.course_submission_feedback FOR SELECT TO authenticated
USING (
  (SELECT auth.uid()) IS NOT NULL AND (SELECT public.ba_email()) IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM public.course_submissions s
    WHERE s.id=course_submission_feedback.submission_id
      AND ((lower(s.user_email)=(SELECT public.ba_email()) AND public.ba_homework_is_visible(s.material_id))
           OR public.ba_course_trainer(public.ba_submission_course(s.material_id)))
  )
);
CREATE POLICY gc_feedback_insert ON public.course_submission_feedback FOR INSERT TO authenticated
WITH CHECK (
  (SELECT auth.uid()) IS NOT NULL AND (SELECT public.ba_email()) IS NOT NULL
  AND EXISTS (SELECT 1 FROM public.course_submissions s WHERE s.id=course_submission_feedback.submission_id
    AND public.ba_course_trainer(public.ba_submission_course(s.material_id)))
);
CREATE POLICY gc_feedback_update ON public.course_submission_feedback FOR UPDATE TO authenticated
USING (
  (SELECT auth.uid()) IS NOT NULL AND (SELECT public.ba_email()) IS NOT NULL
  AND EXISTS (SELECT 1 FROM public.course_submissions s WHERE s.id=course_submission_feedback.submission_id
    AND public.ba_course_trainer(public.ba_submission_course(s.material_id)))
)
WITH CHECK (
  (SELECT auth.uid()) IS NOT NULL AND (SELECT public.ba_email()) IS NOT NULL
  AND EXISTS (SELECT 1 FROM public.course_submissions s WHERE s.id=course_submission_feedback.submission_id
    AND public.ba_course_trainer(public.ba_submission_course(s.material_id)))
);
CREATE POLICY gc_feedback_delete ON public.course_submission_feedback FOR DELETE TO authenticated
USING (
  (SELECT auth.uid()) IS NOT NULL AND (SELECT public.ba_email()) IS NOT NULL
  AND EXISTS (SELECT 1 FROM public.course_submissions s WHERE s.id=course_submission_feedback.submission_id
    AND public.ba_course_trainer(public.ba_submission_course(s.material_id)))
);

CREATE FUNCTION gc_account_private.gc_stamp_submission_feedback()
RETURNS trigger LANGUAGE plpgsql SET search_path=''
AS $f$
BEGIN
  IF NEW.feedback IS DISTINCT FROM OLD.feedback THEN NEW.updated_at:=statement_timestamp(); END IF;
  RETURN NEW;
END;
$f$;
REVOKE ALL ON FUNCTION gc_account_private.gc_stamp_submission_feedback() FROM PUBLIC, anon, authenticated;
CREATE TRIGGER gc_stamp_submission_feedback
BEFORE UPDATE OF feedback ON public.course_submission_feedback
FOR EACH ROW EXECUTE FUNCTION gc_account_private.gc_stamp_submission_feedback();

CREATE FUNCTION public.gc_review_homework(
  p_submission_id uuid,
  p_expected_status text,
  p_expected_feedback_at timestamptz,
  p_status text,
  p_feedback text
) RETURNS void
LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
AS $f$
DECLARE
  stored_status text;
  stored_feedback_at timestamptz;
  normalized_feedback text;
BEGIN
  IF auth.uid() IS NULL OR public.ba_email() IS NULL THEN
    RAISE EXCEPTION 'Keine Berechtigung für diese Abgabe.' USING ERRCODE='42501';
  END IF;
  IF p_status IS NULL OR p_status NOT IN ('eingereicht','geprüft','angenommen','überarbeiten') THEN
    RAISE EXCEPTION 'Ungültiger Abgabestatus.' USING ERRCODE='22023';
  END IF;
  normalized_feedback:=nullif(regexp_replace(coalesce(p_feedback,''),'^[[:space:]]+|[[:space:]]+$','','g'),'');
  IF char_length(normalized_feedback)>2000 THEN
    RAISE EXCEPTION 'Feedback darf höchstens 2.000 Zeichen enthalten.' USING ERRCODE='22023';
  END IF;
  SELECT s.status INTO stored_status
  FROM public.course_submissions s
  WHERE s.id=p_submission_id AND public.ba_course_trainer(public.ba_submission_course(s.material_id))
  FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Keine Berechtigung für diese Abgabe.' USING ERRCODE='42501';
  END IF;
  SELECT f.updated_at INTO stored_feedback_at
  FROM public.course_submission_feedback f WHERE f.submission_id=p_submission_id;
  IF stored_status IS DISTINCT FROM p_expected_status OR stored_feedback_at IS DISTINCT FROM p_expected_feedback_at THEN
    RAISE EXCEPTION 'Die Abgabe wurde geändert. Bitte öffne die Bewertung erneut.' USING ERRCODE='40001';
  END IF;
  IF p_status IS DISTINCT FROM stored_status THEN
    UPDATE public.course_submissions SET status=p_status WHERE id=p_submission_id;
  END IF;
  IF normalized_feedback IS NULL THEN
    DELETE FROM public.course_submission_feedback WHERE submission_id=p_submission_id;
  ELSE
    INSERT INTO public.course_submission_feedback(submission_id,feedback) VALUES (p_submission_id,normalized_feedback)
    ON CONFLICT (submission_id) DO UPDATE SET feedback=EXCLUDED.feedback
      WHERE course_submission_feedback.feedback IS DISTINCT FROM EXCLUDED.feedback;
  END IF;
END;
$f$;
REVOKE ALL ON FUNCTION public.gc_review_homework(uuid,text,timestamptz,text,text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.gc_review_homework(uuid,text,timestamptz,text,text) TO authenticated;
