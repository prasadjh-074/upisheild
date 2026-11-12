"""Build academic documents using the bundled runtime and retained source."""
from pathlib import Path
import hashlib,json,re,copy,zipfile
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION_START
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image,ImageDraw,ImageFont
R=Path(__file__).resolve().parents[2];O=R/'reports/final_completion/phase3';W=O/'work';S=R/'reports/final_completion/submission'
REF=Path('/Users/prasadhemadri99/Downloads/Synopsis_UPIShield (1).docx');PDF=Path('/Users/prasadhemadri99/Downloads/UPIShield_Synopsis.pdf')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# The PDF is the design/institutional authority. The separate DOCX draft has
# placeholder students and a contradictory year; those are explicitly corrected.
(W/'artifact.md').write_text(f'''# Academic document execution contract
Reference authority: {PDF}, SHA256 {sha(PDF)}. Editable draft: {REF}, SHA256 {sha(REF)}.
The source PDF cover/institution/team/guide/year and seven-section order control the synopsis. Its blank trailing pages are intentionally omitted. The DOCX draft has placeholders and year2026–27; those are not authoritative.
Use a copy of the DOCX package; retain its styles, numbering, assets and relationships. Replace the body with the corrected academic sections. A4 portrait, cover centered, institutional logos and exact student/guide text; body Times New Roman12pt, formal black section headings, original section order. The cover is reconstructed with editable text and the original extracted logos; the PDF output retains the exact original cover page without modification. All body text and the three-student plan table remain editable.
Allowed changes: all unsupported claims, citation references/bibliography, work allocation, worked example timing, explicit targets vs measurements, safety and validation qualifications. Add no invented achievement or team member. Final technical report uses the same institutional names and a standard engineering report structure, because a detailed department report template was not supplied.
Every final page must be rendered and inspected. Original PDF and DOCX bytes remain unchanged. No opaque source part is deleted: the cloned package retains relationships/styles/media; document.xml is intentionally replaced. Cover PDF fidelity is exact by retained original page, not an assertion of identical DOCX cover pagination.
''')
TEAMS=[('PRASAD JAGADISH HEMADRI','1DA24IS074'),('RIDA FATIMA','1DA24IS083'),('SHIBI SKANDHAN','1DA24IS089')]
def fresh():
 d=Document(REF)
 for el in list(d._element.body):
  if el.tag!=qn('w:sectPr'):d._element.body.remove(el)
 section=d.sections[0]
 section.different_first_page_header_footer=True
 for p in section.first_page_footer.paragraphs:p.clear()
 for p in section.footer.paragraphs:p.clear()
 section.page_width=Inches(8.27);section.page_height=Inches(11.69)
 section.top_margin=Inches(.65);section.bottom_margin=Inches(.65);section.left_margin=Inches(.8);section.right_margin=Inches(.8)
 return d
def paragraph(d,text='',size=12,bold=False,center=False,color=None,after=7):
 p=d.add_paragraph();p.paragraph_format.space_after=Pt(after);p.paragraph_format.line_spacing=1.08
 if center:p.alignment=WD_ALIGN_PARAGRAPH.CENTER
 r=p.add_run(text);r.font.name='Times New Roman';r.font.size=Pt(size);r.bold=bold
 if color:r.font.color.rgb=RGBColor.from_string(color)
 return p
def heading(d,t,level=1):
 p=paragraph(d,t,size=16 if level==1 else 13,bold=True,after=9);p.paragraph_format.keep_with_next=True;return p
def table(d,headers,rows,widths=None,size=10):
 t=d.add_table(rows=1,cols=len(headers));t.autofit=False
 for c,h in zip(t.rows[0].cells,headers):c.text=h
 for row in rows:
  for c,v in zip(t.add_row().cells,row):c.text=str(v)
 for ir,row in enumerate(t.rows):
  for i,c in enumerate(row.cells):
   if widths:c.width=Inches(widths[i])
   for p in c.paragraphs:
    p.paragraph_format.space_after=Pt(5);p.paragraph_format.line_spacing=1.05
    for r in p.runs:r.font.name='Times New Roman';r.font.size=Pt(size);r.bold=ir==0
  prop=row._tr.get_or_add_trPr();ns=OxmlElement('w:cantSplit');prop.append(ns)
 hdr=t.rows[0]._tr.get_or_add_trPr();repeat=OxmlElement('w:tblHeader');hdr.append(repeat)
 return t
