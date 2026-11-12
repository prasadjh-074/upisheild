"""Live reliability checks. Only the phase3 test-owned Redis26390 is restarted."""
import json,time,subprocess,http.client,urllib.request,urllib.error
from pathlib import Path
O=Path('reports/final_completion/phase3');W=O/'work';BASE='http://127.0.0.1:28090';SHORT='http://127.0.0.1:28091'
def req(base,path,body=None):
 r=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(r,timeout=30) as f:return f.status,json.loads(f.read())
 except urllib.error.HTTPError as e:return e.code,e.read().decode()
def post(base,a,**kwargs):return req(base,'/api/flags',dict(account_id=str(a),event_timestamp=1700000000,detection_timestamp=1700000000,amount=19500,reason_codes=['FANIN_3','FANOUT_3','PASSTHRU_96','HOLD_45M'],**kwargs))
def redis(p,*args):return subprocess.check_output(['/opt/homebrew/bin/redis-cli','-p',str(p),'--raw',*args],text=True).strip()
def connect(port,after):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=3);c.request('GET','/events',headers={'Last-Event-ID':after});r=c.getresponse();return c,r
def event(r):
 data={}
 while True:
  raw=r.readline()
  if not raw:raise RuntimeError('unexpected SSE EOF')
  line=raw.decode().rstrip('\r\n')
  if not line:
   if 'data' in data:return data
   continue
  if ': ' in line:
   k,v=line.split(': ',1);data[k]=v

def main():
 report={'environment':'test-owned loopback services; no full-data live claim','started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
 # Actual TTL decrease, new-event refresh, and absence from recent after expiry.
 _,a=post(SHORT,993001);key='upishield:candidates:account:993001';t1=int(redis(26390,'PTTL',key));time.sleep(.35);t2=int(redis(26390,'PTTL',key));_,a2=post(SHORT,993001);t3=int(redis(26390,'PTTL',key))
 time.sleep(1.2);post(SHORT,993002);time.sleep(.9)
 risk=req(SHORT,'/risk/993001')[1];recent=req(SHORT,'/api/flags?limit=100')[1];assert not risk['flagged'] and all(f['account_id']!='993001' for f in recent['flags'])
 assert t2<t1 and t3>t2 and 1900<t3<=2000
 report['compressed_ttl']={'configured_ms':2000,'initial_pttl_ms':t1,'counted_down_pttl_ms':t2,'refreshed_pttl_ms':t3,'lookup_after_expiry':risk,'recent_after_expiry':recent,'pass':True}
 _,first=post(BASE,993003);key='upishield:candidates:account:993003';t1=int(redis(26389,'PTTL',key));time.sleep(.2);t2=int(redis(26389,'PTTL',key));post(BASE,993003);t3=int(redis(26389,'PTTL',key));assert t2<t1 and t3>t2
 report['default_ttl']={'initial_pttl_ms':t1,'counted_down_pttl_ms':t2,'refreshed_pttl_ms':t3,'pass':86399000<t3<=86400000,'natural_24h_expiration_tested':False}
 # One wire ID, two missed events, ordered replay, and cursor excludes duplicates.
 cursor=req(BASE,'/api/flags')[1]['cursor'];c,r=connect(28090,cursor);_,one=post(BASE,993010);e1=event(r);c.close()
 _,two=post(BASE,993011);_,three=post(BASE,993012);c,r=connect(28090,e1['id']);e2=event(r);e3=event(r);c.close()
 assert [json.loads(e['data'])['flag']['id'] for e in [e2,e3]]==[two['flag']['id'],three['flag']['id']]
 c,r=connect(28090,e3['id']);_,four=post(BASE,993013);e4=event(r);c.close();assert json.loads(e4['data'])['flag']['id']==four['flag']['id']
 (O/'sse_reconnect_capture.txt').write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k,v in e.items()) for e in [e1,e2,e3,e4])+'\n')
 report['SSE_reconnect']={'pass':True,'protocol_ids':[e['id'] for e in [e1,e2,e3,e4]],'missed_ids_replayed':[two['flag']['id'],three['flag']['id']],'duplicate_replayed':False,'capture':'sse_reconnect_capture.txt'}
 old=e1['id']
 for i in range(1002):assert post(BASE,994000+i)[0]==202
 c,r=connect(28090,old);gap=event(r);c.close();assert gap['event']=='reset' and json.loads(gap['data'])['reason']=='replay_window_expired'
 report['replay_window_expiration']={'pass':True,'posted_to_exceed_1000_retention':1002,'response':gap}
 # Failure, bounded memory, restart, recovery without changing C's lifetime.
 owned=json.loads((W/'owned_processes.json').read_text());original=next(x for x in reversed(owned) if x['kind']=='redis' and x['port']==26390)
 assert redis(26390,'INFO','server').find('process_id:'+str(original['pid']))>=0
 redis(26390,'SHUTDOWN','NOSAVE');started=time.perf_counter();health=req(SHORT,'/health')[1];fallrisk=req(SHORT,'/risk/993001')[1];status,fresh=post(SHORT,993020);expiry=fresh['flag']['expires_at'];assert health['store']=='memory' and not fallrisk['flagged'] and status==202
 f=(W/'redis_26390_recovered.txt').open('w');p=subprocess.Popen(original['args'],stdout=f,stderr=f,start_new_session=True);owned.append(dict(kind='redis',port=26390,pid=p.pid,args=original['args']));(W/'owned_processes.json').write_text(json.dumps(owned,indent=2))
 deadline=time.monotonic()+5
 while time.monotonic()<deadline:
  health2=req(SHORT,'/health')[1]
  if health2['store']=='redis':break
  time.sleep(.05)
 assert health2['store']=='redis';recent=req(SHORT,'/api/flags')[1];match=[x for x in recent['flags'] if x['account_id']=='993020'];assert match and match[0]['expires_at']==expiry and match[0]['id']==fresh['flag']['id']
 time.sleep(2.05);assert req(SHORT,'/risk/993020')[1]['flagged'] is False;assert all(x['account_id']!='993020' for x in req(SHORT,'/api/flags')[1]['flags'])
 report['runtime_failure_recovery']={'pass':True,'fallback_health':health,'expired_on_fallback':fallrisk,'fallback_candidate':fresh['flag'],'recovered_health':health2,'recovered_candidate':match[0],'total_transition_seconds_before_expiry_wait':time.perf_counter()-started-2.05,'no_lifetime_extension':True,'expired_after_recovery':True}
 invalid=[]
 for field,value in [('decision','block'),('release_status','approved')]:
  status,response=post(BASE,993030,**{field:value});assert status in [400,403];invalid.append(dict(field=field,status=status,response=response))
 report['safety_rejections']=invalid;report['health_final']=req(BASE,'/health')[1];assert report['health_final']['dropped_events']==0
 (O/'live_reliability_evidence.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
