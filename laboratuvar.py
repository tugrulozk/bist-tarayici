# -*- coding: utf-8 -*-
"""🧪 Geriye dönük test laboratuvarı – kırılım botu (lab-k2, 28 Kasım 2026).

lab-k2 değişiklikleri: (1) saatlik veri günlük veriye göre düzeltilir (bedelsiz/bölünme uyuşmazlığı giderildi),
(2) karşılaştırma için kırılımsız "plasebo": aynı gün, aynı göreli güç grubundaki BÜTÜN hisseler (kırılım bir şey katıyor mu?),
(3) tüm hisselerin medyanı yerine eşit ağırlıklı ORTALAMASI da hesaplanır (medyan, tek tek hisseleri olduğundan iyi gösterebilir),
(4) stoplu çıkış denemesi: kırılan çizginin %0,5 altında 4 saatlik kapanışta çık, en fazla 10 gün tut.

Ne yapar: hisseler.txt'deki hisselerin son ~2 yıllık SAATLİK verisinden canlı botla AYNI 4 saatlik mumları kurar
(08-12 / 12-16 / 16-kapanış) ve canlı botun AYNI fonksiyonlarıyla (bildirim.py: trend_kirilimi, donus_teyidi, macd_teyidi...)
her kapanmış 4 saatlik mumda "düşen trend kırılımı" arar. Her sinyalin özelliklerini ve sonraki getirilerini bir tabloya yazar.

Canlı bottan farkları (bilinçli basitleştirmeler):
- Sinyal yalnız KAPANMIŞ 4 saatlik mumda aranır (canlı bot kapanmamış mumda da arıyor). Giriş = sinyal mumunun kapanışı.
- Hisse listesi bugünkü hisseler.txt'dir; geçmişte borsadan çıkmış hisseler yoktur (sonuç biraz iyimser olabilir).
- Likidite filtresi: önceki 20 günün ortalama işlem tutarı >= 5 mn TL (canlı botun günlük filtresine yakın).
- Aynı hissede aynı gün yalnız ilk kırılım sayılır (canlı botta da günde bir kez bildirilir).

Çalışma: GitHub Actions'ta "Laboratuvar" iş akışı. Hisseler PARCA_SAYI parçaya bölünür, her parça ayrı işte çalışır
(PARCA = 0..PARCA_SAYI-1), sonra BIRLESTIR=1 ile tek tablo + özet rapor üretilir.
Çıktı: lab/sinyaller_<parca>.csv.gz, lab/gunluk_<parca>.csv.gz -> birleşince raporlar/lab_kirilim_sinyaller.csv.gz ve
raporlar/lab_kirilim_ozet.txt. Ayrıntılı analiz bu tablo üzerinden yapılır.
"""
import datetime as dt
import glob
import os
import sys
import time

import numpy as np
import pandas as pd
import yfinance as yf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bildirim as B          # canlı botun kendisi: kurallar birebir aynı kalsın diye

LAB_SURUM = "lab-k2"
CIKTI = "lab"
LIKIDITE_MIN = 5e6
MALIYET = 0.3                 # gidiş-dönüş komisyon + kayma varsayımı (%); özet raporda net getiri için
UFUK_GUN = (1, 3, 5, 10)
STOP_ALTI = 0.5               # stoplu çıkış: kırılan çizginin % kaç altı (canlı botun STOP_ALTI'si)
TUT_GUN = 10                  # stoplu çıkışta en fazla tutma (işlem günü)      # sinyal gününün kapanışından sonraki N. işlem günü kapanışı

# Kapanmış mumda arıyoruz: aktif mum eşiği (%0,5) yerine kapanmış mum eşiği (%0,2) kullanılır.
B.KIRILIM_AKTIF = B.KIRILIM_KAPANMIS


def _tr(df):
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert("Europe/Istanbul")
    return df


