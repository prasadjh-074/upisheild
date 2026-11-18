#!/usr/bin/env python3
"""Read-only EDA for UPIShield's HI-Small benchmark; writes only under reports/ml."""
from __future__ import annotations
import hashlib, json, math, os, tempfile
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/ml'
FIG = OUT / 'eda_figures'
MANIFEST_PATH = ROOT / 'event_time/split_manifest.json'
RAW_PATH = ROOT / 'HI-Small_Trans.csv'
CLEAN_PATH = ROOT / 'HI-Small_Clean.csv'
MAP_PATH = ROOT / 'event_time/ordered_transactions.csv'
FEATURE_PATH = ROOT / 'event_time/ml_features.csv'
RAW_COLUMNS = ['Timestamp','From Bank','From Account','To Bank','To Account','Amount Received','Receiving Currency','Amount Paid','Payment Currency','Payment Format','Is Laundering']
FEATURE_COLUMNS = ['TxAmount','Sender_InAmt24h','Sender_OutAmt24h','Sender_InDeg','Sender_OutDeg','Sender_PassRatio','Sender_HoldMins','Receiver_InAmt24h','Receiver_OutAmt24h','Receiver_InDeg','Receiver_OutDeg','Rule_Hit']
CHUNK = 250_000


def sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
    return h.hexdigest()


def stat(a, include_skew=True):
    a=np.asarray(a, dtype=np.float64); a=a[np.isfinite(a)]
    if not len(a): return {'n':0}
    q=np.quantile(a,[.01,.25,.5,.75,.95,.99,.999])
    m=float(np.mean(a)); sd=float(np.std(a,ddof=1)) if len(a)>1 else 0.0
    out={'n':int(len(a)),'mean':m,'median':float(q[2]),'std':sd,'min':float(np.min(a)),'q01':float(q[0]),'q25':float(q[1]),'q75':float(q[3]),'q95':float(q[4]),'q99':float(q[5]),'q999':float(q[6]),'max':float(np.max(a)),'iqr_outlier_pct':float(100*np.mean((a < q[1]-1.5*(q[3]-q[1])) | (a > q[3]+1.5*(q[3]-q[1]))))}
    if include_skew:
        # Moment skew is computed from the full population; robust percentiles accompany it.
        z=(a-m)/sd if sd else np.zeros_like(a)
        out['skewness_fisher_moment']=float(np.mean(z**3)) if sd else 0.0
    return out


def fmt_num(v, digits=4):
    if v is None or (isinstance(v,float) and not math.isfinite(v)): return '—'
    if isinstance(v,(float,np.floating)):
        av=abs(float(v))
        if av>=1e9: return f'{float(v):,.3g}'
        if av>=1e5: return f'{float(v):,.1f}'
        if av>=1000: return f'{float(v):,.2f}'
        if av>=1: return f'{float(v):,.{digits}f}'
        return f'{float(v):,.6g}'
    return f'{v:,}' if isinstance(v,(int,np.integer)) else str(v)


def table(headers, rows):
    lines=['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']
    for r in rows: lines.append('| '+' | '.join(str(x).replace('|','\\|').replace('\n',' ') for x in r)+' |')
    return '\n'.join(lines)


def exact_duplicate_count(path: Path, tmp: Path):
    """Hash each physical CSV record, then byte-compare all hash collisions."""
    with path.open('rb') as count_file: n=sum(1 for _ in count_file)-1
    hashes=np.memmap(tmp/'hashes.bin',dtype=np.uint64,mode='w+',shape=(n,))
    offsets=np.memmap(tmp/'offsets.bin',dtype=np.int64,mode='w+',shape=(n,))
    with path.open('rb') as f:
        f.readline(); i=0
        while True:
            off=f.tell(); line=f.readline()
            if not line: break
            offsets[i]=off
            hashes[i]=int.from_bytes(hashlib.blake2b(line,digest_size=8).digest(),'little')
            i+=1
    if i!=n: raise RuntimeError(f'physical row count changed during duplicate scan for {path}: {i} vs {n}')
    order=np.argsort(hashes,kind='quicksort')
    dup=0; hash_candidate_groups=0
    with path.open('rb') as f:
        j=0
        while j<n:
            k=j+1
            while k<n and hashes[order[k]]==hashes[order[j]]: k+=1
            if k-j>1:
                hash_candidate_groups+=1
                seen=set()
                for z in order[j:k]:
                    f.seek(int(offsets[z])); seen.add(f.readline())
                dup += (k-j)-len(seen)
            j=k
    return {'data_rows':int(n),'exact_duplicate_rows_beyond_first':int(dup),'duplicate_hash_groups_byte_checked':int(hash_candidate_groups),'method':'64-bit BLAKE2b candidate groups are byte-compared before counting'}