def cover(d,kind):
 paragraph(d,'Dr. AMBEDKAR INSTITUTE OF TECHNOLOGY',17,True,True,'4169AB',4)
 paragraph(d,'An Autonomous Institute affiliated to Visvesvaraya Technological University, Belagavi\nAccredited by NAAC with A Grade',9,False,True,after=4)
 paragraph(d,'Near Jnana Bharathi Campus, Bengaluru – 560056',12,True,True,after=8)
 p=d.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.add_run().add_picture(str(W/'logo-000.png'),height=Inches(.88))
 paragraph(d,'SCHOOL OF COMPUTER SCIENCE AND ENGINEERING',12,True,True,'7030A0',4)
 paragraph(d,'INFORMATION SCIENCE AND ENGINEERING PROGRAMME',11.5,True,True,'C45100',7)
 paragraph(d,kind,12,True,True,after=4)
 title=paragraph(d,'UPIShield',22,True,True,after=5);title.style=d.styles['Title']
 for run in title.runs:run.font.color.rgb=RGBColor(0,0,0);run.font.name='Times New Roman';run.font.size=Pt(22);run.bold=True
 paragraph(d,'Real-Time Mule-Ring Detection on a Time-Aware Transaction Graph',14,True,True,after=8)
 paragraph(d,'Data Science and Big Data Stream Processing\nCybersecurity and Financial Fraud   |   ISM606',11,False,True,after=12)
 paragraph(d,'Submitted in partial fulfilment of the requirement for the award of the Degree of',10,False,True,after=8)
 paragraph(d,'Bachelor of Engineering\nin Information Science and Engineering',14,True,True,after=12)
 paragraph(d,'Submitted by',11,False,True,after=5)
 for name,usn in TEAMS:paragraph(d,f'{name}    {usn}',11,True,True,after=3)
 paragraph(d,'For the academic year 2025–26\nUnder the guidance of',11,False,True,after=8)
 p=d.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.add_run().add_picture(str(W/'logo-001.png'),height=Inches(.6))
 paragraph(d,'Dr. GIRIJA S',14,True,True,'0070C0',5)
 paragraph(d,'Assistant Professor, ISE Programme\nDr. AIT, Bengaluru – 56',11,True,True,after=10)
 paragraph(d,'Visvesvaraya Technological University\nJnana Sangama, Belagavi, Karnataka 590018',11,True,True,after=0)
 d.add_section(WD_SECTION_START.NEW_PAGE)
