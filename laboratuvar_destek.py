# -*- coding: utf-8 -*-
"""🧪 Geriye dönük test laboratuvarı – DESTEK botu (lab-d1, 29 Kasım 2026).

Soru: destek botunun "takibe al" dediği hisseler, sonraki günlerde (a) mutlak olarak, (b) aynı gün aynı kadar düşmüş
ama destekte OLMAYAN hisselere göre, (c) aynı göreli güç grubundaki hisselere göre daha iyi gidiyor mu? Hangi araç işe yarıyor?

Ne yapar: son ~2 yılın SAATLİK verisinde her işlem gününü saat saat yeniden oynatır. Her saatlik mum kapanışında,
o ana kadar bilinen veriyle (dünkü kapanışa kadar günlük mumlar + o saate kadar saatlik/4 saatlik mumlar) canlı botun
AYNI fonksiyonlarını çağırır: önce hızlı eleme (destek_bot.aday_puani), aday çıkarsa ayrıntılı analiz (destek_bot.analiz).
analiz "tetik" verirse o hisse için o günün İLK sinyali kaydedilir (canlıdaki ilk mesaj). Giriş = o saatlik mumun kapanışı.

Canlı bottan farkları (bilinçli basitleştirmeler):
- Canlı bot 5 dakikada bir bakar; burada saatlik mum kapanışlarında bakılır (fiyat = saatlik kapanış, günün en düşüğü o saate kadar).
- SMC mavi bloklar: son KAPANMIŞ 4 saatlik muma kadar hesaplanır (canlı botun fonksiyonuyla aynı sonucu verdiği test edildi),
  o anki yarım mumun düşüğü bloğun altına indiyse blok silinir; yarım mumda oluşacak YENİ blok hesaba katılmaz.
- Günlük veri bölünme/bedelsize göre düzeltilmiş (auto_adjust); canlı bot düzeltilmemiş günlük kullanıyor (EMA200 küçük fark).
- Hisse listesi bugünkü hisseler.txt (borsadan çıkanlar yok -> sonuç biraz iyimser olabilir).
- Likidite (son 20 günün medyan işlem tutarı >= 5 mn TL) ve hareketsiz hisse filtresi canlıdaki fonksiyonlarla uygulanır.

Çalışma: GitHub Actions'ta "Laboratuvar" iş akışı, bot = destek. Parçalar ayrı işlerde (PARCA, PARCA_SAYI), sonra BIRLESTIR=1.
Çıktı: raporlar/lab_destek_ozet.txt ve raporlar/lab_destek_sinyaller.csv.gz
"""
import glob
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import destek_bot as D        # canlı destek botu: kurallar birebir aynı kalsın diye
import laboratuvar as L       # kırılım laboratuvarının veri indirme / düzeltme / istatistik araçları

LAB_SURUM = "lab-d1"
CIKTI = "lab"
LIKIDITE_MIN = 5e6
UFUK_GUN = (1, 3, 5, 10)
TUT_GUN = 10                  # stoplu çıkışta en fazla tutma (işlem günü)
ADIL = 1.0                    # adil ölçü: girişten +%1 mi önce, −%1 mi önce (canlı rapordaki gibi)
ADIL_GUN = 5                  # adil ölçüde en fazla kaç işlem günü beklenir
ISINMA_GUN = 130              # saatlik verinin ilk ~130 günü ısınma (hacim profili 120 gün, 4 saatlik göstergeler) — sinyal aranmaz
SAAT_MAX = None               # deneme için: hisse başına en fazla kaç gün (None = hepsi)

TR = "Europe/Istanbul"


