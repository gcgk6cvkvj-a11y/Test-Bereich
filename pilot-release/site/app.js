document.addEventListener('DOMContentLoaded',()=>{
'use strict';
const app=document.querySelector('#app'), status=document.querySelector('#status');
const table=n=>'gc_pilot_'+n;
let d, user=null, schoolId=null, generation=0, loading=false;
const passwordStepKey='gc-pilot-password-step';
const operatorMode=new URLSearchParams(location.search).get('ansicht')==='schuluebersicht';
function passwordSessionId(session){
 // UI continuity only. Supabase authorizes password updates on the server.
 try{
  const payload=session.access_token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/');
  const id=JSON.parse(atob(payload)).session_id;
  return typeof id==='string' && id ? id : null;
 }catch{return null;}
}
function forgetPasswordStep(){try{sessionStorage.removeItem(passwordStepKey);}catch{}}
function rememberPasswordStep(session){
 forgetPasswordStep();
 const id=passwordSessionId(session);
 if(id && session?.user?.id)try{sessionStorage.setItem(passwordStepKey,JSON.stringify([session.user.id,id]));}catch{}
}
function resumePasswordStep(session){
 try{
  const step=JSON.parse(sessionStorage.getItem(passwordStepKey));
  const id=passwordSessionId(session);
  if(id && step?.[0]===session.user.id && step?.[1]===id)return true;
 }catch{}
 forgetPasswordStep();
 return false;
}
const roles={school_admin:'Schulverwaltung',trainer:'Ausbilder',learner:'Teilnehmer'};
function el(tag,props,...children){
 const node=document.createElement(tag);
 for(const [k,v] of Object.entries(props||{})){if(k==='class')node.className=v;else node.setAttribute(k,String(v));}
 for(const child of children.flat(Infinity)){if(child!=null)node.append(child instanceof Node?child:document.createTextNode(String(child)));}
 return node;
}
const p=(s,cl='')=>el('p',{class:cl},s), button=(label,cls='')=>el('button',{type:'button',class:cls},label);
const date=s=>new Date(s).toLocaleString('de-DE',{dateStyle:'medium',timeStyle:'short'});
const msg=(s='',error=false)=>{status.textContent=s;status.classList.toggle('error',error);};
function field(label,name,tag='input',props={},items=[]){
 return el('label',null,label,el(tag,{name,...props},...items));
}
function section(title,...parts){return el('section',{class:'card'},el('h2',null,title),...parts);}
function option(v,t){return el('option',{value:v},t);}
function form(label,parts,handler){
 const submit=el('button',{type:'submit'},label), f=el('form',null,...parts,submit);
 f.addEventListener('submit',async e=>{
  e.preventDefault(); if(submit.disabled||loading)return;
  submit.disabled=true;const org=schoolId;msg();
  try{await handler(new FormData(f),org);}catch(error){
   if(schoolId===org)msg(error instanceof Error?error.message:'Das hat nicht geklappt. Bitte erneut versuchen.',true);
  }finally{submit.disabled=false;}
 });
 return f;
}
async function need(result,note='Daten konnten nicht geladen werden.'){
 const {data,error}=await result;if(error)throw new Error(note);return data;
}
function toggleBusy(v){app.setAttribute('aria-busy',String(v));loading=v;}
function authView(){
 schoolId=null;user=null;++generation;toggleBusy(false);
 app.replaceChildren(section('Anmelden',p(operatorMode?'Melde dich mit deinem persönlichen Betreiberkonto an.':'Benutze dein persönliches Schulkonto. Eine öffentliche Registrierung gibt es nicht.','muted'),
 form('Anmelden',[field('E-Mail-Adresse','email','input',{type:'email',autocomplete:'username',required:true}),field('Passwort','password','input',{type:'password',autocomplete:'current-password',required:true})],async f=>{
  const result=await d.auth.signInWithPassword({email:String(f.get('email')).trim(),password:String(f.get('password'))});
  if(result.error||!result.data.user)throw new Error('Anmeldung fehlgeschlagen. Prüfe E-Mail und Passwort deines Kontos.');
  forgetPasswordStep();user=result.data.user;await home();
 }), switchAuth("Einladungscode eingeben",()=>codeView("invite")), switchAuth("Passwort vergessen?",()=>resetView())));
}

function switchAuth(label,fn){
 const b=button(label,'outline');b.addEventListener('click',()=>{msg();fn();});return b;
}
function resetView(address=''){
 app.replaceChildren(section('Passwort zurücksetzen',p('Gib deine E-Mail-Adresse ein. Falls für sie ein Konto besteht, erhältst du einen Code.','muted'),
 form('Code anfordern',[field('E-Mail-Adresse','email','input',{type:'email',value:address,autocomplete:'username',required:true})],async f=>{
   const email=String(f.get('email')).trim();
   // Keep the result identical even when the mail service rejects a recipient.
   try{await d.auth.resetPasswordForEmail(email);}catch{}
   codeView('recovery',email);
   msg('Wenn ein Code ankommt, gib ihn hier ein. Ohne E-Mail kannst du es erneut versuchen.');
 }),switchAuth('Zurück zur Anmeldung',authView)));
}
function codeView(kind,email=''){
 const inviting=kind==='invite';
 app.replaceChildren(section(inviting?'Einladung annehmen':'Bestätigungscode eingeben',
 p(inviting?'Nutze die E-Mail-Adresse und den Code aus deiner persönlichen Einladung.':'Trage deine E-Mail-Adresse und den Code aus der Rücksetzmail ein.','muted'),
 inviting?p('Fehlt die E-Mail oder ist der Code abgelaufen? Bitte deine Ansprechperson für den Schulpiloten um Hilfe.','muted'):null,
 form('Code bestätigen',[
  field('E-Mail-Adresse','email','input',{type:'email',value:email,autocomplete:'username',required:true}),
  field('Code','token','input',{type:'text',inputmode:'numeric',autocomplete:'one-time-code',pattern:'[0-9]{6,8}',required:true})
 ],async f=>{
  const result=await d.auth.verifyOtp({email:String(f.get('email')).trim(),token:String(f.get('token')).trim(),type:kind});
  if(result.error||!result.data.user)throw new Error('Der Code ist ungültig oder abgelaufen. Bitte prüfe ihn oder lass dir einen neuen schicken.');
  user=result.data.user;rememberPasswordStep(result.data.session);passwordView();
 }),!inviting?switchAuth('Code erneut anfordern',()=>resetView(app.querySelector('[name="email"]').value)):null,
 switchAuth('Zurück zur Anmeldung',authView)));
}
function passwordView(){
 app.replaceChildren(section('Passwort festlegen',p('Wähle ein neues, einzigartiges Passwort mit mindestens 12 Zeichen.','muted'),
 form('Passwort speichern',[
  field('Neues Passwort','pass','input',{type:'password',minlength:12,autocomplete:'new-password',required:true}),
  field('Passwort wiederholen','repeat','input',{type:'password',minlength:12,autocomplete:'new-password',required:true})
 ],async f=>{
  const password=String(f.get('pass'));
  if(password!==String(f.get('repeat')))throw new Error('Die Passwörter stimmen nicht überein.');
  const result=await d.auth.updateUser({password});
  if(result.error)throw new Error('Passwort wurde nicht gespeichert. Wähle ein anderes Passwort und versuche es erneut.');
  forgetPasswordStep();await home(null,'Passwort gespeichert.');
 }),logoutButton()));
}

function logoutButton(){
 const b=button('Abmelden','outline');b.addEventListener('click',async ()=>{
  if(b.disabled)return;b.disabled=true;
  const r=await d.auth.signOut({scope:'local'});
  if(r.error){msg('Abmeldung fehlgeschlagen. Bitte erneut probieren.',true);b.disabled=false;return;}
  forgetPasswordStep();msg('Abgemeldet.');authView();
 });return b;
}
function operatorRefresh(){
 const b=button('Übersicht aktualisieren','outline');
 b.addEventListener('click',()=>operatorHome());
 return b;
}
function schoolDay(value){
 const iso=typeof value==='string' && /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
 return iso?iso[3]+'.'+iso[2]+'.'+iso[1]:null;
}
async function operatorHome(){
 const ident=++generation; schoolId=null; toggleBusy(true); msg();
 app.replaceChildren(section('Schulübersicht',p('Übersicht wird geladen …','muted')));
 try{
  const {data,error}=await d.rpc('gc_pilot_operator_school_overview');
  if(ident!==generation)return;
  if(error?.code==='42501'){
   app.replaceChildren(section('Keine Betreiberfreigabe',p('Dieses Konto darf keine schulübergreifende Übersicht sehen.','muted'),logoutButton()));
   return;
  }
  if(error||!Array.isArray(data))throw new Error('Die Schulübersicht konnte nicht geladen werden.');
  const cards=data.map(s=>{
   const day=schoolDay(s.last_day);
   return el('article',null,el('h3',null,s.title),
    el('span',{class:'chip'},s.active_recently===true?'Aktiv in den letzten 14 Tagen':day?'Seit 14 Tagen nicht aktiv':'Noch keine Lernaktivität'),
    p('Kurse: '+s.courses), p(day?'Letzte Lernaktivität: '+day:'Noch keine Zuweisung, Abgabe oder Rückmeldung.','muted'));
  });
  app.replaceChildren(section('Schulübersicht',p('Gezählt werden Aufgabenzuweisungen, Abgaben und Rückmeldungen. Eine Anmeldung allein zählt nicht. Es werden keine Schülernamen, Antworten oder Kommentare angezeigt.','muted'),
    el('div',{class:'row'},operatorRefresh(),logoutButton()), ...(cards.length?cards:[p('Noch keine Schulen eingerichtet.','muted')])));
 }catch(e){if(ident===generation){msg(e.message,true);app.replaceChildren(section('Schulübersicht',operatorRefresh(),logoutButton()));}}
 finally{if(ident===generation)toggleBusy(false);}
}
async function home(preferred=null,feedback=''){
 if(operatorMode)return operatorHome();
 const ident=++generation;msg(feedback);toggleBusy(true);
 app.replaceChildren(p('Schulen werden geladen …','muted'));
 try{
  const [schools,members]=await Promise.all([
   need(d.from(table('schools')).select('id,title').order('title')),
   need(d.from(table('memberships')).select('school_id,role,display_label').eq('user_id',user.id))
  ]);
  if(ident!==generation)return;
  const mySchools=schools.map(s=>({...s,member:members.find(m=>m.school_id===s.id)})).filter(s=>s.member);
  if(!mySchools.length){schoolId=null;app.replaceChildren(section('Keiner Schule zugeordnet',
    p('Dieses Konto hat noch keine Freigabe für einen Schulbereich. Die Zuordnung wird für den Pilot eingerichtet.','muted'),logoutButton()));return;}
  schoolId=mySchools.some(s=>s.id===preferred)?preferred:mySchools[0].id;
  const select=el('select',{id:'school-choice',name:'school-choice'},...mySchools.map(s=>option(s.id,s.title)));
  select.value=schoolId;const content=el('div',{id:'school-content'});
  app.replaceChildren(section('Meine Schule',el('div',{class:'row'},el('label',{for:'school-choice'},'Schule auswählen',select),logoutButton())),content);
  select.addEventListener('change',()=>loadSchool(mySchools.find(s=>s.id===select.value),content));
  await loadSchool(mySchools.find(s=>s.id===schoolId),content,feedback);
 }catch(e){if(ident===generation){msg(e.message,true);app.replaceChildren(section('Schulbereich nicht verfügbar',buttonReload(),logoutButton()));}}
 finally{if(ident===generation)toggleBusy(false);}
}
function buttonReload(){const b=button('Erneut laden','outline');b.addEventListener('click',()=>home(schoolId));return b;}
function ordered(t,columns,school,order='created_at'){return d.from(table(t)).select(columns).eq('school_id',school).order(order);}
async function loadSchool(s,content,feedback=''){
 if(!s)return;schoolId=s.id;const ident=++generation;toggleBusy(true);msg(feedback);
 content.replaceChildren(p('Schulbereich wird geladen …','muted'));
 const staff=s.member.role!=='learner';
 try{
  const [courses,assignments,submissions,reviews,files,roster]=await Promise.all([
   need(ordered('courses','id,title',s.id)),need(ordered('assignments','id,course_id,title,instructions,learner_id,created_at',s.id)),
   need(ordered('submissions','id,assignment_id,course_id,learner_id,response,created_at',s.id)),
   need(ordered('feedback','submission_id,decision,feedback,created_at',s.id)),
   need(ordered('attachments','submission_id,filename',s.id,'submission_id')),
   staff?need(ordered('memberships','user_id,display_label,role',s.id,'display_label').eq('role','learner')):[]
  ]);
  if(ident!==generation)return;
  const overview=section(s.title,el('span',{class:'chip'},roles[s.member.role]),p(staff?
   'Lege einen Kurs an und weise eine Aufgabe zu. Antworten und Rückmeldungen bleiben in diesem Schulbereich.':'Hier findest du deine Aufgaben und Rückmeldungen von deinen Ausbildern.','muted'));
  if(s.member.role==='school_admin'){
   const exp=button('Schuldaten exportieren','outline');exp.addEventListener('click',()=>exportSchool(s,exp));overview.append(exp);
   overview.append(el('small',{class:'muted'},'Nur für die Schulverwaltung: Schul-Pilotdaten als JSON, einschließlich gespeicherter Anhänge.'));
  }
  const courseCards=courses.map(c=>{
   const tasks=assignments.filter(a=>a.course_id===c.id);
   return section(c.title,...(tasks.length?tasks.map(a=>taskCard(s,a,submissions.filter(k=>k.assignment_id===a.id),reviews,files,roster)):
    [p('In diesem Kurs sind noch keine Aufgaben zugewiesen.','muted')]));
  });
  const staffForms=staff?el('div',{class:'layout'},section('Kurs anlegen',form('Kurs erstellen',[field('Kurstitel','title','input',{maxlength:140,required:true})],async(f,org)=>{
   await need(d.from(table('courses')).insert({school_id:org,title:String(f.get('title')).trim()}),'Kurs konnte nicht erstellt werden.');
   if(schoolId===org)await home(org,'Kurs erstellt.');
  })),section('Aufgabe zuweisen',courses.length&&roster.length? form('Aufgabe zuweisen',[
   field('Kurs','course','select',{required:true},courses.map(c=>option(c.id,c.title))),
   field('Teilnehmer','learner','select',{required:true},roster.map(m=>option(m.user_id,m.display_label))),
   field('Titel','title','input',{maxlength:140,required:true}),field('Arbeitsauftrag','instructions','textarea',{maxlength:6000,required:true})
  ],async(f,org)=>{
   await need(d.from(table('assignments')).insert({school_id:org,course_id:f.get('course'),learner_id:f.get('learner'),title:String(f.get('title')).trim(),instructions:String(f.get('instructions')).trim()}),'Aufgabe konnte nicht zugewiesen werden.');
   if(schoolId===org)await home(org,'Aufgabe zugewiesen.');
  }):p('Dazu brauchst du einen Kurs und ein zugeordnetes Teilnehmerkonto.','muted'))):null;
  content.replaceChildren(overview,...courseCards,staffForms||(!courseCards.length?p('Dir wurden noch keine Aufgaben zugewiesen.','muted'):null)||'');
 }catch(e){if(ident===generation){msg(e.message,true);content.replaceChildren(buttonReload());}}
 finally{if(ident===generation)toggleBusy(false);}
}
function taskCard(s,a,subs,reviews,files,roster){
 const learner=s.member.role==='learner', rosterName=roster.find(m=>m.user_id===a.learner_id)?.display_label;
 const last=subs.at(-1), lastReview=last&&reviews.find(r=>r.submission_id===last.id);
 const history=subs.map(sub=>{
  const review=reviews.find(r=>r.submission_id===sub.id), file=files.find(f=>f.submission_id===sub.id);
  const stack=[p('Eingereicht am '+date(sub.created_at),'muted'),p(sub.response,'break')];
  if(file){const b=button('Datei herunterladen: '+file.filename,'outline');b.addEventListener('click',()=>getFile(s,sub,b));stack.push(b);}
  if(review)stack.push(el('h4',null,review.decision==='accepted'?'Angenommen':'Überarbeitung erbeten'),p(review.feedback,'break'));
  else if(!learner)stack.push(el('details',null,el('summary',null,'Privates Feedback geben'),form('Feedback speichern',[
   field('Status','decision','select',{required:true},[option('accepted','Angenommen'),option('revision','Überarbeitung erbeten')]),
   field('Rückmeldung','feedback','textarea',{required:true,maxlength:8000})],async(f,org)=>{
    await need(d.from(table('feedback')).insert({school_id:org,course_id:a.course_id,submission_id:sub.id,decision:f.get('decision'),feedback:String(f.get('feedback')).trim()}),'Feedback konnte nicht gespeichert werden.');
    if(schoolId===org)await home(org,'Privates Feedback gespeichert.');
   })));
  else stack.push(p('Feedback steht noch aus.','muted'));
  return el('article',null,...stack);
 });
 const entry=learner&&(!last||lastReview?.decision==='revision')?el('details',null,el('summary',null,last?'Überarbeitete Antwort einreichen':'Antwort einreichen'),form('Antwort abgeben',[
   field('Deine Antwort','response','textarea',{maxlength:8000,required:true}),
   field('Testdatei (PDF oder TXT, optional, max. 1 MB)','file','input',{type:'file',accept:'.pdf,.txt'})],
   async(f,org)=>{
    const upload=f.get('file'), selected=upload instanceof File&&upload.name;let bytes=null,filename=null;
    if(selected){
      if(!/\.(pdf|txt)$/i.test(upload.name)||upload.size<1||upload.size>1048576||upload.name.length>120)throw new Error('Wähle eine PDF- oder TXT-Datei bis 1 MB mit einem Dateinamen bis 120 Zeichen.');
      filename=upload.name;bytes=hexEncode(new Uint8Array(await upload.arrayBuffer()));
    }
    await need(d.rpc('gc_pilot_submit',{p_school:org,p_course:a.course_id,p_assignment:a.id,p_response:String(f.get('response')).trim(),p_filename:filename,p_payload:bytes}),'Antwort konnte nicht abgegeben werden. Prüfe Text und Datei.');
    if(schoolId===org)await home(org,'Antwort abgegeben.');
   })):null;
 return el('article',null,el('h3',null,a.title),rosterName?p('Zugewiesen an '+rosterName,'muted'):null,p(a.instructions,'break'),...history,entry);
}
const hexChars=Array.from({length:256},(_,i)=>i.toString(16).padStart(2,'0'));
function hexEncode(bytes){return '\\x'+Array.from(bytes,b=>hexChars[b]).join('');}
function hexDecode(t){
 if(typeof t!=='string'||!t.startsWith('\\x')||t.length%2)throw new Error('Dateiformat nicht lesbar.');
 const data=new Uint8Array((t.length-2)/2);for(let i=0;i<data.length;i++)data[i]=parseInt(t.slice(2+2*i,4+2*i),16);return data;
}
function download(name,data,type='application/octet-stream'){
 const url=URL.createObjectURL(new Blob([data],{type})),a=el('a',{href:url,download:name});
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
async function getFile(s,sub,b){
 b.disabled=true;msg();const org=schoolId;
 try{
  const f=await need(d.from(table('attachments')).select('filename,payload').eq('school_id',s.id).eq('submission_id',sub.id).single(),'Datei nicht verfügbar.');
  if(schoolId===org)download(f.filename,hexDecode(f.payload));
 }catch(e){if(schoolId===org)msg(e.message,true);}finally{b.disabled=false;}
}
async function collect(t,cols,school,sort) {
 const result=[];
 for(let i=0;i<1000;i+=100){
  const next=await need(ordered(t,cols,school,sort).range(i,i+99),'Export fehlgeschlagen.');
  result.push(...next);if(next.length<100)return result;
 }
 const next=await need(ordered(t,cols,school,sort).range(1000,1000),'Export fehlgeschlagen.');
 if(next.length)throw new Error('Für diesen Umfang ist ein betreuter Export nötig.');
 return result;
}
async function exportSchool(s,b){
 b.disabled=true;msg();
 try{
  const [members,courses,assignments,submissions,feedback,attachments]=await Promise.all([
   collect('memberships','user_id,display_label,role',s.id,'user_id'),
   collect('courses','*',s.id,'id'),collect('assignments','*',s.id,'id'),
   collect('submissions','*',s.id,'id'),collect('feedback','*',s.id,'submission_id'),
   collect('attachments','submission_id,course_id,filename',s.id,'submission_id')
  ]);
  if(attachments.length>20)throw new Error('Für mehr als 20 Dateien ist ein betreuter Export nötig.');
  const files=[];
  for(const a of attachments){
   if(schoolId!==s.id)return;
   const data=await need(d.from(table('attachments')).select('payload').eq('school_id',s.id).eq('submission_id',a.submission_id).single(),'Export fehlgeschlagen.');
   files.push({...a,encoding:'hex',content:data.payload.slice(2)});
  }
  if(schoolId===s.id){
   const report={format:'gleis-campus-schulpilot/v1',generated_at:new Date().toISOString(),school:{id:s.id,title:s.title},members,courses,assignments,submissions,feedback,files};
   download('gleis-campus-schulpilot-'+s.id+'.json',JSON.stringify(report,null,2),'application/json;charset=utf-8');msg('Schul-Pilotdaten exportiert.');
  }
 }catch(e){if(schoolId===s.id)msg(e.message,true);}finally{b.disabled=false;}
}
function configAllowed(config){
 try{
  if(!config || location.origin!==config.siteOrigin || !/^sb_publishable_[A-Za-z0-9_-]+$/.test(config.publishableKey))return false;
  const site=new URL(config.siteOrigin), api=new URL(config.supabaseUrl);
  const dns=name=>/^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/.test(name);
  const forbidden=name=>/(^|\.)(gleiscampus\.de|github\.io)$/.test(name) ||
     /^(ssvlryttjoeywtzzhnrw|iefvluyvbiusrbccoaju|qfitlansvvbspwutcjgh)\.supabase\.co$/.test(name);
  if([site,api].some(u=>u.protocol!=="https:"||u.port||!dns(u.hostname)||forbidden(u.hostname))
     ||api.origin!==config.supabaseUrl||api.origin===site.origin||/(^|\.)supabase\.co$/.test(site.hostname))return false;
  const mode=config.backendMode??"managed";
  if(mode==="managed")return /^[a-z0-9]{20}\.supabase\.co$/.test(api.hostname);
  return mode==="self-hosted"&&!/(^|\.)supabase\.co$/.test(api.hostname);
 }catch{return false;}
}
(async()=>{
 const config=globalThis.GLEIS_CAMPUS_PILOT_CONFIG;
 if(!configAllowed(config)){
   msg('Diese Pilotumgebung ist noch nicht freigegeben.',true);app.replaceChildren();return;
 }
 if(!window.supabase?.createClient){msg('Die Anmeldung konnte nicht geladen werden. Bitte lade die Seite neu.',true);app.replaceChildren();return;}
 d=window.supabase.createClient(config.supabaseUrl,config.publishableKey,{auth:{storageKey:'gc-isolated-pilot-'+new URL(config.supabaseUrl).hostname,detectSessionInUrl:false}});
 d.auth.onAuthStateChange(event=>{if(event==='SIGNED_OUT'){forgetPasswordStep();authView();}});
 const {data}=await d.auth.getSession();
 const session=data?.session;
 if(session?.user){user=session.user;if(resumePasswordStep(session))passwordView();else await home();}
 else{forgetPasswordStep();authView();}
})().catch(()=>{msg('Anmeldung nicht verfügbar. Bitte lade die Seite neu.',true);app.replaceChildren();});
});