import sys, json, numpy as np, pandas as pd
from collections import Counter
from scipy import stats
from scipy.stats import chi2_contingency, fisher_exact, random_table
from scipy.stats.contingency import odds_ratio
data=sys.argv[1]; out=sys.argv[2]
df=pd.read_csv(data,dtype=str,encoding='utf-8-sig').fillna('')
C=list(df.columns); q=lambda n:[c for c in C if c.startswith(f'{n}. ')][0]
toks=lambda v:{t.strip() for t in v.split(',') if t.strip()}
N=len(df); S={'N':N}
def wilson(k,n,z=1.959964):
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [100*(c-h),100*(c+h)]
def cell(k,n): 
    lo,hi=wilson(k,n); return {'n':int(k),'N':int(n),'pct':100*k/n,'lo':lo,'hi':hi}
# ---- residence
inside_kw=['اللاذقية','دمشق','حلب','حمص','حماة','طرطوس','إدلب','دير الزور','الرقة','الحسكة','درعا','السويداء','القنيطرة','الحواش','دورين']  # the 13 governorates on the Q3 pick-list (S1; Rif Dimashq is not on the pick-list) + two observed write-in localities
res=df[q(3)].str.strip()
inside=res.isin(inside_kw)
S['inside']=int(inside.sum()); S['outside']=int((~inside).sum()); S['latakia']=int((res=='اللاذقية').sum())
S['outside_unclassified_check']=sorted(set(res[~inside]))
# ---- single choice tables
def tab(n,mask=None):
    s=df[q(n)] if mask is None else df.loc[mask,q(n)]
    return {k:cell(v,len(s)) for k,v in s.value_counts().items()}
for n in (1,2,4,5,6,8,9,10,12,13,14,15,16,17,19,20,21,22,24,25,26,27,29): S[f'q{n}']=tab(n)
users=~df[q(6)].eq('لا , ابدا'); S['n_users']=int(users.sum()); S['users_q22']=tab(22,users); S['users_q10']=tab(10,users)
S['never_users_q22']=df.loc[~users,q(22)].value_counts().to_dict()
S['never_users_q10']=df.loc[~users,q(10)].value_counts().to_dict()
S['q22_ge_sometimes_all']=cell(df[q(22)].isin(['دائماً','غالباً','أحياناً']).sum(),N)
S['q22_ge_sometimes_users']=cell(df.loc[users,q(22)].isin(['دائماً','غالباً','أحياناً']).sum(),users.sum())
S['q22_ao_all']=cell(df[q(22)].isin(['دائماً','غالباً']).sum(),N)
S['q22_ao_users']=cell(df.loc[users,q(22)].isin(['دائماً','غالباً']).sum(),users.sum())
S['q13_agree']=cell(df[q(13)].isin(['أوافق','أوافق بشدة']).sum(),N)
S['q13_dis']=cell(df[q(13)].isin(['لا أوافق','لا أوافق بشدة']).sum(),N)
S['q21_possible']=cell(df[q(21)].isin(['نعم بالتأكيد','ربما']).sum(),N)
S['q6_ever']=cell(users.sum(),N)
S['q16_any']=cell(df[q(16)].isin(['ربما','نعم','نعم بشدة']).sum(),N)
S['q19_any']=cell(df[q(19)].isin(['ربما','نعم','نعم بشدة']).sum(),N)
S['q20_any']=cell(df[q(20)].isin(['ربما','نعم','نعم بشدة']).sum(),N)
S['q27_possible']=cell(df[q(27)].isin(['ربما في حالات الاستخدام الطويل','نعم , بالتأكيد']).sum(),N)
S['q29_any']=cell(df[q(29)].isin(['نعم بالتأكيد','ربما']).sum(),N)
# ---- multi
def multi(n,mask=None,denom=None):
    s=df[q(n)] if mask is None else df.loc[mask,q(n)]
    cnt=Counter()
    for v in s:
        for t in toks(v): cnt[t]+=1
    d=len(s) if denom is None else denom
    return {k:cell(v,d) for k,v in cnt.items()}