refs=[
'[1] E. Altman, J. Blanuša, L. von Niederhäusern, B. Egressy, A. Anghel and K. Atasu, “Realistic Synthetic Financial Transactions for Anti-Money Laundering Models,” NeurIPS Datasets and Benchmarks, 2023. https://arxiv.org/abs/2306.16424',
'[2] J. Blanuša et al., “Graph Feature Preprocessor: Real-time Subgraph-based Feature Extraction for Financial Crime Detection,” 2024. https://arxiv.org/abs/2402.08593',
'[3] Microsoft, LightGBM documentation. https://lightgbm.readthedocs.io/ (accessed 12 November 2026).',
'[4] The Go Authors, The Go Memory Model. https://go.dev/ref/mem (accessed 12 November 2026).',
'[5] Redis, SET command reference including PXAT absolute expiration. https://redis.io/docs/latest/commands/set/ (accessed 12 November 2026).',
'[6] WHATWG, HTML Standard, Server-sent events and Last-Event-ID. https://html.spec.whatwg.org/multipage/server-sent-events.html (accessed 12 November 2026).']
d=fresh();cover(d,'Mini Project Synopsis')
heading(d,'TABLE OF CONTENTS')
for i,t in enumerate(['Problem Statement and Motivation','Objectives','Proposed System and Methodology','Programming Languages Databases Frameworks and Tools','Expected Outcomes and Deliverables','Tentative Week Wise Work Plan','References'],1):paragraph(d,f'{i}. {t}',12,after=16)
paragraph(d,'Revision note',12,True,after=5)
paragraph(d,'This completion revision preserves the original institutional details and scope while correcting unsupported claims, three-student allocation, bibliography numbering and timing definitions. Measurements are scoped to the evidence. The system remains manual-review-only. Historical evidence and frozen models are unchanged.',11)
d.add_section(WD_SECTION_START.NEW_PAGE);heading(d,'Problem Statement and Motivation')
heading(d,'2.1 Problem statement',2)
paragraph(d,'Money-mule activity can involve connected receiving and forwarding transactions. Checking individual transfers alone can miss fan-in, fan-out, pass-through, chains and cycles. UPIShield studies whether a chronological sliding-window graph can produce explainable review candidates sooner than scheduled daily and weekly checking on the same synthetic bank-transfer data [1].')
paragraph(d,'The project does not claim that all banks use weekly jobs or that every mule can be found within seconds. Immediate event processing, time until a suspicious pattern becomes observable, and time until a candidate is available are different measurements. No candidate triggers an automatic payment decision.')
heading(d,'2.2 Motivation and scope',2)
paragraph(d,'Graph Feature Preprocessor describes streaming subgraph features for downstream financial-crime models [2]. This motivates a bounded temporal-graph approach, but does not establish that the present detector achieves those published results. Synthetic scenario templates and transaction-format associations can limit transfer to unseen behaviour [1].')
paragraph(d,'IBM HI-Small is a stand-in for UPI-oriented graph experiments, not actual UPI customer data. The supplied ledger contains 5,078,345 transactions and 5,177 laundering labels. Ground truth and scenario records support retrospective evaluation; neither predicts real customer guilt. No claim that this is the only public AML dataset, or that no public UPI dataset exists, is needed.')
paragraph(d,'The research contribution is reproducible causal processing, explainable candidates, fair availability comparisons and measured system behaviour. Rule precision is weak and independent ML generalization remains unverified. These limitations are part of the result.')
d.add_page_break();heading(d,'Objectives')
for text in [
'1. Maintain a rolling 24-hour account graph with correct expiration, prior-state event-time features, distinct counterparties and separated monetary currencies.',
'2. Detect and explain fan-in, fan-out, pass-through, short holding time, forwarding chains and time-ordered cycles up to five hops, with explicitly bounded searches.',
'3. Preserve chronological LightGBM experiments and verify existing serving parity; keep the corrected experimental feature schema separate until compatible live serving is validated [3].',
'4. Persist manual-review candidates in Redis with consistent expiry, support bounded SSE reconnect recovery, and measure the lookup API [5], [6].',
'5. Compare identical detectors on streaming, daily and weekly availability schedules. Report precision, recall, conditional time-to-flag and currency-specific simulated exposure, without calling exposure proven financial loss.',
'6. Test throughput, latency, memory, reliability and limitations against the original targets. Distinguish core-process measurements and finite live fixtures from unverified full-dataset live-stack targets.']:
 paragraph(d,text,12,after=14)
paragraph(d,'Release policy',13,True)
paragraph(d,'Every candidate requires human review. All four release files remain manual_review_only and automated_actions_allowed=false. No automated approval, rejection, blocking or financial action exists. AI review outputs are never training labels.')
d.add_page_break();heading(d,'Proposed System and Methodology')
heading(d,'4.1 Dataset and causal state',2)
paragraph(d,'Time-sort the immutable ledger by timestamp and original source row. Derive every equal-timestamp group from the pre-group graph, then apply that group. Expire old edges before feature extraction. Maintain recorded debit and credit amounts separately by currency; use no invented FX rates. Labels and identifiers are not model input features. No future observations enter causal graph state. Dataset provenance follows [1].')
heading(d,'4.2 Modules',2)
for t in [
'M1 Replayer: deterministic time-sorted replay at 1×–1000× and explicit no-pacing mode.',
'M2 Graph: rolling 24-hour adjacency, exact edge expiration, amount totals and reference-counted distinct peers. Fan-in uses its documented six-hour subwindow.',
'M3 Detectors: fan-in/out, pass-through, short holding, chains and strictly increasing-time cycles to five hops. Branch and work caps can miss paths; FX bridges are excluded from conserved-flow paths.',
'M4 Scorer: frozen legacy 12-input Go scoring has parity tests. The corrected experimental model uses 83 raw and 148 encoded inputs and is not a compatible drop-in live replacement [3].',
'M5 Store and API: server-owned manual decisions, absolute Redis deadlines, expiry-preserving bounded fallback and JSON lookup. Actual persistence is serialized JSON, not literal Redis hashes. Bounded Go channels apply backpressure [4], [5].',
'M6 Evaluator: identical causal detectors and continuous graph state; only streaming/daily/weekly flag availability changes. SSE uses process-epoch IDs and bounded replay [6].']:
 paragraph(d,t,11,after=8)
