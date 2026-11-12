import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {Presentation,PresentationFile} from '@oai/artifact-tool';
const root=path.resolve(path.dirname(new URL(import.meta.url).pathname),'../..');
const out=path.join(root,'reports/final_completion/submission');
const build=path.join(root,'reports/final_completion/phase3/work/deck_delivery_build');
const skill='/Users/prasadhemadri99/.codex/plugins/cache/openai-primary-runtime/presentations/26.1111.10930/skills/presentations';
const python='/Users/prasadhemadri99/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3';
const evidence=JSON.parse(await fs.readFile(path.join(out,'verification_evidence.json'),'utf8'));
const m6=JSON.parse(await fs.readFile(path.join(out,'streaming_vs_batch.json'),'utf8'));
await fs.mkdir(build,{recursive:true});
const p=Presentation.create({slideSize:{width:1280,height:720}});
function txt(s,value,x,y,w,h,size=24,bold=false,color='#172B4D'){
 const z=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 z.text=value;z.text.style={fontFamily:'Arial',fontSize:size,bold,color,wrap:'square'};return z;
}
function rect(s,x,y,w,h,fill='#EAF1F7'){return s.shapes.add({geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{fill:'#94A3B8',width:1}})}
function base(title){const s=p.slides.add();s.background.fill='#FFFFFF';txt(s,title,64,42,1152,72,36,true);return s}
function note(s,content){s.speakerNotes.text=content}
function foot(s,n,t='Manual review only · No automated financial actions'){txt(s,t,64,674,1100,24,15,false,'#526277');txt(s,String(n),1185,674,40,24,15,false,'#526277')}
function para(s,t,y,size=24,color='#263B53'){return txt(s,t,64,y,1140,95,size,false,color)}
function table(s,values,x,y,w,h,colWidths){
 const t=s.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width:w,height:h,values,columnWidths:colWidths});
 t.cells.block({row:0,column:0,rowCount:values.length,columnCount:values[0].length}).assign({textStyle:{fontFamily:'Arial',fontSize:22,color:'#172B4D'},margins:{left:14,right:10,top:12,bottom:12}});
 t.borders.assign({fill:'#CCD6E0',width:1,style:'solid'});
 for(let r=0;r<values.length;r++)for(let c=0;c<values[0].length;c++){const ce=t.getCell(r,c);ce.fill=r===0?'#172B4D':r%2?'#F3F6F9':'#FFFFFF';if(r===0)ce.text.style={fontFamily:'Arial',fontSize:22,bold:true,color:'#FFFFFF'}}
 return t;
}
{
 const s=p.slides.add();s.background.fill='#142D46';txt(s,'UPIShield',64,70,1140,100,66,true,'#FFFFFF');
 txt(s,'Temporal transaction graphs for explainable manual review',68,187,1080,110,34,false,'#DDEAF4');
 txt(s,'Final academic evaluation · 12 November 2026',68,330,1100,46,24,false,'#DDEAF4');
 txt(s,'Dr. Ambedkar Institute of Technology\nInformation Science and Engineering · ISM606 · 2025–26',68,413,1120,80,23,false,'#FFFFFF');
 txt(s,'Prasad Jagadish Hemadri 1DA24IS074   |   Rida Fatima 1DA24IS083\nShibi Skandhan 1DA24IS089   |   Guide Dr. Girija S',68,526,1120,80,22,false,'#DDEAF4');
 txt(s,'Academic prototype · Human decisions remain final',68,653,1120,32,21,true,'#B5F2D6');
 note(s,'Institutional details follow the original UPIShield_Synopsis.pdf. Academic year2025–26 is intentionally preserved. This is not a production-readiness claim. Sources: corrected synopsis and final_technical_report.md.');
}
{
 const s=base('A causal pipeline with a human decision at the end');
 const nodes=[['Ordered replay','Timestamp and source row',64,180],['Graph and rules','24h state; bounded paths',470,180],['Backpressure','256-item async queue',876,180],['Human review','Dashboard: 100 active cards',64,390],['SSE replay','1,000 events or 24h',470,390],['API and Redis','Absolute TTL; bounded mirror',876,390]];
 for(const [a,b,x,y] of nodes){rect(s,x,y,340,110);txt(s,a,x+16,y+14,308,36,27,true);txt(s,b,x+16,y+62,310,40,21)}
 for(const [t,x,y] of [['→',418,211],['→',824,211],['↓',1020,320],['←',824,421],['←',418,421]])txt(s,t,x,y,45,50,35,true);
 para(s,'Full corrected currency core is verified offline. Its live path is verified on an engineering fixture only.',548,22);
 foot(s,2);note(s,'Sources: architecture.svg; Phase1 currency verification; Phase3 currency_live_fixture.txt. Existing cleaned live replayer has no currency provenance; do not imply it is equivalent to the raw-ledger corrected adapter. Frozen148-input experiment is not promoted into12-input serving.');
}
{
 const s=base('The worked example distinguishes holding from delay');
 table(s,[['Activity','Time UTC','Amount INR'],['Three incoming credits','10:00 · 10:20 · 10:45','60,000 total'],['Three outgoing transfers','11:05 · 11:10 · 11:30','57,500 total'],['Final transfer and flag','11:30','19,500']],64,160,1152,280,[390,430,332]);
 txt(s,'45 minutes holding',64,470,540,44,30,true);txt(s,'90 minutes time-to-flag',654,470,560,44,30,true);
 txt(s,'Latest credit → final transfer\n57,500 ÷ 60,000 =95.83%',64,527,540,82,23);
 txt(s,'First relevant activity → candidate\nProcessing latency is a different clock',654,527,560,82,23);
 foot(s,3);note(s,'Real graph tests verify FANIN_3_6H, FANOUT_3, PASSTHRU_96, HOLD_45M. Legacy live demonstration uses FANIN_3,FANOUT_3,PASSTHRU_96,HOLD_45M and no ML score. The fixture is INR by construction; no synthetic fixture is counted as detection-accuracy evidence. Sources: currency_live_fixture.txt, dashboard_evidence.json, demo_guide.md.');
}
{
 const s=base('Streaming reduces availability delay but accuracy is weak');
 table(s,[['Mode','TTF median','TTF p90'],...['streaming','daily_batch','weekly_batch'].map(k=>[k.replace('_batch',''),`${m6[k].time_to_flag_median_seconds.toLocaleString('en-US')}s`,`${m6[k].time_to_flag_p90_seconds.toLocaleString('en-US')}s`])],64,160,1152,265,[450,351,351]);
 txt(s,'0.1482% precision   ·   5.0995% recall',64,465,1140,55,31,true,'#9C302A');
 para(s,'178,749 candidate records; 178,132 flagged transactions; 264 true-positive transactions. Same detectors and causal information in all modes.',538,22);
 foot(s,4);note(s,'Sources: streaming_vs_batch.json and.md; historical corrected Phase1 results reproduced in Phase2. TTF is conditional on176eligible detected accounts;6181censored of6357involved. Record precision266/178749 differs from transaction264/178132. Exposure maps are exact per payment currency and are simulated proxies, not proven loss. Batch compute is not inherently slower.');
}
{
 const s=base('Historical ML improvement is not independent validation');
 table(s,[['Model and evaluation','Precision','Recall','AP'],['Event-time v1 saved threshold','6.54%','0.56%','0.03273'],['Corrected frozen experiment\nHistorical examined test','66.89%','50.47%','0.553963']],64,158,1152,248,[552,200,200,200]);
 txt(s,'The frozen experiment is not promoted',64,450,1140,50,30,true,'#9C302A');
 para(s,'All 3,209 supplied joined pattern rows are ACH. The frozen model found no non-ACH positives at its threshold; unseen-pattern generalization is unverified.',520,24);
 foot(s,5);note(s,'Sources: reports/ml/phase4,phase5,phase6; Phase2 ml_integration_audit.md. Ordinary-period frozen precision53.33%,recall42.03%; threshold0.09536953007773108 unchanged. Experimental83raw/148encoded schema differs from legacy12input Go serving. Current phase does not retrain, tune or use reviewer outputs as labels. Historical results cannot be called fresh confirmation.');
}
{
 const s=base('System targets pass only within the measured scope');
 table(s,[['Measurement','Actual result','Scope'],['Core throughput','145,595–152,686 events/s','Full ledger; Phase2 evidence reused'],['Core peak RSS','1.664 GB','Core process; not combined live stack'],['Input-ready→SSE p99','263.958–403.871 ms','Three quiet default-queue fixtures'],['Redis lookup p99','0.155 ms; 0 errors','10,000 local hot-account requests']],64,154,1152,360,[350,390,412]);
 para(s,'Browser-render p99, combined full-stack memory and sustained full-data live traffic remain unverified.',550,24);
 foot(s,6);note(s,'Sources: benchmark_results.json/.md,riskbench.txt. CoreN5078345,3repetitions, maxRSS1663942656B. Fixtures each6600tx,1100candidates,100warmup,1000measured, queue256, oneHTTPworker, oneSSEreader. Lookup100warmup,sequential. SeparatePOST-toSSEp99.631ms excludesgraph. Initial earlier preoptimization contended burstp994353.888ms withzero losses is preserved, not hidden. Excludesbrowserpaint.');
}
{
 const s=base('Three reliability failures now have bounded recovery');
 table(s,[['Failure','Repair','Verification'],['Queue overflow','Producer backpressure\nGraceful drain and cancellation','3,300/3,300 accepted\n0 failed/rejected/dropped'],['Stale expiry and fallback','One absolute expiry\nRecovery preserves ID and deadline','Real 2s expiry/outage/restart\nNo stale resurrection'],['Missed SSE reconnect events','Epoch IDs +Last-Event-ID\nExplicit reset beyond retention','Two missed events replayed\nOrdered; no duplicate replay']],64,155,1152,332,[310,435,407]);
 para(s,'152 Go tests; 59 Python tests; 5 race-tested packages; 10 queue stress repetitions. No model or threshold changed.',535,25);
 foot(s,7);note(s,'Sources: reliability_repair_verification.md,live_reliability_evidence.json,go_tests.jsonl,race_tests.txt,stress_repetitions.txt. Guarantee is finite healthy bursts +cooperative shutdown, not durable crash recovery or exactly-once business requests. Memorymirror1000records, SSE1000events/24h perprocess. SingleAPIwriter perRedis prefix; no split-brain support. Natural 24h expiry and Compose remain untested. Protected442files unchanged;8approvedexisting source changes.');
}
{
 const s=base('One worked-example candidate arrives on the dashboard');
 const b=await fs.readFile(path.join(out,'dashboard_candidate.jpg'));
 s.images.add({blob:b,contentType:'image/jpeg',alt:'Actual Chrome capture: one session candidate,100 visible, account10003 source5 manual review only',fit:'contain',position:{left:64,top:136,width:1152,height:480}});
 txt(s,'Actual Chrome evidence: one new card; no duplicate card; no console errors. Model score is absent for this rule-only fixture.',64,626,1152,38,18);
 foot(s,8);note(s,'Sources: dashboard_candidate.jpg,dashboard_live.txt,dashboard_evidence.json,work/dashboard_demo_final/result.json. Screenshot is real, not a mockup. Other cards in view are explicitengineeringposts from sameisolated testservice, not modelaccuracy evidence. Timestamp2022ledger renderedIST; current API candidate creationwalltime2026 differs. No browser-render percentile measured.');
}
{
 const s=base('Ready for academic demonstration with explicit limitations');
 txt(s,'Verified',64,160,540,44,31,true,'#166344');
 txt(s,'Causal graph and bounded motifs\nIdentical streaming/daily/weekly evaluation\nDefault burst delivery and expiry recovery\nBounded SSE replay and live dashboard\nManual-review-only safeguards',64,226,545,265,26);
 txt(s,'Not established',674,160,540,44,31,true,'#9C302A');
 txt(s,'High-precision rule detection\nIndependent model generalization\nWithin-seconds laundering discovery\nFull-data live-stack and browser targets\nNatural 24h expiry and Docker Compose',674,226,545,265,26);
 txt(s,'Academic prototype—not production-ready',64,558,1152,56,34,true);
 foot(s,9);note(s,'Sources: requirements_traceability.md and final_technical_report.md.25requirements havePASS/FAIL/PARTIAL/UNVERIFIED scope. No training, financial enforcement, reviewer labels,pilot,deployment,push ormerge. Dedicatedlocalbranch commit only. Originalsynopsis and historical results preserved. Bibliography in correctedsynopsis has six primary references numberedonce.');
}
// Source notes preserve full context; numeric table claims are taken from evidence.
for(let i=0;i<p.slides.items.length;i++){
 const slide=p.slides.items[i];const png=await p.export({slide,format:'png',scale:1});await fs.writeFile(path.join(build,`slide-${i+1}.png`),new Uint8Array(await png.arrayBuffer()));
}
const candidatePath=path.join(build,'draft.pptx');await(await PresentationFile.exportPptx(p)).save(candidatePath);
const {finalizePresentation}=await import(pathToFileURL(path.join(skill,'container_tools/artifact_tool_utils.mjs')).href);
const final=path.join(out,'UPIShield_Final_Presentation.pptx');
await finalizePresentation({workspaceDir:root,candidatePath,finalPath:final,pythonExecutable:python,integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit',...[3,4,5,6,7].flatMap(n=>['--require-native-table-slide',String(n)])],explicitTotalSlideCount:9,requiredNativeTableOwnerSlides:[3,4,5,6,7],requiredNativeChartOwnerSlides:[],fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,receiptPath:path.join(build,'final_validation.json')});
console.log(final);
