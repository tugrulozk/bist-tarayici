import sys, numpy as np, pandas as pd
def uc_donem(g):
    gs=sorted(g.unique()); p=np.array_split(gs,3); return g.map({x:i for i,a in enumerate(p) for x in a})
def karsi(a,b,c="fe_k5"):
    ga,gb=a.groupby("gun")[c].mean(),b.groupby("gun")[c].mean(); o=ga.index.intersection(gb.index); f=(ga[o]-gb[o])
    return f.mean(), f.mean()/(f.std(ddof=1)/np.sqrt(len(f))), len(f)
def rapor(ad,x,m):
    a,b=x[m],x[~m]; f,t,n=karsi(a,b); don=[karsi(a[a.dn==i],b[b.dn==i])[0] for i in range(3)]
    gec = f>=1 and t>=2.4 and all(d>0 for d in don)
    print(f"{ad}\n   var n {len(a)} · 5g {a.fe_k5.mean():+.2f} · artıda %{(a.fe_k5>0).mean()*100:.0f} | yok n {len(b)} · 5g {b.fe_k5.mean():+.2f} | fark {f:+.2f} (t {t:+.1f}, {n} gün) · dönemler "+" / ".join(f"{d:+.2f}" for d in don)+(" → GEÇTİ" if gec else " → geçmedi"))
D=pd.read_csv(sys.argv[1],low_memory=False,usecols=["gun","gun_get","gg126","a_NW_alt_bant","fe_k5"]).dropna(subset=["fe_k5","gg126"])
D=D[D.gg126>-10].copy(); D["dn"]=uc_donem(D.gun)
D["rel"]=D.gun_get-D.groupby("gun").gun_get.transform("median")
yildiz=(D.gg126>=10)&(D.a_NW_alt_bant.astype(str)=="True")&~(D.rel<=-5)
print(f"== DESTEK (zayıf hariç) {len(D)} sinyal, {D.gun.nunique()} gün, {D.gun.min()}→{D.gun.max()}")
rapor("D1 ⭐ (💪+🌊, 🚨 yok) vs geri kalan",D,yildiz)
K=pd.read_csv(sys.argv[2],low_memory=False).dropna(subset=["fe_k5"])
K=K[K.gg126>=10].copy(); K["dn"]=uc_donem(K.gun)
kap=K.giris*(1+K.r_gun/100)
print(f"\n== KIRILIM (yalnız 💪) {len(K)} sinyal, {K.gun.nunique()} gün, {K.gun.min()}→{K.gun.max()}")
rapor("K1 ⏳ gün sonu kapanış çizginin üstünde",K,kap>=K.cizgi)
rapor("K2 52 hafta zirvesine %10 yakın",K,K.zirve52>=0.90)
rapor("K3 trend şablonu (50 ve 200 günlük üstü, zirveye %25 yakın)",K,(K.sma50_ust==True)&(K.sma200_ust==True)&(K.zirve52>=0.75))
m=(kap>=K.cizgi)&(K.zirve52>=0.90); rapor("(keşif) K1+K2 birlikte",K,m)
print("\nAynı gün: sinyalden kapanışa endekse göre (girişi kapanışa ertelemenin kazancı) — 💪:", f"{K.fx_gun.mean():+.2f}")