q7=df[q(7)].map(toks)
S['q7']=multi(7)
S['q7_herb_sole']=cell((q7.map(lambda s:s=={'الأعشاب الطبية'})).sum(),N)
S['q11']=multi(11)
yes17=df[q(17)].str.startswith('نعم'); no17=~yes17
S['q17_yes']=int(yes17.sum()); S['q17_no']=int(no17.sum())
q18=df[q(18)]
ans18=yes17&q18.ne('')
S['q18_answered_yes']=int(ans18.sum())
named={'الشاي الأخضر':'green_tea','السنامكي':'senna_leaf','العشرق':'senna_fruit','القهوة الخضراء':'green_coffee','أعشاب بحرية':'seaweed','الاسبيرولينا':'spirulina'}
S['q18']={}
for a,e in named.items():
    k=sum(a in toks(v) for v in q18[ans18]); S['q18'][e]=cell(k,ans18.sum())
S['q18']['senna_both']=int(sum(({'السنامكي','العشرق'}<=toks(v)) for v in q18[ans18]))
S['q18']['senna_any']=cell(sum(bool({'السنامكي','العشرق'}&toks(v)) for v in q18[ans18]),ans18.sum())
S['q18']['other_writein_resp']=int(sum(bool(toks(v)-set(named)) for v in q18[ans18]))
S['q18']['gt_only']=int(sum(toks(v)=={'الشاي الأخضر'} for v in q18[ans18]))
S['q18_no_answered']=int((no17&q18.ne('')).sum())
S['q18_no_named']=int(sum(bool(toks(v)&set(named)) for v in q18[no17]))
S['q18_no_gt']=int(sum('الشاي الأخضر' in toks(v) for v in q18[no17]))
S['q17_reclass_upper']=cell(S['q17_yes']+S['q18_no_named'],N)
# Q23
q23=df[q(23)].map(toks)
fixed=["تقلصات أو آلام في البطن","إسهال","غثيان أو قيء","دوخة","تسارع ضربات القلب","حساسية"]
nos={"لم أشعر بأي أعراض","لم اشعر بأي اعراض"}
anyf=q23.map(lambda s:bool(s&set(fixed))); nosym=q23.map(lambda s:bool(s&nos))
S['q23']={f:cell(sum(f in s for s in q23),N) for f in fixed}
S['q23_any']=cell(anyf.sum(),N); S['q23_any_users']=cell((anyf&users).sum(),users.sum())
S['q23_none']=cell(nosym.sum(),N); S['q23_overlap']=int((anyf&nosym).sum())
S['q23_writein_only']=int(sum(1 for s in q23 if (s-set(fixed)-nos) and not (s&set(fixed))and not(s&nos) and s!={'لم استخدم'}))
S['q23_nonuse']=int(sum(s=={'لم استخدم'} for s in q23))
S['q23_any_among_never']=int((anyf&~users).sum())
# Q28 recoding
q28=df[q(28)].map(toks); allab=q28.map(lambda s:'كل ما سبق' in s)
fac={'قلة الرقابة على المحتوى':'regulation','رغبة الناس في حلول سريعة ورخيصة':'quick','عدم وعي المستخدمين بالمخاطر':'awareness','انتشار الموروث الشعبي الخاطئ':'folk'}
S['q28']={e:cell(sum((a in s) or al for s,al in zip(q28,allab)),N) for a,e in fac.items()}
S['q28_all']=cell(allab.sum(),N)
# Q10/Q22/Q17 etc cross with never-users
S['never_q17yes']=int((yes17&~users).sum()); S['never_q23sym']=int((anyf&~users).sum()); S['never_q14yes']=int((df[q(14)].eq('نعم')&~users).sum())
S['never_q22_notnever']=int((~users & ~df[q(22)].eq('أبداً')).sum())
S['never_q10_rated']=int((~users & df[q(10)].isin(['إلى حد ما','نعم جداً','لم تكن فعالة'])).sum())
S['never_q7_herb']=int((~users & q7.map(lambda s:'الأعشاب الطبية' in s)).sum())
# ---- HC cross-tabs
H=df[q(5)].eq('نعم'); aw=df[q(12)].eq('نعم')
a,b,c,d=int((H&aw).sum()),int((H&~aw).sum()),int((~H&aw).sum()),int((~H&~aw).sum()); n=a+b+c+d
chiU=n*(a*d-b*c)**2/((a+b)*(c+d)*(a+c)*(b+d)); chiY=n*(abs(a*d-b*c)-n/2)**2/((a+b)*(c+d)*(a+c)*(b+d))
OR=a*d/(b*c); se=np.sqrt(1/a+1/b+1/c+1/d); r=odds_ratio([[a,b],[c,d]],kind='conditional'); ci=r.confidence_interval(0.95)
S['assoc1']=dict(a=a,b=b,c=c,d=d,chiY=chiY,pY=stats.chi2.sf(chiY,1),chiU=chiU,pU=stats.chi2.sf(chiU,1),fisher=fisher_exact([[a,b],[c,d]])[1],OR=OR,wlo=float(np.exp(np.log(OR)-1.96*se)),whi=float(np.exp(np.log(OR)+1.96*se)),cmle=float(r.statistic),elo=float(ci.low),ehi=float(ci.high),V=float(np.sqrt(chiU/n)),
   pct_h=100*a/(a+b),pct_nh=100*c/(c+d),ci_h=wilson(a,a+b),ci_nh=wilson(c,c+d))
