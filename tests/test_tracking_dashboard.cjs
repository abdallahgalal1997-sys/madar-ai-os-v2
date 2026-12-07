const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const script = fs.readFileSync(path.resolve(__dirname, '../web/app.js'), 'utf8');
const section = script.slice(script.indexOf('const trackingFixStates'), script.indexOf('function fieldworkPanel('));
const day = '2026-12-06';
const instant = Date.parse(day + 'T08:00:00Z');

function node(tag, props, ...children) {
  return {
    tag, ...props, isConnected:true, children:children.flat(Infinity),
    replaceChildren(...values) { this.children = values.flat(Infinity); },
    setAttribute(key,value) { this[key] = value; },
    focus() { this.focused = true; },
    getContext() {
      this.ink = {moves:0,beginPath(){},fillRect(){},moveTo(){this.moves++;},lineTo(){},
        stroke(){},arc(){},fill(){},fillText(){}};
      return this.ink;
    }
  };
}

function text(element) {
  if (typeof element === 'string') return element;
  return [element.textContent || '', ...element.children.map(text)].join(' ');
}

function find(element, tag, label) {
  if (typeof element !== 'object') return null;
  if (element.tag === tag && text(element).trim() === label) return element;
  for (const child of element.children) {
    const result = find(child,tag,label);
    if (result) return result;
  }
  return null;
}

function setup(api) {
  const context = vm.createContext({
    el:node, api, URLSearchParams, cairoDate:{format:()=>day},cairoTime:{format:date=>date.toISOString()},
    panel:(heading,...contents)=>node('section',{},heading,contents),
    table:(headers,records)=>node('table',{},headers,records),
    label:(label,element)=>node('label',{},label,element),
    input:(name,type,props)=>node('input',{name,type,...props}),
    select:(name,choices)=>node('select',{name,choices}),
    form:(controls,title,submit)=>node('form',{submit},controls,title),
    errorMessage:error=>error.message
  });
  vm.runInContext(section,context);
  return context;
}

function listing(page, id, fix_state) {
  return {page,as_of:instant,has_next:page === 1,items:[{
    id,rep_email:'rep@example.test',started_at:instant,ended_at:null,last_event_at:instant,
    last_event_received_at:instant,active:true,fix_state
  }]};
}

const drain = () => new Promise(resolve=>setImmediate(resolve));

test('owner dashboard loads on open, pages, and renders scoped analysis', async () => {
  const calls = [];
  const context = setup(async url => {
    calls.push(url);
    if (url.endsWith('/analysis')) {
      return {late_data_possible:true, activity_ms:{in_visit:120000},activity:[],
        visits:[{customer:'customer',site_label:'فرع العميل',arrival_at:instant,departure_at:instant+150000,
          duration_ms:120000,status:'automatically_verified'}],
        incidents:{tracking_gap:1},incident_examples:[{captured_at:instant,reason:'tracking_gap'}]};
    }
    const page = Number(new URL(url,'https://test.invalid').searchParams.get('page'));
    return listing(page,page === 1 ? 'first' : 'second',page === 1 ? 'recent' : 'stale');
  });
  const panel = context.trackingDashboard('/companies/example',[],[{id:'customer',name:'عميل تجريبي'}]);
  assert.equal(calls.length,0);
  panel.open = true;
  panel.ontoggle();
  await drain();
  assert.match(text(panel),/قراءة حديثة/);
  await find(panel,'button','التالي').onclick();
  assert.match(text(panel),/آخر قراءة قديمة/);
  await find(panel,'button','عرض التحليل').onclick();
  assert.equal(calls.at(-1),'/companies/example/location/sessions/second/analysis');
  assert.match(text(panel),/عميل تجريبي/);
  assert.match(text(panel),/فرع العميل/);
  assert.match(text(panel),/حضور جغرافي متحقق/);
  assert.match(text(panel),/انقطاع القراءات/);
});

test('switching filters ignores a session analysis still in flight', async () => {
  let finishAnalysis;
  const context = setup(async url => {
    if (url.endsWith('/analysis')) return new Promise(resolve=>{finishAnalysis = resolve;});
    return listing(1,'first','recent');
  });
  const panel = context.trackingDashboard('/companies/example',[],[]);
  panel.open = true;
  panel.ontoggle();
  await drain();
  const old = find(panel,'button','عرض التحليل').onclick();
  await panel.children.find(child=>child.tag === 'form').submit({from:day,to:day,rep:'',state:'active'});
  finishAnalysis({late_data_possible:false,activity_ms:{},activity:[],visits:[],incidents:{},incident_examples:[]});
  await old;
  assert.doesNotMatch(text(panel),/تحليل جلسة العمل/);
});

test('route loads on demand and keeps segments separate across the date line', async () => {
  const apiCalls = [];
  const segment = (longitudes, start) => longitudes.map((longitude,index) =>
    ({longitude,latitude:30,captured_at:start+index*30000}));
  const segments = [segment([179.99,-179.99],instant),segment([-179.98,-179.97],instant+600000)];
  const context = setup(async url => {
    apiCalls.push(url);
    return {segments,as_of:instant+660000,source_segments:2,source_points:4,displayed_points:4};
  });
  const projection = context.trackingRouteProjection(segments);
  assert.ok(Math.abs(projection[0][1].x - projection[0][0].x) < 0.03);
  const panel = context.trackingRoutePanel('/companies/example/location/sessions/id/route');
  assert.equal(apiCalls.length,0);
  panel.open = true;
  panel.ontoggle();
  await drain();
  assert.equal(apiCalls.length,1);
  const content = panel.children.at(-1);
  const map = content.children.find(child => child.tag === 'div').children[0];
  assert.equal(map.tag,'canvas');
  const gridLines = 21 + 12;
  assert.equal(map.ink.moves,gridLines + 2);
  await find(panel,'button','تحديث المسار').onclick();
  assert.equal(apiCalls.length,2);
});
