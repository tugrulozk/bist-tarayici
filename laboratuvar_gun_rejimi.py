# lab-r1 (8 Ara 2026, KEŞİF): kötü piyasa gününde hangi bot daha iyi?
# Ölçüt (testten önce): bir botta "kötü gün − normal gün" farkı 5 günde < −1 puan VE t < −2,4 VE üç dönemde aynı yön
#   → o bota kötü günlerde daha az ağırlık verme adayı. Piyasa günü = o günkü destek sinyali hisselerinin medyan günlük
#   getirisi (yaklaşık; gün sonu bilgisi içerir → keşif, kural değil).
import sys, numpy as np, pandas as pd
D=pd.read_csv(sys.argv[1],low_memory=False,usecols=["gun","gun_get","gg126","fe_k1","fe_k5"])
K=pd.read_csv(sys.argv[2],low_memory=False,usecols=["gun","gg126","fe_k1","fe_k5"])
piy=D.dropna(subset=["gun_get"]).groupby("gun").gun_get.median().rename("piy")
def rejim(x): return np.where(x<=-1,"kötü",np.where(x>=1,"iyi","normal"))
gunler=sorted(piy.index); uc=np.array_split(gunler,3); donem={g:i for i,p in enumerate(uc) for g in p}
print(f"piyasa günleri {len(piy)} · kötü {int((piy<=-1).sum())} · normal {int(((piy>-1)&(piy<1)).sum())} · iyi {int((piy>=1).sum())}")
def fark(a,b,c):
    ga,gb=a.groupby("gun")[c].mean(),b.groupby("gun")[c].mean()
    # günler farklı olduğundan iki örneklem: gün ortalamaları üzerinden Welch t
    f=ga.mean()-gb.mean(); se=np.sqrt(ga.var(ddof=1)/len(ga)+gb.var(ddof=1)/len(gb)); return f,f/se,len(ga),len(gb)
for ad,X,m in (("Destek (zayıf hariç)",D,lambda x:x.gg126>-10),("Kırılım (yalnız 💪)",K,lambda x:x.gg126>=10)):
    x=X[m(X)].merge(piy,left_on="gun",right_index=True).dropna(subset=["fe_k5"]); x["rj"]=rejim(x.piy); x["dn"]=x.gun.map(donem)
    print(f"\n{ad}: {len(x)} sinyal")
    for r in ("kötü","normal","iyi"):
        y=x[x.rj==r]; print(f"  {r:6s} n {len(y):5d} ({y.gun.nunique()} gün) · ertesi gün {y.fe_k1.mean():+.2f} · 5 gün {y.fe_k5.mean():+.2f} (tüm hisselere göre)")
    for r in ("kötü","iyi"):
        f,t,n1,n2=fark(x[x.rj==r],x[x.rj=="normal"],"fe_k5")
        don=[fark(x[(x.rj==r)&(x.dn==i)],x[(x.rj=="normal")&(x.dn==i)],"fe_k5")[0] for i in range(3)]
        print(f"  {r} − normal (5 gün): {f:+.2f} (t {t:+.1f}) · dönemler "+" / ".join(f"{v:+.2f}" for v in don))
