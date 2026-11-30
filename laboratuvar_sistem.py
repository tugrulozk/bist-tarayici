# -*- coding: utf-8 -*-
"""
🧪💼 Sistem simülatörü (lab-s2, 30 Kasım 2026) — canlı botlara DOKUNMAZ.

Soru: Sinyalleri GERÇEK bir portföyle işleseydik para kazanır mıydık? Ortalama getiri değil; giriş + çıkış kuralı +
aynı anda kaç hisse + maliyet + en kötü dönem.

Nasıl:
  * Sinyaller: laboratuvarın kırılım ve destek sinyal tabloları (raporlar/lab_*_sinyaller.csv.gz), KAP olayları
    (raporlar/lab_kap_olaylar.csv.gz; varsa). Giriş = sinyal gününün KAPANIŞI (laboratuvar: sinyal anında girmek
    ortalama daha kötü). Aynı gün birden çok aday varsa göreli gücü yüksek olan önce.
  * Portföy: en fazla K hisse (5 / 10), her girişte o anki portföy değerinin 1/K'sı. Aynı hisse ikinci kez alınmaz.
    Boş para faiz getirmez (TL'de mevduat yüksek: gerçekte nakit de kazandırır -> raporda ayrıca not edilir).
  * Maliyet: her alış ve satışta %0,15 (gidiş-dönüş %0,3).
  * Çıkış kuralları (günlük mumlarla, ertesi günden itibaren):
       T5/T10/T20     : N işlem günü sonra kapanışta
       S5/S8 + T20    : giriş fiyatının %5/%8 altı stop (gün içi değerse stoptan, boşlukla açılırsa açılıştan) + 20 gün sınırı
       ATR1/ATR1.5/ATR2/ATR3 + T20: girişte 14 günlük ATR'nin 1/1,5/2/3 katı altı stop + 20 gün sınırı (30 Kas: 1 ve 1,5 eklendi)
       ATR2-T10       : 2×ATR stop + 10 gün sınırı (mesajdaki 🛡 çıkış planı)
       IZ8/IZ12       : iz süren stop — kapanış, girişten beri en yüksek kapanışın %8/%12 altına inerse; en çok 60 gün
       H8S5           : +%8 hedef / −%5 stop, en çok 20 gün (aynı gün ikisi de değerse stop sayılır: kötümser)
  * Karşılaştırma: BIST100, tüm hisselerin eşit ağırlıklı ortalaması ve basit HAFTALIK MOMENTUM portföyü
    (her cuma 6 ay göreli gücü en yüksek ve 52 hafta zirvesine %15 yakın likit K hisse; bir hafta tut).
  * Ölçüler: toplam getiri, yıllık, BIST100'e fark, en büyük düşüş (zirveden), işlem sayısı, kazanma oranı,
    ort. kazanç/kayıp, yatırımda kalma oranı, iki yarı ayrı.

Uyarı: Çok kombinasyon deneniyor; en iyi satırı seçip "bu çalışır" demek aşırı uyum riski taşır. Güvenilecek sonuç,
farklı stratejilerde ve iki yarıda TUTARLI olan kuraldır. Bugünkü hisse listesi (borsadan çıkanlar yok) → biraz iyimser.
Çıktı: raporlar/lab_sistem_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

RAPOR = "raporlar"
MALIYET = 0.0015            # tek yön
K_LISTE = (5, 10)
LIK_MIN = 10e6              # momentum portföyü için önceki 20 gün ort. işlem tutarı (TL)
SATIRLAR = []
KILIT = True                # 30 Kas (lab-s2): tavan kilitli kapanışta alış dolmaz (aday atlanır); taban kilitli kapanışta satış dolmaz (ertesi gün açılış)
KILIT_ESIK = 0.095          # BIST günlük limit ±%10 (fiyat adımı yuvarlaması için %9,5)
PLASEBO_N = 20                          # her strateji için rastgele seçim tekrarı
PLASEBO_KURALLAR = ("T10", "T20", "IZ8", "ATR1", "ATR1.5", "ATR2", "ATR2-T10")

CIKISLAR = {
    "T5": dict(gun=5), "T10": dict(gun=10), "T20": dict(gun=20),
    "S5": dict(gun=20, stop=0.05), "S8": dict(gun=20, stop=0.08),
    "ATR1": dict(gun=20, atr=1.0), "ATR1.5": dict(gun=20, atr=1.5),
    "ATR2": dict(gun=20, atr=2.0), "ATR3": dict(gun=20, atr=3.0),
    "ATR2-T10": dict(gun=10, atr=2.0),     # mesajdaki 🛡 çıkış planının birebir karşılığı: 2×ATR stop + en geç 10 gün
    "IZ8": dict(gun=60, iz=0.08), "IZ12": dict(gun=60, iz=0.12),
    "H8S5": dict(gun=20, stop=0.05, hedef=0.08),
}


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def _yz(x, b=1):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


# ------------------------------------------------------------------ veri
def fiyat_indir(semboller, bas):
    import yfinance as yf

    def tek(s):
        kod = s if s.startswith("XU") else s + ".IS"
        for deneme in range(3):
            try:
                df = yf.Ticker(kod).history(start=str(bas), interval="1d", auto_adjust=True)
                if df is not None and len(df):
                    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
                    df.index = (df.index.tz_localize(None) if df.index.tz is not None else df.index).normalize()
                    return s, df[~df.index.duplicated(keep="last")]
            except Exception:  # noqa: BLE001
                pass
            time.sleep(2 * (deneme + 1))
        return s, None

    with ThreadPoolExecutor(8) as ex:
        return {s: d for s, d in ex.map(tek, semboller) if d is not None}


def matrisle(veri):
    O = pd.DataFrame({s: d["Open"] for s, d in veri.items()}).sort_index()
    H = pd.DataFrame({s: d["High"] for s, d in veri.items()}).reindex(O.index)
    L = pd.DataFrame({s: d["Low"] for s, d in veri.items()}).reindex(O.index)
    C = pd.DataFrame({s: d["Close"] for s, d in veri.items()}).reindex(O.index)
    V = pd.DataFrame({s: d["Close"] * d["Volume"] for s, d in veri.items()}).reindex(O.index)
    onceki = C.shift(1)
    tr = pd.concat([(H - L), (H - onceki).abs(), (L - onceki).abs()]).groupby(level=0).max().reindex(O.index)
    ATR = tr.rolling(14, min_periods=10).mean()
    return O, H, L, C, V, ATR


# ------------------------------------------------------------------ simülasyon
def simule(adaylar, O, H, L, C, ATR, K, kural, bas, bit):
    """adaylar: DataFrame(gun, sembol, oncelik). Döner: (günlük portföy değeri serisi, işlemler listesi)."""
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    aday_gun = {g: grp.sort_values("oncelik", ascending=False)["sembol"].tolist() for g, grp in adaylar.groupby("gun")}
    Cn, On, Hn, Ln, An = C.to_numpy(), O.to_numpy(), H.to_numpy(), L.to_numpy(), ATR.to_numpy()
    ci = {s: i for i, s in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    nakit, poz, islem, deger = 1.0, {}, [], []
    sayac = {"tavan_atla": 0, "taban_bekle": 0}
    for g in gunler:
        t = gi[g]
        # 1) açık pozisyonlar: çıkış kontrolü
        for s in list(poz):
            p = poz[s]
            j = ci[s]
            c, o, h, lo = Cn[t, j], On[t, j], Hn[t, j], Ln[t, j]
            if np.isnan(c):
                continue                                         # o gün işlem yok: tut
            onceki = p["son"]
            cikis = None
            kilit = KILIT and onceki and c <= onceki * (1 - KILIT_ESIK) and not np.isnan(lo) and c <= lo * 1.001
            if onceki and abs(c / onceki - 1) > 0.25:            # veri hatası (bedelsiz/bölünme düzeltilmemiş): önceki kapanıştan çık
                cikis, neden = onceki, "veri"
            elif p.get("bekle"):                                 # dün taban kilidi yüzünden satılamadı: bugün açılıştan (bugün de kilitse bekle)
                if kilit and not np.isnan(h) and h <= onceki * (1 - KILIT_ESIK) * 1.002:
                    sayac["taban_bekle"] += 1
                else:
                    cikis, neden = (o if not np.isnan(o) else c), p["bekle"]
            else:
                p["gun"] += 1
                if p.get("stop") is not None:
                    if not np.isnan(o) and o <= p["stop"]:
                        cikis, neden = o, "stop"
                    elif not np.isnan(lo) and lo <= p["stop"]:
                        cikis, neden = p["stop"], "stop"
                if cikis is None and p.get("hedef") is not None and not np.isnan(h) and h >= p["hedef"]:
                    cikis, neden = (max(o, p["hedef"]) if not np.isnan(o) else p["hedef"]), "hedef"
                if cikis is None and p.get("iz") is not None:
                    p["tepe"] = max(p["tepe"], c)
                    if c < p["tepe"] * (1 - p["iz"]):
                        cikis, neden = c, "iz"
                if cikis is None and p["gun"] >= kural["gun"]:
                    cikis, neden = c, "sure"
                if cikis is not None and kilit and neden != "hedef":  # gün taban kilitli kapandı: satış emri dolmaz -> ertesi gün açılış
                    p["bekle"], cikis = neden, None
                    sayac["taban_bekle"] += 1
            if cikis is not None:
                nakit += p["adet"] * cikis * (1 - MALIYET)
                islem.append(dict(sembol=s, giris_gun=p["giris_gun"], cikis_gun=g, getiri=(cikis * (1 - MALIYET)) / (p["giris"] * (1 + MALIYET)) - 1,
                                  gun=p["gun"], neden=neden))
                del poz[s]
            else:
                p["son"] = c
        # 2) portföy değeri (kapanış)
        toplam = nakit + sum(p["adet"] * p["son"] for p in poz.values())
        # 3) yeni girişler (kapanışta)
        for s in aday_gun.get(g, []):
            if len(poz) >= K:
                break
            if s in poz or s not in ci:
                continue
            j = ci[s]
            c = Cn[t, j]
            if np.isnan(c) or c <= 0:
                continue
            pc, hh = (Cn[t - 1, j] if t > 0 else np.nan), Hn[t, j]
            if KILIT and not np.isnan(pc) and c >= pc * (1 + KILIT_ESIK) and not np.isnan(hh) and c >= hh * 0.999:
                sayac["tavan_atla"] += 1                         # tavan kilitli kapanış: satıcı yok, alış dolmaz -> sıradaki aday
                continue
            tutar = min(toplam / K, nakit)
            if tutar <= toplam * 0.02:
                break
            adet = tutar / (c * (1 + MALIYET))
            nakit -= tutar
            p = dict(giris=c, giris_gun=g, adet=adet, son=c, gun=0, tepe=c)
            if "stop" in kural:
                p["stop"] = c * (1 - kural["stop"])
            if "atr" in kural and not np.isnan(An[t, j]):
                p["stop"] = c - kural["atr"] * An[t, j]
            if "hedef" in kural:
                p["hedef"] = c * (1 + kural["hedef"])
            if "iz" in kural:
                p["iz"] = kural["iz"]
            poz[s] = p
        deger.append((g, nakit + sum(p["adet"] * p["son"] for p in poz.values()), len(poz)))
    seri = pd.DataFrame(deger, columns=["gun", "deger", "n"]).set_index("gun")
    seri.attrs.update(sayac)
    return seri, pd.DataFrame(islem)


def plasebo_adaylar(s, C, gg_mat, lik, guclu_mu, tohum):
    """Aynı günlerde aynı SAYIDA rastgele hisse: likit hisselerden (güçlü stratejilerde yalnız 6 ay göreli gücü ≥ +10 olanlardan)."""
    rng = np.random.default_rng(tohum)
    sayi = s.groupby("gun").size()
    satirlar = []
    for g, n in sayi.items():
        if g not in lik.index:
            continue
        ok = lik.loc[g].fillna(False).to_numpy(dtype=bool).copy()
        if guclu_mu:
            ok &= (gg_mat.loc[g] >= 10).fillna(False).to_numpy(dtype=bool)
        havuz = C.columns[ok]
        if len(havuz) == 0:
            continue
        sec = rng.choice(havuz, size=min(n, len(havuz)), replace=False)
        satirlar += [(g, x, rng.random()) for x in sec]
    return pd.DataFrame(satirlar, columns=["gun", "sembol", "oncelik"])


def momentum_portfoy(C, O, H, L, V, XU, K, bas, bit, iz=None, tohum=None):
    """1 Ara (lab-s3): haftalık momentum, sinyal stratejileriyle AYNI kurallarla (adet bazlı, kilitli).
    Her haftanın son işlem günü kapanışta: likit, 52h zirvesine ≥%85 yakın hisseler 6 ay göreli güce göre sıralanır, ilk K hedef.
    Hedefte olmayan elde tutulanlar satılır (taban kilitli kapanışta satılamaz -> ertesi gün açılış, o gün de kilitliyse bekler).
    Yeni alışlar sıradan: tavan kilitli kapanan hisse alınamaz -> sıradaki aday. Kalanlar yeniden dengelenmez (kâr koşar).
    lab-s4: iz -> hafta içinde kapanış tepe×(1−iz) altına inerse sat (yer haftaya kadar boş kalır).
    tohum -> PLASEBO: aynı uygun havuzdan (likit + zirveye ≥%85) göreli güce bakmadan RASTGELE sıra."""
    rng = np.random.default_rng(tohum) if tohum is not None else None
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    lik = V.rolling(20, min_periods=10).mean() >= LIK_MIN
    gg = (C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100
    zirve = C / C.rolling(252, min_periods=120).max()
    hafta = set(pd.Series(gunler, index=gunler).groupby(gunler.to_period("W")).max().values)
    Cn, On, Hn, Lm = C.to_numpy(), O.to_numpy(), H.to_numpy(), L.to_numpy()
    ci = {s: i for i, s in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    nakit, poz, deger, alis = 1.0, {}, [], 0
    sayac = {"tavan_atla": 0, "taban_bekle": 0, "iz_cikis": 0}

    def sat(s, fiyat):
        nonlocal nakit
        nakit += poz[s]["adet"] * fiyat * (1 - MALIYET)
        del poz[s]

    for g in gunler:
        t = gi[g]
        # 1) fiyatları güncelle, bekleyen satışları (dünkü taban kilidi) açılıştan yap
        for s in list(poz):
            p, j = poz[s], ci[s]
            c, o, h = Cn[t, j], On[t, j], Hn[t, j]
            if np.isnan(c):
                continue
            if p["son"] and abs(c / p["son"] - 1) > 0.25:        # veri hatası: önceki kapanıştan çık
                sat(s, p["son"])
                continue
            if p.get("bekle"):
                if not np.isnan(h) and h <= p["son"] * (1 - KILIT_ESIK) * 1.002:
                    sayac["taban_bekle"] += 1                    # bugün de tabanda kilitli: satılamadı
                    p["son"] = c
                    continue
                sat(s, o if not np.isnan(o) else c)
                continue
            onceki_c = p["son"]
            p["son"] = c
            if iz is not None:
                p["tepe"] = max(p["tepe"], c)
                if c < p["tepe"] * (1 - iz):
                    lo = Lm[t, j]
                    if KILIT and c <= onceki_c * (1 - KILIT_ESIK) and not np.isnan(lo) and c <= lo * 1.001:
                        p["bekle"] = True                        # taban kilitli: ertesi gün açılıştan
                        sayac["taban_bekle"] += 1
                    else:
                        sat(s, c)
                        sayac["iz_cikis"] += 1
        toplam = nakit + sum(p["adet"] * p["son"] for p in poz.values())
        # 2) hafta sonu: yeniden seçim (kapanışta)
        if g in hafta:
            ok = lik.loc[g] & (zirve.loc[g] >= 0.85)
            sira = list(gg.loc[g][ok].dropna().sort_values(ascending=False).index)
            if rng is not None:
                sira = list(rng.permutation(sira))
            hedef = set(sira[:K])
            for s in list(poz):
                if s in hedef or poz[s].get("bekle"):
                    continue
                j = ci[s]
                c, pc, lo = Cn[t, j], (Cn[t - 1, j] if t > 0 else np.nan), Lm[t, j]
                if np.isnan(c):                                  # 1 Ara: bugün işlem yok -> fiyatsız satılamaz, ilk işlem gününde açılıştan
                    poz[s]["bekle"] = True
                    continue
                kilit = KILIT and not np.isnan(pc) and c <= pc * (1 - KILIT_ESIK) and not np.isnan(lo) and c <= lo * 1.001
                if kilit:
                    poz[s]["bekle"] = True
                    sayac["taban_bekle"] += 1
                else:
                    sat(s, c)
            for s in sira:
                if len(poz) >= K:
                    break
                if s in poz:
                    continue
                j = ci[s]
                c, pc, hh = Cn[t, j], (Cn[t - 1, j] if t > 0 else np.nan), Hn[t, j]
                if np.isnan(c) or c <= 0:
                    continue
                if KILIT and not np.isnan(pc) and c >= pc * (1 + KILIT_ESIK) and not np.isnan(hh) and c >= hh * 0.999:
                    sayac["tavan_atla"] += 1
                    continue
                tutar = min(toplam / K, nakit)
                if tutar <= toplam * 0.02:
                    break
                nakit -= tutar
                poz[s] = dict(adet=tutar / (c * (1 + MALIYET)), son=c, tepe=c)
                alis += 1
        deger.append((g, nakit + sum(p["adet"] * p["son"] for p in poz.values()), len(poz)))
    seri = pd.DataFrame(deger, columns=["gun", "deger", "n"]).set_index("gun")
    seri.attrs.update(sayac)
    return seri, alis


def momentum_kilitsiz(C, V, XU, K, bas, bit):
    """Her haftanın son işlem günü: likit, 52h zirvesine ≥%85 yakın hisselerden 6 ay göreli gücü en yüksek K tanesi; bir hafta tut."""
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    lik = V.rolling(20, min_periods=10).mean() >= LIK_MIN
    gg = (C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100
    zirve = C / C.rolling(252, min_periods=120).max()
    hafta = pd.Series(gunler, index=gunler).groupby(gunler.to_period("W")).max()
    deger, d, elde, agirlik_onceki = [], 1.0, [], {}
    gun_ret = (C / C.shift(1) - 1).where(lambda x: x.abs() <= 0.25).fillna(0.0)
    islem_n = 0
    hset = set(hafta.values)
    for i, g in enumerate(gunler):
        if elde:
            d *= 1 + gun_ret.loc[g, elde].mean()
        if g in hset:
            ok = lik.loc[g] & (zirve.loc[g] >= 0.85)
            aday = gg.loc[g][ok].dropna().sort_values(ascending=False)
            yeni = list(aday.index[:K])
            degisen = len(set(yeni) ^ set(elde)) / 2
            if elde or yeni:
                d *= 1 - MALIYET * 2 * degisen / K
            islem_n += int(len(set(yeni) - set(elde)))
            elde = yeni
        deger.append((g, d, len(elde)))
    return pd.DataFrame(deger, columns=["gun", "deger", "n"]).set_index("gun"), islem_n


# ------------------------------------------------------------------ ölçüler
def olc(seri):
    v = seri["deger"]
    if len(v) < 20:
        return None
    top = v.iloc[-1] / v.iloc[0] - 1
    yil = (1 + top) ** (252 / len(v)) - 1
    dd = (v / v.cummax() - 1).min()
    r = v.pct_change().dropna()
    sharpe = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan
    return dict(top=top * 100, yil=yil * 100, dd=dd * 100, sharpe=sharpe, maruz=(seri["n"] > 0).mean() * 100)


def satir(ad, seri, isl, xu_seri, orta):
    m = olc(seri)
    if m is None:
        return f"  {ad}: veri az"
    x = olc(xu_seri.reindex(seri.index).to_frame("deger").assign(n=1))
    a, b = seri[seri.index < orta], seri[seri.index >= orta]
    xa, xb = xu_seri[xu_seri.index < orta], xu_seri[xu_seri.index >= orta]
    ma, mb = olc(a), olc(b)
    fa = (ma["top"] - (xa.iloc[-1] / xa.iloc[0] - 1) * 100) if ma and len(xa) else np.nan
    fb = (mb["top"] - (xb.iloc[-1] / xb.iloc[0] - 1) * 100) if mb and len(xb) else np.nan
    ek = ""
    if isl is not None and len(isl):
        kaz = isl[isl["getiri"] > 0]["getiri"].mean() * 100
        kay = isl[isl["getiri"] <= 0]["getiri"].mean() * 100
        ek = f" · işlem {len(isl)} · kazanan %{(isl['getiri'] > 0).mean() * 100:.0f} (ort {_yz(kaz)} / {_yz(kay)}) · ort {isl['gun'].mean():.0f}g"
    if seri.attrs.get("tavan_atla") or seri.attrs.get("taban_bekle"):
        ek += f" · 🔒 tavanda alınamayan {seri.attrs.get('tavan_atla', 0)} · tabanda satılamayan gün {seri.attrs.get('taban_bekle', 0)}"
    return (f"  {ad:<26} toplam %{_yz(m['top'])} · BIST100'e fark {_yz(m['top'] - x['top'])} · en büyük düşüş %{_yz(m['dd'])} · "
            f"Sharpe {_yz(m['sharpe'], 2)} · yatırımda %{m['maruz']:.0f}{ek} · yarılar fark {_yz(fa)} / {_yz(fb)}")


# ------------------------------------------------------------------ ana akış
def kap_bayraklari(s, yol):
    """Sinyal günü seans öncesine kadar: son 30 günde devre kesici · son 14 günde kötü haber (tepki ≤ −3, tepki günü < sinyal günü)."""
    s = s.copy()
    s["dk30"], s["kotu14"] = False, False
    if not os.path.exists(yol):
        return s, False
    o = pd.read_csv(yol, parse_dates=["zaman", "r"])
    bilgi = s["gun"] + pd.Timedelta(hours=9, minutes=55)
    for ad, alt, pencere, anahtar in (("dk30", o[o["tur"] == "devre_kesici"], 30, "zaman"),
                                      ("kotu14", o[(~o["tur"].isin(["devre_kesici", "olagandisi"])) & (o["tepki_fark"] <= -3)], 14, "r")):
        e = alt[["hisse", anahtar]].rename(columns={"hisse": "sembol", anahtar: "t"}).astype({"t": "datetime64[ns]"}).sort_values("t")
        if anahtar == "r":
            e["t"] = e["t"] + pd.Timedelta(hours=18, minutes=15)
        x = s.assign(b=bilgi.astype("datetime64[ns]")).reset_index().sort_values("b")
        m = pd.merge_asof(x, e, left_on="b", right_on="t", by="sembol", direction="backward", allow_exact_matches=False).set_index("index").reindex(s.index)
        s[ad] = ((bilgi - m["t"]).dt.total_seconds() / 86400 <= pencere).fillna(False).to_numpy()
    return s, True


def sinyaller_oku(yol):
    if not os.path.exists(yol):
        return None
    s = pd.read_csv(yol)
    if "likit" in s:
        s = s[s["likit"] == True]  # noqa: E712
    s["gun"] = pd.to_datetime(s["gun"]).astype("datetime64[ns]")
    s["sembol"] = s["sembol"].astype(str)
    s = s.sort_values("zaman").drop_duplicates(["gun", "sembol"], keep="first")
    s["oncelik"] = s["gg126"].fillna(-999)
    return s.reset_index(drop=True)


def main(veri_fonk=None):
    t0 = time.time()
    k = sinyaller_oku(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"))
    d = sinyaller_oku(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"))
    kap_yol = os.path.join(RAPOR, "lab_kap_olaylar.csv.gz")
    kap_var = False
    if k is not None:
        k, kap_var = kap_bayraklari(k, kap_yol)
    if d is not None:
        d, _ = kap_bayraklari(d, kap_yol)
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()))
    bas_veri = dt.date(2024, 1, 1)
    veri = (veri_fonk or fiyat_indir)(semboller + ["XU100.IS"], bas_veri)
    xu_df = veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = matrisle(veri)
    XU = xu_df["Close"].reindex(C.index).ffill() if xu_df is not None else C.mean(axis=1)
    yaz(f"Sistem simülatörü (lab-s4: kilitli momentum + IZ8 + rastgele karşılaştırma; lab-s2: dar ATR stopları + tavan/taban kilidi {'AÇIK' if KILIT else 'kapalı'}) — {dt.date.today()} · {C.shape[1]} hisse · KAP bayrakları {'var' if kap_var else 'YOK'} · veri {time.time() - t0:.0f} sn")

    lik = (V.rolling(20, min_periods=10).mean().shift(1) >= 5e6)
    gg_mat = ((C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100).shift(1)
    stratejiler = {}
    if k is not None:
        stratejiler["kırılım (tümü)"] = k
        stratejiler["💪 güçlü kırılım"] = k[k["grup"] == "guclu"]
        if kap_var:
            stratejiler["💪 güçlü kırılım, ⚡ yok"] = k[(k["grup"] == "guclu") & ~k["dk30"]]
            stratejiler["💪 güçlü kırılım, ⚡/⚠️ yok"] = k[(k["grup"] == "guclu") & ~k["dk30"] & ~k["kotu14"]]
    if d is not None:
        stratejiler["destek (tümü)"] = d
        stratejiler["💪 güçlü destek"] = d[d["grup"] == "guclu"]
        if "a_NW_alt_bant" in d:
            stratejiler["🌊💪 güçlü destek + NW"] = d[(d["grup"] == "guclu") & (d["a_NW_alt_bant"] == True)]  # noqa: E712
        if kap_var:
            stratejiler["💪 güçlü destek, ⚡ yok"] = d[(d["grup"] == "guclu") & ~d["dk30"]]
            stratejiler["💪 güçlü destek, ⚡/⚠️ yok"] = d[(d["grup"] == "guclu") & ~d["dk30"] & ~d["kotu14"]]
    if k is not None and d is not None:
        stratejiler["💪 güçlü kırılım + destek"] = pd.concat([k[k["grup"] == "guclu"], d[d["grup"] == "guclu"]]).sort_values("oncelik", ascending=False).drop_duplicates(["gun", "sembol"])

    bas = max(min(s["gun"].min() for s in stratejiler.values()), C.index[0])
    bit = C.index[-1]
    yaz(f"Dönem: {bas:%Y-%m-%d} → {bit:%Y-%m-%d} · maliyet tek yön %{MALIYET * 100:.2f} · giriş sinyal günü kapanışı · nakit faizsiz")
    xu_seri = XU[(XU.index >= bas)]
    orta = bas + (bit - bas) / 2
    ew = (1 + (C / C.shift(1) - 1).where(lambda x: x.abs() <= 0.25)[C.index >= bas].mean(axis=1).fillna(0)).cumprod()
    yaz("")
    yaz("━━━ KARŞILAŞTIRMA ━━━")
    yaz(satir("BIST100", xu_seri.to_frame("deger").assign(n=1), None, xu_seri, orta))
    yaz(satir("tüm hisseler eşit ağırlık", ew.to_frame("deger").assign(n=1), None, xu_seri, orta))
    for K in K_LISTE:
        ms, n = momentum_kilitsiz(C, V, XU, K, bas, bit)
        yaz(satir(f"(eski, kilitsiz) momentum K={K}", ms, None, xu_seri, orta) + f" · alış {n}")
        ms, n = momentum_portfoy(C, O, H, L, V, XU, K, bas, bit)
        for etiket, iz in (("", None), (" + IZ8", 0.08)):
            ms, n = momentum_portfoy(C, O, H, L, V, XU, K, bas, bit, iz=iz)
            gercek = ms["deger"].iloc[-1] / ms["deger"].iloc[0] - 1
            pl = []
            for tohum in range(PLASEBO_N):
                ps, _ = momentum_portfoy(C, O, H, L, V, XU, K, bas, bit, iz=iz, tohum=2000 + tohum)
                pl.append(ps["deger"].iloc[-1] / ps["deger"].iloc[0] - 1)
            pl = np.array(pl) * 100
            yaz(satir(f"haftalık momentum K={K}{etiket} 🔒", ms, None, xu_seri, orta) + f" · alış {n}"
                + (f" · iz çıkışı {ms.attrs['iz_cikis']}" if iz else "")
                + f"\n      🎲 rastgele (aynı havuz: likit + zirveye ≥%85, göreli güce bakmadan; {PLASEBO_N} kez): medyan %{_yz(np.median(pl))} · "
                  f"%10-%90 aralığı {_yz(np.percentile(pl, 10))} / {_yz(np.percentile(pl, 90))} · gerçek, rastgelelerin %{(pl < gercek * 100).mean() * 100:.0f}'ini geçti")

    for ad, s in stratejiler.items():
        yaz("")
        sb = max(s["gun"].min(), C.index[0])
        so = sb + (bit - sb) / 2
        sxu = XU[XU.index >= sb]
        yaz(f"━━━ {ad} (sinyal {len(s)}, günde ort. {len(s) / max(1, s['gun'].nunique()):.1f}, {sb:%Y-%m-%d}'den) ━━━")
        aday = s[["gun", "sembol", "oncelik"]]
        guclu_mu = "güçlü" in ad
        for K in K_LISTE:
            for kad, kural in CIKISLAR.items():
                seri, isl = simule(aday, O, H, L, C, ATR, K, kural, sb, bit)
                ek = ""
                if kad in PLASEBO_KURALLAR:
                    gercek = seri["deger"].iloc[-1] / seri["deger"].iloc[0] - 1
                    pl = []
                    for tohum in range(PLASEBO_N):
                        pa = plasebo_adaylar(s, C, gg_mat, lik, guclu_mu, 1000 + tohum)
                        ps, _ = simule(pa, O, H, L, C, ATR, K, kural, sb, bit)
                        pl.append(ps["deger"].iloc[-1] / ps["deger"].iloc[0] - 1)
                    pl = np.array(pl) * 100
                    yuzde = (pl < gercek * 100).mean() * 100
                    ek = (f"\n      🎲 rastgele {'güçlü ' if guclu_mu else ''}hisse ({PLASEBO_N} kez): medyan %{_yz(np.median(pl))} · "
                          f"%10-%90 aralığı {_yz(np.percentile(pl, 10))} / {_yz(np.percentile(pl, 90))} · gerçek, rastgelelerin %{yuzde:.0f}'ini geçti")
                yaz(satir(f"K={K} {kad}", seri, isl, sxu, so) + ek)
    yaz("")
    yaz("Not: TL nakit gerçekte faiz kazandırır; 'yatırımda %' düşük stratejilerin gerçek getirisi bu tablodakinden yüksek olur.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_sistem_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪💼 Sistem simülatörü bitti. Ayrıntı: raporlar/lab_sistem_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
