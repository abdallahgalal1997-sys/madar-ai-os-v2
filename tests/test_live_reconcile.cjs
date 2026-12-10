const {test}=require('node:test');const assert=require('node:assert/strict');
const {reconcile}=require('../web/connectivity.js');
const scope={account:'a',role:'owner',access:{version:1,modules:{analytics:true,procurement:true}}};
const response={...scope,scope:'owner_snapshot',revisions:{all:'one',orders:'a'},counts:{customers:1,order_lines:2,products:3}};
test('initial and duplicate snapshots do not invalidate; recovered change does',()=>{
 assert.equal(reconcile(scope,null,response).changed,false);
 assert.equal(reconcile(scope,response.revisions,response).changed,false);
 assert.equal(reconcile(scope,response.revisions,{...response,revisions:{all:'two',orders:'b'}}).changed,true);
});
test('account role and policy changes discard snapshot',()=>{
 for(const update of [{account:'b'},{role:'rep'},{access:{...scope.access,version:2}}])assert.equal(reconcile(scope,null,{...response,...update}).invalid,true);
});
test('access only and reordered keys are safe',()=>{
 const out=reconcile(scope,response.revisions,{...response,access:{modules:{procurement:true,analytics:true},version:1},scope:'access_only'});
 assert.equal(out.invalid,false);assert.equal(out.counts,null);assert.equal(out.revisions,null);
});
