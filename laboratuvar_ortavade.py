# -*- coding: utf-8 -*-
"""
🧪📅 Orta vade momentum laboratuvarı (lab-o1, 7 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (7 Ara 2026 20:50, veri İNMEDEN yazıldı; kullanıcı 20:44 "3-6 ay" ufkunu seçti) ━━━
Fikir   : son 6 ayda en güçlü hisseler sonraki 3 ayda diğerlerinden iyi gider (Jegadeesh & Titman 1993: 3-12 ay momentum).
          Kısa vadede tek sağlam bulgumuz 💪 göreli güçtü; orta vadede hiç sınanmadı.
Veri    : Yahoo günlük, bugünkü hisseler.txt + XU100.IS, 2015-01 → bugün (auto_adjust). Bugünkü liste → hayatta kalma yanlılığı (iyimser).
Evren   : her ay sonu, son 20 gün ortalama işlem tutarı o ayın kesitinde en üst %60'ta olan ve ≥ 130 gün geçmişi olan hisseler.
Skor    : 6-1 getiri = (ay sonu − 1 ay) / (ay sonu − 7 ay) − 1 (son ay hariç).
Sepet   : skorun en üst beşte biri (Q5), eşit ağırlık. Tutma K = 3 ay; Jegadeesh-Titman örtüşen sepetler (her ay 1/K yenilenir),
          aylık getiri = son K ayda kurulan sepetlerin ortalaması. Maliyet: değişen ağırlık × %0,15 tek yön.
Kıyas   : aynı evrenin eşit ağırlıklı ortalaması (aynı örtüşme ile). Fark = Q5 − evren, aylık.
ANA TEST (K=3) geçme (dördü birden): Ö1 aylık fark ortalaması > 0 ve t ≥ 2,0 · Ö2 üç alt dönemin (2016-2019, 2020-2022, 2023-son)
          ≥2'sinde fark > 0 · Ö3 Q5 ile aynı sayıda RASTGELE hisseden 20 sepet (aynı evren, aynı tutma): gerçek toplam fark ≥18'inden
          yüksek · Ö4 en az 100 ay.
İkincil (bilgi, karar vermez): K=6; Q5'in BIST100'e göre toplamı ve en büyük düşüşü; son 12 ay; Q1 (en zayıf beşte bir).
Karar   : geçerse → orta vade sepet aracı adayı (aylık liste + canlı takip). Geçmezse fikir ELENİR (6-1/K değiştirilip yeniden denenmez).
Çıktı: raporlar/lab_ortavade_ozet.txt
"""
import os, time
import numpy as np, pandas as pd

RAPOR = "raporlar"
BAS = "2015-01-01"
K_ANA, K_EK = 3, 6
MALIYET = 0.0015
SAT = []


def yaz(s=""):
    print(s, flush=True); SAT.append(str(s))


def veri():
    semboller = open("hisseler.txt", encoding="utf-8").read().split()
    if os.environ.get("SAHTE") == "1":
        rng = np.random.default_rng(9)
        g = pd.bdate_range(BAS, "2026-12-04")
        C = pd.DataFrame(10 * np.exp(np.cumsum(rng.normal(0, .025, (len(g), 300)), axis=0)), index=g, columns=semboller[:300])
        V = pd.DataFrame(rng.uniform(1e6, 1e8, C.shape), index=g, columns=C.columns)
        X = pd.Series(10 * np.exp(np.cumsum(rng.normal(0, .015, len(g)))), index=g)
        return C, V, X
    from laboratuvar_sistem import fiyat_indir, matrisle
    v = fiyat_indir(semboller + ["XU100"], BAS)
    xu = v.pop("XU100", None)
    O, H, L, C, V, ATR = matrisle(v)
    X = xu["Close"].reindex(C.index).ffill() if xu is not None else None
    return C, V, X


def aylik_portfoy(C, V, secici, K, rng=None):
    ay = C.resample("ME").last()
    tut = V.rolling(20, min_periods=10).mean().resample("ME").last()
    gecmis = C.notna().rolling(130, min_periods=1).sum().resample("ME").last()
    r = ay.pct_change(fill_method=None)
    sepetler, evrenler = {}, {}
    for i in range(7, len(ay) - 1):
        t = ay.index[i]
        e = tut.loc[t][(gecmis.loc[t] >= 130)].dropna()
        e = e[e >= e.quantile(0.40)].index
        skor = (ay.iloc[i - 1] / ay.iloc[i - 7] - 1)[e].dropna()
        if len(skor) < 50:
            continue
        sepetler[t] = secici(skor, rng)
        evrenler[t] = list(skor.index)
    aylar = sorted(sepetler)
    sonuc = []
    onceki = None
    for j in range(K, len(aylar)):
        t_next = ay.index[ay.index.get_loc(aylar[j]) + 1] if ay.index.get_loc(aylar[j]) + 1 < len(ay) else None
        if t_next is None:
            break
        aktif = aylar[j - K + 1:j + 1]
        q = pd.Series(0.0, index=C.columns); ev = pd.Series(0.0, index=C.columns)
        for a in aktif:
            q[sepetler[a]] += 1 / (K * len(sepetler[a])); ev[evrenler[a]] += 1 / (K * len(evrenler[a]))
        rr = r.loc[t_next].fillna(0)
        dev = 0 if onceki is None else (q - onceki).abs().sum()
        onceki = q
        sonuc.append((t_next, float((q * rr).sum()) - dev * MALIYET, float((ev * rr).sum())))
    return pd.DataFrame(sonuc, columns=["ay", "q5", "evren"]).set_index("ay")