heading(d,'4.3 Worked example',2)
paragraph(d,'Credits to M at 10:00, 10:20 and 10:45 are INR 20,000 + 15,000 + 25,000 = 60,000. Debits at 11:05, 11:10 and 11:30 are INR 19,000 + 19,000 + 19,500 = 57,500. The last debit completes the example at 11:30: pass-through 57,500/60,000 = 0.95833, rounded to PASSTHRU_96. Holding since the latest credit is 45 minutes. First relevant activity to flag is 90 minutes. These are not millisecond processing latency. FANIN_3_6H, FANOUT_3 and HOLD_45M are explanatory rules, not a fraud verdict.',11)
heading(d,'4.4 Evaluation method',2)
paragraph(d,'Chronological 60/20/20 partitions keep timestamp groups intact; validation choices are locked before historical-test diagnostics. Previously examined test data is not independent confirmation. No reviewed outcome becomes a training label. A cost-based threshold remains unsupported without agreed currency conversion and false-alert costs. Report transaction, account and candidate-record denominators separately.',11)
d.add_page_break();heading(d,'Programming Languages Databases Frameworks and Tools')
table(d,['Category','Verified use','Scope limitation'],[
['Go','Replay, graph, rules, API, concurrency and tests','Bounded channels; no distributed exactly-once claim'],
['Python and LightGBM','Historical analysis, frozen experiments and parity','No new training or model promotion in completion phase'],
['Redis','Candidate JSON, absolute expiry, lookup','Single API writer per prefix; mirrored memory is bounded'],
['HTML CSS JavaScript SSE','Manual-review dashboard, 100 active cards','1000 events or 24h reconnect retention in API memory'],
['Git and documentation','Dedicated local branch, reports, diagrams, deck','No push or production deployment without permission'],
['Docker Compose','Configuration supplied','Untested because Docker is unavailable'],
['Optional components','Redpanda, Prometheus and Grafana','Not implemented or required to claim a verified native demo'],
['Measured laptop','Apple M2, 8 CPUs, 16 GiB RAM','Single-machine evidence; no bank-scale claim']],size=11)
paragraph(d,'Operational bounds',13,True)
paragraph(d,'Queue admission blocks rather than silently dropping burst candidates. Shutdown drains admitted work with a 30-second cancellation grace; sinks must honor context. The API has no durable crash-recovery queue or business-request idempotency guarantee. Expired flags are filtered from recent, lookup and fallback responses. Recovery preserves the original deadline.')
paragraph(d,'SSE retains at most 1,000 events or 24 hours. A slow subscriber disconnects and resumes with Last-Event-ID. A stale cursor or restarted API causes an explicit reset and current snapshot; it cannot recover arbitrary older history. Raw JSON and Redis remain internal to the local prototype.')
d.add_page_break();heading(d,'Expected Outcomes and Deliverables')
heading(d,'6.1 Targets and actual evidence',2)
table(d,['Original commitment','Measured evidence','Remaining boundary'],[
['≥5,000 events/s','145,595–152,686 events/s in three complete core runs','Corrected offline core; full-data live stack unverified'],
['End-to-end p99 ≤1s','263.958–403.871 ms to SSE in three default-queue fixtures','Browser render and full-data live p99 unverified'],
['Lookup p99 ≤10ms','10,000 successes, zero errors, p99 0.155 ms','One local sequential hot account'],
['Peak memory ≤2GB','Core maxRSS 1,663,942,656 bytes','Combined API/Redis/browser full-data peak unverified'],
['Reliable review delivery','3 × 1,100 accepted, zero failed/rejected/dropped','Finite healthy bursts, graceful shutdown, bounded retention'],
['Within-seconds fraud discovery','Not achieved; streaming median TTF 41,700s','Processing speed is distinct from detection delay']],size=10)
paragraph(d,'The corrected rule baseline has 0.1482% transaction precision and 5.0995% recall. Daily and weekly median TTF are 96,480s and 345,540s. These times are conditional on 176 eligible detected accounts. Money-exposure proxies are reported separately by currency; no aggregate rupee loss is claimed.',11)
paragraph(d,'Historical event-time v1 ML remains 6.54% precision and 0.56% recall. A separate frozen corrected experiment reports 66.89% precision and 50.47% recall on an already examined historical period; its independent generalization and non-ACH behaviour remain concerns. It is not promoted.',11)
heading(d,'6.2 Submission deliverables',2)
paragraph(d,'Corrected editable synopsis and PDF; technical report; presentation; traceability matrix; measured benchmarks; streaming/batch comparison; reliability evidence; architecture diagram; demo and reproduction guides. Docker Compose and natural 24-hour TTL expiry remain explicitly untested. The project is an academic manual-review prototype, not production-ready.',11)
d.add_page_break();heading(d,'Tentative Week Wise Work Plan')
paragraph(d,'The original eight-week allocation is corrected to three students. This is a planning allocation, not an unsupported retrospective claim of individual authorship. Each work package ends with a reviewable test or artifact.',11)
table(d,['Week','Prasad J H','Rida Fatima','Shibi Skandhan','Shared result'],[
['1','Repository and replay input','Data audit and time splits','Requirements and label provenance','Scope and metrics frozen'],
['2','24h graph and expiry','Causal feature checks','Worked-example tests','Ordered core verified'],
['3','Redis storage and API','Currency and rule analysis','TTL and API integration tests','Manual candidate lookup'],
['4','Bounded chain/cycle engine','Threshold study design','Timing and batch evaluator','Daily/weekly comparisons'],
['5','Feature export and schema','Historical ML experiments','Leakage/parity audit','Frozen experimental results'],
['6','Backpressure and recovery','Error/format analysis','SSE/dashboard demonstration','End-to-end fixture evidence'],
['7','Native resource benchmarks','Metrics and limitations','Repeatability and race tests','Evidence-backed findings'],
['8','Architecture and demo guide','Report and references','Slides and submission audit','Academic submission']],widths=[.4,1.45,1.45,1.45,1.35],size=10)
paragraph(d,'No optional GNN, new messaging service, additional model search or production rollout is included in completion. Remaining weak precision and generalization are documented rather than hidden by workload redefinition or label changes.',11)
d.add_page_break();heading(d,'References')
for r in refs:paragraph(d,r,11,after=16)
paragraph(d,'Citation audit',12,True)
paragraph(d,'References [1]–[6] are numbered once and cited in the text. Unverified news-adoption counts and unsupported cross-paper accuracy assertions were removed from this revised synopsis. The original PDF and historical literature list remain preserved separately.',11)
# Separate cover and contents from the numbered academic body.
body_section=d.sections[2];body_section.different_first_page_header_footer=False;body_section.footer.is_linked_to_previous=False
num=OxmlElement('w:pgNumType');num.set(qn('w:start'),'1');body_section._sectPr.append(num)
fp=body_section.footer.paragraphs[0];fp.alignment=WD_ALIGN_PARAGRAPH.RIGHT
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');fp._p.append(field)
d.save(S/'UPIShield_Corrected_Synopsis.docx')
# Standard engineering technical report with source academic identity.
d=fresh();cover(d,'Final Technical Report')
for line in (S/'final_technical_report.md').read_text().splitlines():
 if not line.strip():continue
 if line.startswith('# '):heading(d,line[2:])
 elif line.startswith('## '):heading(d,line[3:],2)
 else:paragraph(d,line,11.5,after=9)
