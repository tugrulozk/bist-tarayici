# lab-t4 · Destek botu: iki fikir birlikte (t eşiği 2,4). 7 Ara 2026 19:45, kullanıcı onayı 19:40. Kurallar TESTTEN ÖNCE.
# Veri: raporlar/lab_destek_sinyaller.csv.gz (lab-d1, internete gitmez).
# Fikir 1 🔇 desteğe sessiz iniş: oz_hacim_yaklasma < 0,8 (son 3 kapanmış 4s mumun hacmi / önceki 30 mumun ortalaması;
#   botun mesajındaki "sönüyor" tanımı). A = < 0,8, B = ≥ 0,8. Ölçü fk_k5 (aynı kadar düşmüşlere göre; destek labları gibi).
# Fikir 2 🔻 sert düşüş günü: gun_get ≤ −5 (sinyal günü getirisi %). A = ≤ −5, B = > −5. Ölçü fe_k5 (tüm hisselere göre):
#   fikir düşüşün kendisiyle ilgili olduğu için "aynı kadar düşmüşlere göre" ölçüsü etkiyi tanımı gereği siler.
#   (lab-d1 B tablosunda gün ≤ −5 için +1,50 görülmüştü; kilitli dönem ve rastgele karşılaştırma burada ilk kez.)
# Fark: her gün (A ort − B ort), ikisinin de olduğu günler; t = gün farklarının ortalaması / standart hata.
# GEÇME (her fikir için hepsi): Ö1 fark > 0 ve t ≥ 2,4 · Ö2 üç dönemin ≥2'sinde fark > 0 VE kilitli > 0
#   (G1 2025-06-12→2025-09-05, G2 2025-09-06→2025-11-30, kilitli 2025-12-01→son) · Ö3 A'nın gün-ortalaması, tüm sinyallerden
#   aynı sayıda rastgele 20 grubun ≥18'inden yüksek · Ö4 n(A) ≥ 300 · Ö5 💪 (gg126 ≥ +10) içinde de fark > 0.
# Geçen → bilgi işareti (filtre değil) + canlı takip. Kalan elenir, eşik değiştirilmez.
# Her fikir önce KARIŞTIRILARAK sınanır (anlamlı çıkmamalı).
import os
import numpy as np, pandas as pd

RAPOR = "raporlar"
T_MIN = 2.4
DONEMLER = [("G1", "2025-06-12", "2025-09-05"), ("G2", "2025-09-06", "2025-11-30"), ("kilitli", "2025-12-01", "2099-01-01")]


def gun_farki(a, b, olc):
    ga, gb = a.groupby("gun")[olc].mean(), b.groupby("gun")[olc].mean()
    ortak = ga.index.intersection(gb.index)
    f = ga[ortak] - gb[ortak]
    if len(f) < 3:
        return np.nan, np.nan, len(f)
    return f.mean(), f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def gun_ort(x, olc):
    return x.groupby("gun")[olc].mean().mean()


def sina(d, baslik, olc, rng, s):
    d = d.dropna(subset=[olc])
    A, B = d[d.b_], d[~d.b_]
    s.append(f"\n━━ {baslik} · ölçü {olc} · A {len(A)} · B {len(B)} · gün ort. A {gun_ort(A, olc):+.2f} / B {gun_ort(B, olc):+.2f}")
    m, t, n = gun_farki(A, B, olc)
    s.append(f"  TÜM: A − B {m:+.2f} puan · t {t:+.2f} · {n} gün")
    don = {}
    for ad, b0, b1 in DONEMLER:
        a_, b_ = A[(A.gun >= b0) & (A.gun <= b1)], B[(B.gun >= b0) & (B.gun <= b1)]
        mm, tt, nn = gun_farki(a_, b_, olc)
        don[ad] = mm
        s.append(f"  {ad:8} A {len(a_):5} · B {len(b_):5} · A − B {mm:+.2f} · t {tt:+.2f} · {nn} gün")
    g = d[d.gg126 >= 10]
    mg, tg, _ = gun_farki(g[g.b_], g[~g.b_], olc)
    s.append(f"  💪 içinde: A {int(g.b_.sum())} · A − B {mg:+.2f} · t {tg:+.2f}")
    ra = gun_ort(A, olc)
    rast = [gun_ort(d.iloc[rng.choice(len(d), len(A), replace=False)], olc) for _ in range(20)]
    gr = sum(ra > r for r in rast)
    s.append(f"  🎲 rastgele 20 grup: medyan {np.median(rast):+.2f} · A {ra:+.2f} · geçti {gr}/20")
    o = [m > 0 and t >= T_MIN,
         sum(v > 0 for v in don.values() if not np.isnan(v)) >= 2 and don.get("kilitli", -1) > 0,
         gr >= 18, len(A) >= 300, mg > 0]
    s.append("  KARAR: " + " · ".join(f"Ö{i + 1} {'✅' if x else '❌'}" for i, x in enumerate(o))
             + (" → GEÇTİ" if all(o) else " → GEÇMEDİ"))
    return all(o)


def main():
    d = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False,
                    usecols=["gun", "gg126", "oz_hacim_yaklasma", "gun_get", "fk_k5", "fe_k5"])
    rng = np.random.default_rng(17)
    s = [f"🧪 lab-t4 · destek: 🔇 sessiz iniş + 🔻 sert düşüş günü · {d.gun.min()} → {d.gun.max()} · {len(d)} sinyal · t eşiği {T_MIN}"]
    sonuc = {}
    for ad, kol, kosul, olc in (("🔇 desteğe sessiz iniş (hacim < 0,8x)", "oz_hacim_yaklasma", lambda x: x < 0.8, "fk_k5"),
                                ("🔻 sert düşüş günü (gün ≤ −%5)", "gun_get", lambda x: x <= -5, "fe_k5")):
        x = d.dropna(subset=[kol]).copy()
        x["b_"] = kosul(x[kol])
        k = x.copy(); k["b_"] = rng.permutation(k["b_"].to_numpy())
        sina(k, ad + " [KARIŞIK DENEME]", olc, rng, s)
        sonuc[ad] = sina(x, ad + " [GERÇEK]", olc, rng, s)
    s.append("\nSONUÇ: " + " · ".join(f"{a}: {'GEÇTİ' if g else 'GEÇMEDİ'}" for a, g in sonuc.items()))
    metin = "\n".join(s)
    print(metin)
    open(os.path.join(RAPOR, "lab_hacim_ozet.txt"), "w").write(metin + "\n")


if __name__ == "__main__":
    main()
