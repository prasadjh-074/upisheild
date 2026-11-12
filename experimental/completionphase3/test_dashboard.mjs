import vm from 'node:vm';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
const code=await fs.readFile(new URL('../../internal/api/static/app.js',import.meta.url),'utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function harness(failures=0) {
 const nodes=new Map();const make=()=>({textContent:'',className:'',hidden:false,children:[],append(...a){this.children.push(...a)},appendChild(a){this.children.push(a)},prepend(a){this.children.unshift(a)},replaceChildren(){this.children=[]},removeChild(a){this.children.splice(this.children.indexOf(a),1)},get lastElementChild(){return this.children.at(-1)}});
 const get=id=>{if(!nodes.has(id))nodes.set(id,make());return nodes.get(id)};
 const timers=[],sources=[];let remaining=failures;
 const snapshot={flags:[{id:1,account_id:'42',expires_at:new Date(Date.now()+3600000).toISOString(),amount:1,reason_codes:['RULE']}],cursor:'epoch:1'};
 class Source {constructor(url){this.url=url;this.handlers={};this.closed=false;sources.push(this)}addEventListener(n,fn){this.handlers[n]=fn}close(){this.closed=true}}
 const context={document:{getElementById:get,createElement:make},window:{setTimeout(fn){timers.push(fn)},setInterval(){}},EventSource:Source,fetch:async url=>{
  if(url==='/health')return{ok:true,json:async()=>({store:'redis',automated_actions_allowed:false})};
  if(remaining-->0)throw Error('offline');return{ok:true,json:async()=>snapshot};
 }};vm.runInNewContext(code,context);return{get,timers,sources,snapshot,setFailures(n){remaining=n}};
}
const h=harness();await tick();assert.equal(h.get('session-count').textContent,0);assert.equal(h.get('candidate-list').children.length,1);
const s=h.sources[0];const msg={data:JSON.stringify({flag:{...h.snapshot.flags[0],id:2}}),lastEventId:'epoch:2'};s.handlers.flag(msg);s.handlers.flag(msg);assert.equal(h.get('session-count').textContent,1);assert.equal(h.get('candidate-list').children.length,2);
s.onerror();assert.equal(s.closed,false);assert.equal(h.sources.length,1);
h.setFailures(2);s.handlers.reset();await tick();assert.equal(h.timers.length,1);h.timers.shift()();await tick();assert.equal(h.timers.length,1);h.timers.shift()();await tick();assert.equal(h.sources.length,2);assert.equal(h.get('session-count').textContent,1);
const offline=harness(1);await tick();offline.sources[0].onopen();await tick();assert.equal(offline.sources[0].closed,true);assert.equal(offline.sources.length,2);
console.log('PASS: initial snapshot is not a session event; duplicate suppression; native retry retained; repeated snapshot failures retry; counter preserved on reset; offline bootstrap resynchronizes (6 checks).');
