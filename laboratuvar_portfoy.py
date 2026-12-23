# -*- coding: utf-8 -*-
"""
🧪📊 lab-p1 (23 Aralık 2026) — SİSTEM PORTFÖY SİMÜLASYONU (bilgi amaçlı; kural testi DEĞİL, karar vermez). Canlıya DOKUNMAZ.
━━━ ÖNCEDEN YAZILDI (23 Ara 15:10, sonuç görülmeden) ━━━
Kullanıcı 15:04: "ekrana bakmasam, gün sonu gelen onaylıları alsam, 20. iş gününde satsam ortalama aylık kazancım ne olur?"
Sinyaller ve çıkışlar lab-kk1 ile aynı (temel kural):
  ⭐ (veri 2025-06 → 2026-11) giriş kapanış · stop giriş − 2×ATR14 (kapanışa göre) · en geç 20. iş günü
  🏔 (2019 →) kapanış kırılan 52h seviyenin altı · en geç 20. gün
  📈 (2019 →) hisse/XU100 kırılan göreli seviyenin altı · en geç 20. gün
Portföy: başlangıç 100 · aynı anda en çok N pozisyon (N = 8 / 10 / 15) · her yeni pozisyon = o günkü toplam değer / N
  (yeterli boş para varsa) · aynı gün birden çok sinyal → 6 ay gücü yüksek olan önce · aynı hisse açıkken yeni sinyali alınmaz ·
  maliyet %0,15 alış + %0,15 satış · boş para getirisiz (nema ayrıca kıyaslanır: bugünkü %31 yıllık ≈ ayda %2,27;
  B döneminde ek bilgi satırı: N=10 canlı sıklığı + boş para %31 nemada).
İki dönem:  A) 2019 → 2026-11 yalnız 🏔 + 📈   B) 2025-06 → 2026-11 ⭐ + 🏔 + 📈
Sıklık: (1) laboratuvarın bütün sinyalleri (canlıdan çok daha sık) · (2) CANLI SIKLIĞI: her gün sinyaller rastgele seyreltilir,
  ayda ~14 onaylı sinyal (11-23 Ara canlıda 9 iş gününde 6 onaylı → ~0,67/gün); 200 tekrar, ortanca ve %10-%90 aralığı.
Çıktı (bilgi): aylık ortalama ve ortanca getiri (mutlak TL ve XU100'e göre), zararlı ay oranı, en kötü ay, en büyük düşüş,
  yıllık bileşik, yıllara göre, ortalama dolu pozisyon sayısı.
Deneme: SAHTE=1 rastgele yürüyüş (XU100'e göre ≈ 0 − maliyet).
Çıktı: raporlar/lab_portfoy_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
MAL1 = 0.0015
CANLI_GUN = 0.67
TEKRAR = 200
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def y(x, b=1):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def cikis_gunu(yol_kosul, n=20):
    for d in range(1, n + 1):
        if yol_kosul(d):
            return d
    return n


def islemler(C, H, L, V, X):
    """Her sinyal: (i giriş günü, j hisse, e çıkış günü, guc, tur)."""
    N = len(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = (gg.sub(gg.where(evren).median(axis=1), axis=0)).to_numpy()
    A = Z.atr(H, L, C, 14).to_numpy()
    Cn = C.to_numpy()
    out = []

    def ekle(i, j, kosul, tur):
        if i + 20 >= N or not np.isfinite(Cn[i, j]) or not np.all(np.isfinite(Cn[i:i + 21, j])):
            return
        e = i + cikis_gunu(kosul)
        out.append((i, j, e, gg_rel[i, j] if np.isfinite(gg_rel[i, j]) else -999, tur))

    for i, j in K.yildiz_sinyaller(C, None, list(C.columns)):
        if not np.isfinite(A[i, j]):
            continue
        s = Cn[i, j] - 2 * A[i, j]
        ekle(i, j, lambda d, i=i, j=j, s=s: Cn[i + d, j] < s, "⭐")
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma((Z1 & temiz & (pd.DataFrame(gg_rel, index=C.index, columns=C.columns) >= 10)).fillna(False), Z.SOGUMA)
    zn = z252.to_numpy()
    for i, j in np.argwhere(Z1.to_numpy()):
        if i >= 252:
            ekle(i, j, lambda d, i=i, j=j, s=zn[i, j]: Cn[i + d, j] < s, "🏔")
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)
    G1 = Z.soguma((G1 & temiz & (pd.DataFrame(gg_rel, index=C.index, columns=C.columns) >= 10)).fillna(False), Z.SOGUMA)
    Rn, rzn = R.to_numpy(), rz.to_numpy()
    for i, j in np.argwhere(G1.to_numpy()):
        if i >= 252 and np.isfinite(rzn[i, j]):
            ekle(i, j, lambda d, i=i, j=j, s=rzn[i, j]: Rn[i + d, j] < s, "📈")
    return pd.DataFrame(out, columns=["i", "j", "e", "guc", "tur"])


def simule(T, Cn, bas, bit, Nmax, nema=0.0):
    """Günlük portföy değeri (bas..bit) ve ortalama dolu pozisyon."""
    gunluk = {}
    for r in T.itertuples(index=False):
        if bas <= r.i <= bit:
            gunluk.setdefault(r.i, []).append(r)
    nakit, acik, deger, dolu = 100.0, [], [], []
    for t in range(bas, bit + 1):
        nakit *= 1 + nema
        kalan = []
        for p in acik:                                   # çıkışlar (kapanışta)
            if p["e"] == t:
                nakit += p["lot"] * Cn[t, p["j"]] * (1 - MAL1)
            else:
                kalan.append(p)
        acik = kalan
        top = nakit + sum(p["lot"] * Cn[t, p["j"]] for p in acik)
        aciklar = {p["j"] for p in acik}
        for r in sorted(gunluk.get(t, []), key=lambda r: -r.guc):   # girişler (kapanışta)
            if len(acik) >= Nmax or r.j in aciklar or r.e > bit:
                continue
            tutar = min(top / Nmax, nakit)
            if tutar < top / Nmax * 0.5:
                continue
            fiy = Cn[t, r.j]
            lot = tutar * (1 - MAL1) / fiy
            nakit -= tutar
            acik.append({"j": r.j, "e": r.e, "lot": lot})
            aciklar.add(r.j)
        deger.append(nakit + sum(p["lot"] * Cn[t, p["j"]] for p in acik))
        dolu.append(len(acik))
    return np.array(deger), float(np.mean(dolu))


def olcu(deger, gunler, xu):
    s = pd.Series(deger, index=gunler)
    ay = s.resample("ME").last()
    ar = ay.pct_change().dropna() * 100
    xa = xu.reindex(gunler).ffill().resample("ME").last().pct_change().dropna() * 100
    ex = (ar - xa.reindex(ar.index)).dropna()
    dd = (s / s.cummax() - 1).min() * 100
    yil = len(s) / 252
    cagr = ((s.iloc[-1] / s.iloc[0]) ** (1 / yil) - 1) * 100 if yil > 0 else np.nan
    return dict(ort=ar.mean(), med=ar.median(), neg=(ar < 0).mean() * 100, kotu=ar.min(), dd=dd, cagr=cagr,
                ex=ex.mean(), xcagr=((xu.reindex(gunler).ffill().iloc[-1] / xu.reindex(gunler).ffill().iloc[0]) ** (1 / yil) - 1) * 100,
                ar=ar, exs=ex)


def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    yaz("🧪📊 lab-p1 · sistem portföy simülasyonu (23 Ara 2026) — BİLGİ, karar vermez" + (" · ⚠️ SAHTE" if SAHTE else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    T = islemler(C, H, L, V, X)
    Cn = np.where(np.isfinite(C.to_numpy()), C.to_numpy(), np.nan)
    Cn = pd.DataFrame(Cn).ffill().to_numpy()
    idx = C.index
    yaz(f"Sinyal: " + " · ".join(f"{t} {int((T.tur == t).sum())}" for t in ("⭐", "🏔", "📈")))
    yaz("Mutlak = TL getirisi (enflasyon dahil) · XU100'e göre = aynı ayda endeksin üstü/altı. Boş para getirisiz.")
    yaz("Kıyas: bugünkü nema %31 yıllık ≈ ayda %2,27 (risksiz).")
    son = len(idx) - 22
    donemler = []
    if SAHTE:
        donemler.append(("A) 2019 → (🏔 + 📈)", T[T.tur != "⭐"], int(np.searchsorted(idx, pd.Timestamp("2019-02-01"))), son))
    else:
        donemler.append(("A) 2019 → 2026-11 (🏔 + 📈)", T[T.tur != "⭐"], int(np.searchsorted(idx, pd.Timestamp("2019-02-01"))), son))
        b0 = int(np.searchsorted(idx, pd.Timestamp("2025-06-12")))
        donemler.append(("B) 2025-06 → 2026-11 (⭐ + 🏔 + 📈)", T, b0, son))
    rng = np.random.default_rng(7)
    for ad, TT, bas, bit in donemler:
        gun_n = bit - bas + 1
        icinde = TT[(TT.i >= bas) & (TT.i <= bit)]
        gunde = len(icinde) / gun_n
        yaz(f"\n━━ {ad} · {idx[bas].date()} → {idx[bit].date()} · laboratuvarda günde {gunde:.2f} sinyal (canlı ~{CANLI_GUN})")
        for Nmax in (8, 10, 15):
            dg, dolu = simule(TT, Cn, bas, bit, Nmax)
            m = olcu(dg, idx[bas:bit + 1], X)
            yaz(f"  N={Nmax} · tüm sinyaller: ayda ort {y(m['ort'], 2)}% · ortanca {y(m['med'], 2)}% · zararlı ay %{m['neg']:.0f} · en kötü ay {y(m['kotu'])}%"
                f" · en büyük düşüş {y(m['dd'])}% · yıllık {y(m['cagr'])}% (XU100 {y(m['xcagr'])}%) · XU100'e göre ayda {y(m['ex'], 2)} puan · ort. dolu {dolu:.1f}")
            p = min(1.0, CANLI_GUN / gunde) if gunde > 0 else 1.0
            sonuc = []
            for _ in range(TEKRAR):
                secili = icinde[rng.random(len(icinde)) < p]
                dg2, dolu2 = simule(secili, Cn, bas, bit, Nmax)
                m2 = olcu(dg2, idx[bas:bit + 1], X)
                sonuc.append((m2["ort"], m2["med"], m2["neg"], m2["kotu"], m2["dd"], m2["cagr"], m2["ex"], dolu2))
            S = np.array(sonuc)
            q = lambda k: (np.nanmedian(S[:, k]), np.nanpercentile(S[:, k], 10), np.nanpercentile(S[:, k], 90))
            o, md, ng, kt, dd, cg, ex, dl = (q(k) for k in range(8))
            yaz(f"  N={Nmax} · CANLI SIKLIĞI (~14/ay, {TEKRAR} tekrar, ortanca [%10–%90]): ayda ort {y(o[0], 2)}% [{y(o[1], 2)} – {y(o[2], 2)}]"
                f" · zararlı ay %{ng[0]:.0f} · en kötü ay {y(kt[0])}% · en büyük düşüş {y(dd[0])}% [{y(dd[1])} – {y(dd[2])}]"
                f" · yıllık {y(cg[0])}% [{y(cg[1])} – {y(cg[2])}] · XU100'e göre ayda {y(ex[0], 2)} puan [{y(ex[1], 2)} – {y(ex[2], 2)}] · ort. dolu {dl[0]:.1f}")
        if ad.startswith("B"):   # bilgi: boş para bugünkü %31 nemada (bu dönemde gerçek oranlar daha yüksekti → temkinli)
            ng = 1.31 ** (1 / 252) - 1
            S2 = []
            for _ in range(TEKRAR):
                secili = icinde[rng.random(len(icinde)) < min(1.0, CANLI_GUN / gunde)]
                dg3, _ = simule(secili, Cn, bas, bit, 10, ng)
                m3 = olcu(dg3, idx[bas:bit + 1], X)
                S2.append((m3["ort"], m3["dd"], m3["cagr"]))
            S2 = np.array(S2)
            yaz(f"  N=10 · CANLI SIKLIĞI + boş para %31 nemada: ayda ort {y(np.median(S2[:, 0]), 2)}% [{y(np.percentile(S2[:, 0], 10), 2)} – {y(np.percentile(S2[:, 0], 90), 2)}]"
                f" · en büyük düşüş {y(np.median(S2[:, 1]))}% · yıllık {y(np.median(S2[:, 2]))}% (hepsi nemada: yıllık +31,0%)")
        # yıllara göre (N=10, tüm sinyaller)
        dg, _ = simule(TT, Cn, bas, bit, 10)
        s = pd.Series(dg, index=idx[bas:bit + 1])
        xs = X.reindex(s.index).ffill()
        yy = []
        for yl, g in s.groupby(s.index.year):
            xg = xs[g.index]
            yy.append(f"{yl}: {y((g.iloc[-1] / g.iloc[0] - 1) * 100, 0)}% (XU100 {y((xg.iloc[-1] / xg.iloc[0] - 1) * 100, 0)}%)")
        yaz("  Yıllara göre (N=10, tüm sinyaller; yıl içi): " + " · ".join(yy))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_portfoy_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
