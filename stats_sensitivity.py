import sys,json,numpy as np,pandas as pd
from scipy.stats import chi2_contingency,fisher_exact,random_table,chi2
# usage: python stats_sensitivity.py <analytical CSV (N=287)> <stats_all_output.json> <output.json>
# Locked analytical dataset (md5 9c84be0fa3c6dcb52fda65402269f1bf).
data,primary_json,out=sys.argv[1],sys.argv[2],sys.argv[3]
df0=pd.read_csv(data,dtype=str,encoding='utf-8-sig').fillna('');C=list(df0.columns);q=lambda n:[c for c in C if c.startswith(f'{n}. ')][0]
ts=pd.to_datetime(df0[C[0]]);S=json.load(open(primary_json))
def mc(t,seed,B=10000):
    o=t.values;rt=o.sum(1);ct=o.sum(0);E=np.outer(rt,ct)/o.sum();st=chi2_contingency(o,correction=False)[0]
    s=random_table.rvs(rt,ct,size=B,random_state=np.random.default_rng(seed),method='patefield');x=((s-E)**2/E).sum(axis=(1,2));return np.count_nonzero(x>=st-1e-9)/B
def run(df):
    H=df[q(5)].eq('نعم');aw=df[q(12)].eq('نعم');a,b,c,d=int((H&aw).sum()),int((H&~aw).sum()),int((~H&aw).sum()),int((~H&~aw).sum())
    r={'N':len(df),'fisher':fisher_exact([[a,b],[c,d]])[1],'yatesp':None}
    n=a+b+c+d;y=n*(abs(a*d-b*c)-n/2)**2/((a+b)*(c+d)*(a+c)*(b+d));r['yatesp']=float(chi2.sf(y,1));r['OR']=a*d/(b*c)
    for k,(x,y2) in {'edu_q13':(4,13),'hc_q22':(5,22),'hc_q29':(5,29)}.items(): r[k]=mc(pd.crosstab(df[q(x)],df[q(y2)]),20260415)
    return r
# Content-based detection of the documented probable duplicate pair: the two records identical
# on all 30 questionnaire items (timestamp excluded); the later submission is the one excluded.
items=[c for c in C if c!=C[0]]
dup_rows=df0.index[df0.duplicated(subset=items,keep=False)].tolist()
assert len(dup_rows)==2, f'expected exactly one duplicate pair, found {dup_rows}'
drop_idx=ts.loc[dup_rows].idxmax()  # later submission of the documented pair
res={'primary':run(df0),'dup_excl':run(df0.drop(index=drop_idx)),'pilot_excl':run(df0[ts.dt.date>pd.Timestamp('2026-04-14').date()])}
# max change in single-choice item percentages
def pcts(df):
    out={}
    for n in (1,2,4,5,6,8,9,10,12,13,14,15,16,17,19,20,21,22,24,25,26,27,29):
        for k,v in df[q(n)].value_counts().items(): out[(n,k)]=100*v/len(df)
    return out
p0=pcts(df0)
for nm,d in (('dup_excl',df0.drop(index=drop_idx)),('pilot_excl',df0[ts.dt.date>pd.Timestamp('2026-04-14').date()])):
    p=pcts(d);res[nm]['maxdiff']=max(abs(p0[k]-p.get(k,0)) for k in p0)
    res[nm]['pct_aware_h']=None
# Holm over 8 (same 200,000-table Monte Carlo p-values as stats_all.py: mc_big)
f=S['fig2'];ps=[S['assoc1']['fisher'],S['assoc2']['mc_big'],S['assoc3']['mc_big'],S['assoc4']['mc_big'],f['q21']['fisher'],f['q13dis']['fisher'],f['q26']['fisher'],f['q29def']['fisher']]
o=np.argsort(ps);m=8;adj=[0]*m;run_=0
for rk,i in enumerate(o): run_=max(run_,(m-rk)*ps[i]);adj[i]=min(1,run_)
res['holm8']=adj;res['bonf8']=0.05/8;res['ps8']=ps
json.dump(res,open(out,'w'),indent=1,default=float)
print(json.dumps(res,indent=1,default=float))
