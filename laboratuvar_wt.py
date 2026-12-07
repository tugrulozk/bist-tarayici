# lab-t3 · Destek botu: 🌊 WaveTrend al (7 Ara 2026). Kullanıcı onayı 19:30, kurallar TESTTEN ÖNCE yazıldı.
# Veri: raporlar/lab_destek_sinyaller.csv.gz (lab-d1, internete gitmez). "teyit" sütununda "wt" = sinyal anında
#   4 saatlik grafikte son 3 mumda WaveTrend (LazyBear 10, 21) yukarı kesişimi (destek_bot.py teyit_hesapla ile aynı).
# Fikir: WaveTrend al vermiş destek sinyalleri (A), vermemişlerden (B) iyi mi?
# Ölçü: fk_k5 = 5. gün getirisi − aynı gün aynı kadar düşmüş likit hisseler (lab-d1 ile aynı).
# Fark: her gün (A ort − B ort), yalnız ikisinin de olduğu günler; t = gün farklarının ortalaması / standart hata.
# GEÇME (hepsi): Ö1 fark > 0 ve t ≥ 2,0 (tüm sinyaller, tüm dönem) · Ö2 üç dönemin ≥2'sinde fark > 0 VE kilitli > 0
#   (G1 2025-06-12→2025-09-05, G2 2025-09-06→2025-11-30, kilitli 2025-12-01→son) · Ö3 A'nın gün-ortalamalı fk_k5'i,
#   tüm sinyallerden aynı sayıda rastgele seçilen 20 grubun ≥18'inden yüksek · Ö4 n(A) ≥ 300 ·
#   Ö5 💪 güçlü hisselerin (gg126 ≥ +10) içinde de fark > 0.
# Geçerse: bilgi işareti (filtre değil) + canlı takip. Kalırsa elenir, ayar yok (pencere/eşik değiştirilmez).
# "Çizgiler kesişmeye çok yakın" kısmı kayıtta yok; bu testin dışında.
# Aynı çalışmada önce bilgi KARIŞTIRILARAK sınanır (anlamlı çıkmamalı), sonra gerçek.
import os
import numpy as np, pandas as pd

RAPOR = "raporlar"
DONEMLER = [("G1", "2025-06-12", "2025-09-05"), ("G2", "2025-09-06", "2025-11-30"), ("kilitli", "2025-12-01", "2099-01-01")]


def gun_farki(a, b):
    ga, gb = a.groupby("gun")["fk_k5"].mean(), b.groupby("gun")["fk_k5"].mean()
    ortak = ga.index.intersection(gb.index)
    f = ga[ortak] - gb[ortak]
    if len(f) < 3:
        return np.nan, np.nan, len(f)
    return f.mean(), f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def gun_ort(x):
    return x.groupby("gun")["fk_k5"].mean().mean()


def sina(d, baslik, rng, s):
    A, B = d[d.b_], d[~d.b_]
    s.append(f"\n━━ {baslik} · A (WaveTrend al) {len(A)} · B {len(B)} · gün ort. A {gun_ort(A):+.2f} / B {gun_ort(B):+.2f}")
    m, t, n = gun_farki(A, B)
    s.append(f"  TÜM: A − B {m:+.2f} puan · t {t:+.2f} · {n} gün")
    don = {}
    for ad, b0, b1 in DONEMLER:
        a_, b_ = A[(A.gun >= b0) & (A.gun <= b1)], B[(B.gun >= b0) & (B.gun <= b1)]
        mm, tt, nn = gun_farki(a_, b_)
        don[ad] = mm
        s.append(f"  {ad:8} A {len(a_):5} · B {len(b_):5} · A − B {mm:+.2f} · t {tt:+.2f} · {nn} gün")
    g = d[d.gg126 >= 10]
    mg, tg, ng = gun_farki(g[g.b_], g[~g.b_])
    s.append(f"  💪 içinde: A {int(g.b_.sum())} · A − B {mg:+.2f} · t {tg:+.2f}")
    ra = gun_ort(A)
    rast = [gun_ort(d.iloc[rng.choice(len(d), len(A), replace=False)]) for _ in range(20)]
    gr = sum(ra > r for r in rast)
    s.append(f"  🎲 rastgele 20 grup: medyan {np.median(rast):+.2f} · A {ra:+.2f} · geçti {gr}/20")
    o = [m > 0 and t >= 2.0,
         sum(v > 0 for v in don.values() if not np.isnan(v)) >= 2 and don.get("kilitli", -1) > 0,
         gr >= 18, len(A) >= 300, mg > 0]
    s.append("  KARAR: " + " · ".join(f"Ö{i + 1} {'✅' if x else '❌'}" for i, x in enumerate(o))
             + (" → GEÇTİ" if all(o) else " → GEÇMEDİ"))
    return all(o)


def main():
    d = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False,
                    usecols=["gun", "gg126", "teyit", "fk_k5"]).dropna(subset=["fk_k5"])
    d["b_"] = d["teyit"].fillna("").str.split("|").apply(lambda x: "wt" in x)
    rng = np.random.default_rng(13)
    s = [f"🧪 lab-t3 · destek: WaveTrend al · {d.gun.min()} → {d.gun.max()} · {len(d)} sinyal"]
    k = d.copy(); k["b_"] = rng.permutation(k["b_"].to_numpy())
    sina(k, "KARIŞTIRILMIŞ DENEME (anlamlı çıkmamalı)", rng, s)
    sonuc = sina(d, "GERÇEK", rng, s)
    s.append(f"\nSONUÇ: {'GEÇTİ' if sonuc else 'GEÇMEDİ (elendi)'}")
    metin = "\n".join(s)
    print(metin)
    open(os.path.join(RAPOR, "lab_wt_ozet.txt"), "w").write(metin + "\n")


if __name__ == "__main__":
    main()