def indir(sembol, aralik):
    """Yahoo'dan veri (Istanbul saatiyle). 60m: son ~728 gün, 1d: son 4 yıl. Alınamazsa None."""
    for deneme in range(3):
        try:
            t = yf.Ticker(sembol + ".IS")
            if aralik == "60m":
                bas = dt.date.today() - dt.timedelta(days=728)
                df = t.history(start=str(bas), interval="60m", auto_adjust=True)
            else:
                df = t.history(period="4y", interval="1d", auto_adjust=True)
            if df is not None and len(df):
                df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
                return _tr(df) if len(df) else None
        except Exception:
            pass
        time.sleep(2 * (deneme + 1))
    return None


def saatlik_duzelt(h, g):
    """Yahoo günlük veriyi bedelsiz/bölünmeye göre düzeltiyor, saatliği her zaman düzeltmiyor. Her gün için
    çarpan = günlük kapanış / o günün son saatlik kapanışı; saatlik OHLC bu çarpanla çarpılır (hacim bölünür).
    Çarpan 1'e yakınsa (±%2) dokunulmaz (normal kapanış farkı)."""
    gk = g["Close"].copy()
    gk.index = gk.index.normalize().tz_localize(None)
    gk = gk[~gk.index.duplicated(keep="last")]
    gun = h.index.tz_localize(None).normalize()
    son = h["Close"].groupby(gun).last()
    carpan = (gk.reindex(son.index) / son)
    carpan = carpan.where((carpan - 1).abs() > 0.02, 1.0).ffill().fillna(1.0)
    c = pd.Series(gun, index=h.index).map(carpan).to_numpy()
    h = h.copy()
    for a in ("Open", "High", "Low", "Close"):
        h[a] = h[a].to_numpy() * c
    h["Volume"] = h["Volume"].to_numpy() / c
    return h


def gunluk_ozellikler(g, xu):
    """Günlük tablodan, her günün ÖNCEKİ kapanışına kadar bilinen özellikler (bakış sızıntısı yok)."""
    k = g["Close"]
    o = pd.DataFrame(index=g.index.normalize().tz_localize(None))
    kk = k.copy()
    kk.index = o.index
    tutar = (g["Close"] * g["Volume"])
    tutar.index = o.index
    yuk = g["High"].copy()
    yuk.index = o.index
    o["likidite"] = tutar.rolling(20, min_periods=10).mean().shift(1)
    o["zirve52"] = (kk / yuk.rolling(252, min_periods=120).max()).shift(1)            # 1 = 52 haftalık zirvede
    for n in (63, 126, 252):
        o[f"get{n}"] = (kk / kk.shift(n) - 1).shift(1) * 100
    o["sma50_ust"] = (kk > kk.rolling(50).mean()).shift(1)
    o["sma200_ust"] = (kk > kk.rolling(200).mean()).shift(1)
    if xu is not None:
        xk = xu["Close"].copy()
        xk.index = xk.index.normalize().tz_localize(None)
        for n in (63, 126, 252):
            o[f"gg{n}"] = o[f"get{n}"] - ((xk / xk.shift(n) - 1).shift(1) * 100).reindex(o.index)
    return o


def endeks_rejimi(xu):
    xk = xu["Close"].copy()
    xk.index = xk.index.normalize().tz_localize(None)
    r = pd.DataFrame(index=xk.index)
    r["x_sma50_ust"] = (xk > xk.rolling(50).mean()).shift(1)
    r["x_sma200_ust"] = (xk > xk.rolling(200).mean()).shift(1)
    r["x_get20"] = (xk / xk.shift(20) - 1).shift(1) * 100
    return r[~r.index.duplicated(keep="last")]