# ------------------------------------------------------------------ SMC: canlı fonksiyonun her mumdaki durumu
def smc_anlik(df4, ic=D.SMC_IC_BOYUT, swing=D.SMC_SWING_BOYUT, atr_uz=D.SMC_ATR_UZUNLUK, adet=D.SMC_OB_SAYISI):
    """destek_bot.smc_order_bloklar ile AYNI hesap; tek farkı her mumdan sonraki sonucu (bloklar[:adet]) saklaması.
    Böylece 4 saatlik her an için ayrı ayrı baştan hesaplamak gerekmez. Dönüş: liste, i. eleman = df4.iloc[:i+1] verilseydi
    smc_order_bloklar'ın döndüreceği listedeki BOĞA blokları [(alt, ust)]. (Eşitlik sentetik veride test edildi.)"""
    h = df4["High"].to_numpy(dtype=float)
    l = df4["Low"].to_numpy(dtype=float)
    c = df4["Close"].to_numpy(dtype=float)
    n = len(df4)
    bos = []
    if n < max(swing, ic) + 10:
        return [bos] * n
    onceki_c = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - onceki_c), np.abs(l - onceki_c)))
    tr[0] = h[0] - l[0]
    atr = np.full(n, np.nan)
    if n >= atr_uz:
        atr[atr_uz - 1] = tr[:atr_uz].mean()
        for i in range(atr_uz, n):
            atr[i] = (atr[i - 1] * (atr_uz - 1) + tr[i]) / atr_uz
    yuksek_vol = np.where(np.isnan(atr), False, (h - l) >= 2 * atr)
    ph = np.where(yuksek_vol, l, h)
    pl = np.where(yuksek_vol, h, l)

    def bacak(boyut):
        b = np.zeros(n, dtype=int)
        for i in range(n):
            if i >= boyut:
                yeni_tepe = h[i - boyut] > h[i - boyut + 1:i + 1].max()
                yeni_dip = l[i - boyut] < l[i - boyut + 1:i + 1].min()
                if yeni_tepe:
                    b[i] = 0
                elif yeni_dip:
                    b[i] = 1
                else:
                    b[i] = b[i - 1]
            else:
                b[i] = 0
        return b

    ic_bacak, sw_bacak = bacak(ic), bacak(swing)
    nan = float("nan")
    ic_tepe = dict(seviye=nan, sira=-1, kirildi=False)
    ic_dip = dict(seviye=nan, sira=-1, kirildi=False)
    sw_tepe, sw_dip = nan, nan
    bloklar = []
    anlik = []
    for i in range(n):
        if i > 0:
            if sw_bacak[i] != sw_bacak[i - 1] and i >= swing:
                if sw_bacak[i] == 1:
                    sw_dip = l[i - swing]
                else:
                    sw_tepe = h[i - swing]
            if ic_bacak[i] != ic_bacak[i - 1] and i >= ic:
                if ic_bacak[i] == 1:
                    ic_dip = dict(seviye=l[i - ic], sira=i - ic, kirildi=False)
                else:
                    ic_tepe = dict(seviye=h[i - ic], sira=i - ic, kirildi=False)
            ek_tepe = np.isnan(sw_tepe) or ic_tepe["seviye"] != sw_tepe
            if (not np.isnan(ic_tepe["seviye"]) and not ic_tepe["kirildi"] and ek_tepe
                    and c[i] > ic_tepe["seviye"] and c[i - 1] <= ic_tepe["seviye"]):
                ic_tepe["kirildi"] = True
                dilim = pl[ic_tepe["sira"]:i]
                if len(dilim):
                    k = ic_tepe["sira"] + int(np.argmin(dilim))
                    bloklar.insert(0, dict(tur="boga", ust=float(ph[k]), alt=float(pl[k])))
            ek_dip = np.isnan(sw_dip) or ic_dip["seviye"] != sw_dip
            if (not np.isnan(ic_dip["seviye"]) and not ic_dip["kirildi"] and ek_dip
                    and c[i] < ic_dip["seviye"] and c[i - 1] >= ic_dip["seviye"]):
                ic_dip["kirildi"] = True
                dilim = ph[ic_dip["sira"]:i]
                if len(dilim):
                    k = ic_dip["sira"] + int(np.argmax(dilim))
                    bloklar.insert(0, dict(tur="ayi", ust=float(ph[k]), alt=float(pl[k])))
        bloklar = [b for b in bloklar if not ((b["tur"] == "ayi" and h[i] > b["ust"]) or (b["tur"] == "boga" and l[i] < b["alt"]))]
        anlik.append([(b["alt"], b["ust"]) for b in bloklar[:adet] if b["tur"] == "boga"])
    return anlik


# ------------------------------------------------------------------ anlık görüntü (o saate kadar bilinen veri)
def yarim_mumlu(tam, k, saatler, gun):
    """tam: kapanmış 4 saatlik mumlar (tablo); k: bu anki bloğun tablodaki sırası (bu ve sonrası alınmaz);
    saatler: içinde bulunulan 4 saatlik bloğun o ana kadarki saatlik mumları -> yarım mum eklenir."""
    bas = saatler.index[0]
    blok = 8 if bas.hour < 12 else (12 if bas.hour < 16 else 16)
    zaman = pd.Timestamp(gun) + pd.Timedelta(hours=blok)
    satir = pd.DataFrame(dict(Open=[float(saatler["Open"].iloc[0])], High=[float(saatler["High"].max())],
                              Low=[float(saatler["Low"].min())], Close=[float(saatler["Close"].iloc[-1])],
                              Volume=[float(saatler["Volume"].sum())]), index=pd.DatetimeIndex([zaman]))
    on = tam.iloc[max(0, k - 600):k]                    # NW 500 mum, SMC zaten ayrı; 600 yeter
    return pd.concat([on, satir])


