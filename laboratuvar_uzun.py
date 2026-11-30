# -*- coding: utf-8 -*-
"""
🧪📜 Uzun geçmiş laboratuvarı (lab-u1, 1 Aralık 2026) — canlı botlara DOKUNMAZ. Yalnız fiyat verisi: 2014 → bugün.

━━━ ÖNCEDEN KAYITLI KURALLAR (1 Ara 2026 gece yazıldı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Evren   : her gün, önceki 20 gün ort. işlem tutarına göre EN LİKİT 150 hisse (10 yılda TL değeri çok değiştiği için
          sabit TL eşiği yerine sıra kullanılır).
Dönemler: GELİŞTİRME 2015-01-01 → 2025-11-30 · KİLİTLİ 2025-12-01 → bugün (yalnız en sonda, ayrı bölümde okunur).

B) PİYASA DÜŞÜŞÜNDE KISA VADELİ DÖNÜŞ  (fikir: Demirer, Yuksel & Yuksel 2017 — Borsa İstanbul'da kısa vadeli dönüşler
   piyasa durumuyla öngörülebilir; kötü piyasada aşırı satılan hisse geri döner)
   Durum : BIST100 son 20 işlem gününde ≤ −%5.
   Seçim : evrende son 5 gün getirisi en düşük %10 (15 hisse).
   İşlem : ertesi gün (t+1) AÇILIŞ al → t+5 KAPANIŞ sat (5 işlem günü).
   Ölçü  : seçilenlerin ortalaması − evrenin aynı aralıktaki eşit ağırlıklı ortalaması (puan, günlük portföy).
   Geçme (geliştirme döneminde, hepsi birden):
     B1) düşüş durumunda ortalama fark > 0, aylara kümelenmiş t ≥ 2
     B2) MEKANİZMA: düşüş durumundaki fark, normal durumdakinden büyük (fark farkı t ≥ 2)
     B3) düşüş durumu yaşanan yılların (≥ 20 gün) en az %70'inde pozitif
     B4) portföy (K=10, T5, tavan/taban kilidi, maliyet; simülatör t+1 KAPANIŞINDA alır): toplam > 0 ve Sharpe > BIST100,
         iki yarıda da pozitif
   Kilitli dönem: aynı yönde (fark > 0) olmalı.

C) HAFTALIK MOMENTUM — lab-s3 kuralı DEĞİŞTİRİLMEDEN (likit + 52h zirveye ≥%85 → 6 ay göreli güce göre ilk K=10,
   haftalık, kilitli, stop yok). Tek fark: likidite sabit TL yerine "son 20 günün en az yarısında en likit 150 içinde".
   Geçme: C1) geliştirmede BIST100'e fark > 0 ve rastgele (aynı havuz, 20 kez) %95+ · C2) yılların ≥ %70'inde BIST100'den iyi
          C3) en büyük düşüş BIST100'ünkünden en fazla 1,5 kat · kilitli dönemde BIST100'e fark > 0.

UYARI: hisse listesi BUGÜNKÜ hisseler. Son 10 yılda borsadan çıkanlar yok → B (kaybedenleri alır) için İYİMSER yanlılık
(batan şirketlerin son düşüşleri ölçülemez). Bu yüzden B geçse bile canlı takip şarttır.
Çıktı: raporlar/lab_uzun_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
EVREN_N = 150
DUSUS = -0.05
SECIM = 0.10
TUT = 5
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
GELISTIRME_BAS = pd.Timestamp("2015-01-01")
PLASEBO = 200
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def t_ay(seri):
    """Aylara kümelenmiş t: önce ay ortalaması, sonra aylar arası t (çakışan 5 günlük pencereler için temkinli)."""
    s = seri.dropna()
    if len(s) < 10:
        return np.nan, 0
    a = s.groupby(s.index.to_period("M")).mean()
    if len(a) < 3 or a.std() == 0:
        return np.nan, len(a)
    return a.mean() / (a.std() / np.sqrt(len(a))), len(a)


def t_fark(s1, s2):
    a = s1.dropna().groupby(s1.dropna().index.to_period("M")).mean()
    b = s2.dropna().groupby(s2.dropna().index.to_period("M")).mean()
    if len(a) < 3 or len(b) < 3:
        return np.nan
    return (a.mean() - b.mean()) / np.sqrt(a.var() / len(a) + b.var() / len(b))


def ozet(ad, s):
    t, na = t_ay(s)
    s = s.dropna()
    return f"  {ad}: {len(s)} gün ({na} ay) · ort fark {yz(s.mean())} puan (t={yz(t, 1)}) · pozitif gün %{(s > 0).mean() * 100:.0f}"


def main(veri_fonk=None):
    t0 = time.time()
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()))
    veri = (veri_fonk or LS.fiyat_indir)(semboller + ["XU100.IS"], dt.date(2014, 1, 1))
    xu_df = veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = LS.matrisle(veri)
    XU = xu_df["Close"].reindex(C.index).ffill() if xu_df is not None else C.mean(axis=1)
    yaz(f"Uzun geçmiş laboratuvarı (lab-u1) — {dt.date.today()} · {C.shape[1]} hisse · {C.index[0]:%Y-%m-%d} → {C.index[-1]:%Y-%m-%d} · veri {time.time() - t0:.0f} sn")
    yaz(f"Geliştirme {GELISTIRME_BAS:%Y-%m-%d} → {GELISTIRME_BIT:%Y-%m-%d} · KİLİTLİ {GELISTIRME_BIT + pd.Timedelta(days=1):%Y-%m-%d} → sonu")
    yaz("")

    # evren: en likit 150
    vort = V.rolling(20, min_periods=15).mean()
    sira = vort.rank(axis=1, ascending=False)
    evren = (sira <= EVREN_N) & C.notna()
    R1 = C / C.shift(1) - 1
    bozuk = (R1.abs() > 0.25).rolling(TUT + 6, min_periods=1).max().shift(-TUT).fillna(1).astype(bool)  # pencerede veri hatası
    R5 = C / C.shift(5) - 1
    ileri = C.shift(-TUT) / O.shift(-1) - 1                          # t+1 açılış -> t+5 kapanış
    ileri = ileri.where(~bozuk & (ileri.abs() < 1))
    ev = evren & ileri.notna() & R5.notna() & ~((R5.abs() > 0.6))
    bench = ileri.where(ev).mean(axis=1)
    esik = R5.where(ev).quantile(SECIM, axis=1)
    kaybeden = ev & R5.le(esik, axis=0)
    kazanan = ev & R5.ge(R5.where(ev).quantile(1 - SECIM, axis=1), axis=0)
    fark_k = (ileri.where(kaybeden).mean(axis=1) - bench) * 100
    fark_w = (ileri.where(kazanan).mean(axis=1) - bench) * 100
    xu20 = XU / XU.shift(20) - 1
    dusus = xu20 <= DUSUS
    yeterli = ev.sum(axis=1) >= 100
    gel = (C.index >= GELISTIRME_BAS) & (C.index <= GELISTIRME_BIT) & yeterli
    kil = (C.index > GELISTIRME_BIT) & yeterli

    yaz("━━━ B) PİYASA DÜŞÜŞÜNDE KISA VADELİ DÖNÜŞ (önceden kayıtlı) ━━━")
    yaz(f"  Düşüş durumu (BIST100 20g ≤ −%5): geliştirmede {int((dusus & gel).sum())} gün / {int(gel.sum())}")
    fd, fn = fark_k[gel & dusus], fark_k[gel & ~dusus]
    yaz(ozet("DÜŞÜŞTE, 5g kaybedenler (ANA)", fd))
    yaz(ozet("normal durumda, 5g kaybedenler", fn))
    tf = t_fark(fd, fn)
    yaz(f"  Mekanizma: düşüşteki fark − normaldeki fark = {yz(fd.mean() - fn.mean())} puan (t={yz(tf, 1)})")
    t1, _ = t_ay(fd)
    b1 = fd.mean() > 0 and t1 >= 2
    b2 = (fd.mean() - fn.mean()) > 0 and tf >= 2

    yaz("  Yıllara göre (düşüşte, ≥20 gün olan yıllar sayılır):")
    poz, top = 0, 0
    for y, g in fd.groupby(fd.index.year):
        g = g.dropna()
        if len(g) < 20:
            yaz(f"    {y}: {len(g)} gün (az, sayılmadı) · ort {yz(g.mean())}")
            continue
        top += 1
        poz += g.mean() > 0
        yaz(f"    {y}: {len(g)} gün · ort {yz(g.mean())} · pozitif gün %{(g > 0).mean() * 100:.0f}")
    b3 = top >= 3 and poz / top >= 0.7
    yaz(f"    → {poz}/{top} yıl pozitif")

    # rastgele: aynı günler, evrenden rastgele 15 hisse
    rng = np.random.default_rng(11)
    gunler = fd.dropna().index
    evn, iln, bn = ev.loc[gunler].to_numpy(), ileri.loc[gunler].to_numpy(), bench.loc[gunler].to_numpy()
    secim_n = max(1, int(round(EVREN_N * SECIM)))
    pl = []
    for _ in range(PLASEBO):
        v = []
        for i in range(len(gunler)):
            h = np.flatnonzero(evn[i])
            if len(h) >= secim_n:
                v.append(np.nanmean(iln[i, rng.choice(h, secim_n, replace=False)]) - bn[i])
        pl.append(np.nanmean(v) * 100)
    pl = np.array(pl)
    yaz(f"  Rastgele (aynı günler, evrenden rastgele {secim_n} hisse, {PLASEBO} kez): %5-%95 aralığı {yz(np.percentile(pl, 5))} / "
        f"{yz(np.percentile(pl, 95))} · gerçek, rastgelelerin %{(pl < fd.mean()).mean() * 100:.0f}'ini geçti (bilgi)")

    # portföy
    gun_sonra = pd.Series(C.index[1:], index=C.index[:-1])
    st = kaybeden.where(pd.DataFrame(np.repeat((dusus & yeterli).to_numpy()[:, None], C.shape[1], axis=1), index=C.index, columns=C.columns), False)
    st = st.stack()
    st = st[st].reset_index()
    st.columns = ["t", "sembol", "_"]
    st["gun"] = st["t"].map(gun_sonra)
    st["oncelik"] = -R5.to_numpy()[C.index.get_indexer(st["t"]), C.columns.get_indexer(st["sembol"])]
    st = st.dropna(subset=["gun"])

    def portfoy(bas, bit, etiket):
        a = st[(st["gun"] >= bas) & (st["gun"] <= bit)][["gun", "sembol", "oncelik"]]
        orta = bas + (bit - bas) / 2
        xs = XU[(XU.index >= bas) & (XU.index <= bit)]
        seri, isl = LS.simule(a, O, H, L, C, ATR, 10, dict(gun=TUT), bas, bit)
        yaz(LS.satir(f"{etiket} K=10 T5", seri, isl, xs, orta))
        yaz(LS.satir(f"{etiket} BIST100", xs.to_frame("deger").assign(n=1), None, xs, orta))
        m, mx = LS.olc(seri), LS.olc(xs.to_frame("deger").assign(n=1))
        ma, mb = LS.olc(seri[seri.index < orta]), LS.olc(seri[seri.index >= orta])
        return bool(m and mx and ma and mb and m["top"] > 0 and m["sharpe"] > mx["sharpe"] and ma["top"] > 0 and mb["top"] > 0)

    yaz("  Portföy (yalnız düşüş günlerinde aday; boş para faizsiz):")
    b4 = portfoy(GELISTIRME_BAS, GELISTIRME_BIT, "geliştirme")
    yaz(f"  KARAR B: B1 {'✅' if b1 else '❌'} · B2 {'✅' if b2 else '❌'} · B3 {'✅' if b3 else '❌'} · B4 {'✅' if b4 else '❌'} → "
        f"{'GEÇTİ (kilitli döneme bak)' if all((b1, b2, b3, b4)) else 'GEÇMEDİ: ayar yapılmaz'}")
    yaz("  Bilgi: " + ozet("düşüşte, 5g KAZANANLAR", fark_w[gel & dusus]).strip())

    # ---------------------------------------------------------------- C) momentum
    yaz("")
    yaz("━━━ C) HAFTALIK MOMENTUM, lab-s3 kuralı değiştirilmeden (K=10, kilitli, stopsuz) ━━━")
    V2 = (sira <= EVREN_N).astype(float) * 2 * LS.LIK_MIN      # 20 günün yarısından çoğunda en likit 150 → ort ≥ LIK_MIN
    mbas = max(GELISTIRME_BAS, C.index[260])

    def mom(bas, bit, tohum=None, K=10):
        s, n = LS.momentum_portfoy(C, O, H, L, V2, XU, K, bas, bit, tohum=tohum)
        return s, n

    ms, n = mom(mbas, GELISTIRME_BIT)
    orta = mbas + (GELISTIRME_BIT - mbas) / 2
    xs = XU[(XU.index >= mbas) & (XU.index <= GELISTIRME_BIT)]
    yaz(LS.satir("geliştirme momentum K=10", ms, None, xs, orta) + f" · alış {n}")
    yaz(LS.satir("geliştirme BIST100", xs.to_frame("deger").assign(n=1), None, xs, orta))
    gercek = ms["deger"].iloc[-1] / ms["deger"].iloc[0] - 1
    plm = np.array([(lambda s: s["deger"].iloc[-1] / s["deger"].iloc[0] - 1)(mom(mbas, GELISTIRME_BIT, tohum=3000 + i)[0]) for i in range(20)])
    yuzde = (plm < gercek).mean() * 100
    yaz(f"      🎲 rastgele (aynı havuz, 20 kez): medyan %{yz(np.median(plm) * 100, 1)} · gerçek, rastgelelerin %{yuzde:.0f}'ini geçti")
    m, mx = LS.olc(ms), LS.olc(xs.to_frame("deger").assign(n=1))
    c1 = m["top"] > mx["top"] and yuzde >= 95
    c3 = m["dd"] >= 1.5 * mx["dd"]
    yaz("  Yıllara göre (momentum − BIST100, puan):")
    poz, top = 0, 0
    for y in sorted(set(ms.index.year)):
        a = ms[ms.index.year == y]["deger"]
        x = XU[(XU.index.year == y) & (XU.index >= a.index[0])]
        if len(a) < 60:
            continue
        ra, rx = (a.iloc[-1] / a.iloc[0] - 1) * 100, (x.iloc[-1] / x.iloc[0] - 1) * 100
        top += 1
        poz += ra > rx
        yaz(f"    {y}: momentum %{yz(ra, 1)} · BIST100 %{yz(rx, 1)} · fark {yz(ra - rx, 1)}")
    c2 = top >= 3 and poz / top >= 0.7
    yaz(f"    → {poz}/{top} yıl BIST100'den iyi")
    yaz(f"  KARAR C: C1 {'✅' if c1 else '❌'} · C2 {'✅' if c2 else '❌'} · C3 {'✅' if c3 else '❌'} (düşüş {yz(m['dd'], 1)} vs BIST100 {yz(mx['dd'], 1)}) → "
        f"{'GEÇTİ (kilitli döneme bak)' if all((c1, c2, c3)) else 'GEÇMEDİ: ayar yapılmaz'}")
    ms5, n5 = mom(mbas, GELISTIRME_BIT, K=5)
    yaz("  Bilgi: " + LS.satir("geliştirme momentum K=5", ms5, None, xs, orta).strip())

    # ---------------------------------------------------------------- KİLİTLİ
    yaz("")
    yaz("━━━ KİLİTLİ DÖNEM (son 12 ay; geliştirmede hiç bakılmadı) ━━━")
    fk = fark_k[kil & dusus]
    yaz(ozet("B düşüşte kaybedenler", fk))
    yaz(ozet("B normal durumda kaybedenler", fark_k[kil & ~dusus]))
    kb = GELISTIRME_BIT + pd.Timedelta(days=1)
    portfoy(kb, C.index[-1], "kilitli")
    mk, _ = mom(kb, C.index[-1])
    xk = XU[XU.index >= kb]
    yaz(LS.satir("kilitli momentum K=10", mk, None, xk, kb + (C.index[-1] - kb) / 2))

    yaz("")
    yaz("Uyarı: bugünkü hisse listesi (borsadan çıkanlar yok) → özellikle B için iyimser. Nakit faizsiz.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_uzun_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪📜 Uzun geçmiş laboratuvarı bitti. Ayrıntı: raporlar/lab_uzun_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
