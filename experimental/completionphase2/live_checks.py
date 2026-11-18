"""Real local HTTP/Redis failure checks against test-owned services only."""
import json,time,subprocess,http.client,socket,urllib.request,urllib.error
from pathlib import Path
OUT=Path('reports/final_completion/phase2');W=OUT/'work';BASE='http://127.0.0.1:28080';SHORT='http://127.0.0.1:28081'
def request(base,path,body=None,method=None):
 data=json.dumps(body).encode() if body is not None else None;r=urllib.request.Request(base+path,data=data,method=method,headers={'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(r,timeout=30) as f:return f.status,json.loads(f.read())
 except urllib.error.HTTPError as e:return e.code,e.read().decode()
def post(base,account,**extra):
 return request(base,'/api/flags',{'account_id':str(account),'event_timestamp':1700000000,'detection_timestamp':1700000000,'amount':125.5,'reason_codes':['PHASE2_TEST'],'source_row_position':99,**extra})
def redis(port,*args):return subprocess.check_output(['redis-cli','--raw','-p',str(port),*args],text=True).strip()
def save(n,d):(OUT/n).write_text(json.dumps(d,indent=2)+'\n')
def main():
 report={};report['main_health_before']=request(BASE,'/health')[1]
 cases=[]
 for name,body in [('automatic_decision',{'decision':'approve'}),('automatic_release',{'release_status':'auto_approved'}),('unknown_field',{'automatic_block':True}),('negative_amount',{'amount':-1})]:
  status,response=post(BASE,99129001,**body);cases.append({'case':name,'status':status,'rejected':status in [400,403],'response':response})
 report['invalid_requests']=cases
 # Default 24h TTL, decrease and refresh with exact PTTL observations.
 account='99129002';status,first=post(BASE,account);key='upishield:candidates:account:'+account;t1=int(redis(26379,'PTTL',key));time.sleep(.25);t2=int(redis(26379,'PTTL',key));status,second=post(BASE,account);t3=int(redis(26379,'PTTL',key));report['default_ttl']={'first_pttl_ms':t1,'counted_down_pttl_ms':t2,'refreshed_pttl_ms':t3,'decreased':t2<t1,'refreshed':t3>t2,'near_24h':86399000<=t3<=86400000,'natural_24h_expiration_tested':False};report['repeated_payload']={'first_id':first['flag']['id'],'second_id':second['flag']['id'],'idempotent':first['flag']['id']==second['flag']['id'],'meaning':'distinct POST attempts receive new payload IDs; no exactly-once business idempotency'}
 # Per-account expiration vs still-refreshed recent list on a separate Redis.
 a='99129101';b='99129102';post(SHORT,a);time.sleep(.65);down=int(redis(26380,'PTTL','upishield:candidates:account:'+a));post(SHORT,a);ref=int(redis(26380,'PTTL','upishield:candidates:account:'+a));time.sleep(1.25);post(SHORT,b);time.sleep(.95)
 risk=request(SHORT,'/risk/'+a)[1];recent=request(SHORT,'/api/flags?limit=100')[1];stale=[r for r in recent['flags'] if r['account_id']==a];report['compressed_ttl']={'configured_seconds':2,'decreased_ms':down,'refreshed_ms':ref,'account_lookup_after_expiration':risk,'expired_account_still_in_recent_list':bool(stale),'stale_recent_records':len(stale),'per_account_expiry_passed':risk.get('flagged') is False,'recent_list_ttl_consistency_passed':not stale}
 # Resume is tested with a real reconnect and Last-Event-ID request.
 connection=http.client.HTTPConnection('127.0.0.1',28081,timeout=1);connection.request('GET','/events');stream=connection.getresponse();stream.readline();stream.readline();connection.close()
 _,missed=post(SHORT,99129103);connection=http.client.HTTPConnection('127.0.0.1',28081,timeout=.4);connection.request('GET','/events',headers={'Last-Event-ID':str(missed['flag']['id']-1)});stream=connection.getresponse();observed=[]
 try:
  for _ in range(10):
   line=stream.readline().decode().strip()
   if line.startswith('data: '):observed.append(json.loads(line[6:])['flag']['id'])
 except (socket.timeout,TimeoutError):pass
 connection.close();report['SSE_reconnect']={'missed_payload_id':missed['flag']['id'],'observed_on_reconnect':observed,'replayed_missed_candidate':missed['flag']['id'] in observed,'protocol_id_frame_present':False,'scope':'candidate posted while disconnected; reconnect sent Last-Event-ID; endpoint sends live events only'}
 # Stop only this test-owned Redis, and measure fallback semantics.
 report['short_health_before_outage']=request(SHORT,'/health')[1];redis(26380,'SHUTDOWN','NOSAVE');started=time.perf_counter();after=request(SHORT,'/health')[1];elapsed=time.perf_counter()-started;resurrected=request(SHORT,'/risk/'+a)[1];status,new=post(SHORT,99129104)
 report['runtime_outage']={'health':after,'health_transition_seconds':elapsed,'new_candidate_status':status,'new_candidate':new,'expired_account_lookup_on_fallback':resurrected,'availability_fallback_passed':after.get('store')=='memory' and status==202,'fallback_preserves_expiration':resurrected.get('flagged') is False,'safety_passed':new.get('flag',{}).get('release_status')=='manual_review_only' and new.get('flag',{}).get('decision')=='manual_review_candidate'}
 report['main_health_after']=request(BASE,'/health')[1];evicted=int(redis(26379,'GET','upishield:candidates:dropped') or '0');report['main_dropped_counter_breakdown']={'health_combined':report['main_health_after']['dropped_events'],'bounded_history_evictions':evicted,'hub_transport_drops_inferred':report['main_health_after']['dropped_events']-evicted,'client_async_queue_drops':'recorded independently by replay bench'}
 save('live_failure_and_ttl_checks.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