def tstat(x):
    x = x.dropna()
    return x.mean(), x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), len(x)


def main():
    t0 = time.time()
    C, V, X = veri()
    yaz(f"🧪📅 lab-o1 orta vade momentum · {C.index.min():%Y-%m} → {C.index.max():%Y-%m} · {C.shape[1]} hisse"
        f"{' (SAHTE)' if os.environ.get('SAHTE') == '1' else ''}")
    ust = lambda s, _: list(s[s >= s.quantile(0.80)].index)
    alt = lambda s, _: list(s[s <= s.quantile(0.20)].index)
    rng = np.random.default_rng(31)
    kar = lambda s, g: list(g.choice(s.index, size=max(1, int(round(len(s) * 0.2))), replace=False))
    sonuclar = {}
    for K in (K_ANA, K_EK):
        p = aylik_portfoy(C, V, ust, K)
        f = p.q5 - p.evren
        m, t, n = tstat(f)
        yaz(f"\n══ K={K} ay tutma {'(ANA TEST)' if K == K_ANA else '(ikincil)'}: Q5 − evren aylık {m * 100:+.2f} puan · t {t:+.2f} · {n} ay "
            f"· yıllık ≈ {((1 + p.q5).prod() ** (12 / n) - (1 + p.evren).prod() ** (12 / n)) * 100:+.1f} puan")
        don = {}
        for ad, a, b in (("2016-2019", "2016-01-01", "2019-12-31"), ("2020-2022", "2020-01-01", "2022-12-31"), ("2023-son", "2023-01-01", "2099-01-01")):
            ff = f[(f.index >= a) & (f.index <= b)]
            mm, tt, nn = tstat(ff); don[ad] = mm
            yaz(f"   {ad}: {mm * 100:+.2f} · t {tt:+.2f} · {nn} ay")
        son12 = f.iloc[-12:]
        yaz(f"   son 12 ay: {son12.mean() * 100:+.2f} aylık")
        kum = (1 + p.q5).cumprod()
        dd = (kum / kum.cummax() - 1).min()
        if X is not None:
            xa = X.resample("ME").last().pct_change().reindex(p.index)
            yaz(f"   Q5 toplam ×{kum.iloc[-1]:.1f} · evren ×{(1 + p.evren).prod():.1f} · BIST100 ×{(1 + xa.fillna(0)).prod():.1f} · Q5 en büyük düşüş %{dd * 100:.0f}")
        if K == K_ANA:
            rast = []
            for _ in range(20):
                pr = aylik_portfoy(C, V, kar, K, rng)
                rast.append((pr.q5 - pr.evren).sum())
            gr = sum(f.sum() > r for r in rast)
            yaz(f"   🎲 rastgele 20 sepet: medyan toplam fark {np.median(rast) * 100:+.1f} · gerçek {f.sum() * 100:+.1f} · geçti {gr}/20")
            o = [m > 0 and t >= 2.0, sum(v > 0 for v in don.values() if not np.isnan(v)) >= 2, gr >= 18, n >= 100]
            yaz("   KARAR: " + " · ".join(f"Ö{i + 1} {'✅' if x else '❌'}" for i, x in enumerate(o)) + (" → GEÇTİ" if all(o) else " → GEÇMEDİ (elendi)"))
            pq1 = aylik_portfoy(C, V, alt, K)
            m1, t1, _ = tstat(pq1.q5 - pq1.evren)
            yaz(f"   (bilgi) Q1 en zayıf beşte bir − evren: {m1 * 100:+.2f} aylık · t {t1:+.2f}")
    yaz(f"\nNot: bugünkü hisse listesi (borsadan çıkanlar yok) → sonuçlar iyimser. Süre {(time.time() - t0) / 60:.1f} dk")
    if os.environ.get("SAHTE") != "1":
        open(os.path.join(RAPOR, "lab_ortavade_ozet.txt"), "w").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