def hisse_tara(sembol, xu_gun, rejim):
    """Tek hissenin bütün destek sinyalleri (tablo) + günlük kapanış ve işlem tutarı serileri."""
    h = L.indir(sembol, "60m")
    g = L.indir(sembol, "1d")
    if h is None or g is None or len(h) < 1500 or len(g) < 300:
        return None, None, None
    h = L.saatlik_duzelt(h, g)
    h = h[(h.index.hour >= 10) & (h.index.hour <= 18)]
    df4 = D.gun_kapanisi_duzelt(D.saatlikten_4saatlige(h), g)       # canlıdaki gibi: her günün son mumu resmi kapanışa çekilir
    dfn = D.gun_kapanisi_duzelt(D.saatlikten_3mum(h), g)
    if df4 is None or dfn is None or len(df4) < 300:
        return None, None, None
    smc = smc_anlik(df4)
    i4 = df4.index
    iN = dfn.index
    oz = L.gunluk_ozellikler(g, xu_gun)
    oz = oz[~oz.index.duplicated(keep="last")]
    kap = g["Close"].copy()
    kap.index = kap.index.normalize().tz_localize(None)
    kap = kap[~kap.index.duplicated(keep="last")]
    gun_idx = kap.index
    g_naif = g.index.tz_localize(None).normalize()
    h_naif = h.index.tz_localize(None)
    h_gun = h_naif.normalize()
    hc, hh, hl = (h[x].to_numpy(dtype=float) for x in ("Close", "High", "Low"))
    gunler = pd.DatetimeIndex(sorted(set(h_gun)))
    kayitlar = []
    sayac = dict(gun=0, likit=0, eval=0, aday=0, analiz=0)
    asil_simdi = D._simdi
    for gi, gun in enumerate(gunler):
        if gi < ISINMA_GUN:
            continue
        if SAAT_MAX and sayac["gun"] >= SAAT_MAX:
            break
        sayac["gun"] += 1
        dfp = g[g_naif < gun]                                        # dünkü kapanışa kadar günlük mumlar
        if len(dfp) < D.EMA_UZUNLUK + 25:
            continue
        D._simdi = lambda gun=gun: pd.Timestamp(gun).tz_localize(TR) + pd.Timedelta(hours=10, minutes=30)
        try:
            tutar = D.gunluk_islem_tutari(dfp)
        except Exception:
            tutar = float("nan")
        if np.isfinite(tutar) and tutar < LIKIDITE_MIN:
            continue
        bugun_bas = int(np.searchsorted(h_naif, gun))
        bugun_son = int(np.searchsorted(h_naif, gun + pd.Timedelta(days=1)))
        try:
            donuk = D.donuk_orani(h.iloc[max(0, bugun_bas - 200):bugun_bas])
        except Exception:
            donuk = None
        if donuk is not None and D.DONUK_MAX < 1.0 and donuk > D.DONUK_MAX:
            continue
        sayac["likit"] += 1
        for j in range(bugun_bas, bugun_son):
            bas = h_naif[j]
            simdi = pd.Timestamp(bas).tz_localize(TR) + (pd.Timedelta(hours=1) if bas.hour < 18 else pd.Timedelta(minutes=10))
            D._simdi = lambda simdi=simdi: simdi
            fiyat = float(hc[j])
            bugun_alt = float(hl[bugun_bas:j + 1].min())
            blok = 8 if bas.hour < 12 else (12 if bas.hour < 16 else 16)
            blok_zaman = gun + pd.Timedelta(hours=blok)
            k4 = int(np.searchsorted(i4, blok_zaman))                 # bu bloğun (yarım mumun) sırası
            kN = int(np.searchsorted(iN, blok_zaman))
            blok_bas = int(np.searchsorted(h_naif, blok_zaman))
            saatler = h.iloc[max(blok_bas, bugun_bas):j + 1]
            yarim_dusuk = float(saatler["Low"].min())
            bloklar = [dict(alt=a, ust=u) for a, u in (smc[k4 - 1] if k4 >= 1 else []) if not (yarim_dusuk < a)]
            dfn_an = yarim_mumlu(dfn, kN, saatler, gun)
            try:
                nb = D.nw_bilgi(dfn_an, fiyat) if len(dfn_an) >= 100 else None
            except Exception:
                nb = None
            d4 = dict(bloklar=bloklar, nb_alt=float(nb["alt"]) if nb else None, nb_durum=nb["durum"] if nb else None, donuk=donuk)
            sayac["eval"] += 1
            try:
                _, aday = D.aday_puani(dfp, fiyat, bugun_alt, d4)
            except Exception:
                continue
            if not aday:
                continue
            sayac["aday"] += 1
            df4_an = yarim_mumlu(df4, k4, saatler, gun)
            h_an = h.iloc[max(0, j - 1500):j + 1]
            D.ham_veriler = lambda s, h_an=h_an: (h_an, None)
            D.veri_cek_4saat = lambda s, gunluk=None, ham=None, x=df4_an: x
            D.nw_serisi = lambda ham, gunluk=None, x=dfn_an: x
            D.smc_order_bloklar = lambda d, *a, b=bloklar, **k: [dict(tur="boga", alt=x["alt"], ust=x["ust"], mum=None) for x in b]
            try:
                a = D.analiz(sembol, dfp, fiyat, bugun_alt)
            except Exception as e:
                print(f"  {sembol} {simdi:%Y-%m-%d %H:%M}: analiz hatası ({type(e).__name__}: {str(e)[:60]})")
                continue
            sayac["analiz"] += 1
            if not a["tetik"]:
                continue
            kayitlar.append(sinyal_kaydi(sembol, a, simdi, gun, j, fiyat, h, h_naif, hc, hh, hl, df4, i4, k4, kap, gun_idx, oz, rejim, donuk, tutar))
            break                                                     # canlıdaki gibi: hisse başına günde ilk sinyal
    D._simdi = asil_simdi
    print(f"  {sembol}: {sayac['gun']} gün, likit {sayac['likit']}, bakış {sayac['eval']}, aday {sayac['aday']}, analiz {sayac['analiz']}, sinyal {len(kayitlar)}")
    return (pd.DataFrame(kayitlar) if kayitlar else pd.DataFrame()), kap.rename(sembol), L.tutar_serisi(g, sembol)


