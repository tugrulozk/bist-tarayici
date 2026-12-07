# 7 Ara (bilgi, makro istişare): hisse fiyatlarından sektör / alt sektör getirisi (eşit ağırlık, likit hisseler, medyan ve ortalama).
import pandas as pd
from laboratuvar_sistem import fiyat_indir, matrisle
s = pd.read_csv("raporlar/lab_sektor.csv")
kol_s = [c for c in s.columns if c.lower().startswith("sektor") or c.lower() == "sector"][0]
kol_i = [c for c in s.columns if c.lower().startswith("alt") or c.lower() == "industry"][0]
kol_h = [c for c in s.columns if c.lower() in ("sembol", "hisse", "symbol")][0]
v = fiyat_indir(list(s[kol_h]), (pd.Timestamp.today() - pd.Timedelta(days=420)).date())
O, H, L, C, V, ATR = matrisle(v)
lik = V.iloc[-60:].mean()
gun = len(C)
def g(n): return (C.iloc[-1] / C.iloc[-1 - n] - 1) * 100
t = pd.DataFrame({"g12": g(252), "g6": g(126), "g3": g(63), "g1": g(21), "lik": lik})
t = t.join(s.set_index(kol_h)[[kol_s, kol_i]])
t = t[t.lik >= 5e6].dropna(subset=["g12"])
for ad, kol, nmin in (("SEKTOR", kol_s, 5), ("ALT", kol_i, 4)):
    o = t.groupby(kol).agg(n=("g12", "size"), g12=("g12", "median"), g6=("g6", "median"), g3=("g3", "median"), g1=("g1", "median"))
    o = o[o.n >= nmin].sort_values("g12", ascending=False)
    for k, r in o.iterrows():
        print(f"{ad} {k[:34]:34} n {int(r.n):3} · 12a {r.g12:+6.1f} · 6a {r.g6:+6.1f} · 3a {r.g3:+6.1f} · 1a {r.g1:+5.1f}")
print("TUM likit medyan:", t.g12.median().round(1), t.g6.median().round(1), t.g3.median().round(1), "· hisse", len(t))
for h in ("SOKM", "INDES", "KCHOL", "AKCNS", "THYAO", "GARAN", "ASELS", "BIMAS"):
    if h in t.index:
        print(f"KONTROL {h} 12a {t.loc[h,'g12']:+.1f} 6a {t.loc[h,'g6']:+.1f} son {C[h].last_valid_index().date()} sat {C[h].notna().sum()}")
print("KONTROL son satır tarihi", C.index[-1].date(), "dolu", int(C.iloc[-1].notna().sum()), "· 126 önce", C.index[-127].date(), "· 252 önce", C.index[-253].date())
t["boy"] = pd.qcut(t.lik.rank(method="first"), 4, labels=["1 en küçük", "2", "3", "4 en büyük"])
for b, r in t.groupby("boy", observed=True).agg(n=("g12", "size"), g12=("g12", "median"), g6=("g6", "median"), g3=("g3", "median")).iterrows():
    print(f"BOYUT {b:11} n {int(r.n)} · 12a {r.g12:+.1f} · 6a {r.g6:+.1f} · 3a {r.g3:+.1f}")
b100 = t.sort_values("lik", ascending=False).head(100)
print("BUYUK100 medyan 12a", round(b100.g12.median(), 1), "6a", round(b100.g6.median(), 1), "3a", round(b100.g3.median(), 1))
for k, r in b100.groupby(kol_s).agg(n=("g12", "size"), g12=("g12", "median"), g6=("g6", "median"), g3=("g3", "median")).sort_values("g12", ascending=False).iterrows():
    if r.n >= 3:
        print(f"B100SEK {k[:26]:26} n {int(r.n):2} · 12a {r.g12:+6.1f} · 6a {r.g6:+6.1f} · 3a {r.g3:+6.1f} · " +
              ", ".join(f"{h}{b100.loc[h,'g12']:+.0f}" for h in b100[b100[kol_s] == k].sort_values("g12", ascending=False).index[:5]))