def mc(table,seed,B=10000,plus1=False):
    obs=table.values; rt=obs.sum(1); ct=obs.sum(0); E=np.outer(rt,ct)/obs.sum()
    st=chi2_contingency(obs,correction=False)[0]
    sims=random_table.rvs(rt,ct,size=B,random_state=np.random.default_rng(seed),method='patefield')
    s=((sims-E)**2/E).sum(axis=(1,2)); k=np.count_nonzero(s>=st-1e-9)
    return (k+1)/(B+1) if plus1 else k/B
def rxc(name,r_,c_,mask=None):
    sub=df if mask is None else df[mask]
    t=pd.crosstab(sub[r_],sub[c_]); chi,p,dof,E=chi2_contingency(t.values,correction=False)
    V=float(np.sqrt(chi/(t.values.sum()*(min(t.shape)-1))))
    S[name]=dict(chi=float(chi),df=int(dof),p=float(p),V=V,lowE=int((E<5).sum()),cells=int(E.size),minE=float(E.min()),mc=mc(t,20260415),mc_big=mc(t,7,B=200000,plus1=True),
       mc_seeds=[mc(t,s) for s in (1,2,3,4,5)],table=t.values.tolist(),rows=list(t.index),cols=list(t.columns))
rxc('assoc2',q(4),q(13)); rxc('assoc3',q(5),q(22)); rxc('assoc4',q(5),q(29))
rxc('assoc3_users',q(5),q(22),users)
t=[[int((H&df[q(22)].isin(['دائماً','غالباً']))[users].sum()),0],[0,0]]
# ---- Fig 2 indicators
inds={'aware':(q(12),['نعم']),'q21':(q(21),['نعم بالتأكيد','ربما']),'q13dis':(q(13),['لا أوافق','لا أوافق بشدة']),'q26':(q(26),['نعم , أعرف ذلك جيداً','نعم , سمعت عنه لكن لا أعرف التفاصيل','سمعت بالمصطلح بشكل عام لكن لا أعرف أمثلة']),'q29def':(q(29),['نعم بالتأكيد'])}
S['fig2']={}
for k,(col,vals) in inds.items():
    x=df[col].isin(vals); a_,b_,c_,d_=int((H&x).sum()),int((H&~x).sum()),int((~H&x).sum()),int((~H&~x).sum())
    o=fisher_exact([[a_,b_],[c_,d_]]); rr=odds_ratio([[a_,b_],[c_,d_]],kind='conditional'); cc=rr.confidence_interval(0.95)
    S['fig2'][k]=dict(h=cell(a_,a_+b_),nh=cell(c_,c_+d_),fisher=float(o[1]),OR=float(o[0]),cmle=float(rr.statistic),elo=float(cc.low),ehi=float(cc.high))