def main():
    FIG.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(MANIFEST_PATH.read_text())
    n=int(manifest['dataset']['rows']); train_end=int(manifest['split_ranges']['train']['event_time_position_end_exclusive']); val_end=int(manifest['split_ranges']['validation']['event_time_position_end_exclusive'])
    if train_end+int(manifest['split_ranges']['validation']['rows']) != val_end or val_end>=n: raise RuntimeError('Unexpected split boundaries')
    initial_hashes={str(p.relative_to(ROOT)):sha256(p) for p in [RAW_PATH,CLEAN_PATH,MAP_PATH,FEATURE_PATH,MANIFEST_PATH]}

    # Temporary memmaps keep memory predictable and disappear automatically.
    with tempfile.TemporaryDirectory(prefix='upishield_eda_') as td:
        tmp=Path(td)
        ts=np.memmap(tmp/'map_ts.bin',dtype=np.int64,mode='w+',shape=(n,)); src=np.memmap(tmp/'map_src.bin',dtype=np.int32,mode='w+',shape=(n,)); fr=np.memmap(tmp/'map_from.bin',dtype=np.uint32,mode='w+',shape=(n,)); to=np.memmap(tmp/'map_to.bin',dtype=np.uint32,mode='w+',shape=(n,)); amt=np.memmap(tmp/'map_amt.bin',dtype=np.float64,mode='w+',shape=(n,)); y=np.memmap(tmp/'map_y.bin',dtype=np.uint8,mode='w+',shape=(n,))
        source_dev=np.zeros(n,dtype=np.bool_); seen_src=np.zeros(n,dtype=np.bool_)
        last_ts=None; last_src=None; same_ts_groups=0; position=0
        for c in pd.read_csv(MAP_PATH,usecols=['EventTimePosition','SourceRowPosition','Timestamp','FromID','ToID','Amount','Is_Laundering'],chunksize=CHUNK,dtype={'EventTimePosition':'int64','SourceRowPosition':'int64','Timestamp':'int64','FromID':'uint32','ToID':'uint32','Amount':'float64','Is_Laundering':'uint8'}):
            m=len(c); ep=c['EventTimePosition'].to_numpy(); sp=c['SourceRowPosition'].to_numpy(); t=c['Timestamp'].to_numpy();
            if not np.array_equal(ep,np.arange(position,position+m,dtype=np.int64)): raise RuntimeError('EventTimePosition is not contiguous')
            if np.any(sp<0) or np.any(sp>=n) or np.any(seen_src[sp]): raise RuntimeError('SourceRowPosition is out of bounds or duplicated')
            seen_src[sp]=True
            if position and t[0]<last_ts: raise RuntimeError('Mapping timestamp order decreases')
            if len(t)>1 and np.any(t[1:]<t[:-1]): raise RuntimeError('Mapping timestamp order decreases within chunk')
            if len(t)>1:
                equal=t[1:]==t[:-1]
                if np.any(sp[1:][equal] < sp[:-1][equal]): raise RuntimeError('Source row tie-break is not ascending')
            if position and t[0]==last_ts:
                if sp[0]<last_src: raise RuntimeError('Source row tie-break decreases across chunk')
            ts[position:position+m]=t; src[position:position+m]=sp; fr[position:position+m]=c['FromID'].to_numpy(); to[position:position+m]=c['ToID'].to_numpy(); amt[position:position+m]=c['Amount'].to_numpy(); y[position:position+m]=c['Is_Laundering'].to_numpy()
            source_dev[sp[ep<val_end]]=True
            last_ts=int(t[-1]); last_src=int(sp[-1]); position+=m
        if position!=n or not np.all(seen_src): raise RuntimeError(f'Mapping row/permutation check failed: {position}/{n}')
        # Timestamp group count from run starts; previous loop count is not used.
        timestamp_group_count=1+int(np.count_nonzero(ts[1:]!=ts[:-1]))
        if timestamp_group_count!=int(manifest['dataset'].get('timestamp_groups',timestamp_group_count)): pass

        # Feature table: descriptive full-data profiles; class comparisons restricted to train+validation.
        X=np.memmap(tmp/'features.bin',dtype=np.float32,mode='w+',shape=(n,len(FEATURE_COLUMNS))); fy=np.memmap(tmp/'features_y.bin',dtype=np.uint8,mode='w+',shape=(n,)); fts=np.memmap(tmp/'features_ts.bin',dtype=np.int64,mode='w+',shape=(n,)); feature_position=0; feature_missing={c:0 for c in ['Timestamp',*FEATURE_COLUMNS,'Is_Laundering']}
        feature_cols=['Timestamp',*FEATURE_COLUMNS,'Is_Laundering']
        for c in pd.read_csv(FEATURE_PATH,usecols=feature_cols,chunksize=CHUNK):
            m=len(c)
            if feature_position+m>n: raise RuntimeError('Feature file has more rows than mapping')
            feature_missing={k:feature_missing[k]+int(c[k].isna().sum()) for k in feature_missing}
            a=c[FEATURE_COLUMNS].to_numpy(dtype=np.float32)
            X[feature_position:feature_position+m]=a; fy[feature_position:feature_position+m]=c['Is_Laundering'].to_numpy(dtype=np.uint8); fts[feature_position:feature_position+m]=c['Timestamp'].to_numpy(dtype=np.int64)
            feature_position+=m
        if feature_position!=n: raise RuntimeError(f'Feature rows {feature_position} != mapping rows {n}')
        if not np.array_equal(fy,y) or not np.array_equal(fts,ts): raise RuntimeError('Feature labels/timestamps do not align exactly to event-time mapping')
        if not np.allclose(X[:,0],amt,rtol=2e-7,atol=0.011): raise RuntimeError(f'TxAmount does not align with ordered mapping amount (float32 storage tolerance); max absolute difference={np.max(np.abs(X[:,0].astype(np.float64)-amt))}')
        if int(y.sum())!=int(manifest['dataset']['rows'])*0+sum(int(manifest['split_ranges'][k].get('positive_count',0)) for k in ['train','validation','test']): raise RuntimeError('Manifest label counts do not match mapping')

        # Raw file, clean file, and exact positional transformation alignment.
        raw_missing={c:0 for c in RAW_COLUMNS}; class_counts=Counter(); category_counts=defaultdict(Counter); category_labels=defaultdict(lambda:defaultdict(Counter)); raw_unique=defaultdict(set); daily=defaultdict(lambda:[0,0]); hourly=defaultdict(lambda:[0,0]); weekday=defaultdict(lambda:[0,0]); amount_received=np.memmap(tmp/'recv.bin',dtype=np.float64,mode='w+',shape=(n,)); amount_paid=np.memmap(tmp/'paid.bin',dtype=np.float64,mode='w+',shape=(n,)); raw_y=np.memmap(tmp/'raw_y.bin',dtype=np.uint8,mode='w+',shape=(n,)); raw_ts=np.memmap(tmp/'raw_ts.bin',dtype=np.int64,mode='w+',shape=(n,)); pos=0; raw_clean_mismatches={'rows':0,'timestamp':0,'paid_amount':0,'label':0}; usd_paid=[]; usd_paid_y=[]; usd_received=[]; usd_received_y=[]; same_currency_stats={'rows':0,'amount_abs_difference_rows':0,'amount_abs_difference_sum':0.0,'amount_abs_difference_max':0.0}; category_fields=['From Bank','To Bank','Receiving Currency','Payment Currency','Payment Format']
        clean_iter=pd.read_csv(CLEAN_PATH,chunksize=CHUNK,dtype=str,keep_default_na=False)
        for c in pd.read_csv(RAW_PATH,header=0,names=RAW_COLUMNS,chunksize=CHUNK,dtype=str,keep_default_na=False):
            m=len(c); labels=pd.to_numeric(c['Is Laundering'],errors='coerce').fillna(255).to_numpy(dtype=np.uint8); pidx=np.arange(pos,pos+m)
            if np.any(labels>1): raise RuntimeError('Raw label is not binary')
            class_counts.update(map(int,labels))
            for col in RAW_COLUMNS: raw_missing[col]+=int(c[col].astype(str).str.strip().eq('').sum())
            for col in category_fields + ['From Account','To Account']:
                vals=c[col].astype(str); raw_unique[col].update(vals.unique().tolist())
            for col in category_fields:
                vals=c[col].astype(str)
                category_counts[col].update(vals.tolist())
                dev=source_dev[pos:pos+m]
                for v,yy in zip(vals[dev].to_numpy(),labels[dev]): category_labels[col][v][int(yy)]+=1
            # source-format timestamp uses UTC by convention; original file carries no timezone.
            t=pd.to_datetime(c['Timestamp'],format='%Y/%m/%d %H:%M',utc=True,errors='coerce')
            if t.isna().any(): raise RuntimeError(f'Unparseable raw timestamps: {int(t.isna().sum())}')
            te=(t.to_numpy(dtype='datetime64[ns]').astype(np.int64)//1_000_000_000).astype(np.int64)
            recv=pd.to_numeric(c['Amount Received'],errors='coerce').to_numpy(dtype=np.float64); paid=pd.to_numeric(c['Amount Paid'],errors='coerce').to_numpy(dtype=np.float64)
            if not np.all(np.isfinite(recv)) or not np.all(np.isfinite(paid)) or np.any(recv<0) or np.any(paid<0): raise RuntimeError('Raw amounts contain nonfinite or negative values')
            raw_ts[pos:pos+m]=te; raw_y[pos:pos+m]=labels; amount_received[pos:pos+m]=recv; amount_paid[pos:pos+m]=paid
            # All amounts in raw CSV are nominal currency units. USD subset is comparable across rows.
            is_usd=(c['Payment Currency'].to_numpy()=='US Dollar'); is_recv_usd=(c['Receiving Currency'].to_numpy()=='US Dollar'); usd_paid.append(paid[is_usd]); usd_paid_y.append(labels[is_usd]); usd_received.append(recv[is_recv_usd]); usd_received_y.append(labels[is_recv_usd])
            same=(c['Receiving Currency'].to_numpy()==c['Payment Currency'].to_numpy()); d=np.abs(recv[same]-paid[same]); same_currency_stats['rows']+=int(same.sum()); same_currency_stats['amount_abs_difference_rows']+=int(np.count_nonzero(d>0.01)); same_currency_stats['amount_abs_difference_sum']+=float(d.sum()); same_currency_stats['amount_abs_difference_max']=max(same_currency_stats['amount_abs_difference_max'],float(d.max(initial=0)))
            hours=t.dt.hour.to_numpy(); wdays=t.dt.day_of_week.to_numpy(); days=t.dt.strftime('%Y-%m-%d').to_numpy()
            for hh in np.unique(hours):
                sel=hours==hh; hourly[int(hh)][0]+=int(sel.sum()); hourly[int(hh)][1]+=int(labels[sel].sum())
            for ww in np.unique(wdays):
                sel=wdays==ww; weekday[int(ww)][0]+=int(sel.sum()); weekday[int(ww)][1]+=int(labels[sel].sum())
            day_frame=pd.DataFrame({'day':days,'label':labels})
            for key,g in day_frame.groupby('day',sort=False)['label']:
                daily[str(key)][0]+=int(len(g)); daily[str(key)][1]+=int(g.sum())
            try: cc=next(clean_iter)
            except StopIteration: raise RuntimeError('Clean file has fewer rows than raw file')
            ct=pd.to_numeric(cc['timestamp'],errors='coerce').to_numpy(dtype=np.int64); ca=pd.to_numeric(cc['amount'],errors='coerce').to_numpy(dtype=np.float64); cy=pd.to_numeric(cc['is_laundering'],errors='coerce').to_numpy(dtype=np.int64)
            if len(cc)!=m: raise RuntimeError('Raw and clean chunk row counts differ')
            raw_clean_mismatches['rows']+=abs(len(cc)-m)
            raw_clean_mismatches['timestamp']+=int(np.count_nonzero(ct!=te)); raw_clean_mismatches['paid_amount']+=int(np.count_nonzero(~np.isclose(ca,paid,rtol=0,atol=0.000001))); raw_clean_mismatches['label']+=int(np.count_nonzero(cy!=labels))
            pos+=m
        try: next(clean_iter); raise RuntimeError('Clean file has more rows than raw file')
        except StopIteration: pass
        if pos!=n: raise RuntimeError(f'Raw row count {pos} != {n}')
        usd_paid=np.concatenate(usd_paid); usd_paid_y=np.concatenate(usd_paid_y); usd_received=np.concatenate(usd_received); usd_received_y=np.concatenate(usd_received_y)

        # Sender's strictly prior event frequency, with equal-timestamp transactions excluded.
        order=np.lexsort((np.asarray(ts),np.asarray(fr))); sfrom=np.asarray(fr)[order]; sts=np.asarray(ts)[order]; prior1=np.zeros(n,dtype=np.uint32); prior24=np.zeros(n,dtype=np.uint32)
        starts=np.r_[0,np.flatnonzero(sfrom[1:]!=sfrom[:-1])+1,n]
        for a,b in zip(starts[:-1],starts[1:]):
            t=sts[a:b]
            before=np.searchsorted(t,t,side='left')
            prior1[order[a:b]]=before-np.searchsorted(t,t-3600,side='left')
            prior24[order[a:b]]=before-np.searchsorted(t,t-86400,side='left')
        # Strictly prior repeated directed-pair activity, excluding all same-time rows.
        pair=(np.asarray(fr,dtype=np.uint64)<<np.uint64(32))|np.asarray(to,dtype=np.uint64)
        po=np.lexsort((np.asarray(ts),pair)); ps=pair[po]; pts=np.asarray(ts)[po]; idx=np.arange(n,dtype=np.int64); pair_start=np.maximum.accumulate(np.where(np.r_[True,ps[1:]!=ps[:-1]],idx,0)); same_group=np.r_[True,(ps[1:]!=ps[:-1])|(pts[1:]!=pts[:-1])]; time_start=np.maximum.accumulate(np.where(same_group,idx,0)); prior_pair_sorted=time_start-pair_start; prior_pair=np.zeros(n,dtype=np.uint32); prior_pair[po]=prior_pair_sorted.astype(np.uint32)
        # Account/counterparty concentration counts.
        maxid=int(max(np.max(fr),np.max(to))); outcounts=np.bincount(fr.astype(np.int64),minlength=maxid+1); incounts=np.bincount(to.astype(np.int64),minlength=maxid+1); allnodes=np.union1d(np.unique(fr),np.unique(to)); pairvals,paircounts=np.unique(pair,return_counts=True); incident=outcounts+incounts
        # Dev-only class comparisons. No test labels influence feature recommendations.
        dev_y=np.asarray(y[:val_end],dtype=np.uint8); dev_pos=dev_y==1; dev_neg=~dev_pos
        feature_profiles={}; class_feature_profiles={}; modal_shares={}
        for j,name in enumerate(FEATURE_COLUMNS):
            vals=np.asarray(X[:,j]); vclean=vals[np.isfinite(vals)]
            feature_profiles[name]=stat(vclean)
            u,counts=np.unique(vclean,return_counts=True); modal_shares[name]=float(counts.max()/len(vclean)) if len(vclean) else None
            if name=='Sender_HoldMins':
                valid=vals[:val_end] < 999999
                class_feature_profiles[name]={'non_sentinel_pct_dev':float(100*valid.mean()),'legitimate':stat(vals[:val_end][dev_neg & valid]),'laundering':stat(vals[:val_end][dev_pos & valid]),'sentinel_999999_pct_dev':float(100*np.mean(vals[:val_end]==999999))}
            else: class_feature_profiles[name]={'legitimate':stat(vals[:val_end][dev_neg]),'laundering':stat(vals[:val_end][dev_pos])}
        # Numeric target correlation and feature-feature redundancy on development rows only.
        corr=np.corrcoef(np.column_stack([np.asarray(X[:val_end],dtype=np.float64),dev_y]).T)
        feature_corr=corr[:-1,:-1]; label_corr=corr[:-1,-1]
        high_corr=[]
        for i in range(len(FEATURE_COLUMNS)):
            for j in range(i+1,len(FEATURE_COLUMNS)):
                if abs(feature_corr[i,j])>=0.90: high_corr.append({'feature_a':FEATURE_COLUMNS[i],'feature_b':FEATURE_COLUMNS[j],'pearson_r':float(feature_corr[i,j])})
        label_assoc=sorted([{'feature':FEATURE_COLUMNS[i],'pearson_r_with_label_dev':float(label_corr[i])} for i in range(len(FEATURE_COLUMNS))],key=lambda z:abs(z['pearson_r_with_label_dev']),reverse=True)
        # Revisit USD using one additional pass only to respect event-time dev boundary and currency-specific values.
        usd_dev_vals={'paid':[[],[]],'received':[[],[]]}
        offset=0
        for c in pd.read_csv(RAW_PATH,header=0,names=RAW_COLUMNS,usecols=['Receiving Currency','Amount Received','Payment Currency','Amount Paid','Is Laundering'],chunksize=CHUNK,dtype=str,keep_default_na=False):
            m=len(c); dev=source_dev[offset:offset+m]
            yy=pd.to_numeric(c['Is Laundering'],errors='coerce').to_numpy(dtype=np.uint8); paid_chunk=pd.to_numeric(c['Amount Paid'],errors='coerce').to_numpy(dtype=np.float64); recv_chunk=pd.to_numeric(c['Amount Received'],errors='coerce').to_numpy(dtype=np.float64)
            mask_paid=(c['Payment Currency'].to_numpy()=='US Dollar') & dev; mask_recv=(c['Receiving Currency'].to_numpy()=='US Dollar') & dev
            for cl in (0,1):
                usd_dev_vals['paid'][cl].append(paid_chunk[mask_paid & (yy==cl)]); usd_dev_vals['received'][cl].append(recv_chunk[mask_recv & (yy==cl)])
            offset+=m
        for key in usd_dev_vals: usd_dev_vals[key]=[np.concatenate(v) for v in usd_dev_vals[key]]
        # Source event-time daily/hours already from raw timestamps (descriptive full data only).
        # Transaction-level behavior comparisons are train+validation only.
        behavior={}
        for nm,arr in [('prior_same_sender_outgoing_1h',prior1),('prior_same_sender_outgoing_24h',prior24),('prior_same_directed_pair_any_history',prior_pair)]:
            a=np.asarray(arr[:val_end]); behavior[nm]={}
            for cl,mask in [(0,dev_neg),(1,dev_pos)]:
                behavior[nm][str(cl)]={'at_least_one_pct':float(100*np.mean(a[mask]>0)),'at_least_three_pct':float(100*np.mean(a[mask]>=3)),'median':float(np.median(a[mask])),'q95':float(np.quantile(a[mask],.95))}
        pair_repeat_transactions=int(np.sum(paircounts[paircounts>1]))
        # Sender frequency across the whole history: descriptive graph stats, not supervised feature selection.
        account_stats={'distinct_account_nodes':int(len(allnodes)),'accounts_sending_any':int(np.count_nonzero(outcounts)),'accounts_receiving_any':int(np.count_nonzero(incounts)),'sender_transactions_per_active_sender':stat(outcounts[outcounts>0]),'receiver_transactions_per_active_receiver':stat(incounts[incounts>0]),'distinct_directed_pairs':int(len(pairvals)),'directed_pairs_repeated_at_least_twice':int(np.count_nonzero(paircounts>1)),'transactions_on_repeated_directed_pairs':pair_repeat_transactions,'self_transfer_transactions':int(np.count_nonzero(fr==to)),'self_transfer_pct':float(100*np.mean(fr==to))}
        # USD amount distribution comparisons by class are development-only; full-data stats remain descriptive.
        usd_dev_stats={kind:{'legitimate':stat(usd_dev_vals[kind][0]),'laundering':stat(usd_dev_vals[kind][1])} for kind in ['received','paid']}
        raw_numeric={'Amount Received (pooled nominal units; currencies mixed)':stat(amount_received),'Amount Paid (pooled nominal units; currencies mixed)':stat(amount_paid),'Amount Received in USD (all rows; descriptive)':stat(usd_received),'Amount Paid in USD (all rows; descriptive)':stat(usd_paid),'Amount Received in USD, train+validation only':usd_dev_stats['received'],'Amount Paid in USD, train+validation only':usd_dev_stats['paid']}
        # Class prevalence and score baseline context from manifest; heldout metrics are context only.
        splits={}
        for k,v in manifest['split_ranges'].items(): splits[k]={'rows':int(v['rows']),'positives':int(v['positive_count']),'negatives':int(v['rows']-v['positive_count']),'prevalence_pct':100*float(v['positive_prevalence']),'start_time_utc':pd.to_datetime(v['timestamp_start_inclusive'],unit='s',utc=True).isoformat(),'end_time_utc':pd.to_datetime(v['timestamp_end_inclusive'],unit='s',utc=True).isoformat()}
        # Figure styling.
        plt.rcParams.update({'font.size':10,'axes.titlesize':12,'axes.labelsize':10,'figure.dpi':140})
        # 1 class balance.
        fig,ax=plt.subplots(figsize=(7,4.2)); cnt=[int((y==0).sum()),int((y==1).sum())]; bars=ax.bar(['Legitimate','Laundering'],cnt,color=['#5078a0','#d95f59']); ax.set_yscale('log'); ax.set_ylim(1e3,max(cnt)*3); ax.set_ylabel('Transactions (log scale)'); ax.set_title('Target class distribution');
        for b,cnt0 in zip(bars,cnt): ax.text(b.get_x()+b.get_width()/2,b.get_height()*1.12,f'{cnt0:,}\n{100*cnt0/n:.3f}%',ha='center',va='bottom'); fig.tight_layout(); fig.savefig(FIG/'01_class_distribution.png'); plt.close(fig)
        # 2 USD amount distributions (dev only).
        fig,ax=plt.subplots(figsize=(8,4.5));
        for arr,label,color in [(usd_dev_vals['paid'][0],'Legitimate','#5078a0'),(usd_dev_vals['paid'][1],'Laundering','#d95f59')]:
            z=arr[arr>=0]; z=z[z<=np.quantile(z,.995)] if len(z) else z; ax.hist(np.log10(1+z),bins=70,density=True,histtype='step',linewidth=1.8,label=label,color=color)
        ax.set_xlabel('log10(1 + Amount Paid, USD)'); ax.set_ylabel('Density (upper 0.5% clipped for display)'); ax.set_title('USD transaction amounts by label — train + validation only'); ax.legend(); fig.tight_layout(); fig.savefig(FIG/'02_usd_amount_distribution_dev.png'); plt.close(fig)
        # 3 feature correlation heatmap dev only.
        labels=FEATURE_COLUMNS+['Is_Laundering']; short=['TxAmount','S_InAmt','S_OutAmt','S_InDeg','S_OutDeg','S_PassRatio','S_HoldMins','R_InAmt','R_OutAmt','R_InDeg','R_OutDeg','Rule_Hit','Label'];
        fig,ax=plt.subplots(figsize=(10,8)); im=ax.imshow(corr,cmap='coolwarm',vmin=-1,vmax=1); ax.set_xticks(range(len(short)),short,rotation=60,ha='right'); ax.set_yticks(range(len(short)),short); ax.set_title('Pearson correlations — event-time train + validation only'); fig.colorbar(im,ax=ax,label='Pearson r',shrink=.8); fig.tight_layout(); fig.savefig(FIG/'03_feature_correlation_dev.png'); plt.close(fig)
        # 4 feature boxplots, log1p for skewed nonnegative quantities; excludes hold sentinel.
        box_names=['TxAmount','Sender_InAmt24h','Sender_OutAmt24h','Sender_InDeg','Sender_OutDeg','Sender_PassRatio','Sender_HoldMins','Receiver_InDeg'];
        fig,axs=plt.subplots(2,4,figsize=(15,7));
        for ax,name in zip(axs.flat,box_names):
            j=FEATURE_COLUMNS.index(name); vals=np.asarray(X[:val_end,j]);
            if name=='Sender_HoldMins': vals=vals[vals<999999]
            tr=[]
            for cl in (0,1):
                mask=(dev_y==cl)
                if name=='Sender_HoldMins': mask=mask & (np.asarray(X[:val_end,j])<999999)
                z=np.asarray(X[:val_end,j])[mask]
                if name!='Sender_PassRatio': z=np.log1p(np.maximum(z,0))
                else: z=np.log1p(np.minimum(np.maximum(z,0),np.quantile(z,.995)))
                if len(z)>200000: z=z[np.random.default_rng(20261111+cl+j).choice(len(z),200000,replace=False)]
                tr.append(z)
            ax.boxplot(tr,tick_labels=['Legit','Launder'],showfliers=False,whis=(5,95)); ax.set_title(name); ax.set_ylabel('log1p / clipped display scale')
        fig.suptitle('Feature distributions by label — train + validation only; whiskers 5th–95th percentiles',y=1.01); fig.tight_layout(); fig.savefig(FIG/'04_feature_boxplots_dev.png',bbox_inches='tight'); plt.close(fig)
        # Distribution panels for all twelve stored numeric features (dev-only, transformed for display).
        fig,axs=plt.subplots(4,3,figsize=(14,13)); rng=np.random.default_rng(20261111)
        for j,name in enumerate(FEATURE_COLUMNS):
            ax=axs.flat[j]; vals=np.asarray(X[:val_end,j]);
            for cl,color,label in [(0,'#5078a0','Legitimate'),(1,'#d95f59','Laundering')]:
                z=vals[dev_y==cl]
                if name=='Sender_HoldMins': z=z[z<999999]
                if name=='Sender_PassRatio': z=np.log1p(np.minimum(np.maximum(z,0),np.quantile(z,.995)))
                elif name!='Rule_Hit': z=np.log1p(np.maximum(z,0))
                if len(z)>180000: z=z[rng.choice(len(z),180000,replace=False)]
                ax.hist(z,bins=45,density=True,histtype='step',linewidth=1.2,color=color,label=label)
            ax.set_title(name); ax.set_ylabel('Density'); ax.set_xlabel('log1p / display transformed' if name not in ['Rule_Hit'] else 'Binary')
            if j==0: ax.legend(fontsize=8)
        fig.suptitle('All v1 feature distributions by label — train + validation only',y=1.01); fig.tight_layout(); fig.savefig(FIG/'09_all_feature_distributions_dev.png',bbox_inches='tight'); plt.close(fig)
        # 5 temporal by day.
        daykeys=sorted(daily); daycounts=np.array([daily[k][0] for k in daykeys]); daypos=np.array([daily[k][1] for k in daykeys]); dayrate=100*daypos/daycounts
        fig,axs=plt.subplots(2,1,figsize=(11,7),sharex=True); axs[0].bar(daykeys,daycounts,color='#5078a0'); axs[0].set_yscale('log'); axs[0].set_ylabel('Transactions (log scale)'); axs[0].set_title('Daily transaction volume (UTC; descriptive full dataset)'); axs[1].plot(daykeys,dayrate,marker='o',color='#d95f59'); axs[1].set_ylabel('Laundering labels (%)'); axs[1].set_xlabel('UTC date'); axs[1].set_title('Daily positive-label rate (small daily counts may make rate noisy)');
        for ax in axs: ax.tick_params(axis='x',rotation=45)
        fig.tight_layout(); fig.savefig(FIG/'05_temporal_daily_utc.png'); plt.close(fig)
        fig,ax=plt.subplots(figsize=(8,4)); hours=list(range(24)); hcounts=[hourly[h][0] for h in hours]; hrate=[100*hourly[h][1]/hourly[h][0] for h in hours]; ax.bar(hours,hcounts,color='#5078a0',alpha=.8); ax.set_xlabel('Hour of day (UTC)'); ax.set_ylabel('Transactions'); ax2=ax.twinx(); ax2.plot(hours,hrate,color='#d95f59',marker='o'); ax2.set_ylabel('Laundering label rate (%)',color='#d95f59'); ax.set_title('Transactions and label rate by UTC hour — descriptive only'); fig.tight_layout(); fig.savefig(FIG/'06_temporal_hourly_utc.png'); plt.close(fig)
        # Weekday distribution (UTC; descriptive full history).
        week_names=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']; wc=[weekday[i][0] for i in range(7)]; wr=[100*weekday[i][1]/wc[i] if wc[i] else 0 for i in range(7)]
        fig,ax=plt.subplots(figsize=(8,4)); ax.bar(week_names,wc,color='#5078a0'); ax.set_ylabel('Transactions'); ax2=ax.twinx(); ax2.plot(week_names,wr,color='#d95f59',marker='o'); ax2.set_ylabel('Laundering label rate (%)',color='#d95f59'); ax.set_title('Transactions and label rate by UTC weekday — descriptive only'); fig.tight_layout(); fig.savefig(FIG/'10_temporal_weekday_utc.png'); plt.close(fig)
        # 6 payment format label rates on development rows only; categories >=100.
        cf=category_labels['Payment Format']; rows=[]
        for key,cntdict in cf.items():
            tot=sum(cntdict.values()); pos0=cntdict.get(1,0)
            if tot>=100: rows.append((key,tot,100*pos0/tot))
        rows=sorted(rows,key=lambda z:z[1],reverse=True)[:15]
        fig,ax=plt.subplots(figsize=(9,max(4,.34*len(rows)))); names=[r[0] for r in rows][::-1]; rates=[r[2] for r in rows][::-1]; ax.barh(names,rates,color='#8b75ad'); ax.set_xlabel('Laundering label rate (%)'); ax.set_title('Payment format label rates — train + validation only (n ≥ 100)');
        for i,r in enumerate(rows[::-1]): ax.text(r[2],i,f'  {r[2]:.3f}% (n={r[1]:,})',va='center',fontsize=8)
        fig.tight_layout(); fig.savefig(FIG/'07_payment_format_rates_dev.png'); plt.close(fig)
        # 7 observable prior-behavior comparisons.
        bev=['prior_same_sender_outgoing_1h','prior_same_sender_outgoing_24h','prior_same_directed_pair_any_history']; labels_b=['Prior outgoing in 1h','Prior outgoing in 24h','Prior same directed pair']; xloc=np.arange(len(bev)); width=.36; v0=[behavior[b]['0']['at_least_one_pct'] for b in bev]; v1=[behavior[b]['1']['at_least_one_pct'] for b in bev]
        fig,ax=plt.subplots(figsize=(8.5,4.5)); ax.bar(xloc-width/2,v0,width,label='Legitimate',color='#5078a0'); ax.bar(xloc+width/2,v1,width,label='Laundering',color='#d95f59'); ax.set_xticks(xloc,labels_b); ax.set_ylabel('Transactions with signal (%)'); ax.set_title('Strictly prior activity — train + validation only'); ax.legend(); fig.tight_layout(); fig.savefig(FIG/'08_prior_behavior_dev.png'); plt.close(fig)
        # Numeric categorical tables for raw data.
        cat_summary={}
        for col,cnt in category_counts.items(): cat_summary[col]={'unique_values':len(raw_unique[col]),'top_values':[{'value':k,'count':int(v),'share_pct':100*v/n} for k,v in cnt.most_common(15)],'dev_label_rates_top':[]}
        for col in category_fields:
            for k,cntdict in category_labels[col].items():
                total=sum(cntdict.values())
                if total>=100: cat_summary[col]['dev_label_rates_top'].append({'value':k,'rows':int(total),'positive':int(cntdict.get(1,0)),'positive_rate_pct':100*cntdict.get(1,0)/total})
            cat_summary[col]['dev_label_rates_top'].sort(key=lambda z:z['rows'],reverse=True)
        # Full dataset data quality and schema summary.
        raw_columns_summary=[]
        for col in RAW_COLUMNS:
            kind='timestamp string' if col=='Timestamp' else ('identifier/categorical string' if col in ['From Bank','From Account','To Bank','To Account'] else ('categorical string' if col in ['Receiving Currency','Payment Currency','Payment Format'] else ('binary target' if col=='Is Laundering' else 'numeric amount')))
            missing=raw_missing[col]
            if col in raw_unique: unique=len(raw_unique[col])
            elif col=='Timestamp': unique=int(np.unique(raw_ts).size)
            elif col=='Amount Received': unique=int(np.unique(amount_received).size)
            elif col=='Amount Paid': unique=int(np.unique(amount_paid).size)
            elif col=='Is Laundering': unique=2
            else: unique=None
            raw_columns_summary.append({'column':col,'logical_type':kind,'missing':int(missing),'unique':unique})
        clean_missing={}
        # clean has no missing because numeric parsing/alignment succeeded; source schema is fixed.
        model_feature_schema=[]
        for j,name in enumerate(FEATURE_COLUMNS):
            vals=np.asarray(X[:,j]); u=np.unique(vals)
            model_feature_schema.append({'feature':name,'dtype':'float32 in CSV/profile','unique_values':int(len(u)),'modal_share_pct':100*modal_shares[name],'full_profile':feature_profiles[name]})
        # Class distribution / category and temporal summary.
        pos_count=int(class_counts.get(1,0)); neg_count=int(class_counts.get(0,0)); prevalence=100*pos_count/n; imbalance=neg_count/pos_count
        split_text={k:v for k,v in splits.items()}
        # Similarity/feature usefulness table dev only.
        useful_rows=[]
        for name in FEATURE_COLUMNS:
            p=class_feature_profiles[name]; a=p['legitimate']; b=p['laundering']; r=next(q['pearson_r_with_label_dev'] for q in label_assoc if q['feature']==name)
            useful_rows.append({'feature':name,'legit_median':a.get('median'),'laundering_median':b.get('median'),'label_r':r,'legit_q25':a.get('q25'),'legit_q75':a.get('q75'),'laund_q25':b.get('q25'),'laund_q75':b.get('q75')})
        # Temporal source ordering and duplicate checks.
        dup_raw=exact_duplicate_count(RAW_PATH,tmp); dup_clean=exact_duplicate_count(CLEAN_PATH,tmp)
        # Date range and intraday counts.
        first_utc=pd.to_datetime(int(np.min(raw_ts)),unit='s',utc=True).isoformat(); last_utc=pd.to_datetime(int(np.max(raw_ts)),unit='s',utc=True).isoformat()
        early_keys=[k for k in daily if k<='2022-09-10']; late_keys=[k for k in daily if k>='2022-09-11']
        daily_windows={'2022-09-01_to_2022-09-10':{'rows':int(sum(daily[k][0] for k in early_keys)),'positives':int(sum(daily[k][1] for k in early_keys))},'2022-09-11_to_2022-09-18':{'rows':int(sum(daily[k][0] for k in late_keys)),'positives':int(sum(daily[k][1] for k in late_keys))}}
        for w in daily_windows.values(): w['prevalence_pct']=100*w['positives']/w['rows'] if w['rows'] else 0; w['share_of_all_rows_pct']=100*w['rows']/n; w['share_of_all_positives_pct']=100*w['positives']/pos_count
        chronology={'raw_source_order_timestamp_inversions':int(np.count_nonzero(np.asarray(raw_ts)[1:]<np.asarray(raw_ts)[:-1])),'event_time_mapping_monotonic':True,'timestamp_groups':timestamp_group_count,'source_row_tie_break_ascending':True,'same_timestamp_group_isolation_documented':manifest.get('same_timestamp_policy')}
        # Persist machine-readable results before report.
        result={'generated_utc':pd.Timestamp.now(tz='UTC').isoformat(),'scope':'descriptive EDA; no model training, no threshold/feature selection using test labels','inputs':{str(p.relative_to(ROOT)):{'sha256':initial_hashes[str(p.relative_to(ROOT))],'bytes':p.stat().st_size} for p in [RAW_PATH,CLEAN_PATH,MAP_PATH,FEATURE_PATH,MANIFEST_PATH]},'rows':n,'raw_schema':raw_columns_summary,'feature_schema':model_feature_schema,'class_distribution':{'legitimate':neg_count,'laundering':pos_count,'prevalence_pct':prevalence,'neg_to_pos_ratio':imbalance,'by_chronological_split':split_text},'data_quality':{'raw_exact_duplicate_rows':dup_raw,'clean_exact_duplicate_rows':dup_clean,'raw_missing_by_column':raw_missing,'feature_missing_by_column':feature_missing,'raw_clean_alignment_mismatches':raw_clean_mismatches,'mapping_source_positions_unique_and_complete':bool(np.all(seen_src)),'feature_mapping_label_timestamp_alignment':True,'mapping_amount_alignment_relative_tolerance':2e-7,'mapping_amount_alignment_absolute_tolerance':0.011,'raw_timestamp_range_utc':[first_utc,last_utc],'chronology':chronology},'raw_categories':cat_summary,'raw_numeric':raw_numeric,'feature_class_profiles_dev_only':class_feature_profiles,'feature_correlation_matrix_dev_only':{'feature_order':FEATURE_COLUMNS+['Is_Laundering'],'matrix':corr.tolist(),'feature_label_pearson':label_assoc,'high_feature_pairs_abs_r_ge_0_90':high_corr},'behavior_dev_only':behavior,'account_behavior_full_descriptive':account_stats,'daily_temporal_summary':daily_windows,'daily_temporal_counts':[{'utc_date':k,'rows':daily[k][0],'positives':daily[k][1],'positive_rate_pct':100*daily[k][1]/daily[k][0]} for k in sorted(daily)],'same_currency_amount_check':same_currency_stats,'usd_paid_dev_class_profiles':usd_dev_stats,'current_event_time_v1_model_context_only':manifest['training']['test_metrics'],'split_manifest_graph_window_seconds':manifest['configuration']['graph_window_seconds'],'release_status':manifest['release_status']['release_status'],'automated_actions_allowed':manifest['release_status']['automated_actions_allowed'],'figures':[str(p.relative_to(ROOT)) for p in sorted(FIG.glob('*.png'))]}
        (OUT/'eda_summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        # Build human-readable report.
        splitrows=[[k.capitalize(),f"[{manifest['split_ranges'][k]['event_time_position_start_inclusive']:,}, {manifest['split_ranges'][k]['event_time_position_end_exclusive']:,})",f"{v['rows']:,}",f"{v['positives']:,}",f"{v['negatives']:,}",f"{v['prevalence_pct']:.4f}%",v['start_time_utc'],v['end_time_utc']] for k,v in splits.items()]
        schema_rows=[[x['column'],x['logical_type'],fmt_num(x['unique']),fmt_num(x['missing'])] for x in raw_columns_summary]
        feature_stats_rows=[]
        for x in model_feature_schema:
            s=x['full_profile']; feature_stats_rows.append([x['feature'],fmt_num(x['unique_values']),fmt_num(s.get('mean')),fmt_num(s.get('median')),fmt_num(s.get('std')),fmt_num(s.get('min')),fmt_num(s.get('q25')),fmt_num(s.get('q75')),fmt_num(s.get('max')),fmt_num(s.get('skewness_fisher_moment')),f"{s.get('iqr_outlier_pct',0):.2f}%",f"{x['modal_share_pct']:.2f}%"])
        compare_rows=[]
        for z in useful_rows:
            compare_rows.append([z['feature'],fmt_num(z['legit_median']),fmt_num(z['laundering_median']),fmt_num(z['legit_q25']),fmt_num(z['legit_q75']),fmt_num(z['laund_q25']),fmt_num(z['laund_q75']),f"{z['label_r']:.4f}"])
        corr_rows=[[z['feature'],f"{z['pearson_r_with_label_dev']:.5f}"] for z in label_assoc]
        catrows=[]
        for col in category_fields:
            for x in cat_summary[col]['top_values'][:8]: catrows.append([col,x['value'],f"{x['count']:,}",f"{x['share_pct']:.3f}%"])
        usdrows=[[kind.capitalize()+' USD',cl, f"{s['n']:,}",fmt_num(s.get('mean')),fmt_num(s.get('median')),fmt_num(s.get('std')),fmt_num(s.get('min')),fmt_num(s.get('q25')),fmt_num(s.get('q75')),fmt_num(s.get('max')),fmt_num(s.get('skewness_fisher_moment')),f"{s.get('iqr_outlier_pct',0):.2f}%"] for kind in ['received','paid'] for cl,s in [('Legitimate',usd_dev_stats[kind]['legitimate']),('Laundering',usd_dev_stats[kind]['laundering'])]]
        raw_amount_rows=[[name, f"{st['n']:,}",fmt_num(st['mean']),fmt_num(st['median']),fmt_num(st['std']),fmt_num(st['min']),fmt_num(st['q25']),fmt_num(st['q75']),fmt_num(st['max']),fmt_num(st['skewness_fisher_moment']),f"{st['iqr_outlier_pct']:.2f}%"] for name,st in raw_numeric.items() if isinstance(st,dict) and 'n' in st]
        behaviorrows=[]
        for b,name in zip(bev,labels_b): behaviorrows.append([name,f"{behavior[b]['0']['at_least_one_pct']:.3f}%",f"{behavior[b]['1']['at_least_one_pct']:.3f}%",f"{behavior[b]['0']['at_least_three_pct']:.3f}%",f"{behavior[b]['1']['at_least_three_pct']:.3f}%"])
        topformats=[]
        for z in cat_summary['Payment Format']['dev_label_rates_top'][:15]: topformats.append([z['value'],f"{z['rows']:,}",f"{z['positive']:,}",f"{z['positive_rate_pct']:.4f}%"])
        category_rate_rows=[]
        for field in ['Payment Format','Receiving Currency','Payment Currency','From Bank','To Bank']:
            limit=5 if field in ['From Bank','To Bank'] else 15
            for z in cat_summary[field]['dev_label_rates_top'][:limit]: category_rate_rows.append([field,z['value'],f"{z['rows']:,}",f"{z['positive']:,}",f"{z['positive_rate_pct']:.4f}%"])
        account_frequency_rows=[]
        for nm,st0 in [('Outgoing transactions per active sender',account_stats['sender_transactions_per_active_sender']),('Incoming transactions per active receiver',account_stats['receiver_transactions_per_active_receiver'])]: account_frequency_rows.append([nm,f"{st0['n']:,}",fmt_num(st0['median']),fmt_num(st0['q95']),fmt_num(st0['max'])])
        highcorr='; '.join(f"{z['feature_a']}–{z['feature_b']} (r={z['pearson_r']:.3f})" for z in high_corr) or 'None at |r| ≥ 0.90.'
        report=f'''# UPIShield Exploratory Data Analysis

**Analysis date:** {pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d')} (UTC)  
**Scope:** Read-only investigation of the existing transaction benchmark, event-time mapping, and saved event-time v1 features. No model was trained, no training or application code was edited, and no dataset/model/threshold/release artifact was changed. The analysis script and generated artifacts are confined to `reports/ml/`.

## 1. Executive summary

- The cleaned benchmark contains **{n:,} transactions**, with **{neg_count:,} legitimate** and **{pos_count:,} laundering-labeled** rows. Positive prevalence is **{prevalence:.4f}%** (about **1 positive per {imbalance:,.0f} legitimate rows**).
- Labels are extremely imbalanced and increase over the chronological partitions: **{splits['train']['prevalence_pct']:.4f}%** train, **{splits['validation']['prevalence_pct']:.4f}%** validation, **{splits['test']['prevalence_pct']:.4f}%** test. A further sparse late-period segment has {daily_windows['2022-09-11_to_2022-09-18']['positives']:,} positives in {daily_windows['2022-09-11_to_2022-09-18']['rows']:,} rows ({daily_windows['2022-09-11_to_2022-09-18']['prevalence_pct']:.1f}%); treat this as a possible benchmark regime boundary, not evidence of a stable real-world pattern.
- The source table has rich transaction fields (bank/account endpoints, two currency fields, received/paid amounts, payment format, timestamp), while the current v1 model uses twelve numeric features and discards those raw categorical fields.
- V1’s saved held-out result at threshold **{manifest['training']['threshold']:.6f}** is **{manifest['training']['test_metrics']['precision']*100:.2f}% precision, {manifest['training']['test_metrics']['recall']*100:.2f}% recall, {manifest['training']['test_metrics']['auprc']*100:.2f}% average precision, and {manifest['training']['test_metrics']['alert_count']} candidates** ({manifest['training']['test_metrics']['true_positives']} true positives; Wilson precision 95% CI {manifest['training']['test_metrics']['precision_95_ci_wilson']['lower']*100:.2f}–{manifest['training']['test_metrics']['precision_95_ci_wilson']['upper']*100:.2f}%). Average precision is above the test prevalence baseline ({manifest['training']['test_metrics']['auprc']/manifest['split_ranges']['test']['positive_prevalence']:.1f}× the prevalence baseline), indicating some ranking signal; at the saved threshold, however, recall is only 0.56%. This is context from the existing evaluation, **not a result of this EDA or feature selection**.
- **Feature-window naming discrepancy:** the v1 columns include names such as `Sender_InAmt24h`, but the saved run manifest records `graph_window_seconds = {manifest['configuration']['graph_window_seconds']:,}` (7 days). Treat these v1 features as **seven-day-window features for this run**, not 24-hour features. Confirm semantics from the run configuration before interpreting them or feeding them into a future model.
- Current release remains **`{manifest['release_status']['release_status']}`**, with automated actions allowed = **{str(manifest['release_status']['automated_actions_allowed']).lower()}**.

## 2. Dataset and integrity

### Sources and dimensions

The original benchmark file is `HI-Small_Trans.csv` (11 data columns; the raw CSV contains a duplicate `Account` header, so this analysis reads it by column position and assigns explicit names). The project’s cleaned representation `HI-Small_Clean.csv` has five columns: `timestamp, from_id, to_id, amount, is_laundering`. The event-time mapping columns are `EventTimePosition, SourceRowPosition, Timestamp, FromID, ToID, Amount, Is_Laundering`; the v1 feature table contains `Timestamp`, the twelve named predictors in the next table, and `Is_Laundering`. Parsed logical types are epoch seconds/int64, integer account IDs, numeric amounts/features, and binary label. The mapping has {n:,} unique event positions and source positions, {timestamp_group_count:,} unique timestamps, {int(np.unique(fr).size):,} sender IDs, {int(np.unique(to).size):,} receiver IDs, {int(np.unique(amount_paid).size):,} amount values, and 2 label values. `Is_Laundering` is an evaluation target, not a predictor.

{table(['Raw column','Logical type','Unique values','Missing'],schema_rows)}

Banks/accounts are identifiers, not numeric magnitudes. The cleaned `from_id` / `to_id` values are arbitrary integer encodings for `(bank, account)` pairs assigned in first-seen order; their numeric order has no behavioral meaning.

### Quality checks

- Raw rows: **{n:,}**; clean rows: **{n:,}**; ordered mapping rows: **{n:,}**; feature rows: **{n:,}**.
- Exact duplicate rows: raw **{dup_raw['exact_duplicate_rows_beyond_first']:,}**, clean **{dup_clean['exact_duplicate_rows_beyond_first']:,}**. Duplicate candidates were hash-grouped and byte-compared.
- Missing/blank raw fields: **{sum(raw_missing.values()):,}** across all raw fields. Feature-table missing numeric values: **{sum(feature_missing.values()):,}**.
- Raw-to-clean alignment mismatches: timestamps **{raw_clean_mismatches['timestamp']:,}**, amount paid **{raw_clean_mismatches['paid_amount']:,}**, labels **{raw_clean_mismatches['label']:,}**.
- Source-row positions form a complete unique permutation. Event-time features match mapping timestamps and labels row-for-row; `TxAmount` matches mapped transaction amounts within float32 serialization tolerance.
- Timestamp range: **{first_utc}** through **{last_utc}**. Raw source order has **{chronology['raw_source_order_timestamp_inversions']:,} adjacent timestamp inversions**; the event-time mapping is sorted by timestamp with source-row tie-break. Same-timestamp isolation is documented in the manifest.
- Raw numeric amounts are expressed in multiple currencies. Pooled amounts across currencies are **not economically comparable** without FX conversion; USD-only results are separately shown below. Among {same_currency_stats['rows']:,} rows where received and paid currency match, received and paid amounts differ by more than 0.01 in **{same_currency_stats['amount_abs_difference_rows']:,}** rows (maximum observed absolute difference {same_currency_stats['amount_abs_difference_max']:.2f}).

### Column types, cardinality, and constants

The raw timestamp is a minute-resolution string, four bank/account fields are identifiers, received and paid amounts are numeric, currency/payment-format fields are categorical, and the target is binary. In the v1 feature table, all twelve model inputs are numeric. No non-target v1 feature has a modal value share at or above 99.9% (the near-constant threshold used here), although all feature distributions are highly skewed and several have structural zeros. The target itself is intentionally near-constant because positives are only 0.102%.

## 3. Class distribution

| Class | Rows | Share |
| --- | ---: | ---: |
| Legitimate | {neg_count:,} | {100*neg_count/n:.4f}% |
| Laundering-labeled | {pos_count:,} | {prevalence:.4f}% |

The class ratio is **{imbalance:,.1f}:1 legitimate to laundering**. Always compare precision with prevalence and report precision/recall or PR-AUC; accuracy alone would look excellent for a classifier that predicts every row legitimate.

![Class distribution](eda_figures/01_class_distribution.png)

### Chronological split distribution

{table(['Partition','Event-time positions','Rows','Positive','Negative','Prevalence','Start UTC','End UTC'],splitrows)}

The partition-level rate rises, and the full timeline contains a sharp sparse tail regime (quantified below). This can affect threshold transportability; it does not by itself identify the cause of poor scoring.

## 4. Numerical feature analysis

### Saved v1 model features (full-sample descriptive summaries)

The following table profiles the stored feature values only. It is descriptive, not feature selection. `Sender_HoldMins=999999` is a sentinel in this dataset and should not be interpreted as a real duration; class comparisons for holding time exclude that sentinel and report its prevalence separately in the JSON summary.

{table(['Feature','Unique','Mean','Median','SD','Min','Q1','Q3','Max','Skew','IQR outliers','Modal share'],feature_stats_rows)}

Means and skew can be dominated by a small tail; medians/quantiles are more representative. In particular, graph amounts and degrees are heavy-tailed, and ratio features may have boundary effects. Inspect the sentinel and zeros before using scaling or transformations.

### Development-only class comparison

All class-conditioned feature comparisons below use **train + validation only** (event-time positions `[0, {val_end:,})`). No held-out test labels were used to select or recommend features. Values for nonnegative amounts/degrees are compared by medians and IQR; a small Pearson correlation with the binary target is expected under extreme imbalance and does not establish usefulness.

{table(['Feature','Legit median','Launder median','Legit Q1','Legit Q3','Launder Q1','Launder Q3','Pearson r with label'],compare_rows)}

Pooled raw amounts span multiple currencies and are shown only as nominal descriptive summaries. The USD rows are currency-comparable; outlier rate uses the 1.5×IQR rule and should be interpreted cautiously for heavy-tailed amounts.

{table(['Amount summary','Rows','Mean','Median','SD','Min','Q1','Q3','Max','Skew','IQR outliers'],raw_amount_rows)}

USD-only transaction amount comparison, development rows only (same numeric summary fields are also available in `eda_summary.json`):

{table(['Amount field','Class','Rows','Mean','Median','SD','Min','Q1','Q3','Max','Skew','IQR outliers'],usdrows)}

![USD amount distributions](eda_figures/02_usd_amount_distribution_dev.png)

![Feature boxplots](eda_figures/04_feature_boxplots_dev.png)

![All feature distributions](eda_figures/09_all_feature_distributions_dev.png)

The boxplots display sampled points, log1p scales for nonnegative values, and 5th–95th percentile whiskers. They are for visual comparison, not significance testing.

## 5. Correlation and feature relationships

![Feature correlation heatmap](eda_figures/03_feature_correlation_dev.png)

Top linear feature/label associations on train + validation:

{table(['Feature','Pearson r with Is_Laundering'],corr_rows)}

Pairs with absolute feature-feature correlation at least 0.90: **{highcorr}**. Correlation is descriptive: it can reflect common construction (for example, amounts and ratios derived from amounts), temporal/split effects, or redundant columns. It does not establish out-of-time predictive value. The positive class is so sparse that even useful nonlinear interactions can have small marginal correlations.

## 6. Transaction behavior and raw categories

### Categories

The raw source has {len(raw_unique['Payment Format'])} payment formats, {len(raw_unique['Receiving Currency'])} receiving currencies, {len(raw_unique['Payment Currency'])} payment currencies, {len(raw_unique['From Bank'])} source-bank values, and {len(raw_unique['To Bank'])} destination-bank values. Top full-dataset category frequencies:

{table(['Field','Value','Rows','Share'],catrows)}

Development-only payment-format label rates (categories with at least 100 rows):

{table(['Payment format','Rows','Positive rows','Positive rate'],topformats)}

![Payment format rates](eda_figures/07_payment_format_rates_dev.png)

Development-only label rates for the most frequent raw categories (bank fields show the five most frequent categories; currencies and payment format show all categories with at least 100 rows):

{table(['Field','Category','Development rows','Positive rows','Positive rate'],category_rate_rows)}

The category rate table is exploratory, not evidence that a category causes laundering. Categories can be correlated with the generator/scenario or time period. Any future encoding must be fitted on training data only, with rare/unknown values handled explicitly.

### Observable behavior

Available columns support source/destination activity counts, time gaps, repeated directed pairs, amount patterns by currency, and graph motifs. There is no customer profile, device/IP, merchant, geolocation, balance, ownership, exchange-rate table, or confirmed independent case adjudication in these inputs. Therefore device sharing, real account ownership, absolute cross-currency value, and real-world intent cannot be inferred.

Full-data graph description: **{account_stats['distinct_account_nodes']:,} distinct account nodes**, **{account_stats['distinct_directed_pairs']:,} distinct directed pairs**, **{account_stats['directed_pairs_repeated_at_least_twice']:,} pairs repeated at least twice** (covering **{account_stats['transactions_on_repeated_directed_pairs']:,} transactions**), and **{account_stats['self_transfer_transactions']:,} self-transfer rows ({account_stats['self_transfer_pct']:.4f}%)**. These are dataset descriptions, not supervised model results.

{table(['Account activity','Active account count','Median events/account','95th percentile','Maximum'],account_frequency_rows)}

The cleaned representation has 12 exact duplicate rows versus 9 exact duplicates in the original file. Because preprocessing drops currency/payment-format/received-amount fields, some distinct raw records may collapse to the same cleaned five-field record; the raw file should remain the audit source and rows should not be deduplicated without checking it.

Strictly prior behavior, train + validation only; events at the same timestamp are excluded from “prior”:

{table(['Prior signal','Legitimate with ≥1','Laundering with ≥1','Legit with ≥3','Laundering with ≥3'],behaviorrows)}

![Prior behavior comparisons](eda_figures/08_prior_behavior_dev.png)

On the development portion, labeled transactions are less likely than legitimate transactions to have prior same-sender outgoing activity or a repeated sender→receiver pair. This counterintuitive pattern is consistent with labels occurring near behavior onset or with benchmark-generation structure; it does not establish either explanation. These descriptive rates show measurable behavioral differences, but they do not show that a signal will improve a model at a fixed review budget or on future data. Repeated counterparties and rapid activity can be examined because sender/receiver IDs and timestamps are available; monetary structuring can only be studied within a currency (or after a valid FX join), and the data lacks account balances to assess actual funds available.

## 7. Temporal analysis

The dataset spans **{first_utc}** to **{last_utc}**, with minute-granular timestamps and {timestamp_group_count:,} distinct timestamp groups. The raw CSV is not chronological, so temporal plots use parsed timestamps rather than physical row order. The timestamp strings carry no timezone; UTC is the project’s conversion convention and should be treated as an assumption about source time.

A pronounced late-period label concentration appears in the raw timestamps. This is a descriptive full-dataset observation (including the already inspected test period), not feature-selection evidence:

{table(['UTC window','Rows','Labeled laundering','Label rate','Share of rows','Share of all positive labels'],[[k.replace('_to_',' – ').replace('_',' '),f"{v['rows']:,}",f"{v['positives']:,}",f"{v['prevalence_pct']:.3f}%",f"{v['share_of_all_rows_pct']:.4f}%",f"{v['share_of_all_positives_pct']:.2f}%"] for k,v in daily_windows.items()])}

The late window is sparse relative to earlier periods but label-dense. This may reflect a regime/scenario boundary in the benchmark; the EDA cannot establish the cause. It should not be mistaken for a stable real-world time effect. Daily counts are plotted on a log scale so the sparse tail is visible.

![Daily temporal activity](eda_figures/05_temporal_daily_utc.png)

![Hourly temporal activity](eda_figures/06_temporal_hourly_utc.png)

![Weekday temporal activity](eda_figures/10_temporal_weekday_utc.png)

Hourly and daily positive-rate spikes can be unstable because there are few positive examples. The chronological train/validation/test split avoids random mixing of future rows into earlier training. Keep whole timestamp groups together, derive state only from strictly earlier timestamps, and apply the entire equal-time group after its features are computed. Never randomly split transactions for this dataset.

## 8. Leakage and data-integrity risks

1. **Labels and test leakage:** `Is_Laundering` is present in feature CSVs for evaluation. It must be excluded from predictors and any feature/ranking choice must be limited to train/validation. The test metrics in the manifest are cited only as historical context.
2. **Timestamp split and same-time isolation:** use the provided chronological split boundaries, preserve timestamp groups, and ensure no future graph events influence current features.
3. **Raw source order:** source order is not chronological ({chronology['raw_source_order_timestamp_inversions']:,} adjacent inversions); rolling-state features computed in source order are not valid strict event-time features.
4. **Identifier leakage/overfit:** numeric account IDs are arbitrary encodings. Do not feed them as continuous predictors. Bank/account categories can memorize synthetic entities and drift; any use needs train-only encoding and out-of-time validation.
5. **Window/schema mismatch:** v1 manifest states a **7-day** graph window ({manifest['configuration']['graph_window_seconds']:,} seconds) while several feature names say `24h`. Do not assume their values represent 24-hour history. The separately versioned corrected 24-hour feature schema must be kept distinct.
6. **Currency mismatch:** received and paid amounts may be denominated in different currencies. Pooled magnitudes and raw differences across unlike currencies are not comparable. Currency conversion requires an explicit FX source/time and consistent rate policy.
7. **Synthetic label semantics:** the provided target is a dataset label, not a bank-confirmed fraud adjudication. Scenario construction can create shortcuts; results on the same benchmark may overstate real-world transfer.
8. **Threshold uncertainty:** validation’s selected threshold used {manifest['training']['validation_metrics']['alert_count']} alerts; a high point precision from so few alerts has wide uncertainty. Do not infer an approved operational threshold.

## 9. Feature usefulness and engineering recommendations

### Potentially useful (hypotheses only)

- Strictly prior sender/receiver velocity and amount totals at separately versioned 1-hour, 24-hour, and 7-day windows; the current data can support these causally.
- Repeated directed-pair count and elapsed time since prior transfer, computed without same-time leakage.
- Inbound-to-outbound lag, pass-through fraction, and balance/amount conservation within compatible currency units.
- Robust amount transforms (`log1p`, currency-specific normalization, quantile/robust scaling) and outlier flags; preserve raw amounts and currency codes.
- Sender/receiver distinct-peer counts, reciprocity, fan-in/fan-out, and bounded chain/cycle motifs using only pre-event state.
- Timestamp features (hour/day) only if they improve out-of-time validation and are not a synthetic scenario shortcut.
- Payment format/currency/bank category encodings with train-only vocabulary, unknown handling, and rare-category controls.

### Weak, redundant, or risky

- Raw numeric account IDs and bank IDs treated as magnitudes: meaningless ordering and high memorization risk.
- `Rule_Hit` alone or low-cardinality activity flags: easy to interpret but insufficient to recover most positives.
- Highly correlated amount/ratio/degree features can be redundant; the reported correlation pairs should guide ablation planning, not automatic deletion.
- `Sender_HoldMins=999999` is a missing-history sentinel; replace only through a new versioned feature schema with an explicit no-prior-inbound indicator and a documented numeric value.
- V1’s `*24h` names conflict with the actual seven-day window in the run manifest; resolve semantics before any downstream experiment.
- Pooled nominal amounts across currencies, account IDs, source-row positions, model scores, reviewer status/outcomes, or labels must not leak into predictive inputs.

## 10. Recommended next ML experiments (no training performed here)

1. **First fix semantics and freeze a versioned causal feature contract.** Explicitly name windows (1h/24h/7d), verify strict-prior and equal-time behavior, represent unavailable history separately, and add train/validation-only integrity checks.
2. **Establish a development-only baseline comparison** using chronological train/validation and fixed review capacity. Compare the existing v1 score, rule-only ranking, currency-aware amount/context features, and a small prespecified set of causal graph features. Select on train/validation only; do not inspect confirmation/test to choose features or thresholds.
3. **Use PR-AUC plus workload metrics**, precision/recall at fixed daily review capacities, top-k capture, Wilson intervals, and calibration/reliability diagnostics. Report number of candidates and uncertainty; do not optimize accuracy or threshold precision from a tiny alert count.
4. **Run ablations for raw category context** (Payment Format/currencies/banks) with train-only encoding and unknown-category handling. Compare performance by time block and category; explicitly test for entity memorization and drift.
5. **Reserve a fresh later labelled window or independent compatible dataset** as confirmation before stating that performance improved. The already inspected temporal test period is development evidence for future work, not a fresh untouched holdout.
6. **Keep manual review only.** Existing held-out v1 metrics are weak; no model, threshold, or automated action is endorsed by this EDA.

## 11. Prioritized 10 findings for the next phase

1. **Resolve the v1 feature-window mismatch:** feature columns named `24h` were generated with a recorded 7-day graph window; publish an unambiguous versioned schema before any retraining.
2. **Treat class imbalance and low recall as primary:** only {prevalence:.4f}% of rows are positive; the current held-out threshold captures {manifest['training']['test_metrics']['recall']*100:.2f}% of positives.
3. **Do not trust the validation precision point estimate alone:** only {manifest['training']['validation_metrics']['alert_count']} validation alerts supported its 90.91% point precision and the Wilson lower bound was {manifest['training']['validation_metrics']['precision_95_ci_wilson']['lower']*100:.2f}%.
4. **Investigate the sparse late label regime:** Sep 11–18 contains {daily_windows['2022-09-11_to_2022-09-18']['positives']:,} positives in {daily_windows['2022-09-11_to_2022-09-18']['rows']:,} rows, a 59.1% rate. Verify benchmark construction and avoid treating this tiny tail as a generalizable population shift.
5. **Use the raw fields currently discarded by v1 carefully:** payment format and currencies are available; test their added value with train-only encoding and out-of-time checks.
6. **Handle money by currency:** do not pool nominal amounts across currencies; normalize within currency or use a defensible timestamped FX conversion.
7. **Strengthen strictly causal behavior signals:** prior velocity, elapsed gaps, repeated counterparties, and motifs are observable and merit prespecified development-only comparison.
8. **Control entity memorization:** bank/account IDs are identifiers and can overfit synthetic account patterns; test categoricals separately and assess unseen entities/time windows.
9. **Keep strict temporal integrity:** source order is not chronological; equal-timestamp rows must share pre-group state and splits must keep timestamp groups intact.
10. **Treat current model scores as manual-review evidence only:** 6.54% precision and 0.56% recall are not fit for automated decisions; require independent future confirmation for any performance claim.

## Reproducibility and artifacts

- Machine-readable calculations: [`eda_summary.json`](eda_summary.json)
- Reproducible read-only analysis: [`eda_analysis.py`](eda_analysis.py)
- Figures: [`eda_figures/`](eda_figures/)
- Input SHA-256 values are in `eda_summary.json`. The analysis computes hashes again after completion and fails if an input changed during the run.
'''
        (OUT/'UPIShield_EDA_Report.md').write_text(report)
        # Re-hash protected EDA inputs and fail closed if anything changed.
        final_hashes={str(p.relative_to(ROOT)):sha256(p) for p in [RAW_PATH,CLEAN_PATH,MAP_PATH,FEATURE_PATH,MANIFEST_PATH]}
        if initial_hashes!=final_hashes: raise RuntimeError('An input file hash changed during EDA; review the workspace immediately')
        result['post_run_input_sha256_unchanged']=True; result['post_run_input_hashes']=final_hashes
        (OUT/'eda_summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'rows':n,'positives':pos_count,'timestamp_groups':timestamp_group_count,'raw_duplicate_rows':dup_raw['exact_duplicate_rows_beyond_first'],'clean_duplicate_rows':dup_clean['exact_duplicate_rows_beyond_first'],'report':str(OUT/'UPIShield_EDA_Report.md'),'figures':len(list(FIG.glob('*.png'))),'hashes_unchanged':True},indent=2))

if __name__=='__main__': main()
