/* Owner-only visual review of responses captured from real disposable PG.
   Only the presentation is served; no business API/network requests or real identity. */
(() => {
  const allowed = ['owner','accountant','rep'];
  const chosen = new URLSearchParams(location.search).get('role') || 'owner';
  const role=allowed.includes(chosen)?chosen:'owner';
  const realFetch=window.fetch.bind(window);
  const data=realFetch('/review-data/'+role+'.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('بيانات المعاينة غير متوفرة');return r.json()});
  let signedIn=true;
  const reply=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
  const feedback=(msg)=>{const node=document.getElementById('review-feedback');if(node)node.textContent=msg;};
  const responseFor=(map,path)=>{
    if(map[path])return map[path];
    const u=new URL(path,location.origin);
    // Normalize query parameter order only; do not invent responses.
    u.searchParams.sort();
    for(const [key,value] of Object.entries(map)){
      const candidate=new URL(key,location.origin);candidate.searchParams.sort();
      if(candidate.pathname+candidate.search===u.pathname+u.search)return value;
    }
    return null;
  };
  window.fetch=async(input,init={})=>{
    const url=new URL(typeof input==='string'||input instanceof URL?String(input):input.url,location.href);
    if(url.origin!==location.origin)return reply({error:'review_external_disabled'},403);
    const method=(init.method||(input instanceof Request?input.method:'GET')).toUpperCase();
    const pathname=url.pathname;
    const api=pathname.startsWith('/api/v1/')||pathname==='/readyz';
    if(!api){if(method!=='GET'&&method!=='HEAD')return reply({error:'review_read_only'},403);return realFetch(input,init);}
    if(pathname==='/api/v1/logout'&&method==='POST'){signedIn=false;return reply({});}
    if(method!=='GET'){
      feedback('الحفظ غير متاح في نسخة المعاينة. لم يتم تسجيل أي حركة.');
      return reply({error:'review_read_only'},403);
    }
    if(!signedIn&&pathname.startsWith('/api/v1/'))return reply({error:'login_required'},401);
    const fixture=await data;
    let entry=responseFor(fixture.responses,pathname+url.search);
    if(!entry&&url.search && fixture.date){
      // Translate today's default date filters to the dated visual capture.
      const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Africa/Cairo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
      const delta=(Date.parse(fixture.date)-Date.parse(today))/86400000;
      if(Number.isFinite(delta)){
        const shifted=(pathname+url.search).replace(/\d{4}-\d{2}-\d{2}/g,s=>new Date(Date.parse(s)+delta*86400000).toISOString().slice(0,10));
        entry=responseFor(fixture.responses,shifted);
      }
    }
    if(entry)return reply(entry.body,entry.status);
    feedback('هذه القراءة التفصيلية لم تُلتقط في المعاينة الحالية.');
    return reply({error:'review_not_captured'},503);
  };
  const strip=document.getElementById('review-strip');
  if(strip){for(const a of strip.querySelectorAll('nav a'))if(new URL(a.href).searchParams.get('role')===role)a.setAttribute('aria-current','page');}
})();