ps=[S['assoc1']['fisher'],S['assoc2']['mc_big'],S['assoc3']['mc_big'],S['assoc4']['mc_big']]+[S['fig2'][k]['fisher'] for k in ('q21','q13dis','q26','q29def')]
S['ptests']=ps
# Holm adjustment over the declared 8-comparison inferential family (fisher for the 2x2 test;
# 200,000-table Monte Carlo p-values for the three R x C tests, matching the manuscript).
# The ever-users Q5 x Q22 analysis (assoc3_users) is a sensitivity analysis and is NOT part of the family.
order=np.argsort(ps); m=len(ps); adj=[0]*m; run=0
for rank,i in enumerate(order):
    run=max(run,(m-rank)*ps[i]); adj[i]=min(1,run)
S['holm']=adj; S['bonf']=0.05/m
# ---- adjusted logistic
X=pd.DataFrame({'HC':H.astype(float),'female':df[q(1)].eq('أنثى').astype(float)})
for lvl in ['26-35 سنة','36-50 سنة','أكثر من 50 سنة']: X['age_'+lvl]=df[q(2)].eq(lvl).astype(float)
for lvl in ['ثانوية','بكالوريوس','دراسات عليا']: X['edu_'+lvl]=df[q(4)].eq(lvl).astype(float)
y=aw.astype(float).values
def fit(Xm,y):
    Xm=np.column_stack([np.ones(len(y)),Xm]); b=np.zeros(Xm.shape[1])
    for _ in range(100):
        p=1/(1+np.exp(-Xm@b)); W=p*(1-p); g=Xm.T@(y-p); Hh=(Xm*W[:,None]).T@Xm; st=np.linalg.solve(Hh,g); b+=st
        if np.abs(st).max()<1e-12: break
    p=1/(1+np.exp(-Xm@b)); ll=float(np.sum(y*np.log(p)+(1-y)*np.log(1-p))); cov=np.linalg.inv((Xm*(p*(1-p))[:,None]).T@Xm)
    return b,np.sqrt(np.diag(cov)),ll
b,se_,ll=fit(X.values,y); names=['const']+list(X.columns)
S['adj']={nm:dict(aor=float(np.exp(bb)),lo=float(np.exp(bb-1.959964*s)),hi=float(np.exp(bb+1.959964*s)),p=float(2*stats.norm.sf(abs(bb/s)))) for nm,bb,s in zip(names,b,se_) if nm!='const'}
b0,_,ll0=fit(X.drop(columns='HC').values,y); S['adj_lr']=dict(chi=float(2*(ll-ll0)),p=float(stats.chi2.sf(2*(ll-ll0),1)))
# cross-check with scipy.optimize
from scipy.optimize import minimize
Xm=np.column_stack([np.ones(N),X.values])
nll=lambda bt:-np.sum(y*(Xm@bt)-np.log1p(np.exp(Xm@bt)))
res_=minimize(nll,np.zeros(Xm.shape[1]),method='BFGS',options={'gtol':1e-9}); S['adj_check_maxdiff']=float(np.abs(res_.x-b).max())
# ---- duplicates & pilot
ts=pd.to_datetime(df[C[0]]); ans=[c for c in C if c!=C[0]]
key=df[ans].apply(lambda r:tuple(' '.join(x.split()) for x in r),axis=1); dup=key[key.duplicated(keep=False)]
i,j=list(dup.index[:2]); S['dup']=dict(rows=[i+1,j+1],gap=(ts[j]-ts[i]).total_seconds(),q30_same=df.loc[i,C[30]]==df.loc[j,C[30]],q30_nonblank=bool(df.loc[i,C[30]].strip()),n_dup_groups=int(key.duplicated().sum()),hc=df.loc[i,q(5)],aware=df.loc[i,q(12)])
pilot=ts.dt.date<=pd.Timestamp('2026-04-14').date(); S['n_pilot']=int(pilot.sum()); S['ts_min']=str(ts.min()); S['ts_max']=str(ts.max())
# ---- Q6 vs others contradictions
S['never']=int((~users).sum())
# ---- Q30
q30=df[C[30]].str.strip(); S['q30_nonblank']=int((q30!='').sum())
json.dump(S,open(out,'w'),ensure_ascii=False,indent=1,default=float)
print('ok')