def sinyal_kaydi(sembol, a, simdi, gun, j, fiyat, h, h_naif, hc, hh, hl, df4, i4, k4, kap, gun_idx, oz, rejim, donuk, tutar):
    ana = a.get("ana") or {}
    araclar = list(ana.get("araclar", []))
    teyit = list(a["teyit"]["anahtar"]) if a.get("teyit") else []
    ty = a.get("trend") or {}
    o = a.get("oz") or {}
    k = dict(sembol=sembol, zaman=str(simdi), gun=str(gun.date()), saat=int(simdi.hour), giris=fiyat, puan=a["puan"],
             kademe=a["kademe"], dokundu=bool(a["dokundu"]), arac_n=len(araclar), araclar="|".join(araclar),
             kesisim=(a["kesisim"][0] if a.get("kesisim") else 0), bagimsiz="|".join(a.get("bagimsiz", [])),
             teyit="|".join(teyit), teyit_n=len(teyit), destek_alt=ana.get("alt"), destek_ust=ana.get("ust"),
             mesafe=ana.get("mesafe"), trend_ema=bool(ty.get("ema_yol")), trend_cizgi=bool(ty.get("cizgi_yol")),
             trend_mikro=bool(ty.get("mikro")), donuk=donuk, tutar_med=tutar)
    for x in ("geri_cekilme", "kirmizi_seri", "dusus_3g", "gap", "bolge_genislik", "test_n", "kirik_test", "son_tepki", "hacim_yaklasma"):
        k["oz_" + x] = o.get(x)
    for ad in ("Yatay destek", "Yükselen trend", "EMA200", "NW alt bant", "SMC mavi blok", "Hacim düğümü"):
        k["a_" + D.KISA[ad].replace(" ", "_")] = ad in araclar
    if gun in oz.index:
        for x, v in oz.loc[gun].items():
            k[x] = None if pd.isna(v) else (bool(v) if isinstance(v, (bool, np.bool_)) else float(v))
    if rejim is not None and gun in rejim.index:
        for x, v in rejim.loc[gun].items():
            k[x] = None if pd.isna(v) else (bool(v) if isinstance(v, (bool, np.bool_)) else float(v))
    # --- getiriler (kırılım laboratuvarıyla aynı tanımlar)
    if gun in gun_idx:
        i = gun_idx.get_loc(gun)
        gk = float(kap.iloc[i])
        k["r_gun"] = (gk / fiyat - 1) * 100
        if i >= 1:
            k["gun_get"] = (gk / float(kap.iloc[i - 1]) - 1) * 100                 # sinyal gününün kendi getirisi (plasebo eşleştirme)
        for n in UFUK_GUN:
            if i + n < len(kap):
                k[f"r_k{n}"] = (float(kap.iloc[i + n]) / fiyat - 1) * 100
                k[f"s_k{n}"] = (float(kap.iloc[i + n]) / gk - 1) * 100
    # --- adil ölçü: sonraki saatlik mumlarda önce +%1 mi, −%1 mi (aynı mumda ikisi = 'ikisi')
    son_gun = gun + pd.Timedelta(days=ADIL_GUN * 7 // 5 + 3)
    j2 = int(np.searchsorted(h_naif, son_gun))
    hedef, stop1 = fiyat * (1 + ADIL / 100), fiyat * (1 - ADIL / 100)
    adil = "belirsiz"
    for x in range(j + 1, min(j2, len(hc))):
        yuk, dus = hh[x] >= hedef, hl[x] <= stop1
        if yuk and dus:
            adil = "ikisi"
            break
        if yuk:
            adil = "tepki"
            break
        if dus:
            adil = "bozuldu"
            break
    k["adil"] = adil
    sonra = slice(j + 1, min(j2, len(hc)))
    if j + 1 < min(j2, len(hc)):
        k["mfe5"] = (float(hh[sonra].max()) / fiyat - 1) * 100
        k["mae5"] = (float(hl[sonra].min()) / fiyat - 1) * 100
    # --- bölge ölçüsü (canlı rapordaki gibi): önce +%1 tepki mi, bölge altının %0,3 altı mı
    alt = ana.get("alt")
    if alt:
        bstop = float(alt) * (1 - D.BOLGE_STOP_PAY / 100)
        bolge = "belirsiz"
        for x in range(j + 1, min(j2, len(hc))):
            yuk, dus = hh[x] >= hedef, hl[x] < bstop
            if yuk and dus:
                bolge = "ikisi"
                break
            if yuk:
                bolge = "tepki"
                break
            if dus:
                bolge = "bozuldu"
                break
        k["bolge"] = bolge
        k["stop_mesafe"] = (bstop / fiyat - 1) * 100
        # --- stoplu çıkış: bölge altının %0,3 altında 4 saatlik KAPANIŞ -> o kapanışta çık; yoksa 10. işlem günü kapanışında
        c4 = df4["Close"].to_numpy(dtype=float)
        gun4 = i4.normalize()
        sonraki = [x for x in gun_idx if x > gun]
        bitis = sonraki[TUT_GUN - 1] if len(sonraki) >= TUT_GUN else None
        cikis, neden, kac = None, None, 0
        for x in range(k4, len(c4)):                       # k4 = sinyalin içinde olduğu blok; o blok kapanınca ilk kontrol
            kac += 1
            if c4[x] < bstop:
                cikis, neden = c4[x], "stop"
                break
            if bitis is not None and gun4[x] >= bitis and (x + 1 == len(c4) or gun4[x + 1] > gun4[x]):
                cikis, neden = c4[x], "sure"
                break
        if cikis is not None:
            k["r_stop"] = (cikis / fiyat - 1) * 100
            k["stop_neden"] = neden
            k["stop_mum"] = kac
    return k


def parca_calistir(parca, parca_sayi):
    os.makedirs(CIKTI, exist_ok=True)
    hepsi = D.hisse_listesi()
    secili = [x.strip().upper() for x in os.environ.get("HISSELER", "").split() if x.strip()]
    benim = (secili or hepsi)[parca::parca_sayi]
    print(f"{LAB_SURUM} · parça {parca + 1}/{parca_sayi}: {len(benim)} hisse")
    xu_g = L.indir("XU100", "1d")
    rejim = L.endeks_rejimi(xu_g) if xu_g is not None else None
    if parca == 0 and xu_g is not None:
        xk = xu_g["Close"].copy()
        xk.index = xk.index.normalize().tz_localize(None)
        xk.rename("XU100").to_csv(os.path.join(CIKTI, "xu100_gun.csv.gz"))
    tablolar, kapanislar, tutarlar, t0 = [], [], [], time.time()
    for n, s in enumerate(benim, 1):
        t1 = time.time()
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
        print(f"  [{n}/{len(benim)}] {s} {time.time() - t1:.0f} sn · toplam {sum(len(x) for x in tablolar)} sinyal · {time.time() - t0:.0f} sn")
    sin = pd.concat(tablolar, ignore_index=True) if tablolar else pd.DataFrame()
    sin.to_csv(os.path.join(CIKTI, f"dsinyaller_{parca}.csv.gz"), index=False)
    if kapanislar:
        pd.concat(kapanislar, axis=1).to_csv(os.path.join(CIKTI, f"dgunluk_{parca}.csv.gz"))
    if tutarlar:
        pd.concat(tutarlar, axis=1).to_csv(os.path.join(CIKTI, f"dtutar_{parca}.csv.gz"))
    print(f"Bitti: {len(sin)} sinyal, {len(kapanislar)} hisse verisi, {time.time() - t0:.0f} sn")


# ------------------------------------------------------------------ birleştirme ve özet
_yz, gun_bazli, satir = L._yz, L.gun_bazli, L.satir


def _kova(x):
    """Sinyal gününün getirisi için kova (aynı kadar düşmüş hisselerle karşılaştırma)."""
    return np.select([x <= -5, x <= -3, x <= -1.5, x <= -0.5, x <= 0.5, x <= 2], [0, 1, 2, 3, 4, 5], 6)


KOVA_AD = ["≤−5", "−5…−3", "−3…−1,5", "−1,5…−0,5", "−0,5…+0,5", "+0,5…+2", ">+2"]


def birlestir():
    os.makedirs("raporlar", exist_ok=True)
    oku = lambda desen: [pd.read_csv(f, index_col=0, parse_dates=True) for f in sorted(glob.glob(os.path.join(CIKTI, desen)))]
    parcalar = [pd.read_csv(f) for f in sorted(glob.glob(os.path.join(CIKTI, "dsinyaller_*.csv.gz"))) if os.path.getsize(f) > 30]
    sin = pd.concat(parcalar, ignore_index=True)
    kap = pd.concat(oku("dgunluk_*.csv.gz"), axis=1).sort_index()
    kap = kap.loc[:, ~kap.columns.duplicated()]
    tut = pd.concat(oku("dtutar_*.csv.gz"), axis=1).sort_index()
    tut = tut.loc[:, ~tut.columns.duplicated()].reindex(kap.index)
    xu = pd.read_csv(os.path.join(CIKTI, "xu100_gun.csv.gz"), index_col=0, parse_dates=True)["XU100"].sort_index()
    xu = xu[~xu.index.duplicated(keep="last")].reindex(kap.index).ffill()

    # --- bütün likit hisse-günler (plasebo)
    likit = tut.rolling(20, min_periods=10).median().shift(1) >= LIKIDITE_MIN
    xg = (xu.shift(1) / xu.shift(127) - 1) * 100
    gg = ((kap.shift(1) / kap.shift(127) - 1) * 100).sub(xg, axis=0)
    grup = pd.DataFrame(np.where(gg >= 10, "guclu", np.where(gg <= -10, "zayif", "notr")), index=kap.index, columns=kap.columns).where(gg.notna())
    gunget = (kap / kap.shift(1) - 1) * 100
    kova = pd.DataFrame(_kova(gunget.to_numpy()), index=kap.index, columns=kap.columns).where(gunget.notna())
    ileri = {}
    for n in UFUK_GUN:
        f = (kap.shift(-n) / kap - 1) * 100
        ileri[n] = f.where(f.abs() < 10.5 * n + 1).where(likit)
    pl_hepsi, pl_grup, pl_kova = {}, {}, {}
    for n in UFUK_GUN:
        pl_hepsi[n] = ileri[n].mean(axis=1)
        for gr in ("guclu", "notr", "zayif"):
            pl_grup[(n, gr)] = ileri[n].where(grup == gr).mean(axis=1)
        for kv in range(7):
            pl_kova[(n, kv)] = ileri[n].where(kova == kv).mean(axis=1)

    # --- sinyaller
    sin["gun_dt"] = pd.to_datetime(sin["gun"])
    sin["grup"] = np.where(sin["gg126"] >= 10, "guclu", np.where(sin["gg126"] <= -10, "zayif", "notr"))
    sin.loc[sin["gg126"].isna(), "grup"] = None
    sin["kova"] = np.where(sin["gun_get"].notna(), _kova(sin["gun_get"].fillna(0).to_numpy()), -1)
    for n in UFUK_GUN:
        sin.loc[sin[f"s_k{n}"].abs() >= 10.5 * n + 1, f"s_k{n}"] = np.nan
        sin[f"fe_k{n}"] = sin[f"s_k{n}"] - sin["gun_dt"].map(pl_hepsi[n])
        sin[f"fp_k{n}"] = sin[f"s_k{n}"] - [pl_grup[(n, g)].get(d, np.nan) if isinstance(g, str) else np.nan for g, d in zip(sin["grup"], sin["gun_dt"])]
        sin[f"fk_k{n}"] = sin[f"s_k{n}"] - [pl_kova[(n, kv)].get(d, np.nan) if kv >= 0 else np.nan for kv, d in zip(sin["kova"], sin["gun_dt"])]
        sin[f"x_k{n}"] = sin["gun_dt"].map((xu.shift(-n) / xu - 1) * 100)
    sin.loc[sin["r_gun"].abs() > 21, "r_gun"] = np.nan
    if "r_stop" in sin:
        sin.loc[sin["r_stop"].abs() > 120, "r_stop"] = np.nan
    sin = sin.drop(columns=["gun_dt"])
    sin.to_csv(os.path.join("raporlar", "lab_destek_sinyaller.csv.gz"), index=False)

    d = sin.copy()
    gunler = sorted(d["gun"].unique())
    orta = gunler[len(gunler) // 2] if gunler else None
    ar = lambda kod: d["araclar"].fillna("").str.split("|").apply(lambda x: kod in x)
    G = [("hepsi", d), ("💪 güçlü hisse (GG6ay ≥ +10)", d[d.grup == "guclu"]), ("nötr", d[d.grup == "notr"]),
         ("⚠️ zayıf hisse (GG6ay ≤ −10)", d[d.grup == "zayif"])]
    G2 = [("🧱 yatay destek var", d[ar("Yatay destek")]), ("📐 yükselen trend var", d[ar("Yükselen trend")]),
          ("〰️ EMA200 var", d[ar("EMA200")]), ("🌊 NW alt bant var", d[ar("NW alt bant")]),
          ("🟦 SMC blok var", d[ar("SMC mavi blok")]), ("📦 hacim düğümü var", d[ar("Hacim düğümü")]),
          ("tek araç", d[d.arac_n == 1]), ("2 araç kesişimi", d[d.arac_n == 2]), ("3+ araç kesişimi", d[d.arac_n >= 3]),
          ("teyit yok", d[d.teyit_n == 0]), ("1 teyit", d[d.teyit_n == 1]), ("2+ teyit", d[d.teyit_n >= 2]),
          ("desteğe değdi/içinde (kademe 3)", d[d.kademe == 3]), ("henüz yaklaşıyor (kademe 0-2)", d[d.kademe < 3]),
          ("〰️ EMA200 tetik (bağımsız)", d[d.bagimsiz.fillna("").str.contains("ema")]),
          ("🌊 NW tetik (bağımsız)", d[d.bagimsiz.fillna("").str.contains("nw")]),
          ("🟦 SMC tetik (bağımsız)", d[d.bagimsiz.fillna("").str.contains("smc")]),
          ("sabah (11-12 kapanışı)", d[d.saat <= 12]), ("öğle (13-16)", d[(d.saat > 12) & (d.saat <= 16)]), ("akşam (17-18)", d[d.saat > 16]),
          ("hızlı düşüş (3 günde ≤ −5)", d[d.oz_dusus_3g <= -5]), ("3+ kırmızı gün", d[d.oz_kirmizi_seri >= 3]),
          ("geniş bölge (> %3)", d[d.oz_bolge_genislik > 3]), ("sinyal günü ≤ −3%", d[d.gun_get <= -3]),
          ("endeks 50 ve 200 günlüğün üstünde", d[(d.x_sma50_ust == True) & (d.x_sma200_ust == True)]),
          ("endeks ikisinin de altında", d[(d.x_sma50_ust == False) & (d.x_sma200_ust == False)]),
          ("52 hafta zirvesine %10 yakın", d[d.zirve52 >= 0.9]),
          ("💪 güçlü + 2+ araç", d[(d.grup == "guclu") & (d.arac_n >= 2)]),
          ("💪 güçlü + 🧱 yatay", d[(d.grup == "guclu") & ar("Yatay destek")])]
    s = [f"🧪 LABORATUVAR · destek botu ({LAB_SURUM}, kurallar {D.KURAL_SURUMU}) · {gunler[0] if gunler else '?'} – {gunler[-1] if gunler else '?'}",
         f"Sinyal: {len(d)} · {d['sembol'].nunique()} hisse · {len(gunler)} gün (günde ort. {len(d) / max(1, len(gunler)):.1f}) · maliyet varsayımı %0.3 gidiş-dönüş (sayılardan düşülmedi)",
         "Getiriler: sinyal günü KAPANIŞINDAN N. gün kapanışına (%). t-değeri gün bazında; |t| ≥ 2 kabaca 'şans eseri değil'.", ""]
    s.append("== A) MUTLAK GETİRİ (al-tut, maliyet hariç) ==")
    for ad, g in G:
        s.append("  " + " | ".join([ad + f" (n={len(g)})"] + [f"{n}g: " + (lambda r: "—" if r is None else f"{_yz(r[2])}% (t={_yz(r[3], 1)})")(gun_bazli(g[f"s_k{n}"], g["gun"])) for n in UFUK_GUN]))
    s.append("")
    s.append("== B) DESTEK BİR ŞEY KATIYOR MU? Sinyal − aynı gün AYNI KADAR DÜŞMÜŞ/YÜKSELMİŞ bütün likit hisselerin ortalaması ==")
    s.append("   (Destek sinyalleri düşüş günlerinde gelir; 'düşen hisse ertesi gün tepki verir' etkisini ayırmak için.)")
    for ad, g in G:
        s.append("  " + " | ".join([ad] + [f"{n}g: " + (lambda r: "—" if r is None else f"{_yz(r[2])} (t={_yz(r[3], 1)})")(gun_bazli(g[f"fk_k{n}"], g["gun"])) for n in UFUK_GUN]))
    s.append("  Sinyal gününün getirisine göre dağılım ve katkı (5 gün):")
    for kv in range(7):
        gk = d[d.kova == kv]
        if len(gk):
            s.append("    " + satir(f"gün {KOVA_AD[kv]}%", gk, "fk_k5"))
    s.append("")
    s.append("== C) AYNI GÜN AYNI GÖRELİ GÜÇ GRUBUNA GÖRE (sinyal − o gruptaki bütün likit hisseler) ==")
    for ad, g in G[1:]:
        s.append("  " + " | ".join([ad] + [f"{n}g: " + (lambda r: "—" if r is None else f"{_yz(r[2])} (t={_yz(r[3], 1)})")(gun_bazli(g[f"fp_k{n}"], g["gun"])) for n in UFUK_GUN]))
    s.append("")
    s.append("== D) ARAÇ VE ÖZELLİK GRUPLARI (5 gün: tüm hisselere göre fe · aynı kadar düşmüşlere göre fk) ==")
    for ad, g in G + G2:
        s.append("  " + satir(ad, g, "fe_k5") + " || " + satir("fk", g, "fk_k5", poz=False))
    s.append("")
    s.append(f"== E) GİRİŞ SONRASI (sinyal fiyatından; saatlik mumlarla, en çok {ADIL_GUN} gün) ==")
    for ad, g in G + G2[:6]:
        if len(g) < 20:
            continue
        a = g["adil"].value_counts(normalize=True) * 100
        b = g["bolge"].value_counts(normalize=True) * 100 if "bolge" in g else pd.Series(dtype=float)
        s.append(f"  {ad}: ±%{ADIL:g} önce tepki %{a.get('tepki', 0):.0f} / önce bozuldu %{a.get('bozuldu', 0):.0f} (aynı mum %{a.get('ikisi', 0):.0f})"
                 f" · bölge stopu: tepki %{b.get('tepki', 0):.0f} / bozuldu %{b.get('bozuldu', 0):.0f}"
                 f" · ort. stop uzaklığı %{_yz(g['stop_mesafe'].mean(), 1)} · girişten gün kapanışı {_yz(g['r_gun'].mean())}%")
    s.append("")
    if "r_stop" in d:
        s.append(f"== F) ÇIKIŞ KURALI (girişten; stop = bölge altının %{D.BOLGE_STOP_PAY} altında 4 saatlik kapanış, en çok {TUT_GUN} gün) ==")
        for ad, g in G + G2[:6]:
            g2 = g[g["r_stop"].notna() & g["r_k10"].notna()]
            if len(g2) < 20:
                continue
            sr = gun_bazli(g2["r_stop"], g2["gun"])
            tr = gun_bazli(g2["r_k10"], g2["gun"])
            if sr is None or tr is None:
                continue
            oran = (g2["stop_neden"] == "stop").mean() * 100
            s.append(f"  {ad}: stoplu {_yz(sr[2])}% (t={_yz(sr[3], 1)}, kârda %{sr[4]:.0f}) · stopsuz 10 gün {_yz(tr[2])}% (kârda %{tr[4]:.0f})"
                     f" · stop olan %{oran:.0f} · ort. tutma {g2['stop_mum'].mean() / 3:.1f} gün")
        s.append("")
    if orta:
        s.append(f"== G) ZAMAN BÖLMESİ (5 gün, mutlak / aynı kadar düşmüşlere göre): ilk yarı < {orta} ≤ ikinci yarı ==")
        for ad, g in G:
            for yari, gy in (("1", g[g.gun < orta]), ("2", g[g.gun >= orta])):
                s.append(f"  [{yari}] " + satir(ad + " · mutlak", gy, "s_k5") + " || " + satir("fk", gy, "fk_k5", poz=False))
        s.append("")
    metin = "\n".join(s)
    print(metin)
    with open(os.path.join("raporlar", "lab_destek_ozet.txt"), "w", encoding="utf-8") as f:
        f.write(metin + "\n")
    return metin


if __name__ == "__main__":
    if os.environ.get("BIRLESTIR") == "1":
        metin = birlestir()
        if os.environ.get("DESTEK_TELEGRAM_TOKEN"):
            satirlar = metin.split("\n")
            kisa = satirlar[:2] + [x.strip() for x in satirlar if x.strip().startswith("hepsi")][:2]
            D.telegram_gonder("\n".join(["✅ Destek laboratuvarı bitti."] + kisa +
                                        ["Ayrıntılar depoda (raporlar/lab_destek_ozet.txt). Claude'a \"destek laboratuvarına bak\" demen yeterli."]))
    else:
        parca_calistir(int(os.environ.get("PARCA", "0")), int(os.environ.get("PARCA_SAYI", "1")))
