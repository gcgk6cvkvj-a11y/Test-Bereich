// Read-only synthetic smoke checks. Node.js >=20; no dependencies or test accounts.
// Fetches the fixed staging site's public assets only; never calls Supabase.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { Script, createContext } from "node:vm";

const stage = new URL("https://gcgk6cvkvj-a11y.github.io/Test-Bereich/");
const live = new URL("https://gleiscampus.de/");
const options = Object.fromEntries(process.argv.slice(2).map(argument => {
  const match = /^--(stage-sha|live-sha)=([a-f0-9]{40})$/.exec(argument);
  assert(match, "Use --stage-sha=<Git blob SHA> and/or --live-sha=<Git blob SHA>.");
  return [match[1], match[2]];
}));
const authUser = { id: "synthetic-learner", email: "night-qa@example.invalid" };
const fixtureIds = {
  course: "00000000-0000-4000-8000-000000000001",
  work: "00000000-0000-4000-8000-000000000002",
  submission: "00000000-0000-4000-8000-000000000003",
  revision: "00000000-0000-4000-8000-000000000004"
};

async function read(url, mime) {
  const target = new URL(url, stage);
  // Fixed HTTPS origins only, and do not follow a redirect to any service.
  assert(target.href === live.href || target.href.startsWith(stage.href), "Unexpected smoke target");
  const response = await fetch(target, {redirect:"error", signal:AbortSignal.timeout(15000)});
  assert.equal(response.status, 200, target.pathname);
  assert(response.headers.get("content-type")?.includes(mime), "Wrong content-type: " + target.pathname);
  return Buffer.from(await response.arrayBuffer());
}
function blob(data) {
  return createHash("sha1").update("blob " + data.length + "\0").update(data).digest("hex");
}
function sourceFunction(source, name) {
  const start = new RegExp("^(?:async )?function " + name + "\\s*\\(", "m").exec(source);
  assert(start, "Missing source function " + name);
  // The staged app uses column-zero closing braces on top-level helpers.
  const part = source.slice(start.index).match(/^[\s\S]*?^}/m);
  assert(part, "Could not isolate " + name);
  return part[0];
}
function load(source, names, context) {
  const workspace = createContext(context);
  new Script(names.map(name => sourceFunction(source,name)).join("\n")).runInContext(workspace);
  return workspace;
}
function inlineScripts(source, where) {
  const blocks = [...source.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi)];
  for (const [_, attr, text] of blocks) {
    if (!/\bsrc\s*=/.test(attr) && !/\btype\s*=\s*['"](?:application\/[^'"]+|module)/.test(attr) && text.trim()) {
      new Script(text, {filename:where + "-inline.js"});
    }
  }
  assert(blocks.length > 0, "Missing script tags on " + where);
}
class N {
  constructor() {
    this.hidden = true;
    this.value = "";
    this.textContent = "";
    this.disabled = false;
    this.children = [];
    this.events = Object.create(null);
    this.dataset = Object.create(null);
    this.attributes = Object.create(null);
  }
  setAttribute(name,value) { this.attributes[name] = value; }
  removeAttribute(name) { delete this.attributes[name]; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  addEventListener(event, callback) { this.events[event] = callback; }
  focus() { this.focused = true; }
  scrollIntoView() { this.scrolled = true; }
}
function nodes() {
  const map = new Map();
  return name => { if (!map.has(name)) map.set(name,new N()); return map.get(name); };
}
const results = [];
async function check(name, run) {
  try {
    await run();
    results.push({name, passed:true});
    console.log("PASS " + name);
  } catch (error) {
    results.push({name, passed:false});
    console.error("FAIL " + name + ": " + error.message);
  }
}

const [appBlob, demoBlob, schoolBlob, manifestBlob, hintBlob, cssBlob, icon] = await Promise.all([
  read(".", "text/html"),
  read("ausbilder.html", "text/html"),
  read("schulbereich.html", "text/html"),
  read("manifest.webmanifest", "application/"),
  read("assets/gc-install-hint.js", "javascript"),
  read("assets/gc-install-hint.css", "text/css"),
  read("assets/gleiscampus-app-192.png", "image/png")
]);
const [app, demo, school, manifest, hint] = [appBlob,demoBlob,schoolBlob,manifestBlob,hintBlob].map(data=>data.toString("utf8"));
console.log("Test-Bereich index blob: " + blob(appBlob));

await check("Correct staging bytes and syntactically valid inline scripts", () => {
  if(options["stage-sha"]) assert.equal(blob(appBlob),options["stage-sha"],"Stage is still serving a different revision");
  inlineScripts(app,"stage");
  inlineScripts(school,"school");
  assert.doesNotMatch(app,/src\s*=\s*["']https?:\/\/gleiscampus\.de\//i,"Unexpected live script in test page");
});
if(options["live-sha"]) await check("Production fingerprint unchanged (public GET only)", async () => {
  const actual = blob(await read(live,"text/html"));
  assert.equal(actual,options["live-sha"]);
  console.log("Production index blob: " + actual);
});
await check("Native Enter, form validation, and sign-in handler", async () => {
  const form = app.match(/<form\b[^>]*\bid="loginView"[^>]*>([\s\S]+?)<\/form>/i);
  assert(form,"Missing sign-in form");
  assert.doesNotMatch(form[0].split(">")[0],/\bnovalidate\b/i);
  assert.match(form[1],/<input\b(?=[^>]*\bid="loginEmail")(?=[^>]*\btype="email")(?=[^>]*\brequired\b)[^>]*>/i);
  assert.match(form[1],/<input\b(?=[^>]*\bid="loginPassword")(?=[^>]*\btype="password")(?=[^>]*\brequired\b)[^>]*>/i);
  assert.match(form[1],/<button\b(?=[^>]*\bid="loginBtn")(?=[^>]*\btype="submit")[^>]*>/i);
  assert.match(app,/\$\("loginView"\)\.addEventListener\("submit",\s*handleLogin\)/);
  const $ = nodes(), calls = [];
  let prevented = 0;
  let mode = "ok";
  const api = load(app, ["handleLogin"], {
    $, gcRequestedArea:null, notify:message=>calls.push(["notify",message]),
    gcForgetRecovery:()=>calls.push(["forget"]),
    gcRouteSession:async value=>{calls.push(["route",value.user.id]);return "legacy";},
    _supabase:{auth:{signInWithPassword:async request=>{
      calls.push(["auth",request.email]);
      assert($("loginBtn").disabled,"Duplicate submit not guarded");
      if (mode === "error") return {error:{message:"synthetic rejection"}};
      return {data:{session:{user:authUser}}};
    }}}
  });
  const evt = {preventDefault:()=>{prevented++;}};
  await api.handleLogin(evt);
  assert(!calls.some(call=>call[0]==="auth"),"Empty input reached Auth stub");
  $("loginEmail").value = authUser.email;
  $("loginPassword").value = "made-up-passphrase";
  await api.handleLogin(evt);
  assert(calls.some(call=>call[0]==="route" && call[1]===authUser.id));
  assert.equal(prevented,2);
  assert.equal($("loginBtn").disabled,false);
  mode = "error";
  calls.length = 0;
  await api.handleLogin(evt);
  assert(!calls.some(call=>call[0]==="route"),"Rejected sign-in was routed");
  assert.equal($("loginBtn").disabled,false);
});
await check("School/personal route decisions with synthetic, mocked server responses", async () => {
  async function route(data, desired = null, error = null) {
    const $ = nodes(), calls = [];
    const api = load(app, ["gcRouteSession"], {
      $, gcRouteCheck:0, gcRoutingUserId:null, gcRequestedArea:desired, currentUser:null,
      AbortController,setTimeout,clearTimeout,console,
      notify:()=>{}, switchAuthView:view=>calls.push(["view",view]),
      gcAuthMessage:(id,text,fail)=>calls.push(["message",fail]),
      gcSetProgressOwner:id=>calls.push(["progress-owner",id]),
      initUserSession:async()=>{calls.push(["legacy"]);},
      location:{replace:href=>calls.push(["link",href])},
      _supabase:{rpc:name=>{
        assert.equal(name,"gc_pilot_route");
        return {abortSignal:async()=>({data,error})};
      }}
    });
    const result = await api.gcRouteSession({user:authUser});
    return {result, $, calls};
  }
  const ordinary = await route("legacy");
  assert.equal(ordinary.result,"legacy");
  assert.equal(ordinary.$("gcSchoolAreaLink").hidden,true);
  const learner = await route("school");
  assert.equal(learner.result,"school");
  assert(learner.calls.some(call=>call[0]==="link" && call[1]==="./schulbereich.html"));
  assert(!learner.calls.some(call=>call[0]==="legacy"),"School-only session opened personal UI");
  assert.equal((await route("dual")).result,"school");
  assert.equal((await route("dual","persoenlich")).$("gcSchoolAreaLink").hidden,false);
  for (const unexpected of [await route("locked"),await route(null,null,{message:"offline"})]) {
    assert.equal(unexpected.result,null);
    assert(!unexpected.calls.some(call=>["legacy","link"].includes(call[0])),"Failed route should not fall back");
  }
  assert.match(school,/index\.html\?bereich=schule#loginView/);
});
await check("Learner results render with synthetic responses; trainer overview is role-gated", async () => {
  const $ = nodes(), calls = [];
  const title = "Synthetische Aufgabe <A>";
  const api = load(app, ["gcClearUnreadHomeworkFeedback","gcLoadUnreadHomeworkFeedback","gcCanShowTrainerReview","gcLoadTrainerReviewQueue"], {
    $, gcUnreadRequest:0,gcUnreadPage:1,gcNextRun:null,gcNextSource:()=>null,gcTrainerReviewRequest:0,gcTrainerReviewPage:1,currentUser:authUser,userRole:"user",
    gcFeedbackId:/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i,
    gcClearTrainerReviewQueue:()=>calls.push("clear-trainer"),
    document:{createElement:()=>new N()},
    _supabase:{rpc:async name=>{
      calls.push(name);
      assert.equal(name,"gc_my_unread_homework_feedback");
      return {data:{total:1,items:[{submission_id:fixtureIds.submission,material_id:fixtureIds.work,course_id:fixtureIds.course,title,course_name:"Nur Musterkurs"}]}};
    }}
  });
  $("learningHub").hidden = false;
  await api.gcLoadUnreadHomeworkFeedback();
  assert.equal($("gcUnreadFeedback").hidden,false);
  assert.equal($("gcUnreadError").hidden,true,"Unread feedback entered the UI error path");
  assert.equal($("gcUnreadCount").textContent,"1");
  assert.equal($("gcUnreadList").children[0].children[0].children[0].textContent,title);
  assert.equal($("gcUnreadFeedback").attributes["aria-busy"],"false");
  assert.equal(api.gcCanShowTrainerReview(),false);
  await api.gcLoadTrainerReviewQueue();
  assert.deepEqual(calls,["gc_my_unread_homework_feedback","clear-trainer"]);
  api.userRole = "trainer";
  assert.equal(api.gcCanShowTrainerReview(),true);
  api.userRole = "admin";
  assert.equal(api.gcCanShowTrainerReview(),true);
  api.currentUser = null;
  assert.equal(api.gcCanShowTrainerReview(),false);
});
await check("Opening a feedback card marks only the visible saved revision and focuses the card", async () => {
  const $ = nodes(), calls = [], button = new N(), feedback = new N();
  const item = {course_id:fixtureIds.course,material_id:fixtureIds.work,submission_id:fixtureIds.submission};
  $("learningHub").hidden = false;
  $("courseDetail").hidden = false;
  $("courseHomeworkList").querySelector = () => ({querySelector:()=>feedback});
  const api = load(app, ["gcOpenUnreadFeedback","gcCourseRequestIsCurrent","baFeedbackRecord"], {
    $, currentUser:authUser, activeCourseId:fixtureIds.course, gcCourseOpenGeneration:1, gcUnreadPage:1,
    gcFeedbackId:/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i,
    baHomeworkState:{courseId:fixtureIds.course,submissions:new Map([[fixtureIds.work,{
      id:fixtureIds.submission,review_feedback:{gc_learner_revision:fixtureIds.revision}
    }]])},
    openCourse:async (course, context)=>{
      assert.equal(course,fixtureIds.course);
      if(context) assert.equal(context.overview,"feedback");
    }, notify:()=>{},
    _supabase:{rpc:async (name,args)=>{calls.push([name,args.p_submission_id,args.p_feedback_revision]);return {data:true};}}
  });
  await api.gcOpenUnreadFeedback(item,button,authUser.id);
  assert.equal(feedback.focused,true);
  assert.equal(feedback.scrolled,true);
  assert.equal(button.disabled,false);
  assert.deepEqual(calls,[["gc_mark_homework_feedback_read",fixtureIds.submission,fixtureIds.revision]]);
  await api.gcOpenUnreadFeedback(item,button,"different-synthetic-user");
  assert.equal(calls.length,1,"Different user triggered read mark");
});
await check("Trainer-only file section and escaped learner feedback templates", () => {
  assert.match(app, /\$\{isTrainer\s*\?\s*[^}]*id="baTrainerFileSection"/);
  const api = load(app,["esc","baFeedbackRecord","baRenderHomeworkFeedback"], {Intl,Date});
  const rendered = api.baRenderHomeworkFeedback({review_feedback:[{
    feedback:"Text mit <em>Markup</em> und &", updated_at:"2026-01-01T10:00:00Z"
  }]});
  assert.match(rendered,/tabindex="-1"/);
  assert(rendered.includes("&lt;em&gt;Markup&lt;/em&gt;") && rendered.includes("&amp;"),"Feedback was not rendered as plain text");
});
await check("Public trainer demo remains navigation-only and labeled as sample", () => {
  assert.match(demo, /name="robots"\s+content="noindex,\s*nofollow"/);
  assert.match(demo, /Beispieldaten/i);
  assert.doesNotMatch(demo, /<(?:form|iframe|script)\b/i);
  assert.match(demo,/href="#ablauf"/);
  assert.match(demo,/\bid="ablauf"/);
  assert.match(demo,/href="mailto:/);
});
await check("Installable app shell, compact viewport and valid local icons", () => {
  const m = JSON.parse(manifest);
  assert.equal(new URL(m.start_url,stage).href,stage.href);
  assert.equal(new URL(m.scope,stage).href,stage.href);
  assert.equal(m.display,"standalone");
  assert(m.icons.some(item => item.sizes==="192x192" && item.type==="image/png"));
  assert.deepEqual([...icon.subarray(0,8)], [137,80,78,71,13,10,26,10]);
  const viewport = app.match(/<meta\s+name="viewport"[^>]*width=device-width[^>]*>/);
  assert(viewport, "Missing responsive viewport");
  assert.doesNotMatch(viewport[0], /user-scalable\s*=\s*(?:no|0)|maximum-scale\s*=\s*1(?:\.0+)?\b/i, "Mobile zoom disabled");
  assert.match(app,/@media\s*\(\s*max-width\s*:\s*520px/);
  assert(cssBlob.length>0);
});
await check("iPhone/Android hint, no repeat, and no hint in recovery or standalone", () => {
  const script = new Script(hint);
  function simulate({agent, standalone=false, search="", storage=new Map()}) {
    const $ = nodes(), ev = Object.create(null);
    script.runInNewContext({
      URL,URLSearchParams,
      document:{getElementById:$,querySelectorAll:()=>[]},
      navigator:{userAgent:agent,standalone},
      location:{href:stage.href+search,search},
      window:{
        matchMedia:()=>({matches:false}),
        addEventListener:(name,fn)=>{ev[name]=fn;},
        localStorage:{getItem:key=>storage.get(key),setItem:(key,v)=>storage.set(key,v)}
      }
    });
    return {hint:$("gcInstallHint"),ios:$("gcInstallIOS"),android:$("gcInstallAndroid")};
  }
  const storage=new Map();
  const iphone = simulate({agent:"iPhone",storage});
  assert.equal(iphone.hint.hidden,false);
  assert.equal(iphone.ios.hidden,false);
  assert.equal(iphone.android.hidden,true);
  assert.equal(simulate({agent:"iPhone",storage}).hint.hidden,true);
  assert.equal(simulate({agent:"iPhone",standalone:true}).hint.hidden,true);
  assert.equal(simulate({agent:"iPhone",search:"?auth=recovery"}).hint.hidden,true);
  const android = simulate({agent:"Android"});
  assert.equal(android.hint.hidden,false);
  assert.equal(android.android.hidden,false);
  assert.equal(android.ios.hidden,true);
});

await check("Next learning step: strict scoped evidence, priorities, and stale responses", () => {
  const valid = {
    open:{id:fixtureIds.work,course_id:fixtureIds.course,title:"A: offen",course_name:"Testkurs",due_date:null,state:"open"},
    overdue:{id:fixtureIds.work,course_id:fixtureIds.course,title:"B: überfällig",course_name:"Testkurs",due_date:null,state:"overdue"},
    revision:{id:fixtureIds.work,course_id:fixtureIds.course,title:"C: Überarbeitung",course_name:"Testkurs",due_date:null,state:"revision"},
    feedback:{submission_id:fixtureIds.submission,material_id:fixtureIds.work,course_id:fixtureIds.course,title:"D: Feedback",course_name:"Testkurs"}
  };
  const makeTasks = (...keys) => ({
    open:keys.filter(key=>key==="open").length,
    overdue:keys.filter(key=>key==="overdue").length,
    revision:keys.filter(key=>key==="revision").length,
    items:keys.map(key=>valid[key])
  });
  const noFeedback = {total:0,items:[]};
  const someFeedback = {total:1,items:[valid.feedback]};
  const $ = nodes();
  const api = load(app, ["gcNextIsCurrent","gcNextRender","gcNextStop","gcNextSource","gcNextState","gcNextResult"], {
    $, gcNextRun:null,currentUser:authUser,gcHomeworkDeadline:()=>"Frist",
    gcFeedbackId:/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
  });
  $("learningHub").hidden=false;
  function fresh() {
    const run = {owner:authUser.id,tasks:{state:"pending"},feedback:{state:"pending"},tokens:{tasks:0,feedback:0},choice:null};
    api.gcNextRun=run;
    api.gcNextRender(run);
    return run;
  }
  function apply(run, source, payload) {
    const token=api.gcNextSource(run,source);
    api.gcNextResult(run,source,token,payload);
  }
  for(const [keys,feedback,winner] of [
    [["revision","overdue","open"],someFeedback,"revision"],
    [["overdue","open"],someFeedback,"overdue"],
    [["open"],someFeedback,"feedback"],
    [["open"],noFeedback,"open"],
    [[],noFeedback,null]
  ]) {
    const run=fresh();
    apply(run,"tasks",makeTasks(...keys));
    assert.equal($("gcNextCandidate").hidden,true,"Source pending: do not show advice");
    assert.equal($("gcNextRetry").hidden,true);
    apply(run,"feedback",feedback);
    assert.equal(run.choice?.item.title ?? null,winner ? valid[winner].title : null);
    assert.equal($("gcNextCandidate").hidden,!winner);
    assert.equal($("gcNextRetry").hidden,true);
    assert.equal($("gcNextLearning").attributes["aria-busy"],"false");
    assert.equal($("gcNextItem").textContent,winner ? valid[winner].title : "");
  }
  for(const [tasks,feedback] of [
    [{...makeTasks("open"),revision:2},noFeedback],
    [makeTasks("open"),{...someFeedback,total:0}],
    [makeTasks("open","revision"),someFeedback],
    [makeTasks("open"),{total:1,items:[{...valid.feedback,submission_id:"invalid-id"}]}]
  ]) {
    const run=fresh();
    apply(run,"tasks",tasks);
    apply(run,"feedback",feedback);
    assert.equal($("gcNextRetry").hidden,false);
    assert.equal($("gcNextCandidate").hidden,true);
    assert.equal(run.choice,null);
  }
  const run=fresh(), older = api.gcNextSource(run,"tasks");
  const newer = api.gcNextSource(run,"tasks");
  api.gcNextResult(run,"tasks",newer,makeTasks("open"));
  api.gcNextResult(run,"tasks",older,makeTasks("revision"));
  apply(run,"feedback",noFeedback);
  assert.equal(run.choice?.item.title,valid.open.title,"Outdated response displaced the new one");
  api.gcNextStop();
  assert.equal($("gcNextLearning").hidden,true);
  assert.equal(api.gcNextRun,null);
});

const failures = results.filter(result=>!result.passed).length;
console.log((results.length-failures) + "/" + results.length + " checks passed (no real authentication or learner data).");
if(failures) process.exitCode = 1;
