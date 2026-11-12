import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=path.resolve(path.dirname(new URL(import.meta.url).pathname),'../..');
const out=path.join(root,'reports/final_completion/ml_precision_research');
const build=path.join(root,'experimental/mlprecision/.build/appendix');
const runtime='/Users/prasadhemadri99/.cache/codex-runtimes/codex-primary-runtime/dependencies';
const {Presentation,PresentationFile}=await import(pathToFileURL(path.join(runtime,'node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs')).href).catch(async()=>await import('@oai/artifact-tool'));
const skill='/Users/prasadhemadri99/.codex/plugins/cache/openai-primary-runtime/presentations/26.1111.10930/skills/presentations';
await fs.mkdir(build,{recursive:true});
const data=JSON.parse(await fs.readFile(path.join(out,'all_results.json'),'utf8'));
const p=Presentation.create({slideSize:{width:1280,height:720}});
function text(s,t,y,size=25,bold=false,color='#173047',x=64,w=1152,h=92){let z=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});z.text=t;z.text.style={fontFamily:'Arial',fontSize:size,bold,color,wrap:'square'};return z}
function base(title,n){let s=p.slides.add();s.background.fill='#FFFFFF';text(s,title,42,36,true);text(s,`Research appendix · 12 November 2026 · Manual review only                                       ${n} / 4`,674,17,false,'#526277',64,1152,28);return s}
function tab(s,rows,y,h,widths){let t=s.tables.add({rows:rows.length,columns:rows[0].length,left:64,top:y,width:1152,height:h,values:rows,columnWidths:widths});t.cells.block({row:0,column:0,rowCount:rows.length,columnCount:rows[0].length}).assign({textStyle:{fontFamily:'Arial',fontSize:23,color:'#173047'},margins:{left:14,right:12,top:14,bottom:14}});t.borders.assign({fill:'#CDD7DF',width:1,style:'solid'});for(let r=0;r<rows.length;r++)for(let c=0;c<rows[0].length;c++){let ce=t.getCell(r,c);ce.fill=r===0?'#173047':r%2?'#F1F5F8':'#FFFFFF';if(r===0)ce.text.style={fontFamily:'Arial',fontSize:23,bold:true,color:'#FFFFFF'}}}
function pct(n){return(100*n).toFixed(2)+'%'}
{
 let s=base('Why graph rules need better prioritization',1);
 text(s,'0.1482% precision · 5.0995% recall',154,43,true,'#9C302A');
 text(s,'Broad graph patterns also occur in legitimate transfers.\nAt very low laundering prevalence, false alarms dominate.',249,29,false,'#173047',64,1152,110);
 text(s,'We tested four LightGBM candidates using corrected causal features,\n15 added graph signals, and validation-only model selection.',404,27,false,'#173047',64,1152,105);
 text(s,'Labels evaluate transactions. Scores prioritize sender events.\nConnected review cases have no independent ground-truth labels.',553,23,false,'#526277',64,1152,80);
 s.speakerNotes.text='Sources: research_summary.md,feature_integrity_report.md,experiment_plan.json. Full corrected Phase1 ledger:5078345transactions,178749 account-candidate records,178132 unique flagged transactions,264 true-positive transactions. The0.1482% figure is not a matched-window comparison to model metrics. Cases/day is an admission workload unit, not proof of adjudicated case accuracy. Existing academic submission is unchanged.';
}
{
 let s=base('Graph additions help the numeric control',2);
 const names=['B_behavior_only','C_motif_regularized','A_corrected_context'];
 tab(s,[['Validation model','Precision','Recall','AP'],...names.map((n,i)=>{let m=data[n].populations.validation_all;return[['Numeric graph control','Control +15 graph signals','Contextual / frozen replica'][i],pct(m.precision),pct(m.recall),m.average_precision.toFixed(5)]})],157,293,[522,210,210,210]);
 text(s,'Concentration and reciprocity contribute most in permutation checks.\nCycles and chains add little in this validation sample.',493,26,false,'#173047',64,1152,95);
 text(s,'The contextual model still wins. Its metrics match the frozen baseline.',605,24,true,'#9C302A',64,1152,45);
 s.speakerNotes.text='Sources: all_results.json,validation_ablation.json,selection_lock.json. All four fits same chronological populations/common depth4 leaves15 minleaf300 L2=10; C3 changes positive weight1→3. B excludes transaction format AND currency identities, retains currency-separated monetary features; C adds15features. C gains validation AP0.0179529635 vsB, but recall drops24.2844→23.3610%. A validationF1.51634349; cut.09536953007773108; no improvement vsfrozen. Two rule hybrids fail qualification and are not evaluated on historical test. Conditional permutation is model dependence, not causality. Historical outcomes previously examined.';
}
{
 let s=base('Review workload and cross-format limits',3);
 tab(s,[['Historical evaluation','Precision','Recall','TP / FP'],['Ordinary period, no capacity','53.33%','42.03%','480 /420'],['Ordinary at100 cases/day','65.63%','27.76%','317 /166'],['Ordinary at100 alerts/day','56.00%','14.71%','168 /132'],['Non-ACH, no capacity','Undefined','0.00%','0 /0']],150,345,[522,210,210,210]);
 text(s,'Case grouping changes capacity; it does not improve the classifier.\nAll four fitted candidates miss the144 non-ACH positives at locked cuts.',535,26,true,'#9C302A',64,1152,95);
 s.speakerNotes.text='Sources: review_capacity_results.md,alerts_vs_cases.json,cross_format_evaluation.md,queue_results.json. At100cases/day across historical data, A admits744TP195FP (79.2332%P41.4023%R),939transactions. Cases are causal first-eligible connected admissions perUTCday, merge slots not refunded, no retrospective credit. Ordinary N1014456 positive1142; tailN1108 positive655. PreservedPhase6 A_frozen100alerts/day already has168ordinaryTP; the zeroordinaryTP premise is not supported for this frozen model/cohort. Original evidence unchanged. No adjudicated case precision. Tail prevalence abnormal. NonACHN876355positive144; noalerts meansprecisionundefined. All3209 supplied joinedpatternrows ACH; independentpatterntransferunverified.';
}
{
 let s=base('Decision: reject a new model advancement',4);
 text(s,'No new replacement or shadow integration',159,39,true,'#9C302A');
 text(s,'Selected model replicates frozen performance.\nNo independent compatible evaluation was completed.\nNon-ACH detection remains unresolved.',250,29,false,'#173047',64,1152,150);
 text(s,'Encoded Go scoring: p99 0.039ms; peak RSS12.06MB.\nThis excludes raw features, preprocessing, Redis, SSE and browser.',446,25,false,'#173047',64,1152,95);
 text(s,'Next: authorized independent transaction labels, new scenarios and\nnon-ACH examples. Keep human review and the existing release.',575,25,true,'#173047',64,1152,80);
 s.speakerNotes.text='Sources: model_decision_gate.md,shadow_integration_report.md,performance_and_regression_tests.md,dataset_validation_audit.md. FinalREJECT refers to newreplacement/shadowadvancement; preserve research. Strictpredeclared>=.01AP orcaseF1gainoverfrozenwithnonlowerprecisionfails. Go10000timed100warmup256parityvectorsmaxerror2.1684e-19tol1e-12; nativepeakRSS12058624B. Offline encodedvector tool is not a sharedlivecausalfeaturepipeline; boundedIDstate/timeoutsunverified.158Go67Python6racepackages6clientchecks; fixture6600tx1100accepted0drops0duplicateIDs, notfull-dataSLA. IBMofficialhttps://github.com/IBM/AML-Data; SynthAMLhttps://pmc.ncbi.nlm.nih.gov/articles/PMC10539331/ incompatiblealertleveltarget/noendpoints. Existingmanual-only releaseunchanged, noreviewerlabels,nofinancialactions,noproductiondeployment.';
}
for(let i=0;i<p.slides.items.length;i++){const png=await p.export({slide:p.slides.items[i],format:'png',scale:1});await fs.writeFile(path.join(build,`slide-${i+1}.png`),new Uint8Array(await png.arrayBuffer()))}
const candidatePath=path.join(build,'draft.pptx');await(await PresentationFile.exportPptx(p)).save(candidatePath);
const {finalizePresentation}=await import(pathToFileURL(path.join(skill,'container_tools/artifact_tool_utils.mjs')).href);
await finalizePresentation({workspaceDir:root,candidatePath,finalPath:path.join(out,'ML_Precision_Research_Appendix.pptx'),pythonExecutable:path.join(runtime,'python/bin/python3'),integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit',... [2,3].flatMap(n=>['--require-native-table-slide',String(n)])],explicitTotalSlideCount:4,requiredNativeTableOwnerSlides:[2,3],requiredNativeChartOwnerSlides:[],fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,receiptPath:path.join(build,'validation.json')});
console.log('APPENDIX COMPLETE');
