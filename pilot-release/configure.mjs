import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const [destination, ...unknown] = process.argv.slice(2);
if (!destination || unknown.length) throw new Error('Usage: node configure.mjs NEW_OUTPUT_DIRECTORY');
const src = fileURLToPath(new URL('./site/', import.meta.url));
const out = resolve(destination);

function exactOrigin(raw, label) {
 const u = new URL(raw);
 if (u.protocol!=='https:' || u.origin!==raw || u.port || !u.hostname.includes('.')) throw new Error(label+' must be an exact HTTPS origin, without a trailing slash.');
 return u;
}
const forbidden = hostname => /(^|\.)(gleiscampus\.de|github\.io)$/.test(hostname) ||
 /^(ssvlryttjoeywtzzhnrw|iefvluyvbiusrbccoaju|qfitlansvvbspwutcjgh)\.supabase\.co$/.test(hostname);
const dnsName = name => /^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/.test(name);
const site = exactOrigin(process.env.GC_PILOT_ORIGIN, 'GC_PILOT_ORIGIN');
if (!dnsName(site.hostname) || forbidden(site.hostname) || /(^|\.)supabase\.co$/.test(site.hostname)) throw new Error('Use an independent pilot hostname outside existing projects and GitHub Pages.');
const backend = exactOrigin(process.env.GC_PILOT_SUPABASE_URL, 'GC_PILOT_SUPABASE_URL');
const backendMode = process.env.GC_PILOT_BACKEND_MODE || 'managed';
if (!dnsName(backend.hostname) || forbidden(backend.hostname) || backend.origin===site.origin) throw new Error('The pilot needs a separate and freshly initialized API hostname.');
if (backendMode==='managed') {
 if (!/^[a-z0-9]{20}\.supabase\.co$/.test(backend.hostname)) throw new Error('Use a dedicated managed pilot project.');
} else if (backendMode==='self-hosted') {
 if (/(^|\.)supabase\.co$/.test(backend.hostname)) throw new Error('Use the separate self-hosted pilot API hostname, not a managed Supabase project.');
} else throw new Error('Choose a supported backend mode: managed or self-hosted.');
const key = process.env.GC_PILOT_PUBLISHABLE_KEY || '';
if (!/^sb_publishable_[A-Za-z0-9_-]+$/.test(key)) throw new Error('Only the new project’s publishable key is allowed.');
function legalPath(raw,label){
 const u=new URL(raw,site);
 if(!raw?.startsWith('/') || u.origin!==site.origin || u.pathname==='/' || u.search || u.hash || !/^\/[A-Za-z0-9/_.-]+$/.test(u.pathname)) throw new Error(label+' must be a same-origin path such as /datenschutz.html.');
 const filename=u.pathname.slice(1);
 if(filename.includes('..') || !filename.endsWith('.html')) throw new Error(label+' must point to a provided HTML file.');
 return [u.pathname,filename];
}
const [imprintPath,imprintFile]=legalPath(process.env.GC_PILOT_IMPRINT_PATH,'GC_PILOT_IMPRINT_PATH');
const [privacyPath,privacyFile]=legalPath(process.env.GC_PILOT_PRIVACY_PATH,'GC_PILOT_PRIVACY_PATH');
if(imprintFile===privacyFile || [imprintFile,privacyFile].includes('index.html')) throw new Error('Provide two distinct legal files.');
const legalRoot=resolve(process.env.GC_PILOT_LEGAL_DIR||'_missing_legal_directory_');
const [index,app,imprint,privacy]=await Promise.all([
 readFile(join(src,'index.html'),'utf8'),readFile(join(src,'app.js'),'utf8'),
 readFile(join(legalRoot,imprintFile),'utf8'),readFile(join(legalRoot,privacyFile),'utf8')
]);
if(!imprint.trim() || !privacy.trim()) throw new Error('Approved legal files must not be empty.');
const rendered=index.replace("connect-src 'none'",'connect-src '+backend.origin)
 .replace('</footer>',` · <a href="${imprintPath}">Impressum</a> · <a href="${privacyPath}">Datenschutz</a></footer>`);
if(rendered===index || !rendered.includes('connect-src '+backend.origin)) throw new Error('Build failed to pin the API origin.');
const config={siteOrigin:site.origin,supabaseUrl:backend.origin,publishableKey:key,backendMode};
const headers=`/*
  Content-Security-Policy: frame-ancestors 'none'
  Referrer-Policy: no-referrer
  X-Content-Type-Options: nosniff
  X-Robots-Tag: noindex, nofollow
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Cache-Control: no-store
`;
await mkdir(out); // intentionally rejects existing destinations
const files={'index.html':rendered,'app.js':app,'pilot-config.js':'globalThis.GLEIS_CAMPUS_PILOT_CONFIG = Object.freeze('+JSON.stringify(config)+');\n','_headers':headers,[imprintFile]:imprint,[privacyFile]:privacy};
for(const [name,value] of Object.entries(files)){
 const target=join(out,name);
 if(name.includes('/')) await mkdir(resolve(target,'..'),{recursive:true});
 await writeFile(target,value,{flag:'wx'});
}
console.log('Pilot bundle built. No hosting or Supabase changes were made.');
