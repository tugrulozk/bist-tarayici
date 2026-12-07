# -*- coding: utf-8 -*-
"""
🧪🌍 Yabancı akışı laboratuvarı (lab-y2, 7 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (7 Ara 2026 20:40, yabancı veri seti İNMEDEN ve hiç bakılmadan yazıldı; kullanıcı fikri 20:25 onayladı) ━━━
Fikir   : yabancı yatırımcının payını artırdığı hisseler kısa vadede diğerlerinden iyi gider (Froot, O'Connell & Seasholes 2001;
          Richards 2005 — gelişmekte olan piyasalarda yabancı akışı kısa vadeli getiriyi öngörüyor).
Veri    : raporlar/lab_yabanci_veri.csv.gz (İş Yatırım günlük yabancı oranları; yabancı payı ≥ %2 olan hisseler; tarih = YAYIN günü).
Bilgi   : Δ5 = yayın günü D'deki yabancı payı − 5 rapor önceki yabancı payı (puan). D sabahı bilinir.
Getiri  : D kapanışından D+5 kapanışına (D'nin kendisi dahil değil; açılışta alan biri için temkinli ölçü), aynı gün örnekteki
          tüm hisselerin ortalamasından farkı (piyasadan arındırılmış). Fiyat: Yahoo günlük (auto_adjust).
Evren   : o gün yabancı verisi ve fiyatı olan, son 20 gün ortalama işlem tutarı ≥ 5 milyon TL hisseler.
ANA TEST (T1): her gün hisseler Δ5'e göre beşe bölünür; en çok artan beşte bir (Q5) − en çok azalan beşte bir (Q1) farkı.
          Örtüşmeyen ölçüm: her 5. rapor günü (5 günlük getiriler çakışmasın); t = bu günlerin farklarının ortalaması / standart hata.
Geçme (dördü birden): Ö1 Q5 − Q1 > 0 ve t ≥ 2,0 · Ö2 üç dönemin ≥2'sinde fark > 0 VE kilitli dönemde > 0
          (D1 2025-01-02→2025-08-31, D2 2025-09-01→2025-11-30, KİLİTLİ 2025-12-01→son) · Ö3 Δ5 her gün hisseler arasında
          KARIŞTIRILARAK 20 kez: gerçek fark bunların ≥18'inden yüksek · Ö4 en az 60 örtüşmeyen gün.
İkincil (yalnız bilgi, karar vermez): T2 destek bot sinyallerinde (lab_destek_sinyaller) sinyal günü Δ5 > 0 olanlar vs ≤ 0 (fe_k5);
          T3 Q5 tek başına tüm hisselere göre; T4 10 gün ufku.
Karar   : T1 geçerse → bilgi satırı adayı (🌍 "yabancı son 5 günde payını artırdı") + canlı takip; ayrıca orta vade için not.
          Geçmezse fikir ELENİR (Δ penceresi/ufuk değiştirilip yeniden denenmez).
Uyarılar: yabancı payı < %2 hisseler veride yok; blok satış/sermaye artırımı payı mekanik değiştirebilir; bugünkü hisse listesi.
Çıktı: raporlar/lab_yabanci_ozet.txt
"""
import os
import numpy as np, pandas as pd

RAPOR = "raporlar"
DONEM = [("D1", "2025-01-02", "2025-08-31"), ("D2", "2025-09-01", "2025-11-30"), ("KİLİTLİ", "2025-12-01", "2099-12-31")]
SAT = []


def yaz(s=""):
    print(s, flush=True); SAT.append(str(s))


def fiyatlar(semboller, bas):
    if os.environ.get("SAHTE") == "1":
        rng = np.random.default_rng(3)
        g = pd.bdate_range(bas, pd.Timestamp.today())
        C = pd.DataFrame(10 * np.exp(np.cumsum(rng.normal(0, .02, (len(g), len(semboller))), axis=0)), index=g, columns=semboller)
        return C, C * 1e7
    from laboratuvar_sistem import fiyat_indir, matrisle
    O, H, L, C, V, ATR = matrisle(fiyat_indir(semboller, bas))
    return C, V


def hazirla():
    y = pd.read_csv(os.path.join(RAPOR, "lab_yabanci_veri.csv.gz"))
    y["tarih"] = pd.to_datetime(y["tarih"])
    P = y.pivot_table(index="tarih", columns="sembol", values="yabanci_pay").sort_index()
    D5 = P - P.shift(5)
    C, V = fiyatlar(list(P.columns), (P.index.min() - pd.Timedelta(days=60)).date())
    C = C.reindex(columns=P.columns)
    lik = V.reindex(columns=P.columns).rolling(20, min_periods=10).mean()
    gun = C.index
    satir = []
    for t in D5.index:
        i = gun.searchsorted(t)
        if i >= len(gun) or gun[i] != t or i + 10 >= len(gun):
            continue
        for ufuk in (5, 10):
            r = (C.iloc[i + ufuk] / C.iloc[i] - 1) * 100
            d = pd.DataFrame({"d5": D5.loc[t], "r": r, "lik": lik.iloc[i]}).dropna()
            d = d[d.lik >= 5e6]
            if len(d) < 50:
                continue
            d["ex"] = d.r - d.r.mean()
            d["tarih"], d["ufuk"] = t, ufuk
            satir.append(d.reset_index().rename(columns={"index": "sembol"}))
    return pd.concat(satir, ignore_index=True)