def hisse_tara(sembol, xu_gun, rejim):
    """Tek hissenin bütün kırılım sinyalleri (DataFrame) ve günlük kapanışları (Series)."""
    h = indir(sembol, "60m")
    g = indir(sembol, "1d")
    if h is None or g is None or len(h) < 300 or len(g) < 260:
        return None, None, None
    h = saatlik_duzelt(h, g)
    if h is None or len(h) < 300:
        return None, None, None
    d4 = B.dort_saatlik_eski(h)
    oz = gunluk_ozellikler(g, xu_gun)
    oz = oz[~oz.index.duplicated(keep="last")]
    kap = g["Close"].copy()
    kap.index = kap.index.normalize().tz_localize(None)
    kap = kap[~kap.index.duplicated(keep="last")]
    gunler = kap.index
    cl = d4["Close"].to_numpy(dtype=float)
    kayitlar, son_gun = [], None
    for t in range(B.MIN_MUM, len(d4)):
        if cl[t] <= cl[t - 1]:               # hız için ön eleme: kırılım mumu bir öncekinin üstünde kapanır
            continue
        zaman = d4.index[t]
        gun = zaman.tz_localize(None).normalize()
        if gun == son_gun:
            continue
        df = d4.iloc[max(0, t - 199):t + 1]
        try:
            tr = B.trend_kirilimi(df, B.P)
        except Exception:
            continue
        if not tr or tr.get("durum") != 2 or tr.get("kirilim_geri") != 0:
            continue
        son_gun = gun
        n_teyit, isaret = B.donus_teyidi(df)
        try:
            _, kama_ust, _ = B.kama_kesisimi(df)
            macd = B.macd_teyidi(df)
            wt = B.wt_teyidi(df)
        except Exception:
            kama_ust = macd = wt = False
        yesil, hacim = "🟢" in isaret, "📊" in isaret
        kademe = "guclu" if (yesil and hacim) else ("hacimsiz" if yesil else "elenen")
        k = dict(sembol=sembol, zaman=str(zaman), gun=str(gun.date()), mum=int(zaman.hour),
                 giris=float(cl[t]), kademe=kademe, yesil=yesil, hacim=hacim, dip="🔒" in isaret,
                 kama_ust=bool(kama_ust), macd=bool(macd), wt=bool(wt), temas=int(tr["temas"]),
                 kirilim=round(float(tr["kirilim"]), 3), hacim_x=None if not np.isfinite(tr["hacim"]) else round(float(tr["hacim"]), 2),
                 ust_cizgi=tr.get("ust_cizgi") is not None, cizgi=float(tr["cizgi"]))
        if gun in oz.index:
            for a, v in oz.loc[gun].items():
                k[a] = None if pd.isna(v) else (bool(v) if isinstance(v, (bool, np.bool_)) else float(v))
        if rejim is not None and gun in rejim.index:
            for a, v in rejim.loc[gun].items():
                k[a] = None if pd.isna(v) else (bool(v) if isinstance(v, (bool, np.bool_)) else float(v))
        # getiriler: aynı gün kapanışı ve N. gün kapanışı (girişe ve gün kapanışına göre)
        if gun in gunler:
            i = gunler.get_loc(gun)
            gk = float(kap.iloc[i])
            k["r_gun"] = (gk / k["giris"] - 1) * 100
            for n in UFUK_GUN:
                if i + n < len(kap):
                    k[f"r_k{n}"] = (float(kap.iloc[i + n]) / k["giris"] - 1) * 100       # girişten N. gün kapanışına
                    k[f"s_k{n}"] = (float(kap.iloc[i + n]) / gk - 1) * 100               # sinyal günü kapanışından N. gün kapanışına
        # stoplu çıkış: kırılan çizginin %0,5 altında 4 saatlik KAPANIŞ olursa o kapanışta çık; yoksa 10. işlem günü sonunda çık
        stop = k["cizgi"] * (1 - STOP_ALTI / 100)
        gun_list = [x.tz_localize(None).normalize() for x in d4.index[t + 1:]]
        bitis_gunu = None
        sonraki = sorted({x for x in gun_list if x > gun})
        if len(sonraki) >= TUT_GUN:
            bitis_gunu = sonraki[TUT_GUN - 1]
        cikis, neden, kac = None, None, 0
        for j in range(t + 1, len(d4)):
            kac += 1
            gj = gun_list[j - t - 1]
            if cl[j] < stop:
                cikis, neden = cl[j], "stop"
                break
            if bitis_gunu is not None and gj >= bitis_gunu and (j + 1 == len(d4) or gun_list[j - t] > gj):
                cikis, neden = cl[j], "sure"
                break
        if cikis is not None:
            k["r_stop"] = (cikis / k["giris"] - 1) * 100
            k["stop_neden"] = neden
            k["stop_mum"] = kac
        kayitlar.append(k)
    return (pd.DataFrame(kayitlar) if kayitlar else pd.DataFrame()), kap.rename(sembol), tutar_serisi(g, sembol)


