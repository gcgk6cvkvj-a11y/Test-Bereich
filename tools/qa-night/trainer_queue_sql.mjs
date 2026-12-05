// Run the checked-in query on fresh in-memory PostgreSQL. Never opens a DB network socket.
// Usage: node trainer_queue_sql.mjs /path/to/actual-migration.sql /path/to/pglite/dist/index.js
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [migrationPath,pglitePath] = process.argv.slice(2);
assert(migrationPath && pglitePath,"Provide local migration and local PGlite module paths");
const {PGlite} = await import(pathToFileURL(resolve(pglitePath)).href);
const db = new PGlite();
const migration = await readFile(migrationPath,"utf8");
const id = n => "00000000-0000-4000-8000-" + String(n).padStart(12,"0");
const principals = {a:id(1),b:id(2),learner:id(3),missing:id(4)};
const courses = {a:id(801),b:id(802),empty:id(803),outside:id(804),unknown:id(805)};
const activeRoleQuery = "select public.gc_homework_review_queue_filtered($1,$2,$3) as q";
const clean = {total:0,resubmitted:0,unfiltered_total:0,courses:[],items:[]};
async function selectAs(user) {
  await db.exec("reset role");
  await db.query("select set_config('qa.uid',$1,false)",[user??""]);
  await db.exec("set role authenticated");
}
const get = async (page=1,course=null,state="all") => (await db.query(activeRoleQuery,[page,course,state])).rows[0].q;
function brief(q,total,resubmitted,unfiltered,courseIds) {
  assert.equal(q.total,total);
  assert.equal(q.resubmitted,resubmitted);
  assert.equal(q.unfiltered_total,unfiltered);
  assert.deepEqual(q.courses.map(course=>course.id),courseIds);
}
try {
  await db.exec(
    "create role authenticated nologin; create role anon nologin;" +
    "create schema auth; create schema qa;" +
    "create function auth.uid() returns uuid language sql stable as " +
      "$$select nullif(current_setting('qa.uid',true),'')::uuid$$;" +
    "grant usage on schema auth,qa to authenticated;" +
    "create table qa.actors(user_id uuid primary key,email text,is_trainer boolean);" +
    "create table qa.managed(user_id uuid,course_id uuid,primary key(user_id,course_id));" +
    "grant select on all tables in schema qa to authenticated;" +
    "create function public.ba_email() returns text language sql stable as " +
      "$$select email from qa.actors where user_id=auth.uid()$$;" +
    "create function public.ba_trainer() returns boolean language sql stable as " +
      "$$select coalesce((select is_trainer from qa.actors where user_id=auth.uid()),false)$$;" +
    "create function public.ba_course_trainer(cid uuid) returns boolean language sql stable as " +
      "$$select exists(select 1 from qa.managed where user_id=auth.uid() and course_id=cid)$$;" +
    "create table public.courses(id uuid primary key,name text not null);" +
    "create table public.course_materials(id uuid primary key,course_id uuid not null references public.courses,title text not null,is_homework boolean not null);" +
    "create table public.course_submissions(id uuid primary key,material_id uuid not null references public.course_materials,user_email text not null,created_at timestamptz not null,resubmitted_at timestamptz,status text not null);" +
    "grant select on table public.courses,public.course_materials,public.course_submissions to authenticated;"
  );
  for(const [key, user] of Object.entries(principals)) {
    await db.query("insert into qa.actors values($1,$2,$3)", [user,key==="missing"?null:key+"@trainer-fixture.invalid", key!=="learner"]);
  }
  for(const [cid,name,owner] of [
    [courses.a,"A: Testkurs",principals.a],
    [courses.b,"B: Testkurs",principals.a],
    [courses.empty,"C: Leerer Testkurs",principals.a],
    [courses.outside,"D: Anderer Testkurs",principals.b]
  ]) {
    await db.query("insert into public.courses values($1,$2)",[cid,name]);
    await db.query("insert into qa.managed values($1,$2)",[owner,cid]);
  }
  // Even erroneous course ownership cannot authorize a school account that is not a trainer.
  for(const user of [principals.learner,principals.missing])await db.query("insert into qa.managed values($1,$2)",[user,courses.a]);
  for(const [i,c,isHomework] of [[901,courses.a,true],[902,courses.b,true],[904,courses.outside,true],[905,courses.a,false]]) {
    await db.query("insert into public.course_materials values($1,$2,$3,$4)",[id(i),c,"Fiktive Aufgabe "+i,isHomework]);
  }
  const created = n=>new Date(Date.UTC(2026,0,1,0,Math.floor(n/2))).toISOString();
  const revised = n=>new Date(Date.UTC(2026,0,1,1,Math.floor(n/2))).toISOString();
  async function row(n,material,status,repeated=false) {
    await db.query("insert into public.course_submissions values($1,$2,$3,$4,$5,$6)",
      [id(100+n),id(material),"submission-"+n+"@trainer-fixture.invalid",created(n),repeated?revised(n):null,status]);
  }
  // Deliberately insert out of display order, with duplicate timestamps to require a stable tie break.
  for(let n=15;n>=1;n--) await row(n,901,n%2?"eingereicht":"submitted",n>=13);
  await row(16,902,"eingereicht");await row(17,902,"submitted",true);
  await row(18,904,"eingereicht");
  await row(19,901,"angenommen");await row(20,901,"überarbeiten",true);
  await row(21,905,"eingereicht");
  await db.exec(migration);

  const properties = (await db.query(
    "select p.prosecdef,p.provolatile,has_function_privilege('authenticated',p.oid,'execute') as signed_in, " +
    "has_function_privilege('anon',p.oid,'execute') as public_guest from pg_proc p " +
    "where p.oid='public.gc_homework_review_queue_filtered(integer,uuid,text)'::regprocedure"
  )).rows[0];
  assert.deepEqual(properties,{prosecdef:false,provolatile:"s",signed_in:true,public_guest:false});
  await db.exec("set role anon");
  await assert.rejects(get(),{code:"42501"});
  console.log("PASS read-only invoker and no anonymous execution");

  const ownCourses = [courses.a,courses.b,courses.empty];
  await selectAs(principals.a);
  const overall = await get();
  brief(overall,17,4,17,ownCourses);
  assert.equal(overall.items.length,8);
  assert(!overall.items.some(item=>item.course_id===courses.outside));
  brief(await get(1,courses.a),15,3,17,ownCourses);
  const first = await get(1,courses.a,"new");
  const second = await get(2,courses.a,"new");
  brief(first,12,0,17,ownCourses);
  brief(second,12,0,17,ownCourses);
  assert.equal(first.items.length,8);
  assert.equal(second.items.length,4);
  const groupedIds = [...first.items,...second.items].map(x=>x.id);
  assert.deepEqual(groupedIds,Array.from({length:12},(_,i)=>id(101+i)));
  assert.deepEqual((await get(0,courses.a,"new")).items,first.items);
  assert.deepEqual((await get(2147483647,courses.a,"new")).items,[]);
  console.log("PASS select course and first submissions; stable disjoint 8/4 pages and page boundaries");

  const repeat = await get(1,courses.a,"resubmitted");
  brief(repeat,3,3,17,ownCourses);
  assert(repeat.items.every(item=>Boolean(item.resubmitted_at)));
  brief(await get(1,null,"resubmitted"),4,4,17,ownCourses);
  for (const badCourse of [courses.empty,courses.outside,courses.unknown]) {
    const noRows = await get(1,badCourse,"all");
    brief(noRows,0,0,17,ownCourses);
    assert.deepEqual(noRows.items,[]);
  }
  const invalidState = await get(1,null,"unexpected-state");
  brief(invalidState,0,0,17,ownCourses);
  assert.deepEqual(invalidState.items,[]);
  assert.deepEqual(await get(1,null,null),overall);
  console.log("PASS resubmissions; excluded and unrelated rows cannot enter counts or page data");

  await selectAs(principals.b);
  const other = await get();
  brief(other,1,0,1,[courses.outside]);
  assert.equal(other.items[0].course_id,courses.outside);
  brief(await get(1,courses.a),0,0,1,[courses.outside]);
  for (const nonTrainer of [principals.learner,principals.missing,null]) {
    await selectAs(nonTrainer);
    assert.deepEqual(await get(),clean);
    assert.deepEqual(await get(1,courses.a,"resubmitted"),clean);
  }
  console.log("PASS account scope, trainer guard and missing identity fail closed");
  console.log("4/4 PostgreSQL groups passed using fictional records and actual migration; no remote calls.");
} finally {
  await db.close();
}
