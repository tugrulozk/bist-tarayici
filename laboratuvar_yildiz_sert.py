# lab-y3 (8 Ara 2026): ⭐ (güçlü+NW) sinyallerde sert düşüş günü 5 günlük sonucu bozuyor mu?
# Ölçüt (testten önce): fark < −1 puan VE t < −2,4 VE üç dönemde eksi VE n ≥ 30 → "⭐ + 🚨 işlem açma" kural adayı.
# Not: endeks Yahoo yerine yaklaşık (o günün tüm sinyal hisselerinin medyan günlük getirisi); Claude ortamında çalıştırıldı.
# Çalıştırma: python laboratuvar_yildiz_sert.py raporlar/lab_destek_sinyaller.csv.gz
import sys, numpy as np, pandas as pd
d=pd.read_csv(sys.argv[1],low_memory=False,usecols=["gun","gun_get","gg126","a_NW_alt_bant","fe_k5"]).dropna(subset=["gun_get","fe_k5","gg126"])
d["xu_yak"]=d.groupby("gun")["gun_get"].transform("median")
d["rel"]=d.gun_get-d.xu_yak
d["yildiz"]=(d.gg126>=10)&(d.a_NW_alt_bant.astype(str)=="True")
gunler=sorted(d.gun.unique()); uc=np.array_split(gunler,3); donem={g:i for i,p in enumerate(uc) for g in p}
d["donem"]=d.gun.map(donem)
def fark(a,b):
    ga,gb=a.groupby("gun").fe_k5.mean(),b.groupby("gun").fe_k5.mean(); o=ga.index.intersection(gb.index); f=ga[o]-gb[o]
    return f.mean(), (f.mean()/(f.std(ddof=1)/np.sqrt(len(f))) if len(f)>2 else np.nan), len(f)
print(f"tüm sinyal {len(d)} · gün {d.gun.nunique()} · {gunler[0]} → {gunler[-1]}")
for ad,s in (("A) hisse − yaklaşık endeks ≤ −5", d.rel<=-5),("B) hisse günü ≤ −5", d.gun_get<=-5)):
  for grup,m in (("⭐ güçlü+NW",d.yildiz),("💪 güçlü (hepsi)",d.gg126>=10),("tüm sinyaller",d.gun.notna())):
    a=d[m&s]; b=d[m&~s]
    f,t,n=fark(a,b)
    don=[fark(a[a.donem==i],b[b.donem==i])[0] for i in range(3)]
    print(f"{ad} · {grup}: sert n {len(a)} (5g tüm hisselere göre {a.fe_k5.mean():+.2f}) · sert değil n {len(b)} ({b.fe_k5.mean():+.2f}) · fark {f:+.2f} (t {t:+.1f}, {n} gün) · dönemler "+" / ".join(f"{x:+.2f}" for x in don))