def tutar_serisi(g, sembol):
    t = (g["Close"] * g["Volume"]).copy()
    t.index = t.index.normalize().tz_localize(None)
    return t[~t.index.duplicated(keep="last")].rename(sembol)


def parca_calistir(parca, parca_sayi):
    os.makedirs(CIKTI, exist_ok=True)
    hepsi = B.hisse_listesi()
    benim = hepsi[parca::parca_sayi]
    print(f"{LAB_SURUM} · parça {parca + 1}/{parca_sayi}: {len(benim)} hisse")
    xu_g = indir("XU100", "1d")
    xu_h = indir("XU100", "60m")
    rejim = endeks_rejimi(xu_g) if xu_g is not None else None
    if parca == 0 and xu_g is not None and xu_h is not None:   # endeks verisini bir kez sakla (birleştirmede lazım)
        xk = xu_g["Close"].copy()
        xk.index = xk.index.normalize().tz_localize(None)
        xk.rename("XU100").to_csv(os.path.join(CIKTI, "xu100_gun.csv.gz"))
        B.dort_saatlik_eski(xu_h)["Close"].rename("XU100").to_csv(os.path.join(CIKTI, "xu100_4s.csv.gz"))
    tablolar, kapanislar, tutarlar, t0 = [], [], [], time.time()
    for n, s in enumerate(benim, 1):
        try:
            sin, kap, tut = hisse_tara(s, xu_g, rejim)
        except Exception as e:
            print(f"  {s}: hata ({type(e).__name__}: {str(e)[:80]})")
            continue
        if kap is not None:
            kapanislar.append(kap)
        if tut is not None:
            tutarlar.append(tut)
        if sin is not None and len(sin):
            tablolar.append(sin)
        if n % 10 == 0:
            print(f"  {n}/{len(benim)} hisse · {sum(len(x) for x in tablolar)} sinyal · {time.time() - t0:.0f} sn")
    sin = pd.concat(tablolar, ignore_index=True) if tablolar else pd.DataFrame()
    sin.to_csv(os.path.join(CIKTI, f"sinyaller_{parca}.csv.gz"), index=False)
    if kapanislar:
        pd.concat(kapanislar, axis=1).to_csv(os.path.join(CIKTI, f"gunluk_{parca}.csv.gz"))
    if tutarlar:
        pd.concat(tutarlar, axis=1).to_csv(os.path.join(CIKTI, f"tutar_{parca}.csv.gz"))
    print(f"Bitti: {len(sin)} sinyal, {len(kapanislar)} hisse verisi, {time.time() - t0:.0f} sn")


# ------------------------------------------------------------------ birleştirme ve özet
def _yz(x, n=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{n}f}".replace(".", ",")


def gun_bazli(seri, gunler):
    """Aynı günün sinyalleri bağımsız değil: önce gün ortalaması, sonra günlerin ortalaması ve t-değeri."""
    v = pd.DataFrame({"g": gunler, "v": seri}).dropna()
    if len(v) < 20:
        return None
    gm = v.groupby("g")["v"].mean()
    if len(gm) < 3 or gm.std(ddof=1) == 0:
        return None
    return len(v), len(gm), gm.mean(), gm.mean() / (gm.std(ddof=1) / np.sqrt(len(gm))), (v["v"] > 0).mean() * 100


