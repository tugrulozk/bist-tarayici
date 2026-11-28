# -*- coding: utf-8 -*-
"""🧪 Geriye dönük test laboratuvarı – kırılım botu (lab-k1, 28 Kasım 2026).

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

LAB_SURUM = "lab-k1"
CIKTI = "lab"
LIKIDITE_MIN = 5e6
MALIYET = 0.3                 # gidiş-dönüş komisyon + kayma varsayımı (%); özet raporda net getiri için
UFUK_GUN = (1, 3, 5, 10)      # sinyal gününün kapanışından sonraki N. işlem günü kapanışı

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
        return None, None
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
        kayitlar.append(k)
    return (pd.DataFrame(kayitlar) if kayitlar else pd.DataFrame()), kap.rename(sembol)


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
    tablolar, kapanislar, t0 = [], [], time.time()
    for n, s in enumerate(benim, 1):
        try:
            sin, kap = hisse_tara(s, xu_g, rejim)
        except Exception as e:
            print(f"  {s}: hata ({type(e).__name__}: {str(e)[:80]})")
            continue
        if kap is not None:
            kapanislar.append(kap)
        if sin is not None and len(sin):
            tablolar.append(sin)
        if n % 10 == 0:
            print(f"  {n}/{len(benim)} hisse · {sum(len(x) for x in tablolar)} sinyal · {time.time() - t0:.0f} sn")
    sin = pd.concat(tablolar, ignore_index=True) if tablolar else pd.DataFrame()
    sin.to_csv(os.path.join(CIKTI, f"sinyaller_{parca}.csv.gz"), index=False)
    if kapanislar:
        pd.concat(kapanislar, axis=1).to_csv(os.path.join(CIKTI, f"gunluk_{parca}.csv.gz"))
    print(f"Bitti: {len(sin)} sinyal, {len(kapanislar)} hisse verisi, {time.time() - t0:.0f} sn")


# ------------------------------------------------------------------ birleştirme ve özet
def _yz(x, n=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{n}f}".replace(".", ",")


def grup_satiri(ad, d, kolon):
    """Gün bazında ortalama (aynı günün sinyalleri birbirinden bağımsız değil): önce her günün ortalaması, sonra günlerin
    ortalaması ve t-değeri. |t| >= 2 kabaca 'şans eseri olma ihtimali düşük' demektir."""
    d = d[d[kolon].notna()]
    if len(d) < 20:
        return f"{ad}: n={len(d)} (az)"
    gunluk = d.groupby("gun")[kolon].mean()
    ort = gunluk.mean()
    t = ort / (gunluk.std(ddof=1) / np.sqrt(len(gunluk))) if len(gunluk) > 2 and gunluk.std(ddof=1) > 0 else np.nan
    kazanan = (d[kolon] > 0).mean() * 100
    return (f"{ad}: n={len(d)} ({len(gunluk)} gün) · ort {_yz(d[kolon].mean())}% · gün bazlı ort {_yz(ort)}% (t={_yz(t, 1)})"
            f" · pozitif %{kazanan:.0f}")


def birlestir():
    os.makedirs("raporlar", exist_ok=True)
    sin = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(CIKTI, "sinyaller_*.csv.gz")))
                     if os.path.getsize(f) > 30], ignore_index=True)
    kap = pd.concat([pd.read_csv(f, index_col=0, parse_dates=True) for f in sorted(glob.glob(os.path.join(CIKTI, "gunluk_*.csv.gz")))], axis=1)
    kap = kap.sort_index()
    xu = pd.read_csv(os.path.join(CIKTI, "xu100_gun.csv.gz"), index_col=0, parse_dates=True)["XU100"].sort_index()
    xu4 = pd.read_csv(os.path.join(CIKTI, "xu100_4s.csv.gz"), index_col=0)["XU100"]
    xu4.index = pd.to_datetime(xu4.index, utc=True).tz_convert("Europe/Istanbul")
    # tüm hisselerin medyanı: sinyal günü kapanışından N. gün kapanışına
    gun_idx = kap.index
    medyan = {}
    for n in UFUK_GUN:
        medyan[n] = (kap.shift(-n) / kap - 1).median(axis=1) * 100
    xu = xu.reindex(gun_idx)
    sin["gun_dt"] = pd.to_datetime(sin["gun"])
    for n in UFUK_GUN:
        sin[f"m_k{n}"] = sin["gun_dt"].map(medyan[n])
        sin[f"x_k{n}"] = sin["gun_dt"].map((xu.shift(-n) / xu - 1) * 100)
        sin[f"fm_k{n}"] = sin[f"s_k{n}"] - sin[f"m_k{n}"]          # sinyal günü kapanışından sonra: hisse − tüm hisseler medyanı
        sin[f"fx_k{n}"] = sin[f"s_k{n}"] - sin[f"x_k{n}"]          # hisse − BIST100
    # aynı gün içi: girişten gün kapanışına, endeks aynı aralıkta
    zaman = pd.to_datetime(sin["zaman"], utc=True).dt.tz_convert("Europe/Istanbul")
    xu4 = xu4[~xu4.index.duplicated(keep="last")]
    xg = xu4.reindex(pd.DatetimeIndex(zaman)).to_numpy()
    sin["x_gun"] = (sin["gun_dt"].map(xu).to_numpy() / xg - 1) * 100
    sin["fx_gun"] = sin["r_gun"] - sin["x_gun"]
    # likidite filtresi (canlı bot gibi)
    sin["likit"] = sin["likidite"].fillna(0) >= LIKIDITE_MIN
    sin = sin.drop(columns=["gun_dt"])
    sin.to_csv(os.path.join("raporlar", "lab_kirilim_sinyaller.csv.gz"), index=False)

    d = sin[sin["likit"]].copy()
    bas, son = d["gun"].min(), d["gun"].max()
    orta = sorted(d["gun"].unique())[len(d["gun"].unique()) // 2] if len(d) else None
    s = [f"🧪 LABORATUVAR · kırılım botu ({LAB_SURUM}) · {bas} – {son}",
         f"Likit sinyal: {len(d)} (tüm sinyal {len(sin)}) · {d['sembol'].nunique()} hisse · maliyet varsayımı %{MALIYET} gidiş-dönüş",
         "Ölçüler: gün = girişten aynı gün kapanışına; k1/k3/k5 = sinyal günü KAPANIŞINDAN N. gün kapanışına, tüm hisselerin medyanına göre fark.",
         "t-değeri gün bazında: |t| ≥ 2 kabaca 'şans eseri olma ihtimali düşük'.", ""]
    gruplar = [("hepsi", d), ("🚀 hacim+yeşil", d[d.kademe == "guclu"]), ("🔸 hacimsiz+yeşil", d[d.kademe == "hacimsiz"]),
               ("🚫 elenen", d[d.kademe == "elenen"]),
               ("sabah mumu (08-12)", d[d.mum == 8]), ("öğle mumu (12-16)", d[d.mum == 12]), ("akşam mumu (16-)", d[d.mum == 16]),
               ("endeks 50 ve 200 günlüğün üstünde", d[(d.x_sma50_ust == True) & (d.x_sma200_ust == True)]),
               ("endeks ikisinin de altında", d[(d.x_sma50_ust == False) & (d.x_sma200_ust == False)]),
               ("göreli güç 6 ay > +10 puan", d[d.gg126 > 10]), ("göreli güç 6 ay < −10 puan", d[d.gg126 < -10]),
               ("52 hafta zirvesine %10 yakın", d[d.zirve52 >= 0.9]), ("52 hafta zirvesinin %30+ altında", d[d.zirve52 < 0.7]),
               ("MACD var", d[d.macd == True]), ("MACD yok", d[d.macd == False]),
               ("WaveTrend var", d[d.wt == True]), ("WaveTrend yok", d[d.wt == False])]
    for baslik, kolon in (("AYNI GÜN (girişten kapanışa, BIST100'e göre)", "fx_gun"),
                          ("ERTESİ GÜN (tüm hisselere göre)", "fm_k1"),
                          ("3. GÜN (tüm hisselere göre)", "fm_k3"),
                          ("5. GÜN (tüm hisselere göre)", "fm_k5")):
        s.append(f"== {baslik} ==")
        for ad, g in gruplar:
            s.append("  " + grup_satiri(ad, g, kolon))
        s.append("")
    if orta:
        s.append(f"== ZAMAN BÖLMESİ (ertesi gün, tüm hisselere göre): ilk yarı < {orta} ≤ ikinci yarı ==")
        for ad, g in gruplar[:4]:
            s.append("  ilk yarı  · " + grup_satiri(ad, g[g.gun < orta], "fm_k1"))
            s.append("  ikinci y. · " + grup_satiri(ad, g[g.gun >= orta], "fm_k1"))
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
            kisa, bolum = satirlar[:2], ""
            for x in satirlar:
                if x.startswith("== AYNI GÜN"):
                    bolum = "Aynı gün"
                elif x.startswith("== ERTESİ GÜN"):
                    bolum = "Ertesi gün"
                elif x.startswith("=="):
                    bolum = ""
                elif bolum and x.strip().startswith("hepsi:"):
                    kisa.append(f"{bolum} · " + x.strip())
            B.telegram_gonder("\n".join(["✅ Laboratuvar bitti."] + kisa +
                                         ["Ayrıntılar depoda (raporlar/lab_kirilim_ozet.txt). Claude'a \"laboratuvar sonuçlarına bak\" demen yeterli."]))
    else:
        parca_calistir(int(os.environ.get("PARCA", "0")), int(os.environ.get("PARCA_SAYI", "1")))