def spread(d, kol="d5"):
    out = {}
    for t, g in d.groupby("tarih"):
        q = pd.qcut(g[kol].rank(method="first"), 5, labels=False)
        out[t] = g.ex[q == 4].mean() - g.ex[q == 0].mean()
    s = pd.Series(out).sort_index()
    return s.iloc[::5]                                     # örtüşmeyen günler


def ozet(s):
    if len(s) < 3:
        return np.nan, np.nan, len(s)
    return s.mean(), s.mean() / (s.std(ddof=1) / np.sqrt(len(s))), len(s)


def main():
    d = hazirla()
    d5 = d[d.ufuk == 5].copy()
    yaz(f"🧪🌍 lab-y2 yabancı akışı · {d5.tarih.min():%Y-%m-%d} → {d5.tarih.max():%Y-%m-%d} · {d5.tarih.nunique()} gün · "
        f"{d5.sembol.nunique()} hisse · gün başına ort. {len(d5) / max(1, d5.tarih.nunique()):.0f} hisse")
    yaz("Ölçü: D kapanışı → D+5 kapanışı, aynı gün tüm hisselerin ortalamasına göre (puan). Q5 = Δ5 en çok artan beşte bir, Q1 = en çok azalan.")
    rng = np.random.default_rng(21)
    k = d5.copy(); k["d5"] = k.groupby("tarih")["d5"].transform(lambda x: rng.permutation(x.to_numpy()))
    m, t, n = ozet(spread(k))
    yaz(f"\n── KARIŞTIRILMIŞ DENEME (anlamlı çıkmamalı): Q5 − Q1 {m:+.2f} · t {t:+.2f} · {n} gün")
    s = spread(d5)
    m, t, n = ozet(s)
    yaz(f"\n══ T1 ANA TEST: Q5 − Q1 {m:+.2f} puan · t {t:+.2f} · {n} örtüşmeyen gün")
    don = {}
    for ad, b0, b1 in DONEM:
        ss = s[(s.index >= b0) & (s.index <= b1)]
        mm, tt, nn = ozet(ss); don[ad] = mm
        yaz(f"   {ad:8} {b0} → {b1[:10]}: {mm:+.2f} · t {tt:+.2f} · {nn} gün")
    rast = []
    for _ in range(20):
        k = d5.copy(); k["d5"] = k.groupby("tarih")["d5"].transform(lambda x: rng.permutation(x.to_numpy()))
        rast.append(ozet(spread(k))[0])
    gr = sum(m > r for r in rast)
    yaz(f"   🎲 karıştırılmış 20 koşu: medyan {np.median(rast):+.2f} · gerçek geçti {gr}/20")
    o = [m > 0 and t >= 2.0, sum(v > 0 for v in don.values() if not np.isnan(v)) >= 2 and don.get("KİLİTLİ", -1) > 0, gr >= 18, n >= 60]
    yaz("   KARAR: " + " · ".join(f"Ö{i + 1} {'✅' if x else '❌'}" for i, x in enumerate(o)) + (" → GEÇTİ" if all(o) else " → GEÇMEDİ (elendi)"))
    yaz("\n── İkincil (bilgi, karar vermez)")
    q5 = []
    for tt_, g in d5.groupby("tarih"):
        q = pd.qcut(g.d5.rank(method="first"), 5, labels=False); q5.append((tt_, g.ex[q == 4].mean()))
    q5 = pd.Series(dict(q5)).sort_index().iloc[::5]
    yaz(f"   T3 Q5 tek başına (tüm hisselere göre): {ozet(q5)[0]:+.2f} · t {ozet(q5)[1]:+.2f}")
    m10, t10, n10 = ozet(spread(d[d.ufuk == 10].copy()).iloc[::2])
    yaz(f"   T4 10 gün ufku Q5 − Q1: {m10:+.2f} · t {t10:+.2f} · {n10} gün")
    try:
        ds = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), usecols=["sembol", "gun", "fe_k5", "gg126"], low_memory=False)
        ds["gun"] = pd.to_datetime(ds["gun"])
        dd = d5[["tarih", "sembol", "d5"]].rename(columns={"tarih": "gun"})
        x = ds.merge(dd, on=["gun", "sembol"], how="inner").dropna(subset=["fe_k5", "d5"])
        a, b = x[x.d5 > 0], x[x.d5 <= 0]
        yaz(f"   T2 destek sinyalleri: yabancı artan {len(a)} · fe_k5 {a.fe_k5.mean():+.2f} / azalan-aynı {len(b)} · {b.fe_k5.mean():+.2f}"
            f" · 💪 içinde {x[(x.gg126 >= 10) & (x.d5 > 0)].fe_k5.mean():+.2f} / {x[(x.gg126 >= 10) & (x.d5 <= 0)].fe_k5.mean():+.2f}")
    except Exception as e:
        yaz(f"   T2 hesaplanamadı ({type(e).__name__})")
    if os.environ.get("SAHTE") != "1":
        open(os.path.join(RAPOR, "lab_yabanci_ozet.txt"), "w").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