section=d.sections[1];section.different_first_page_header_footer=False;section.footer.is_linked_to_previous=False
num=OxmlElement('w:pgNumType');num.set(qn('w:start'),'1');section._sectPr.append(num)
fp=section.footer.paragraphs[0];fp.alignment=WD_ALIGN_PARAGRAPH.RIGHT
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');fp._p.append(field)
d.save(S/'UPIShield_Final_Technical_Report.docx')
# Vector architecture plus high-resolution raster for office embedding.
boxes=[(50,95,430,95,'Ordered transactions','Timestamp groups and source rows'),(550,95,430,95,'Temporal graph and rules','24h state • currency-aware fixture'),(1050,95,430,95,'Bounded async queue','256 items • producer backpressure'),(1050,305,430,95,'Review API and Redis','Absolute TTL • bounded fallback'),(550,305,430,95,'SSE recovery','Epoch IDs • 1000 events or 24h'),(50,305,430,95,'Dashboard and human','100 active cards • no financial actions')]
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1530" height="570" viewBox="0 0 1530 570"><rect width="1530" height="570" fill="white"/><defs><marker id="a" markerWidth="10" markerHeight="10" refX="8" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="none" stroke="#334155" stroke-width="1.5"/></marker></defs><text x="50" y="45" font-family="Arial" font-size="28" font-weight="bold">UPIShield manual review architecture</text>']
for x,y,w,h,t,sub in boxes:
 svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#eef5fa" stroke="#64748b"/><text x="{x+18}" y="{y+35}" font-family="Arial" font-size="24" font-weight="bold">{t}</text><text x="{x+18}" y="{y+69}" font-family="Arial" font-size="18">{sub}</text>')
