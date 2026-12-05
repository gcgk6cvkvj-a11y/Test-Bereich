SET LOCAL lock_timeout='4s';
ALTER TABLE public.course_submissions ADD COLUMN resubmitted_at timestamptz;
COMMENT ON COLUMN public.course_submissions.resubmitted_at IS
  'Server-recorded time of the latest permitted learner resubmission; historical records are not backfilled.';

CREATE FUNCTION gc_account_private.gc_record_homework_resubmission()
RETURNS trigger LANGUAGE plpgsql SET search_path=''
AS $f$
BEGIN
  IF TG_OP='INSERT' THEN
    NEW.resubmitted_at:=NULL;
    RETURN NEW;
  END IF;
  NEW.resubmitted_at:=OLD.resubmitted_at;
  IF OLD.status='überarbeiten' AND NEW.status='eingereicht'
     AND auth.uid() IS NOT NULL AND public.ba_email()=lower(OLD.user_email)
     AND public.ba_course_member(public.ba_submission_course(OLD.material_id))
     AND NOT public.ba_course_trainer(public.ba_submission_course(OLD.material_id))
  THEN
    NEW.resubmitted_at:=statement_timestamp();
  END IF;
  RETURN NEW;
END;
$f$;
REVOKE ALL ON FUNCTION gc_account_private.gc_record_homework_resubmission() FROM PUBLIC, anon, authenticated;
CREATE TRIGGER gc_record_homework_resubmission
BEFORE INSERT OR UPDATE ON public.course_submissions
FOR EACH ROW EXECUTE FUNCTION gc_account_private.gc_record_homework_resubmission();

CREATE FUNCTION public.gc_homework_review_queue(p_page integer DEFAULT 1)
RETURNS jsonb
LANGUAGE sql STABLE SECURITY INVOKER SET search_path=''
AS $f$
WITH managed AS MATERIALIZED (
  SELECT c.id,c.name
  FROM public.courses c
  WHERE (SELECT auth.uid()) IS NOT NULL AND (SELECT public.ba_email()) IS NOT NULL
    AND (SELECT public.ba_trainer()) AND public.ba_course_trainer(c.id)
), waiting AS MATERIALIZED (
  SELECT s.id,s.material_id,m.course_id,c.name AS course_name,m.title,
         s.user_email,s.created_at,s.resubmitted_at
  FROM managed c
  JOIN public.course_materials m ON m.course_id=c.id AND m.is_homework
  JOIN public.course_submissions s ON s.material_id=m.id
  WHERE s.status IN ('eingereicht','submitted')
), page_rows AS (
  SELECT * FROM waiting ORDER BY coalesce(resubmitted_at,created_at),id
  LIMIT 8 OFFSET ((greatest(coalesce(p_page,1),1)::bigint-1)*8)
)
SELECT jsonb_build_object(
  'total',(SELECT count(*) FROM waiting),
  'resubmitted',(SELECT count(*) FROM waiting WHERE resubmitted_at IS NOT NULL),
  'items',coalesce((SELECT jsonb_agg(to_jsonb(p) ORDER BY coalesce(p.resubmitted_at,p.created_at),p.id)
                   FROM page_rows p),'[]'::jsonb)
);
$f$;
REVOKE ALL ON FUNCTION public.gc_homework_review_queue(integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.gc_homework_review_queue(integer) TO authenticated;