
const assert=require("node:assert/strict"),path=require("node:path"),url=require("node:url"),vm=require("node:vm");
const fs=require('node:fs');
const originalBuild=fs.readFileSync(path.join(__dirname,'../configure.mjs'),'utf8'),
 siteIndex=fs.readFileSync(path.join(__dirname,'../site/index.html'),'utf8'),
 app=fs.readFileSync(path.join(__dirname,'../site/app.js'),'utf8');
const site="https://gleis-pilot.test-host.de";
const allow={GC_PILOT_ORIGIN:site,GC_PILOT_SUPABASE_URL:"https://aaaaaaaaaaaaaaaaaaaa.supabase.co",GC_PILOT_PUBLISHABLE_KEY:"sb_publishable_fake_only",GC_PILOT_IMPRINT_PATH:"/impressum.html",GC_PILOT_PRIVACY_PATH:"/datenschutz.html",GC_PILOT_LEGAL_DIR:"/approved"};
async function build(env){
 const written={};
 const AsyncFunction=Object.getPrototypeOf(async()=>{}).constructor;
 const run=new AsyncFunction("process","readFile","mkdir","writeFile","join","resolve","fileURLToPath","console",
  originalBuild.replace(/^import .*?;\n/gm,"").replace("import.meta.url","'file:///release/configure.mjs'"));
 await run({argv:["node","configure.mjs","/new-out"],env},async(p)=>p.endsWith("/site/index.html")?siteIndex:p.endsWith("/site/app.js")?app:"<p>SYNTHETIC LEGAL FIXTURE</p>",
  async()=>{},async(p,v)=>{written[p]=v},path.join,path.resolve,url.fileURLToPath,{log(){}});
 return written;
}
class Node {
 constructor(tag,text){this.tagName=tag;this.text=text||'';this.attrs={};this.children=[];this.handlers={};this.classList={toggle(){}};}
 setAttribute(k,v){this.attrs[k]=v;} append(...ch){this.children.push(...ch);}
 replaceChildren(...ch){this.children=ch;} addEventListener(k,f){this.handlers[k]=f;}
 get textContent(){return this.text+this.children.map(c=>typeof c==="string"?c:c.textContent).join("");}
 set textContent(value){this.text=value;this.children=[];}
}
const find=(root,pred)=>pred(root)?root:root.children.find(c=>c instanceof Node&&find(c,pred))&&find(root.children.find(c=>c instanceof Node&&find(c,pred)),pred);
function simulate(config,host=site){
 const appNode=new Node("app"), status=new Node("status"), calls=[], events=[];
 const user={id:"fake-user"};
 const auth={getSession:async()=>({data:{session:null}}),onAuthStateChange(){},
  verifyOtp:async args=>{calls.push(["verify",args]);return {data:{user}};},
  updateUser:async args=>{calls.push(["update",args]);return {data:{user}};},
  resetPasswordForEmail:async email=>{calls.push(["reset",email]);return {data:{}};},
  signInWithPassword:async args=>{calls.push(["login",args]);return {data:{user}};}
 };
 const doc={querySelector:s=>s==="#app"?appNode:status,createElement:t=>new Node(t),createTextNode:t=>new Node("text",t),addEventListener:(k,fn)=>events.push(fn)};
 const mocks={Node,URL,document:doc,location:new URL(host),GLEIS_CAMPUS_PILOT_CONFIG:config,
  window:{supabase:{createClient:(...args)=>{calls.push(["client",args[0]]);return {auth,from(table){
   return {select(){return this;},order:async()=>({data:[]}),eq:async()=>({data:[]})};
  }};}}},
  FormData:class {constructor(f){this.f=f;}get(k){return this.f.fixture[k];}}};
 vm.runInNewContext(app,mocks);events[0]();
 const pause=()=>new Promise(r=>setImmediate(r));
 return {appNode,status,calls,pause,click:async label=>{find(appNode,n=>n.tagName==="button"&&n.textContent===label).handlers.click();await pause();},
  submit:async values=>{const f=find(appNode,n=>n.tagName==="form");f.fixture=values;await f.handlers.submit({preventDefault(){}});await pause();}};
}
(async()=>{
 const built=await build(allow);
 assert.match(built["/new-out/index.html"],/connect-src https:\/\/aaaaaaaaaaaaaaaaaaaa\.supabase\.co/);
 assert.match(built["/new-out/index.html"],/impressum\.html/);assert.match(built["/new-out/_headers"],/frame-ancestors 'none'/);
 for(const env of [
  {...allow,GC_PILOT_SUPABASE_URL:"https://ssvlryttjoeywtzzhnrw.supabase.co"},
  {...allow,GC_PILOT_SUPABASE_URL:"https://iefvluyvbiusrbccoaju.supabase.co"},
  {...allow,GC_PILOT_PUBLISHABLE_KEY:"sb_secret_SYNTHETIC"},
  {...allow,GC_PILOT_ORIGIN:"https://x.github.io"},
  {...allow,GC_PILOT_ORIGIN:"https://gleiscampus.de"},
  {...allow,GC_PILOT_PRIVACY_PATH:"//wrong.invalid/datenschutz.html"}]) await assert.rejects(build(env));
 const self="https://api.pilot-separated.invalid";
 const selfenv={...allow,GC_PILOT_BACKEND_MODE:"self-hosted",GC_PILOT_SUPABASE_URL:self};
 const selfbuild=await build(selfenv);
 assert.match(selfbuild["/new-out/index.html"],/connect-src https:\/\/api\.pilot-separated\.invalid/);
 assert.match(selfbuild["/new-out/pilot-config.js"],/"backendMode":"self-hosted"/);
 for(const env of [
  {...selfenv,GC_PILOT_SUPABASE_URL:"https://qfitlansvvbspwutcjgh.supabase.co"},
  {...selfenv,GC_PILOT_SUPABASE_URL:"https://api.gleiscampus.de"},
  {...selfenv,GC_PILOT_SUPABASE_URL:site},
  {...selfenv,GC_PILOT_SUPABASE_URL:"https://127.0.0.1"},
  {...selfenv,GC_PILOT_SUPABASE_URL:self+"/rest/v1"},
  {...selfenv,GC_PILOT_SUPABASE_URL:self+":9443"},
  {...selfenv,GC_PILOT_BACKEND_MODE:"invalid"},
  {...allow,GC_PILOT_SUPABASE_URL:self}
 ]) await assert.rejects(build(env));
 const cfg={siteOrigin:site,supabaseUrl:allow.GC_PILOT_SUPABASE_URL,publishableKey:allow.GC_PILOT_PUBLISHABLE_KEY};
 const selfcfg={...cfg,supabaseUrl:self,backendMode:"self-hosted"};
 const selfRuntime=simulate(selfcfg);await selfRuntime.pause();
 assert.deepEqual(selfRuntime.calls[0],["client",self]);
 for(const x of [
  {...selfcfg,supabaseUrl:"https://qfitlansvvbspwutcjgh.supabase.co"},
  {...selfcfg,supabaseUrl:"https://api.gleiscampus.de"},
  {...selfcfg,supabaseUrl:site},
  {...selfcfg,supabaseUrl:"https://127.0.0.1"},
  {...selfcfg,supabaseUrl:self+"/rest/v1"},
  {...selfcfg,backendMode:"invalid"}
 ]) {
  const blocked=simulate(x);await blocked.pause();
  assert.equal(blocked.calls.length,0);
 }
 for(const [x,origin] of [[null,site],[cfg,"https://wrong.test-host.de"],[{...cfg,supabaseUrl:"https://iefvluyvbiusrbccoaju.supabase.co"},site]]){
  const sim=simulate(x,origin);await sim.pause();assert.equal(sim.calls.length,0);assert.match(sim.status.textContent,/nicht freigegeben/);
 }
 const inv=simulate(cfg);await inv.pause();
 await inv.click("Einladungscode eingeben");await inv.submit({email:"dummy@sample.invalid",token:"123456"});
 assert.equal(inv.calls.at(-1)[1].type,"invite");assert.match(inv.appNode.textContent,/Passwort festlegen/);
 await inv.submit({pass:"long-test-password",repeat:"other-password"});assert.match(inv.status.textContent,/stimmen nicht/);
 await inv.submit({pass:"long-test-password",repeat:"long-test-password"});assert.match(inv.appNode.textContent,/Keiner Schule zugeordnet/);
 const rec=simulate(cfg);await rec.pause();await rec.click("Passwort vergessen?");await rec.submit({email:"dummy@sample.invalid"});
 assert.deepEqual(rec.calls.at(-1),["reset","dummy@sample.invalid"]);
 await rec.submit({email:"dummy@sample.invalid",token:"456789"});assert.equal(rec.calls.at(-1)[1].type,"recovery");
 const sign=simulate(cfg);await sign.pause();await sign.submit({email:"dummy@sample.invalid",password:"long-test-password"});
 assert.match(sign.appNode.textContent,/Keiner Schule zugeordnet/);
 console.log("OK: build origin/key restrictions, no request when unconfigured, invite/recovery/password UI handler, ordinary login with no membership, school view closed. Mock SDK + DOM, no hosted Auth or mail submitted.");
})().catch(e=>{console.error(e);process.exitCode=1;});