for x1,y1,x2,y2 in [(480,143,550,143),(980,143,1050,143),(1265,190,1265,305),(1050,353,980,353),(550,353,480,353)]:svg.append(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="#334155" stroke-width="3" marker-end="url(#a)"/>')
svg+=['<text x="50" y="465" font-family="Arial" font-size="21">Corrected offline core: full ledger verified. Corrected currency live path: engineering fixture only.</text>','<text x="50" y="510" font-family="Arial" font-size="21">Frozen experimental ML remains separate • No approval, rejection, blocking or automatic financial action.</text></svg>']
(S/'architecture.svg').write_text(''.join(svg))
(S/'architecture.mmd').write_text('''flowchart LR
 T[Ordered event-time transactions] --> G[24h graph and rules]
 G --> Q[Bounded producer backpressure]
 Q --> A[Manual-review API]
 A --> R[Redis absolute expiry]
 R -. expiry-preserving bounded mirror .-> M[Memory fallback]
 A --> H[SSE bounded replay]
 H --> D[Dashboard 100 active candidates]
 D --> U[Human review]
 E[Frozen experimental ML] -. not promoted .-> G
''')
im=Image.new('RGB',(1530,570),'white');draw=ImageDraw.Draw(im);font='/System/Library/Fonts/Supplemental/Arial.ttf';bfont='/System/Library/Fonts/Supplemental/Arial Bold.ttf';F=lambda n,b=False:ImageFont.truetype(bfont if b else font,n)
draw.text((50,18),'UPIShield manual review architecture',font=F(28,True),fill='#0f172a')
for x,y,w,h,t,sub in boxes:draw.rounded_rectangle((x,y,x+w,y+h),8,fill='#eef5fa',outline='#64748b',width=2);draw.text((x+18,y+22),t,font=F(24,True),fill='#0f172a');draw.text((x+18,y+60),sub,font=F(18),fill='#334155')
for x1,y1,x2,y2 in [(480,143,550,143),(980,143,1050,143),(1265,190,1265,305),(1050,353,980,353),(550,353,480,353)]:
 draw.line((x1,y1,x2,y2),fill='#334155',width=3)
 if y1==y2:
  sign=1 if x2>x1 else -1;draw.polygon([(x2,y2),(x2-sign*12,y2-7),(x2-sign*12,y2+7)],fill='#334155')
 else:draw.polygon([(x2,y2),(x2-7,y2-12),(x2+7,y2-12)],fill='#334155')
draw.text((50,445),'Corrected offline core: full ledger verified. Corrected currency live path: engineering fixture only.',font=F(21),fill='#334155');draw.text((50,492),'Frozen experimental ML stays separate. No automatic financial actions.',font=F(21),fill='#334155');im.save(S/'architecture.png')
print('Built synopsis, technical report, architecture; retained original sources unchanged')

# Embed the generated architecture in the editable report.
d=Document(S/'UPIShield_Final_Technical_Report.docx')
for para in d.paragraphs:
 if para.text=='System and detection':
  pic=d.add_paragraph();pic.add_run().add_picture(str(S/'architecture.png'),width=Inches(6.65));para._p.addnext(pic._p)
  caption=d.add_paragraph('Figure 1  Verified pipeline boundaries and manual review');caption.paragraph_format.space_after=Pt(8)
  for run in caption.runs:run.font.name='Times New Roman';run.font.size=Pt(10)
  pic._p.addnext(caption._p);break
d.save(S/'UPIShield_Final_Technical_Report.docx')
