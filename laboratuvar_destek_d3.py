# -*- coding: utf-8 -*-
# lab-d3 (10 Ara 2026): ⭐ içinde iyileştirme. Ön kayıt: D2 zirve52≥0,90 · D3 gg126 en üst üçte bir (gün içi sıra değil, tüm ⭐ içinde) · D4 kademe==1.
# Eşik: fark ≥ +1, t ≥ 2,4, üç dönemde aynı yön (pozitif). Bilgi: k1/k3/k5/k10 fazla getiri.
import sys, numpy as np, pandas as pd
D=pd.read_csv(sys.argv[1],low_memory=False,usecols=["gun","gun_get","gg126","a_NW_alt_bant","zirve52","kademe","fe_k1","fe_k3","fe_k5","fe_k10"]).dropna(subset=["fe_k5","gg126"])
D["rel"]=D.gun_get-D.groupby("gun").gun_get.transform("median")
Y=D[(D.gg126>=10)&(D.a_NW_alt_bant.astype(str)=="True")&~(D.rel<=-5)].copy()
gs=sorted(Y.gun.unique()); p=np.array_split(gs,3); Y["dn"]=Y.gun.map({g:i for i,a in enumerate(p) for g in a})
def karsi(a,b):
    ga,gb=a.groupby("gun").fe_k5.mean(),b.groupby("gun").fe_k5.mean(); o=ga.index.intersection(gb.index); f=ga[o]-gb[o]
    return f.mean(), f.mean()/(f.std(ddof=1)/np.sqrt(len(f))) if len(f)>2 else np.nan, len(f)
print(f"⭐ (🚨 hariç): {len(Y)} sinyal, {Y.gun.nunique()} gün · zirve52 aralığı {Y.zirve52.min():.2f}-{Y.zirve52.max():.2f} · kademe {sorted(Y.kademe.dropna().unique())[:6]}")
q=Y.gg126.quantile(2/3)
for ad,m in (("D2 🧱 52h zirveye %10 yakın",Y.zirve52>=0.90),(f"D3 6 ay gücü en üst üçte bir (≥ {q:.0f})",Y.gg126>=q),("D4 ilk kademe",Y.kademe==1)):
    a,b=Y[m],Y[~m]; f,t,n=karsi(a,b); don=[karsi(a[a.dn==i],b[b.dn==i])[0] for i in range(3)]
    gec=f>=1 and t>=2.4 and all(d>0 for d in don)
    print(f"{ad}: var n {len(a)} 5g {a.fe_k5.mean():+.2f} | yok n {len(b)} 5g {b.fe_k5.mean():+.2f} | fark {f:+.2f} (t {t:+.1f}, {n} gün) · dönem "+" / ".join(f"{d:+.2f}" for d in don)+(" → GEÇTİ" if gec else " → geçmedi"))
print("Bilgi ⭐ fazla getiri (tüm hisselere göre, medyan): "+" · ".join(f"{k} gün {Y[c].mean():+.2f} (artıda %{(Y[c]>0).mean()*100:.0f})" for k,c in ((1,'fe_k1'),(3,'fe_k3'),(5,'fe_k5'),(10,'fe_k10'))))
