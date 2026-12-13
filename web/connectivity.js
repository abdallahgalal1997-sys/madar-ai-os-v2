/* Checkpoint 08: scoped polling and state reconciliation; never claims write sync. */
(function () {
  function canonical(value) {
    if (Array.isArray(value)) return value.map(canonical);
    if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));
    return value;
  }
  function same(a,b) { return JSON.stringify(canonical(a))===JSON.stringify(canonical(b)); }
  function reconcile(scope, prior, next) {
    if (!next || next.account!==scope.account || next.role!==scope.role || !same(next.access,scope.access)) return {invalid:true};
    if(!['owner_snapshot','staff_snapshot'].includes(next.scope)) return {invalid:false,changed:false,revisions:null,counts:null};
    if (!next.revisions || (next.scope==='owner_snapshot'&&!next.counts) || typeof next.revisions.all!=='string') throw Error('invalid_live_state');
    return {invalid:false,changed:!!prior && !same(prior,next.revisions),revisions:next.revisions,counts:next.counts||null};
  }
  if (typeof module==='object' && module.exports) { module.exports={reconcile}; return; }
  const indicator=document.getElementById('madar-connectivity');
  const strip=document.getElementById('madar-live-summary');
  if(!indicator||!strip)return;
  let scope=null, generation=0, controller=null, timer=null, last=null, lastLive=null, revisions=null, stale=false, busy=false, failures=0, stripKey=null;
  function clearSummary(){stripKey=null;strip.hidden=true;strip.replaceChildren();}
  function render(state,detail='') {
    indicator.dataset.connection=state;
    const device=navigator.onLine?'الجهاز: الشبكة متاحة':'الجهاز: غير متصل';
    const time=last?`آخر فحص ناجح للخادم: ${last.toLocaleTimeString('ar-EG')}`:'لم ينجح فحص الخادم بعد';
    const snapshot=lastLive?`آخر قراءة حية: ${lastLive.toLocaleTimeString('ar-EG')}`:'';
    indicator.textContent=[state,device,time,snapshot,detail].filter(Boolean).join(' · ');
  }
  function summary(counts){
    if(!counts&&!stale){clearSummary();return;}
    const key=JSON.stringify([counts,stale]);if(stripKey===key)return;stripKey=key;
    const label=document.createElement('span');label.textContent=counts?`قراءة حية · العملاء: ${counts.customers} · بنود الطلبات: ${counts.order_lines} · الأصناف: ${counts.products}`:'تغيرت بيانات نطاق عملك.';
    const nodes=[label];
    if(stale){const msg=document.createElement('span');msg.textContent='تغيرت بيانات الشركة. حدّث مساحة العمل بعد إنهاء أي إدخال مفتوح.';nodes.push(msg);
      const btn=document.createElement('button');btn.type='button';btn.className='secondary';btn.textContent='تحديث مساحة العمل';btn.onclick=()=>scope?.refresh();nodes.push(btn);}
    strip.replaceChildren(...nodes);strip.hidden=false;
  }
  async function get(path, signal){
    const r=await fetch(path,{cache:'no-store',credentials:'same-origin',redirect:'error',signal});
    if(!r.ok){const e=Error('http_'+r.status);e.status=r.status;throw e;}
    return r.json();
  }
  function schedule(){clearTimeout(timer);if(!document.hidden&&navigator.onLine)timer=setTimeout(check,Math.min(60000,10000*2**Math.min(failures,3)));}
  async function check(){
    if(busy||document.hidden)return;
    if(!navigator.onLine){clearSummary();render('OFFLINE','الخادم: غير متاح');return;}
    const stamp=generation, active=scope;busy=true;let reached=false;
    const c=new AbortController();controller=c;const timeout=setTimeout(()=>c.abort(),7000);
    try{
      const ready=await get('/readyz',c.signal);
      if(stamp!==generation)return;
      if(ready.status!=='ready')throw Error('not_ready');
      last=new Date();reached=true;
      if(!active){failures=0;render('ONLINE','الخادم متاح؛ لا توجد مساحة عمل مراقبة');return;}
      render('SYNCING','جارٍ التحقق من قراءة البيانات؛ لا يعني مزامنة الكتابة');
      const next=await get('/api/v1/companies/'+active.company+'/live-state',c.signal);
      if(stamp!==generation||!navigator.onLine)return;
      const update=reconcile(active,revisions,next);
      if(update.invalid){setScope(null);active.invalidate();return;}
      revisions=update.revisions;lastLive=new Date();failures=0;
      // The main workspace is not an atomic subscriber; mark it stale rather than
      // silently destroy unsaved forms. Only the dedicated read projection updates.
      stale=stale||update.changed;
      summary(update.counts);
      if(update.changed)active.onChange?.();
      render('ONLINE',update.revisions?'تمت قراءة الحالة المصرح بها؛ مزامنة الكتابة غير معتمدة':'تم التحقق من صلاحية الحساب؛ لا تتوفر قراءة أحداث لهذا الدور');
    }catch(e){
      if(stamp!==generation)return;
      clearSummary();failures++;
      if(active&&[401,403,404].includes(e.status)){setScope(null);active.invalidate();return;}
      render(reached&&navigator.onLine?'SYNC ERROR':'OFFLINE','تعذر التحقق من الحالة الحالية؛ إعادة المحاولة تلقائيًا');
    }finally{
      clearTimeout(timeout);
      if(stamp===generation){busy=false;controller=null;schedule();}
    }
  }
  function setScope(next){generation++;controller?.abort();clearTimeout(timer);scope=next;busy=false;controller=null;lastLive=null;revisions=next?.baseline||null;stale=false;failures=0;clearSummary();check();}
  window.MadarLive={setScope};
  window.addEventListener('online',()=>check());
  window.addEventListener('offline',()=>{generation++;controller?.abort();busy=false;clearTimeout(timer);clearSummary();render('OFFLINE','الخادم: غير متاح');});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)check();else clearTimeout(timer);});
  check();
})();