def satir(ad, d, kolon, poz=True):
    r = gun_bazli(d[kolon], d["gun"]) if len(d) else None
    if r is None:
        return f"{ad}: n={len(d)} (az)"
    ek = f" · pozitif %{r[4]:.0f}" if poz else ""
    return f"{ad}: n={r[0]} ({r[1]} gün) · {_yz(r[2])}% (t={_yz(r[3], 1)}){ek}"


def birlestir():
    os.makedirs("raporlar", exist_ok=True)
    oku = lambda desen: [pd.read_csv(f, index_col=0, parse_dates=True) for f in sorted(glob.glob(os.path.join(CIKTI, desen)))]
    sin = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(CIKTI, "sinyaller_*.csv.gz")))
                     if os.path.getsize(f) > 30], ignore_index=True)
    kap = pd.concat(oku("gunluk_*.csv.gz"), axis=1).sort_index()
    tut = pd.concat(oku("tutar_*.csv.gz"), axis=1).sort_index().reindex(kap.index)
    xu = pd.read_csv(os.path.join(CIKTI, "xu100_gun.csv.gz"), index_col=0, parse_dates=True)["XU100"].sort_index()
    xu = xu[~xu.index.duplicated(keep="last")].reindex(kap.index).ffill()
    xu4 = pd.read_csv(os.path.join(CIKTI, "xu100_4s.csv.gz"), index_col=0)["XU100"]
    xu4.index = pd.to_datetime(xu4.index, utc=True).tz_convert("Europe/Istanbul")
    xu4 = xu4[~xu4.index.duplicated(keep="last")]

    # --- bütün hisse-günler (plasebo): likidite, göreli güç, ileri getiriler
    likit = tut.rolling(20, min_periods=10).mean().shift(1) >= LIKIDITE_MIN
    xg = (xu.shift(1) / xu.shift(127) - 1) * 100
    gg = (kap.shift(1) / kap.shift(127) - 1) * 100
    gg = gg.sub(xg, axis=0)
    grup = pd.DataFrame(np.where(gg >= 10, "guclu", np.where(gg <= -10, "zayif", "notr")), index=kap.index, columns=kap.columns)
    grup = grup.where(gg.notna())
    ileri = {}
    for n in UFUK_GUN:
        f = (kap.shift(-n) / kap - 1) * 100
        f = f.where(f.abs() < 10.5 * n + 1)                      # veri hatası uçları
        ileri[n] = f.where(likit)
    plasebo = {}                                                  # (n, grup) -> gün bazlı ortalama seri
    for n in UFUK_GUN:
        plasebo[(n, "hepsi")] = ileri[n].mean(axis=1)            # eşit ağırlıklı ortalama (tüm likit hisseler)
        for gr in ("guclu", "notr", "zayif"):
            plasebo[(n, gr)] = ileri[n].where(grup == gr).mean(axis=1)

    # --- sinyaller
    sin["gun_dt"] = pd.to_datetime(sin["gun"])
    sin["likit"] = sin["likidite"].fillna(0) >= LIKIDITE_MIN
    sin["grup"] = np.where(sin["gg126"] >= 10, "guclu", np.where(sin["gg126"] <= -10, "zayif", "notr"))
    sin.loc[sin["gg126"].isna(), "grup"] = None
    for n in UFUK_GUN:
        sin.loc[sin[f"s_k{n}"].abs() >= 10.5 * n + 1, f"s_k{n}"] = np.nan
        sin[f"e_k{n}"] = sin["gun_dt"].map(plasebo[(n, "hepsi")])                    # tüm hisselerin eşit ağırlıklı ortalaması
        sin[f"fe_k{n}"] = sin[f"s_k{n}"] - sin[f"e_k{n}"]
        pg = [plasebo[(n, g)].get(d, np.nan) if isinstance(g, str) else np.nan for g, d in zip(sin["grup"], sin["gun_dt"])]
        sin[f"p_k{n}"] = pg                                                             # aynı gün, aynı göreli güç grubu, kırılımsız
        sin[f"fp_k{n}"] = sin[f"s_k{n}"] - sin[f"p_k{n}"]
        sin[f"x_k{n}"] = sin["gun_dt"].map((xu.shift(-n) / xu - 1) * 100)
    zaman = pd.to_datetime(sin["zaman"], utc=True).dt.tz_convert("Europe/Istanbul")
    sin["x_gun"] = (sin["gun_dt"].map(xu).to_numpy() / xu4.reindex(pd.DatetimeIndex(zaman)).to_numpy() - 1) * 100
    sin.loc[sin["r_gun"].abs() > 21, "r_gun"] = np.nan
    sin["fx_gun"] = sin["r_gun"] - sin["x_gun"]
    if "r_stop" in sin:
        sin.loc[sin["r_stop"].abs() > 120, "r_stop"] = np.nan
        sin["r_k10_giris"] = sin.get("r_k10")
    sin = sin.drop(columns=["gun_dt"])
    sin.to_csv(os.path.join("raporlar", "lab_kirilim_sinyaller.csv.gz"), index=False)

    d = sin[sin["likit"]].copy()
    gunler = sorted(d["gun"].unique())
    orta = gunler[len(gunler) // 2] if gunler else None
    G = [("hepsi", d), ("💪 güçlü hisse (GG6ay ≥ +10)", d[d.grup == "guclu"]), ("nötr", d[d.grup == "notr"]),
         ("⚠️ zayıf hisse (GG6ay ≤ −10)", d[d.grup == "zayif"])]
    s = [f"🧪 LABORATUVAR · kırılım botu ({LAB_SURUM}) · {gunler[0] if gunler else '?'} – {gunler[-1] if gunler else '?'}",
         f"Likit sinyal: {len(d)} (tüm {len(sin)}) · {d['sembol'].nunique()} hisse · maliyet varsayımı %{MALIYET} gidiş-dönüş (aşağıdaki sayılardan düşülmedi)",
         "Getiriler: sinyal günü KAPANIŞINDAN N. gün kapanışına (%). t-değeri gün bazında; |t| ≥ 2 kabaca 'şans eseri değil'.", ""]
    s.append("== A) MUTLAK GETİRİ (al-tut, maliyet hariç) ==")
    for ad, g in G:
        s.append("  " + " | ".join([ad] + [f"{n}g: " + (lambda r: "—" if r is None else f"{_yz(r[2])}% (t={_yz(r[3], 1)})")(gun_bazli(g[f"s_k{n}"], g["gun"])) for n in UFUK_GUN]))
    s.append("")
    s.append("== B) KIRILIM BİR ŞEY KATIYOR MU? (sinyal − aynı gün aynı gruptaki BÜTÜN likit hisselerin ortalaması) ==")
    s.append("   Pozitif ve t ≥ 2 ise kırılım, sadece 'o gruptaki hisseyi almak'tan daha iyi demektir.")
    for ad, g in G[1:]:
        s.append("  " + " | ".join([ad] + [f"{n}g: " + (lambda r: "—" if r is None else f"{_yz(r[2])} (t={_yz(r[3], 1)})")(gun_bazli(g[f"fp_k{n}"], g["gun"])) for n in UFUK_GUN]))
    s.append("  Karşılaştırma için plasebo (kırılım şartı yok) gruplarının kendisi, tüm likit hisselere göre (5 gün):")
    for gr, ad in (("guclu", "güçlü"), ("notr", "nötr"), ("zayif", "zayıf")):
        fark = (plasebo[(5, gr)] - plasebo[(5, "hepsi")]).dropna()
        if len(fark) > 3:
            s.append(f"    {ad} hisseler (kırılımsız) − tüm hisseler: {_yz(fark.mean())}% (t={_yz(fark.mean() / (fark.std(ddof=1) / np.sqrt(len(fark))), 1)}, {len(fark)} gün)")
    s.append("")
    s.append("== C) TÜM HİSSELERİN EŞİT AĞIRLIKLI ORTALAMASINA GÖRE (5 gün) ==")
    G2 = G + [("🚀 hacim+yeşil", d[d.kademe == "guclu"]), ("🔸 hacimsiz+yeşil", d[d.kademe == "hacimsiz"]), ("🚫 elenen", d[d.kademe == "elenen"]),
              ("sabah mumu (08-12)", d[d.mum == 8]), ("öğle mumu (12-16)", d[d.mum == 12]), ("akşam mumu (16-)", d[d.mum == 16]),
              ("endeks 50 ve 200 günlüğün üstünde", d[(d.x_sma50_ust == True) & (d.x_sma200_ust == True)]),
              ("endeks ikisinin de altında", d[(d.x_sma50_ust == False) & (d.x_sma200_ust == False)]),
              ("hisse 200 günlüğün üstünde", d[d.sma200_ust == True]), ("52 hafta zirvesine %10 yakın", d[d.zirve52 >= 0.9]),
              ("💪 güçlü + öğle mumu", d[(d.grup == "guclu") & (d.mum == 12)]),
              ("💪 güçlü + endeks ortalamaların üstünde", d[(d.grup == "guclu") & (d.x_sma50_ust == True) & (d.x_sma200_ust == True)])]
    for ad, g in G2:
        s.append("  " + satir(ad, g, "fe_k5"))
    s.append("")
    if "r_stop" in d:
        s.append(f"== D) ÇIKIŞ KURALI (girişten; stop = kırılan çizginin %{STOP_ALTI} altında 4 saatlik kapanış, en çok {TUT_GUN} gün) ==")
        for ad, g in G:
            g2 = g[g["r_stop"].notna() & g["r_k10"].notna()]
            if len(g2) < 20:
                continue
            sr = gun_bazli(g2["r_stop"], g2["gun"])
            tr = gun_bazli(g2["r_k10"], g2["gun"])
            oran = (g2["stop_neden"] == "stop").mean() * 100
            s.append(f"  {ad}: stoplu {_yz(sr[2])}% (t={_yz(sr[3], 1)}, kârda %{sr[4]:.0f}) · stopsuz 10 gün {_yz(tr[2])}% (kârda %{tr[4]:.0f})"
                     f" · stop olan %{oran:.0f} · ort. tutma {g2['stop_mum'].mean() / 3:.1f} gün")
        s.append("")
    if orta:
        s.append(f"== E) ZAMAN BÖLMESİ (5 gün, mutlak / kırılımın katkısı): ilk yarı < {orta} ≤ ikinci yarı ==")
        for ad, g in G:
            for yari, gy in (("1", g[g.gun < orta]), ("2", g[g.gun >= orta])):
                s.append(f"  [{yari}] " + satir(ad + " · mutlak", gy, "s_k5") + " || " + satir("katkı", gy, "fp_k5", poz=False))
        s.append("")
    s.append("== F) AYNI GÜN (girişten gün kapanışına, BIST100'e göre; saatlik veri düzeltildi) ==")
    for ad, g in G2[:10]:
        s.append("  " + satir(ad, g, "fx_gun"))
    metin = "\n".join(s)
    print(metin)
    with open(os.path.join("raporlar", "lab_kirilim_ozet.txt"), "w", encoding="utf-8") as f:
        f.write(metin + "\n")
    return metin


if __name__ == "__main__":
    if os.environ.get("BIRLESTIR") == "1":
        metin = birlestir()
        if os.environ.get("TELEGRAM_TOKEN"):           # kısa haber: tam sonuç depoda, Claude oradan okur
            satirlar = metin.split("\n")
            kisa = satirlar[:2] + [x.strip() for x in satirlar if x.strip().startswith(("hepsi |", "💪 güçlü hisse (GG6ay ≥ +10) |"))][:2]
            B.telegram_gonder("\n".join(["✅ Laboratuvar bitti."] + kisa +
                                         ["Ayrıntılar depoda (raporlar/lab_kirilim_ozet.txt). Claude'a \"laboratuvar sonuçlarına bak\" demen yeterli."]))
    else:
        parca_calistir(int(os.environ.get("PARCA", "0")), int(os.environ.get("PARCA_SAYI", "1")))
