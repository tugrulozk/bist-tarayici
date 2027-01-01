# -*- coding: utf-8 -*-
"""
🏔 Zirve kırılımı sinyali + 🚪 çıkış uyarısı (z1-11Ara). Kırılım botu (bildirim.py dongu) her işlem günü ZIRVE_SAAT'ten
sonra BİR KEZ çağırır; hata kırılım taramasını etkilemez (çağıran try/except içinde).

Kurallar (laboratuvar):
  lab-z1 (9 Ara): kapanış > önceki 252 günün en yükseği, dün değildi → 5 gün +1,10 / 20 gün +2,29 puan (t 4,5–4,8), GEÇTİ.
          💪 (6 ay göreli güç ≥ +10) içinde +1,33; güçlü değilse ~0 → canlıda YALNIZ 💪 gönderilir, diğerleri kaydedilir.
  lab-z2 (10 Ara): gün içi kırıldığı saatte almak, kapanışı beklemekten kötü (−0,42, t −2,2) → giriş KAPANIŞTA.
  lab-z3 (10 Ara): çıkış = kapanış kırılan zirve seviyesinin altına inerse (en çok 20 iş günü): işlem başına +2,19 puan
          (t 5,7; 5 gün çıkışından +1,38, t 4,4), kazanan ~%30, ort. tutma 9,5 gün.
  lab-z5 (13 Ara): 💪 🏔 içinde 6 ay gücü en üst üçte bir: işlem başına +4,12 / diğerleri +1,34 (fark +2,78, t 3,5; eşik 2,8)
          → GÖRÜNÜM (kural değil, kullanıcı onayı 13 Ara 22:08): bu 🏔'lerin başına 🥇 (canlı eşik BIST100'e göre ≥ +79,
          lab-z5 ek). Gönderilen sinyaller DEĞİŞMEZ. Raporda 🥇 / diğer ayrı ölçülür.
Evren: önceki 20 gün ort. işlem tutarı ≥ 10 mn TL; aynı hissede 20 iş günü soğuma; tavandaki hisse (≥ +%9,5) bildirilmez
(kullanıcı tavanda almıyor; kaydedilir).
Kayıt: durum/zirve.json (acik = takip edilen 🏔 sinyalleri; kayitlar = tüm adaylar, gönderilmeyenler sessiz=True).
Deneme: python zirve_bot.py deneme  → mesaj göndermez, raporlar/zirve_deneme.txt yazar.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

TR = ZoneInfo("Europe/Istanbul")
KURAL_SURUMU = "z1-11Ara"
ZIRVE_SAAT = (17, 40)
DOSYA = Path("durum") / "zirve.json"
LIK_MIN = 10e6
SOGUMA_IS_GUNU = 20
TUTMA_IS_GUNU = 20
GG_ESIK = 10.0
TAVAN_ESIK = 9.5
MAX_MESAJ = 8
GORELI_SINYAL = True  # 20 Ara (kullanıcı onayı 21:59): 📈 GÖRELİ ZİRVE + 👀 gün içi izle + 🚪/⌛ çıkış. 🏔 kurallarına DOKUNMAZ.
G_SURUM = "g1-20Ara"  # lab-g2 (20 Ara, GEÇTİ): fiyatı 52h zirvesinde değilken hisse/BIST100 oranı 1 yılın zirvesini kıran 💪 hisse
                      # → işlem başına +1,92 puan (t 4,6; 3 dönem +; plasebo ✅; düşen piyasada +2,26). Çıkış: oran seviye altı / 20 gün.
ZAYIF_UYARI = True    # 20 Ara (GÖRÜNÜM/BİLGİ, kullanıcı onayı 16 Ara): portföydeki hisse güç sırasında en zayıf beşte bire düşerse ⚠️ mesajı.
ZAYIF_YUZDE = 20.0    # lab-g1 (16 Ara, GEÇTİ): güçlüyken alınıp en zayıf beşte bire düşen hisse sonraki 20 günde −1,85 puan (t −4,8).
PORTFOY_DOSYA = Path("portfoy.txt")   # Claude her akşam ekran görüntülerinden günceller; bir satıra bir hisse, # sonrası not.
GENC_SINYAL = True    # 27 Ara (kullanıcı onayı 19:57; mesaj GRUBA): 👶 GENÇ ZİRVE. 🏔 / 📈 kurallarına DOKUNMAZ.
Y_SURUM = "y1-27Ara"  # lab-n1 (27 Ara, GEÇTİ): borsada 40-251 iş günüdür işlem gören hisse, kapanışta ilk kez bütün zamanların en yükseğini geçer
                      # → işlem başına +4,1 puan (t 3,1; 3 dönem +; kazanan %35; ayda ~3). Çıkış: kapanış seviye altı / 20 gün. lab-n1b: 5/5 kontrol ✅.
GENC_MIN, GENC_MAX = 40, 251   # borsadaki iş günü sayısı (bugün dahil)
IZLE_OZET = True      # 21 Ara (GÖRÜNÜM, kullanıcı onayı 20:23): 17:40'ta o gün 👀/👀📈 gelip sinyale dönüşmeyen hisseler tek mesajda (kural değişmez)
YILDIZ_CIKIS = True   # 24 Ara (GÖRÜNÜM, kullanıcı onayı 20:54): 17:40'ta portfoy.txt'deki ⭐ pozisyonlarının stop / son gün kontrolü (kural değişmez)
UST_GUC_ESIK = 79.0   # 13 Ara (GÖRÜNÜM): 🥇 = 💪 🏔 içinde 6 ay gücü (BIST100'e göre) ≥ 79 (lab-z5 H1 + lab-z5 ek). Mesaj sayısı/kuralı değişmez.


def _t(x, b=2):
    return f"{x:,.{b}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# 24 Ara (HATA DÜZELTMESİ): hafta içine denk gelen Borsa İstanbul tam gün tatilleri iş günü sayılmaz (lab da yalnız seans günlerini sayıyordu).
# Her yıl Aralık'ta Borsa İstanbul tatil tablosundan yenilenir. Yarım günler (8 Mart, 28 Ekim 2027) seans günüdür, listede yok.
TATILLER = ["2027-01-01", "2027-03-09", "2027-03-10", "2027-03-11", "2027-04-23", "2027-05-17", "2027-05-18", "2027-05-19",
            "2027-07-15", "2027-08-30", "2027-10-29"]


def _isgunu(a, b):
    return int(np.busday_count(a, b, holidays=TATILLER))


def _son_gun(gun):
    """Giriş gününden sonraki TUTMA_IS_GUNU'nuncu seans günü (⌛)."""
    return np.busday_offset(str(gun), TUTMA_IS_GUNU, roll="forward", holidays=TATILLER).item()


def oku():
    try:
        return json.loads(DOSYA.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"son_tarama": None, "acik": [], "kayitlar": [], "soguma": {}}


def yaz(d):
    DOSYA.parent.mkdir(parents=True, exist_ok=True)
    DOSYA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def indir(semboller):
    import yfinance as yf

    def tek(s):
        kod = s + ".IS"   # XU100 da .IS ile (XU100 tek başına 404)
        for deneme in range(3):
            try:
                df = yf.Ticker(kod).history(period="2y", interval="1d", auto_adjust=True)
                if df is not None and len(df) > 30:
                    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
                    df.index = (df.index.tz_localize(None) if df.index.tz is not None else df.index).normalize()
                    return s, df[~df.index.duplicated(keep="last")]
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1.5 * (deneme + 1))
        return s, None

    with ThreadPoolExecutor(8) as ex:
        return {s: d for s, d in ex.map(tek, semboller) if d is not None}


SON_DENEME = (17, 55)   # 25 Ara: BIST100'ün bugünkü verisi gelmezse bu saate kadar 5 dk'da bir baştan denenir


def eksik_tamamla(veri, bugun, onemli):
    """25 Ara (HATA DÜZELTMESİ): BIST100 / takipteki / portföydeki hisselerin bugünkü günü inmediyse 3 kez daha ister.
    (25 Ara 17:40'ta BIST100'ün o günü inmedi; 📈 çıkış kontrolü sessizce atlandı, KRGYO 🚪 mesajı gitmedi.) Döner: hâlâ eksik olanlar."""
    def eksikler():
        return sorted(s for s in onemli if s not in veri or veri[s].index[-1].date() != bugun)
    for k in range(3):
        e = eksikler()
        if not e:
            return []
        if k:
            time.sleep(8)
        for s, df in indir(e).items():
            if s not in veri or df.index[-1] >= veri[s].index[-1]:
                veri[s] = df
    return eksikler()


def tara(veri, bugun):
    """Bugünkü (kısmi) gün çubuğuna göre 🏔 adayları ve tüm hisselerin bugünkü fiyatı."""
    xu = veri.get("XU100")
    xu_g = None
    if xu is not None and len(xu) > 127 and xu.index[-1].date() == bugun:
        xu_g = (xu.Close.iloc[-1] / xu.Close.iloc[-127] - 1) * 100
    aday, fiyat = [], {}
    for s, d in veri.items():
        if s.startswith("XU") or len(d) < 255 or d.index[-1].date() != bugun:
            continue
        C, H, V = d.Close.to_numpy(), d.High.to_numpy(), (d.Close * d.Volume).to_numpy()
        c0, c1 = C[-1], C[-2]
        fiyat[s] = float(c0)
        z = H[-253:-1].max()          # önceki 252 gün (bugün hariç)
        z_dun = H[-254:-2].max()      # dün için önceki 252 gün
        if not (c0 > z and c1 <= z_dun):
            continue
        tut = V[-21:-1].mean()
        degisim = (c0 / c1 - 1) * 100
        gg = (c0 / C[-127] - 1) * 100 - (xu_g if xu_g is not None else 0.0)
        aday.append(dict(sembol=s, fiyat=round(float(c0), 4), seviye=round(float(z), 4), degisim=round(float(degisim), 2),
                         gg=round(float(gg), 1), likit=bool(tut >= LIK_MIN), tutar=round(float(tut)),
                         bozuk=bool(abs(degisim) > 11)))
    return aday, fiyat, xu_g


IZLE_BAS = (10, 15)


def ek_satirlar(sembol, fiyat, kapanis=None, xu_kapanis=None, geri_alim=False):
    """📋 temel kart + 🟢/📰 KAP bilgi satırları (kullanıcı isteği 10 Ara 16:11). Hata olursa boş; mesaj yine gider."""
    satir = []
    try:
        import temel_kart
        x = temel_kart.satir(sembol, fiyat)
        if x:
            satir.append(x)
    except Exception as e:  # noqa: BLE001
        print(f"🏔 temel kart eklenemedi: {sembol} ({type(e).__name__})")
    try:
        import kap_bilgi
        k, _ = kap_bilgi.bilgi(sembol, kapanis, xu_kapanis, geri_alim_goster=geri_alim)
        satir += [x for x in (k or []) if x]
    except Exception as e:  # noqa: BLE001
        print(f"🏔 KAP bilgisi eklenemedi: {sembol} ({type(e).__name__})")
    return satir


def seviye_hazirla(d, bugun):
    """Günde bir kez: her hissenin dünkü veriye göre 52h zirve seviyesi, likidite, 💪, 'dün zaten üstünde mi'."""
    semboller = open("hisseler.txt", encoding="utf-8").read().split()
    veri = indir(semboller + ["XU100"])

    def gecmis(df):
        return df.iloc[:-1] if df.index[-1].date() == bugun else df

    xu = veri.get("XU100")
    xu_g = None
    if xu is not None:
        xh = gecmis(xu)
        if len(xh) > 126:
            xu_g = (xh.Close.iloc[-1] / xh.Close.iloc[-126] - 1) * 100
    sev = {}
    xc = gecmis(xu).Close if xu is not None else None
    for s_, df in veri.items():
        if s_.startswith("XU"):
            continue
        h = gecmis(df)
        if len(h) < 254:
            continue
        H, C, V = h.High.to_numpy(), h.Close.to_numpy(), (h.Close * h.Volume).to_numpy()
        sev[s_] = dict(z=round(float(H[-252:].max()), 4), dun_ustu=bool(C[-1] > H[-253:-1].max()),
                       likit=bool(V[-20:].mean() >= LIK_MIN),
                       gg=round(float((C[-1] / C[-126] - 1) * 100 - (xu_g or 0.0)), 1))
        if GORELI_SINYAL and xc is not None:   # 20 Ara: göreli seviye = son 252 günün en yüksek hisse/BIST100 oranı (dün dahil)
            try:
                R = (h.Close / xc.reindex(h.index)).dropna().to_numpy()
                if len(R) >= 254:
                    sev[s_].update(g=float(R[-252:].max()), g_dun_ustu=bool(R[-1] > R[-253:-1].max()))
            except Exception:  # noqa: BLE001
                pass
    d["seviyeler"], d["seviye_gun"], d["izlenen"], d["g_izlenen"] = sev, str(bugun), [], []
    return len(sev)


def izle(gonder, fiyatlar, simdi=None):
    """Gün içi 👀: 💪 likit hisse 52h zirveyi ilk kez geçince BİLGİ mesajı (al sinyali değil). Her hisse günde bir kez."""
    simdi = simdi or dt.datetime.now(TR)
    if simdi.weekday() >= 5 or not (IZLE_BAS <= (simdi.hour, simdi.minute) < ZIRVE_SAAT):
        return None
    bugun = simdi.date()
    d = oku()
    if d.get("seviye_gun") != str(bugun):
        n = seviye_hazirla(d, bugun)
        yaz(d)
        if n < 50:
            return f"👀 seviye verisi yetersiz ({n})"
    izlenen = set(d.get("izlenen", []))
    gonderilen = []
    for s_, v in d.get("seviyeler", {}).items():
        if s_ in izlenen or v["dun_ustu"] or not v["likit"] or v["gg"] < GG_ESIK:
            continue
        son = d.get("soguma", {}).get(s_)
        if son and _isgunu(son, str(bugun)) <= SOGUMA_IS_GUNU:
            continue
        f = fiyatlar.get(s_)
        if f is None or not np.isfinite(f) or f <= v["z"]:
            continue
        ust = v["gg"] >= UST_GUC_ESIK   # 13 Ara GÖRÜNÜM: dünkü güce göre 🥇 adayı (kesin 🥇 17:40'ta bugünkü güçle)
        metin = (f"{'🥇 ' if ust else ''}👀 ZİRVE İZLE · {s_} {_t(f)} TL: 52 haftalık zirve {_t(v['z'])} gün içinde geçildi · 💪 6 ay: endeksten {v['gg']:+.0f} puan"
                 + (f" (🥇 en güçlü üçte bir, ≥ +{UST_GUC_ESIK:.0f})" if ust else "") + "\n"
                 f"AL sinyali DEĞİL. {ZIRVE_SAAT[0]}:{ZIRVE_SAAT[1]:02d}'ta hâlâ {_t(v['z'])} üstündeyse 🏔 sinyali gelir. "
                 f"Testte gün içi kırılımların ~%27'si kapanışa kadar geri düşüyor ve bunlar 5 günde ~−3 puan kaybettiriyor.")
        ek = ek_satirlar(s_, f)
        if ek:
            metin += "\n" + "\n".join(ek)
        if gonder:
            gonder(metin)
            time.sleep(0.6)
        izlenen.add(s_)
        gonderilen.append(s_)
    if gonderilen:
        d["izlenen"] = sorted(izlenen)
        yaz(d)
    g_gon = goreli_izle(d, gonder, fiyatlar, bugun) if GORELI_SINYAL else []
    return f"👀 izle: {', '.join(gonderilen) or '—'}" + (f" · 👀📈 göreli: {', '.join(g_gon)}" if g_gon else "")


def xu_anlik(bugun):
    """BIST100'ün bugünkü son fiyatı (5 dk). Alınamazsa None."""
    import yfinance as yf
    try:
        x = yf.Ticker("XU100.IS").history(period="1d", interval="5m")["Close"].dropna()
        if len(x) and x.index[-1].date() == bugun:
            return float(x.iloc[-1])
    except Exception:  # noqa: BLE001
        pass
    return None


def goreli_izle(d, gonder, fiyatlar, bugun):
    """20 Ara: gün içi 👀📈 — 💪 likit hisse, fiyatı 52h zirvesinde değilken hisse/BIST100 oranı 1 yılın zirvesini geçince BİLGİ."""
    adaylar = [(s_, v) for s_, v in d.get("seviyeler", {}).items()
               if v.get("g") and not v.get("g_dun_ustu") and v["likit"] and v["gg"] >= GG_ESIK and s_ not in set(d.get("g_izlenen", []))]
    if not adaylar:
        return []
    x = xu_anlik(bugun)
    if not x:
        return []
    gon = []
    for s_, v in adaylar:
        son = d.get("g_soguma", {}).get(s_)
        if son and _isgunu(son, str(bugun)) <= SOGUMA_IS_GUNU:
            continue
        f = fiyatlar.get(s_)
        if f is None or not np.isfinite(f) or f > v["z"] or f / x <= v["g"]:
            continue
        esik_tl = v["g"] * x
        metin = (f"👀📈 GÖRELİ ZİRVE İZLE (bilgi, al değil) · {s_} {_t(f)} TL\n"
                 f"Hisse, endekse (BIST100) göre son 1 yılın en güçlü noktasını gün içinde geçti · fiyat 52 haftalık zirvenin "
                 f"%{_t((1 - f / v['z']) * 100, 1)} altında · 💪 güçlü: 6 ay endeksten {v['gg']:+.0f} puan\n"
                 f"AL sinyali DEĞİL. {ZIRVE_SAAT[0]}:{ZIRVE_SAAT[1]:02d}'ta hâlâ geçiyorsa 📈 GÖRELİ ZİRVE sinyali gelir "
                 f"(BIST100 şimdiki seviyesindeyken eşik ~{_t(esik_tl)} TL). Bu arada incelemeni yapabilirsin.")
        if gonder:
            gonder(metin)
            time.sleep(0.6)
        gon.append(s_)
    if gon:
        d["g_izlenen"] = sorted(set(d.get("g_izlenen", [])) | set(gon))
        yaz(d)
    return gon


MALIYET_GIDIS_DONUS = 0.30   # %; lab-z3 ile aynı (tek yön %0,15)


def rapor_satirlari(bugun, veri=None):
    """12 Ara (GÖRÜNÜM/ÖLÇÜM, kural değil): kırılım gün sonu raporuna 🏔 bölümü. Bugünkü adaylar, açık takipler, kapananlar ve
    canlı ölçüt (ilk 30 💪 🏔: X5 sonucu, piyasaya göre, maliyet dahil > 0 ise sistem sürer). veri: {sembol: günlük df}, XU100 dahil;
    None ise indirilir. Çıkış fiyatı: çıkış günü KAPANIŞI (veri varsa), yoksa 17:40'taki fiyat."""
    d = oku()
    bugun = str(bugun)
    sat = ["", f"🏔 ZİRVE SİSTEMİ ({KURAL_SURUMU})"]
    sat.append("Bugünkü tarama: " + ("yapıldı" if d.get("son_tarama") == bugun else f"YAPILMADI (son tarama {d.get('son_tarama')})"))
    bk = [k for k in d.get("kayitlar", []) if k.get("gun") == bugun]
    gid = [k for k in bk if not k.get("sessiz")]
    ses = [k for k in bk if k.get("sessiz")]
    sat.append(f"Bugünkü adaylar: {len(bk)} · gönderilen 🏔 {len(gid)}" + (" (" + ", ".join(k["sembol"] for k in gid) + ")" if gid else "")
               + f" · sessiz {len(ses)}" + (" (" + ", ".join(f"{k['sembol']}:{k.get('eleme')}" for k in ses[:15]) + ")" if ses else ""))
    acik = [p for p in d.get("acik", []) if not p.get("bitti")]
    bit = [p for p in d.get("acik", []) if p.get("bitti")]
    g_hepsi = d.get("g_acik", []) if GORELI_SINYAL else []
    if veri is None and (acik or bit or g_hepsi):
        try:
            veri = indir(sorted({p["sembol"] for p in acik + bit + g_hepsi} | {"XU100"}))
        except Exception:  # noqa: BLE001
            veri = {}
    veri = veri or {}

    def kap(sem, gun):
        df = veri.get(sem)
        if df is None:
            return None
        x = df[df.index <= np.datetime64(gun)]
        return float(x.Close.iloc[-1]) if len(x) else None

    def xu(gun1, gun2):
        a, b = kap("XU100", gun1), kap("XU100", gun2)
        return None if a is None or b is None else (b / a - 1) * 100

    if acik:
        sat.append(f"Açık takip: {len(acik)}")
        for p in sorted(acik, key=lambda p: p["gun"]):
            f = kap(p["sembol"], bugun)
            g = _isgunu(p["gun"], bugun)
            if f is None:
                sat.append(f"• {p['sembol']} (🏔 {p['gun'][8:10]}.{p['gun'][5:7]}, giriş {_t(p['giris'])}): bugünkü kapanış alınamadı · {g}. iş günü")
                continue
            r = (f / p["giris"] - 1) * 100
            sat.append(f"• {p['sembol']} (🏔 {p['gun'][8:10]}.{p['gun'][5:7]}): {_t(p['giris'])} → {_t(f)} ({'+' if r >= 0 else ''}{_t(r, 1)}%) · "
                       f"seviye {_t(p['seviye'])} {'üstünde' if f >= p['seviye'] else 'ALTINDA'} · {g}. iş günü (en çok {TUTMA_IS_GUNU})")
    else:
        sat.append("Açık takip: yok")
    sonuc = []
    for p in sorted(bit, key=lambda p: p.get("cikis_gun") or ""):
        cg = p.get("cikis_gun")
        c = kap(p["sembol"], cg) if cg else None
        c = c if c is not None else p.get("cikis")
        if c is None:
            continue
        r = (c / p["giris"] - 1) * 100
        e = xu(p["gun"], cg)
        net = None if e is None else r - e - MALIYET_GIDIS_DONUS
        sonuc.append((p, c, r, net))
    son20 = [x for x in sonuc if _isgunu(x[0]["cikis_gun"], bugun) <= 20]
    if son20:
        sat.append("Kapanan (son 20 iş günü):")
        for p, c, r, net in son20:
            sat.append(f"• {'🚪' if p.get('neden') == 'seviye' else '⌛'} {p['sembol']}: {_t(p['giris'])} → {_t(c)} ({'+' if r >= 0 else ''}{_t(r, 1)}%"
                       + (f"; piyasaya göre, maliyet dahil {'+' if net >= 0 else ''}{_t(net, 1)} puan" if net is not None else "") + f") · {_isgunu(p['gun'], p['cikis_gun'])} gün")
    olc = sorted([x for x in sonuc if x[3] is not None and (x[0].get("gg") or 0) >= GG_ESIK], key=lambda x: x[0]["gun"])[:30]   # giriş sırasına göre ilk 30
    if olc:
        ort = float(np.mean([x[3] for x in olc]))
        kaz = sum(1 for x in olc if x[3] > 0)
        sat.append(f"📏 Canlı ölçüt (ilk 30 💪 🏔): kapanan {len(olc)}/30 · işlem başına ort {'+' if ort >= 0 else ''}{_t(ort, 2)} puan "
                   f"(piyasaya göre, maliyet dahil) · kazanan {kaz}/{len(olc)} · test beklentisi ~+1,0, endeksi geçen ~%31"
                   + (" · 30'a ulaşınca karar" if len(olc) < 30 else (" → SÜRER" if ort > 0 else " → hafta sonu gözden geçir")))
    else:
        sat.append("📏 Canlı ölçüt (ilk 30 💪 🏔): henüz kapanan işlem yok")
    # 13 Ara (ÖLÇÜM, karar vermez): aynı ilk 30 içinde 🥇 / diğer. Ön kayıt: 30 dolunca 🥇 ort > diğer ort ise 🥇 işareti sürer.
    if olc:
        u = [x[3] for x in olc if (x[0].get("gg") or 0) >= UST_GUC_ESIK]
        o = [x[3] for x in olc if (x[0].get("gg") or 0) < UST_GUC_ESIK]
        f = lambda xs: (f"{'+' if np.mean(xs) >= 0 else ''}{_t(float(np.mean(xs)), 2)}" if xs else "—")
        sat.append(f"🥇 ayrımı (aynı 30 içinde): 🥇 🏔 {len(u)} işlem ort {f(u)} · diğer 💪 🏔 {len(o)} işlem ort {f(o)} "
                   f"(test: 🥇 ~+1,7 / diğer ~+0,7, kanıtlanmadı)")
    if GORELI_SINYAL:
        try:
            sat += goreli_rapor(d, bugun, kap, xu)
        except Exception as e:  # noqa: BLE001
            sat.append(f"📈 göreli rapor hata: {e!r}")
    if GENC_SINYAL:
        try:
            sat += genc_rapor(d, bugun, kap, xu)
        except Exception as e:  # noqa: BLE001
            sat.append(f"👶 genç rapor hata: {e!r}")
    return sat


def tara_goreli(veri, bugun, xu_g):
    """20 Ara: 17:40 📈 adayları. Bugün hisse/BIST100 oranı önceki 252 günün en yükseğini geçti, dün geçmemişti;
    fiyat 52h zirvesinin üstünde DEĞİL (o zaman 🏔). Döner: (adaylar, bugünkü BIST100)."""
    xu = veri.get("XU100")
    if xu is None or xu.index[-1].date() != bugun:
        return [], None
    xc = xu.Close
    aday = []
    for s_, df in veri.items():
        if s_.startswith("XU") or len(df) < 256 or df.index[-1].date() != bugun:
            continue
        R = (df.Close / xc.reindex(df.index)).to_numpy()
        C, H, V = df.Close.to_numpy(), df.High.to_numpy(), (df.Close * df.Volume).to_numpy()
        if not (np.isfinite(R[-1]) and np.isfinite(R[-2])):
            continue
        lvl, lvl_dun = np.nanmax(R[-253:-1]), np.nanmax(R[-254:-2])
        if not (R[-1] > lvl and R[-2] <= lvl_dun) or C[-1] > H[-253:-1].max():
            continue
        degisim = (C[-1] / C[-2] - 1) * 100
        aday.append(dict(sembol=s_, fiyat=round(float(C[-1]), 4), seviye_g=float(lvl), z=round(float(H[-253:-1].max()), 4),
                         degisim=round(float(degisim), 2), gg=round(float((C[-1] / C[-127] - 1) * 100 - (xu_g or 0.0)), 1),
                         likit=bool(V[-21:-1].mean() >= LIK_MIN), bozuk=bool(abs(degisim) > 11)))
    return aday, float(xc.iloc[-1])


def goreli_mesaj(a, son_gun, x):
    esik = a["seviye_g"] * x
    return (f"📈 GÖRELİ ZİRVE · {a['sembol']} {_t(a['fiyat'])} TL (bugün %{_t(a['degisim'], 1)})\n"
            f"Hisse, endekse (BIST100) göre son 1 yılın en güçlü noktasını kırdı (ilk gün) · fiyat 52 haftalık zirvenin "
            f"%{_t((1 - a['fiyat'] / a['z']) * 100, 1)} altında · 💪 güçlü: 6 ay endeksten {a['gg']:+.0f} puan\n"
            f"⏳ Giriş: kapanışta hâlâ ~{_t(esik)} üstündeyse kapanış seansında al, altındaysa ALMA (18:00'e doğru bak)\n"   # 30 Ara (GÖRÜNÜM, kullanıcı onayı 20:50): şart yazıya eklendi; lab-g2 girişi zaten kapanışa göre
            f"🚪 Çıkış (sat): hisse endekse göre bu seviyenin altına inerse bot 17:40'ta 🚪 mesajı atar, o gün kapanışta sat. "
            f"BIST100 bugünkü seviyesinde kalırsa bu ~{_t(esik)} TL demek (endeks düşerse eşik de düşer) · "
            f"inmezse en geç {son_gun:%d.%m} kapanışı (⌛ süre doldu)\n"
            f"🧪 Testte (2019-26, 2.118 sinyal): işlem başına BIST100'den ~+1,0 puan iyi (maliyet dahil), kesin kanıtlanmış değil. "   # 1 Oca (GÖRÜNÜM, kullanıcı onayı 13:15): gerçekçi ölçü lab-e2
            f"Endeksi geçen işlem ~%21, ort. 7 gün. Art arda küçük zararlar normal; kâr birkaç büyük hareketten gelir, kurala sadık kal.")


def goreli_calistir(d, veri, bugun, xu_g, fiyat):
    """20 Ara: 17:40 📈 giriş + 🚪/⌛ çıkış. Döner: (mesajlar, çıktı satırları)."""
    mesajlar, cikti = [], []
    aday, x = tara_goreli(veri, bugun, xu_g)
    if x is None:
        return [], ["📈 göreli: bugünkü BIST100 verisi yok, yapılmadı"]
    for p in d.get("g_acik", []):
        if p.get("bitti"):
            continue
        f = fiyat.get(p["sembol"])
        if f is None:
            continue
        gecen = _isgunu(p["gun"], str(bugun))
        r = (f / p["giris"] - 1) * 100
        if f / x < p["seviye_g"]:
            mesajlar.append(f"🚪 GÖRELİ ÇIKIŞ (sat) · {p['sembol']} {_t(f)} TL: hisse endekse göre kırdığı seviyenin altına indi "
                            f"(bugünkü eşik ~{_t(p['seviye_g'] * x)} TL). Kural: kapanışta hâlâ altındaysa SAT "
                            f"(📈 {p['gun'][8:10]}.{p['gun'][5:7]}, girişten %{_t(r, 1)}, {gecen}. gün)")
            p.update(bitti=True, cikis_gun=str(bugun), cikis=f, cikis_xu=x, neden="seviye")
        elif gecen >= TUTMA_IS_GUNU:
            mesajlar.append(f"⌛ SÜRE DOLDU (sat) · {p['sembol']} {_t(f)} TL: {gecen}. iş günü. Kural: bugün kapanışta SAT "
                            f"(📈 {p['gun'][8:10]}.{p['gun'][5:7]}, girişten %{_t(r, 1)})")
            p.update(bitti=True, cikis_gun=str(bugun), cikis=f, cikis_xu=x, neden="sure")
    yeni = []
    for a in sorted(aday, key=lambda a: -a["gg"]):
        son = d.get("g_soguma", {}).get(a["sembol"])
        neden = None
        if not a["likit"]:
            neden = "likidite"
        elif a["bozuk"]:
            neden = "veri"
        elif son and _isgunu(son, str(bugun)) <= SOGUMA_IS_GUNU:
            neden = "soguma"
        elif a["degisim"] >= TAVAN_ESIK:
            neden = "tavan"
        elif a["gg"] < GG_ESIK:
            neden = "guclu_degil"
        d.setdefault("g_kayitlar", []).append(dict(a, gun=str(bugun), surum=G_SURUM, sessiz=neden is not None, eleme=neden))
        if neden in (None, "tavan", "guclu_degil"):
            d.setdefault("g_soguma", {})[a["sembol"]] = str(bugun)
        if neden is None:
            yeni.append(a)
    for a in yeni[:MAX_MESAJ]:
        son_gun = _son_gun(bugun)
        mesajlar.append(goreli_mesaj(a, son_gun, x))
        d.setdefault("g_acik", []).append(dict(sembol=a["sembol"], gun=str(bugun), giris=a["fiyat"], giris_xu=x,
                                               seviye_g=a["seviye_g"], gg=a["gg"]))
    if len(yeni) > MAX_MESAJ:
        mesajlar.append("📈 Ayrıca (mesaj sınırı): " + ", ".join(f"{a['sembol']} {_t(a['fiyat'])}" for a in yeni[MAX_MESAJ:]))
    el = [k for k in d.get("g_kayitlar", []) if k["gun"] == str(bugun) and k["sessiz"]]
    cikti.append(f"📈 göreli: aday {len(aday)} · gönderilecek {min(len(yeni), MAX_MESAJ)} · sessiz {len(el)} ("
                 + ", ".join(f"{k['sembol']}:{k['eleme']}" for k in el[:20]) + ")")
    d["g_kayitlar"] = d.get("g_kayitlar", [])[-3000:]
    return mesajlar, cikti


def goreli_rapor(d, bugun, kap, xu):
    """20 Ara (ÖLÇÜM): rapora 📈 bölümü. Canlı ölçüt (önceden yazıldı): ilk 30 📈 işleminin sonucu (piyasaya göre, maliyet dahil)
    ortalaması > 0 ise sinyal sürer."""
    sat = ["", f"📈 GÖRELİ ZİRVE ({G_SURUM})"]
    bk = [k for k in d.get("g_kayitlar", []) if k.get("gun") == bugun]
    gid = [k for k in bk if not k.get("sessiz")]
    sat.append(f"Bugünkü adaylar: {len(bk)} · gönderilen 📈 {len(gid)}" + (" (" + ", ".join(k["sembol"] for k in gid) + ")" if gid else "")
               + f" · sessiz {len(bk) - len(gid)}")
    acik = [p for p in d.get("g_acik", []) if not p.get("bitti")]
    bit = [p for p in d.get("g_acik", []) if p.get("bitti")]
    if acik:
        sat.append(f"Açık takip: {len(acik)}")
        for p in sorted(acik, key=lambda p: p["gun"]):
            f, x = kap(p["sembol"], bugun), kap("XU100", bugun)
            if f is None or x is None:
                sat.append(f"• {p['sembol']} (📈 {p['gun'][8:10]}.{p['gun'][5:7]}, giriş {_t(p['giris'])}): bugünkü kapanış alınamadı")
                continue
            r = (f / p["giris"] - 1) * 100
            sat.append(f"• {p['sembol']} (📈 {p['gun'][8:10]}.{p['gun'][5:7]}): {_t(p['giris'])} → {_t(f)} ({'+' if r >= 0 else ''}{_t(r, 1)}%) · "
                       f"çıkış eşiği bugün ~{_t(p['seviye_g'] * x)} TL ({'üstünde' if f / x >= p['seviye_g'] else 'ALTINDA'}) · "
                       f"{_isgunu(p['gun'], bugun)}. iş günü (en çok {TUTMA_IS_GUNU})")
    else:
        sat.append("Açık takip: yok")
    sonuc = []
    for p in bit:
        cg = p.get("cikis_gun")
        c = kap(p["sembol"], cg) if cg else None
        c = c if c is not None else p.get("cikis")
        e = xu(p["gun"], cg) if cg else None
        if c is None:
            continue
        r = (c / p["giris"] - 1) * 100
        sonuc.append((p, c, r, None if e is None else r - e - MALIYET_GIDIS_DONUS))
    son20 = [x for x in sonuc if _isgunu(x[0]["cikis_gun"], bugun) <= 20]
    if son20:
        sat.append("Kapanan (son 20 iş günü):")
        for p, c, r, net in sorted(son20, key=lambda x: x[0]["cikis_gun"]):
            sat.append(f"• {'🚪' if p.get('neden') == 'seviye' else '⌛'} {p['sembol']}: {_t(p['giris'])} → {_t(c)} ({'+' if r >= 0 else ''}{_t(r, 1)}%"
                       + (f"; piyasaya göre, maliyet dahil {'+' if net >= 0 else ''}{_t(net, 1)} puan" if net is not None else "") + ")")
    olc = sorted([x for x in sonuc if x[3] is not None], key=lambda x: x[0]["gun"])[:30]
    if olc:
        ort = float(np.mean([x[3] for x in olc]))
        sat.append(f"📏 Canlı ölçüt (ilk 30 📈): kapanan {len(olc)}/30 · işlem başına ort {'+' if ort >= 0 else ''}{_t(ort, 2)} puan · "
                   f"kazanan {sum(1 for x in olc if x[3] > 0)}/{len(olc)} · test beklentisi ~+1,0, endeksi geçen ~%21"
                   + (" · 30'a ulaşınca karar" if len(olc) < 30 else (" → SÜRER" if ort > 0 else " → hafta sonu gözden geçir")))
    else:
        sat.append("📏 Canlı ölçüt (ilk 30 📈): henüz kapanan işlem yok")
    return sat


def genc_mi(df, bugun, xu):
    """Gerçekten yeni halka arz mı: 40-251 gün geçmiş, geçmişi 2 yıllık pencerenin başından sonra başlıyor ve veri deliksiz."""
    n = len(df)
    if not (GENC_MIN <= n <= GENC_MAX) or df.index[-1].date() != bugun or xu is None:
        return False
    beklenen = int((xu.index >= df.index[0]).sum())
    return df.index[0] > xu.index[min(10, len(xu) - 1)] and n >= 0.9 * beklenen


def tara_genc(veri, bugun):
    """27 Ara: 👶 adayları (lab-n1 N1 ile aynı): kapanış > o güne kadarki en yüksek, dün değildi. Döner: (adaylar, genç hisse fiyatları)."""
    xu = veri.get("XU100")
    aday, fiyat = [], {}
    for s_, df in veri.items():
        if s_.startswith("XU") or not genc_mi(df, bugun, xu):
            continue
        C, H, V = df.Close.to_numpy(), df.High.to_numpy(), (df.Close * df.Volume).to_numpy()
        fiyat[s_] = float(C[-1])
        z = H[:-1].max()
        if not (C[-1] > z and C[-2] <= H[:-2].max()):
            continue
        degisim = (C[-1] / C[-2] - 1) * 100
        aday.append(dict(sembol=s_, fiyat=round(float(C[-1]), 4), seviye=round(float(z), 4), degisim=round(float(degisim), 2), yas=len(df),
                         likit=bool(V[-21:-1].mean() >= LIK_MIN), bozuk=bool(abs(degisim) > 11)))
    return aday, fiyat


def genc_mesaj(a, son_gun, ek=()):
    return "\n".join([f"👶 GENÇ ZİRVE · {a['sembol']} {_t(a['fiyat'])} TL (bugün %{_t(a['degisim'], 1)})\n"
            f"Yeni hisse ({a['yas']} iş günüdür borsada) işlem gördüğünden beri en yüksek fiyatını aştı: {_t(a['seviye'])} TL (ilk gün)\n"
            f"⏳ Giriş: kapanışta hâlâ {_t(a['seviye'])} üstündeyse kapanış seansında\n"
            f"🚪 Çıkış: herhangi bir gün kapanış {_t(a['seviye'])} altına inerse sat · inmezse en geç {son_gun:%d.%m} kapanışı\n"
            f"🧪 Testte (2019-26, 249 sinyal): işlem başına BIST100'den ~+3,9 puan iyi (maliyet dahil), ama kesin kanıtlanmış değil: endeksi geçen işlem "   # 1 Oca (GÖRÜNÜM, kullanıcı onayı 13:15): gerçekçi ölçü lab-m1
            f"~%38, 2026'daki 7 sinyal ort. −5,3. Oynak hisse → küçük pozisyon.", *ek])


def genc_calistir(d, veri, bugun, taranan, aday):
    """27 Ara: 17:40 👶 giriş + 🚪/⌛ çıkış. Döner: (mesajlar, çıktı satırları)."""
    mesajlar = []
    for p in d.get("y_acik", []):
        df = veri.get(p["sembol"])   # çıkış BIST100 verisine bağlı değil; hisse 1 yılını doldursa da takip sürer
        if p.get("bitti") or df is None or df.index[-1].date() != bugun:
            continue
        f = float(df.Close.iloc[-1])
        gecen = _isgunu(p["gun"], str(bugun))
        r = (f / p["giris"] - 1) * 100
        bilgi = f"(👶 {p['gun'][8:10]}.{p['gun'][5:7]}, girişten %{_t(r, 1)}"
        if f < p["seviye"]:
            mesajlar.append(f"🚪 ÇIKIŞ (sat) · {p['sembol']} {_t(f)} TL: genç zirve seviyesi {_t(p['seviye'])} altında. "
                            f"Kural: kapanışta hâlâ altındaysa SAT {bilgi}, {gecen}. gün)")
            p.update(bitti=True, cikis_gun=str(bugun), cikis=f, neden="seviye")
        elif gecen >= TUTMA_IS_GUNU:
            mesajlar.append(f"⌛ SÜRE DOLDU (sat) · {p['sembol']} {_t(f)} TL: {gecen}. iş günü. Kural: bugün kapanışta SAT {bilgi})")
            p.update(bitti=True, cikis_gun=str(bugun), cikis=f, neden="sure")
    gun_ = str(bugun)
    for a in aday:
        son = d.get("y_soguma", {}).get(a["sembol"])
        neden = ("likidite" if not a["likit"] else "veri" if a["bozuk"] else "soguma" if son and _isgunu(son, gun_) <= SOGUMA_IS_GUNU
                 else "tavan" if a["degisim"] >= TAVAN_ESIK else None)
        d.setdefault("y_kayitlar", []).append(dict(a, gun=gun_, surum=Y_SURUM, sessiz=neden is not None, eleme=neden))
        if neden is None:
            d.setdefault("y_soguma", {})[a["sembol"]] = gun_
            xu = veri.get("XU100")
            mesajlar.append(genc_mesaj(a, _son_gun(bugun), ek_satirlar(a["sembol"], a["fiyat"], veri[a["sembol"]].Close, None if xu is None else xu.Close)))
            d.setdefault("y_acik", []).append(dict(sembol=a["sembol"], gun=gun_, giris=a["fiyat"], seviye=a["seviye"], yas=a["yas"]))
    d["y_kayitlar"] = d.get("y_kayitlar", [])[-1000:]
    bk = [k for k in d["y_kayitlar"] if k["gun"] == gun_]
    return mesajlar, [f"👶 genç: taranan {taranan} hisse · aday {len(bk)} · gönderilecek {sum(not k['sessiz'] for k in bk)} · sessiz ("
                      + ", ".join(f"{k['sembol']}:{k['eleme']}" for k in bk if k["sessiz"]) + ")"]


def genc_rapor(d, bugun, kap, xu):
    """27 Ara (ÖLÇÜM): rapora 👶 bölümü. Canlı ölçüt (önceden yazıldı): ilk 20 👶 işleminin sonucu (piyasaya göre, maliyet dahil) ort > 0 ise sürer."""
    bk = [k for k in d.get("y_kayitlar", []) if k.get("gun") == bugun]
    gid = [k["sembol"] for k in bk if not k.get("sessiz")]
    sat = ["", f"👶 GENÇ ZİRVE ({Y_SURUM})", f"Bugünkü adaylar: {len(bk)} · gönderilen 👶 {len(gid)}" + (f" ({', '.join(gid)})" if gid else "")]
    net = []
    for p in sorted(d.get("y_acik", []), key=lambda p: p["gun"]):
        bas = f"{p['sembol']} (👶 {p['gun'][8:10]}.{p['gun'][5:7]})"
        gun_ = p.get("cikis_gun") if p.get("bitti") else bugun
        c = kap(p["sembol"], gun_)
        c = c if c is not None else p.get("cikis")
        if c is None:
            sat.append(f"• {bas}: bugünkü kapanış alınamadı")
            continue
        r = (c / p["giris"] - 1) * 100
        if not p.get("bitti"):
            sat.append(f"• {bas}: {_t(p['giris'])} → {_t(c)} ({r:+.1f}%) · seviye {_t(p['seviye'])} {'üstünde' if c >= p['seviye'] else 'ALTINDA'} · "
                       f"{_isgunu(p['gun'], bugun)}. iş günü (en çok {TUTMA_IS_GUNU})")
            continue
        e = xu(p["gun"], gun_)
        if e is not None:
            net.append(r - e - MALIYET_GIDIS_DONUS)
        if _isgunu(gun_, bugun) <= 20:
            sat.append(f"• kapandı {'🚪' if p.get('neden') == 'seviye' else '⌛'} {bas}: {_t(p['giris'])} → {_t(c)} ({r:+.1f}%)")
    net = net[:20]
    sat.append(f"📏 Canlı ölçüt (ilk 20 👶): " + (f"kapanan {len(net)}/20 · işlem başına ort {np.mean(net):+.2f} puan · kazanan {sum(x > 0 for x in net)}/{len(net)}"
               if net else "henüz kapanan işlem yok"))
    return sat


def portfoy_oku():
    try:
        return [x.split("#")[0].split()[0].strip().upper() for x in PORTFOY_DOSYA.read_text(encoding="utf-8").splitlines() if x.split("#")[0].strip()]
    except Exception:  # noqa: BLE001
        return []


def zayif_kontrol(veri, bugun, xu_g):
    """⚠️ ZAYIFA DÜŞTÜ (20 Ara): portföydeki hisselerin bugünkü 6 ay gücünün, likit hisseler içindeki sırası.
    Sıra = hissenin gücü likit hisselerin yüzde kaçından yüksek. %20 altı = en zayıf beşte bir → mesaj.
    🏔 kurallarına DOKUNMAZ. Döner: (mesajlar, satırlar, kayıt)."""
    portfoy = portfoy_oku()
    if not portfoy:
        return [], ["⚠️ zayıf kontrolü: portföy listesi boş"], []
    gg = {}
    for s_, df in veri.items():
        if s_.startswith("XU") or len(df) < 130 or df.index[-1].date() != bugun:
            continue
        C, V = df.Close.to_numpy(), (df.Close * df.Volume).to_numpy()
        if not np.isfinite(C[-1]) or not np.isfinite(C[-127]) or C[-127] <= 0:
            continue
        gg[s_] = (float((C[-1] / C[-127] - 1) * 100 - (xu_g or 0.0)), bool(np.nanmean(V[-21:-1]) >= LIK_MIN))
    likit = np.array([g for g, l in gg.values() if l])
    if len(likit) < 100:
        return [], [f"⚠️ zayıf kontrolü: likit hisse az ({len(likit)}), yapılmadı"], []
    mesajlar, satirlar, kayit = [], [], []
    for h in portfoy:
        if h not in gg:
            satirlar.append(f"{h}: bugün veri yok")
            continue
        g = gg[h][0]
        sira = float((likit < g).mean() * 100)
        kayit.append(dict(sembol=h, gun=str(bugun), gg=round(g, 1), sira=round(sira, 1)))
        satirlar.append(f"{h}: 6 ay gücü {g:+.1f} · güç sırası %{sira:.0f}")
        if sira < ZAYIF_YUZDE:
            mesajlar.append(f"⚠️ ZAYIFA DÜŞTÜ · {h} (portföyde) · 6 ay gücü {_t(g, 1)} · güç sırası %{sira:.0f} "
                            f"(likit hisselerin en zayıf beşte biri: %{ZAYIF_YUZDE:.0f} altı). Testte (lab-g1) bu durumdaki hisseyi "
                            f"tutmaya devam etmek sonraki 20 günde piyasadan ~1,9 puan geride kaldı. Bilgi; karar senin.")
    return mesajlar, satirlar, kayit


IZLE_NEDEN = {"tavan": "tavana yakın (kural: tavandaki hisse alınmaz)", "soguma": "son 20 iş günü içinde sinyal vermişti (soğuma)",
              "guclu_degil": "6 ay gücü yetmedi", "likidite": "işlem hacmi düşük", "veri": "veri sorunlu"}


def yildiz_cikis_kontrol(fiyat, bugun):
    """24 Ara (görünüm): portfoy.txt satırı 'HİSSE STOP YYYY-AA-GG' ise 17:40 fiyatı stopun altındaysa 🛡, son gün geldiyse ⌛ mesajı.
    Kural (destek ⭐): stop = alış − 2×ATR, sabit; en geç 20. iş günü; kapanış seansında sat. Döner: (mesajlar, satırlar)."""
    mesajlar, satirlar = [], []
    try:
        satirlar_ham = PORTFOY_DOSYA.read_text(encoding="utf-8").splitlines()
    except Exception:  # noqa: BLE001
        return [], ["⭐ çıkış kontrolü: portföy dosyası okunamadı"]
    for x in satirlar_ham:
        p = x.split("#")[0].split()
        if len(p) < 3:
            continue
        h = p[0].upper()
        try:
            stop = float(p[1].replace(",", "."))
            son = dt.date.fromisoformat(p[2])
        except ValueError:
            satirlar.append(f"{h}: satır okunamadı")
            continue
        f = fiyat.get(h)
        if f is None or not np.isfinite(f):
            satirlar.append(f"{h}: bugün fiyat yok")
            continue
        mesafe = (f / stop - 1) * 100
        satirlar.append(f"{h}: {_t(f)} · stop {_t(stop)} ({mesafe:+.1f}%) · son gün {son:%d.%m}")
        if f < stop:
            mesajlar.append(f"🛡 STOP ALTINDA · {h} (⭐ pozisyonu) · fiyat {_t(f)} < stop {_t(stop)}. "
                            f"Kural: kapanış hâlâ stopun altındaysa kapanış seansında SAT.")
        elif bugun >= son:
            mesajlar.append(f"⌛ SÜRE DOLDU · {h} (⭐ pozisyonu) · bugün son gün ({son:%d.%m}). Kural: kapanış seansında SAT.")
    return mesajlar, satirlar


def izle_ozeti(d, bugun):
    """21 Ara (görünüm): bugün 👀 ZİRVE İZLE / 👀📈 GÖRELİ ZİRVE İZLE gelip 17:40'ta sinyale dönüşmeyenler. Yoksa None."""
    gun = str(bugun)
    if d.get("seviye_gun") != gun:   # izleme listeleri başka güne aitse (gün içi tarama olmadıysa) özet yok
        return None
    bugunku = [k for k in d.get("kayitlar", []) + d.get("g_kayitlar", []) if k.get("gun") == gun]
    giden = {k["sembol"] for k in bugunku if not k.get("sessiz")}
    neden = {k["sembol"]: k.get("eleme") for k in bugunku if k.get("sessiz")}
    satirlar = []
    for e, liste in (("👀", d.get("izlenen", [])), ("👀📈", d.get("g_izlenen", []))):
        for s_ in liste:
            if s_ in giden:
                continue
            n = neden.get(s_)
            satirlar.append(f"{e} {s_}: " + (IZLE_NEDEN.get(n, n) if n else "kapanışa yakın fiyat şartı sağlamadı"))
    if not satirlar:
        return None
    return "👀 BUGÜN İZLENENLER · 17:40 sonucu: sinyal YOK (al değil)\n" + "\n".join(satirlar)


def ozel_gonder(metin):
    """24 Ara (GİZLİLİK, kullanıcı isteği 22:28): portföyü belli eden mesajlar yalnız kullanıcının kendi sohbetine (destek botu) gider.
    Token ve sohbet hiçbir yere yazdırılmaz. Döner: gönderildi mi."""
    token = os.environ.get("DESTEK_TELEGRAM_TOKEN", "").strip()
    sohbet = os.environ.get("DESTEK_TELEGRAM_SOHBET", "").strip()
    if not token or not sohbet:
        print("🔒 özel mesaj: destek sohbeti bilgisi tanımlı değil")
        return False
    veri = json.dumps({"chat_id": sohbet, "text": metin, "disable_web_page_preview": True}).encode("utf-8")
    for deneme in range(3):
        try:
            istek = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=veri,
                                           headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(istek, timeout=20) as yanit:
                if json.load(yanit).get("ok"):
                    return True
        except Exception as e:  # noqa: BLE001
            print(f"🔒 özel mesaj hatası: {type(e).__name__}")
        time.sleep(2 * (deneme + 1))
    return False


def giris_mesaji(a, son_gun, ek=()):
    ust = a["gg"] >= UST_GUC_ESIK
    return "\n".join([(f"{'🥇 ' if ust else ''}🏔 ZİRVE KIRILIMI · {a['sembol']} {_t(a['fiyat'])} TL (bugün %{_t(a['degisim'], 1)})\n"
            f"52 haftalık zirve {_t(a['seviye'])} aşıldı (ilk gün) · 💪 6 ay: endeksten {a['gg']:+.0f} puan\n"
            f"⏳ Giriş: kapanışta hâlâ {_t(a['seviye'])} üstündeyse kapanış seansında al (testte gün içi giriş daha kötü)\n"
            f"🚪 Çıkış: herhangi bir gün kapanış {_t(a['seviye'])} altına inerse sat · inmezse en geç {son_gun:%d.%m} kapanışı\n"
            f"🧪 Testte (2019-26, 2.520 sinyal): işlem başına BIST100'den ~+1,0 puan iyi (maliyet dahil), kesin kanıtlanmış değil; "   # 1 Oca (GÖRÜNÜM, kullanıcı onayı 13:15): gerçekçi ölçü lab-e2
            f"endeksi geçen işlem ~%31, ort. 9-10 gün. Art arda zararlar normal; kurala sadık kal."
            + (f"\n🥇 En güçlü üçte bir (6 ay ≥ +{UST_GUC_ESIK:.0f}): testte ~+1,7 puan (diğer 🏔 ~+0,7); üstünlüğü kanıtlanmadı" if ust else "")), *ek])


def genc_gecmis(veri, gun_n=300):
    """Yalnız deneme: 👶 kuralını son gun_n iş gününde bot koduyla geriye doğru çalıştırır (lab listesiyle karşılaştırmak için)."""
    xu = veri["XU100"]
    son, out = {}, []
    for g in xu.index[-gun_n:]:
        kes = {s_: df.loc[:g] for s_, df in veri.items() if (s_ == "XU100" or df.index[0] > xu.index[10]) and df.index[0] <= g}
        aday, f = tara_genc(kes, g.date())
        for a in aday:
            if a["likit"] and not a["bozuk"] and a["degisim"] < TAVAN_ESIK and not (a["sembol"] in son and _isgunu(son[a["sembol"]], str(g.date())) <= SOGUMA_IS_GUNU):
                son[a["sembol"]] = str(g.date())
                out.append((str(g.date()), a))
    return out, sorted(f)


VERI_YOK_SAAT = (17, 50)   # 1 Oca: bu saatten sonra hâlâ hiç veri yoksa kullanıcı uyarılır (kapanış seansından önce yetişsin)


def veri_yok_uyar(d, bugun, simdi, sayi, gonder):
    """1 Oca 2027 (HATA DÜZELTMESİ, kullanıcı onayı 17:25): hisselerin bugünkü fiyatı hiç gelmezse tarama sessizce atlanıyordu.
    Yalnız kullanıcıya, günde bir kez; tatilde ve hafta sonu gönderilmez. Tarama yapılmış SAYILMAZ, sonraki turlar denemeye devam eder."""
    if (gonder is None or sayi >= 50 or (simdi.hour, simdi.minute) < VERI_YOK_SAAT or _isgunu(str(bugun), str(bugun + dt.timedelta(days=1))) == 0
            or d.get("veri_yok_uyari") == str(bugun)):
        return False
    if not ozel_gonder("⚠️ VERİ EKSİK: bugün hisse fiyatları alınamadı. 🚪 / ⌛ / 🛡 çıkış kontrolleri ve 🏔 / 📈 / 👶 taraması YAPILAMADI. "
                       "Elindeki hisselerin çıkış seviyelerini kapanıştan önce kendin kontrol et ya da Claude'a sor. Veri gelirse normal mesajlar ayrıca gelir."):
        gonder("⚠️ Bot: bir bilgi mesajı iletilemedi, kayıtlara bakılmalı.")   # gruba portföy bilgisi YAZILMAZ
    d["veri_yok_uyari"] = str(bugun)
    yaz(d)
    return True


def calistir(gonder=None, simdi=None, deneme=False):
    bas_ = time.monotonic()
    simdi = simdi or dt.datetime.now(TR)
    bugun = simdi.date()
    d = oku()
    if not deneme and d.get("son_tarama") == str(bugun):
        return "bugün yapıldı"
    semboller = open("hisseler.txt", encoding="utf-8").read().split()
    veri = indir(semboller + ["XU100"])
    uyari = None
    if not deneme:
        takip = {p["sembol"] for k in ("acik", "g_acik", "y_acik") for p in d.get(k, []) if not p.get("bitti")}
        eksik = eksik_tamamla(veri, bugun, {"XU100"} | takip | set(portfoy_oku()))
        try:   # veri indirme uzun sürebilir: saat, indirme bittikten sonraki saattir
            veri_yok_uyar(d, bugun, simdi + dt.timedelta(seconds=time.monotonic() - bas_),
                          sum(1 for s, df in veri.items() if s != "XU100" and df.index[-1].date() == bugun), gonder)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ veri yok uyarısı hata: {e!r}")
        if "XU100" in eksik and (simdi.hour, simdi.minute) < SON_DENEME:
            return f"⏳ BIST100'ün bugünkü verisi yok ({simdi:%H:%M}); tarama YAPILDI SAYILMADI, sonraki turda yeniden denenecek"
        if eksik:   # yalnız kullanıcıya: sessizce atlanmasın
            uyari = ("⚠️ VERİ EKSİK: " + ", ".join("BIST100" if s == "XU100" else s for s in eksik) + " için bugünkü fiyat alınamadı. "
                     + ("📈 (göreli zirve) giriş ve çıkış kontrolü YAPILAMADI. " if "XU100" in eksik else "")
                     + "Bu hisselerin çıkış seviyelerini kapanıştan önce kendin kontrol et ya da Claude'a sor.")
    aday, fiyat, xu_g = tara(veri, bugun)
    g_aday, gfiyat = [], {}
    if GENC_SINYAL:   # 27 Ara: 👶; hata 🏔'yi etkilemez
        try:
            g_aday, gfiyat = tara_genc(veri, bugun)
        except Exception as e:  # noqa: BLE001
            print(f"👶 genç tarama hata: {e!r}")
    cikti = [f"🏔 zirve taraması {simdi:%Y-%m-%d %H:%M} · veri {len(veri)} hisse · bugün fiyatı olan {len(fiyat)} · aday {len(aday)}"]
    if deneme and GENC_SINYAL and "XU100" in veri:   # 27 Ara: 👶 geçmiş denetimi
        try:
            gl, gh = genc_gecmis(veri)
            cikti.append(f"👶 son 300 iş gününde bot kuralıyla {len(gl)} sinyal: " + ", ".join(f"{a['sembol']} {g}" for g, a in gl))
            cikti.append(f"👶 şu an taranan genç hisse ({len(gh)}): " + " ".join(gh))
            yk = sorted(((veri[h].Close.iloc[-1] / veri[h].High.iloc[:-1].max() - 1) * 100, h) for h in gh)[::-1]
            cikti.append("👶 zirvesine en yakın: " + ", ".join(f"{h} %{x:+.1f}" for x, h in yk[:8]))
            if gl:
                cikti += ["👶 örnek mesaj:", genc_mesaj(gl[-1][1], _son_gun(gl[-1][0]))]
        except Exception as e:  # noqa: BLE001
            cikti.append(f"👶 deneme hata: {e!r}")
    if len(fiyat) < 50:
        cikti.append("⚠️ bugünkü veri yetersiz; tarama yapılmadı")
        if deneme and ZAYIF_UYARI:   # 20 Ara: hafta sonu denemesi → zayıf kontrolü son işlem gününün verisiyle
            try:
                son = max(df.index[-1].date() for df in veri.values())
                _, _, xu_s = tara(veri, son)
                zm, zs, _ = zayif_kontrol(veri, son, xu_s)
                cikti += [f"⚠️ zayıf kontrolü (deneme, {son}): " + " · ".join(zs), *zm]
                if GORELI_SINYAL:
                    ga, gx = tara_goreli(veri, son, xu_s)
                    cikti.append(f"📈 göreli adaylar (deneme, {son}): " + (", ".join(f"{a['sembol']} gg {a['gg']:+.0f}{' likit' if a['likit'] else ''}" for a in ga) or "—"))
                    gs = [a for a in ga if a["likit"] and not a["bozuk"] and a["gg"] >= GG_ESIK and a["degisim"] < TAVAN_ESIK]
                    if gs:
                        son_gun = _son_gun(son)
                        cikti += ["Örnek mesaj:", goreli_mesaj(gs[0], son_gun, gx)]
            except Exception as e:  # noqa: BLE001
                cikti.append(f"⚠️ zayıf kontrolü hata: {e!r}")
        return "\n".join(cikti)
    if deneme:   # doğrulama: zirveye en yakınlar ve son 20 günde kural kaç sinyal verirdi
        yakin = []
        for s_, d_ in veri.items():
            if s_.startswith("XU") or len(d_) < 255 or d_.index[-1].date() != bugun:
                continue
            z_ = d_.High.to_numpy()[-253:-1].max()
            yakin.append((d_.Close.iloc[-1] / z_ - 1) * 100)
            yakin[-1] = (yakin[-1], s_)
        yakin.sort(reverse=True)
        cikti.append("En yakın 8 (fiyat / önceki 252 gün zirvesi): " + ", ".join(f"{n} {v:+.1f}%" for v, n in yakin[:8]))
        if yakin:   # 📋/KAP satırlarını gerçek veriyle dene (en yakın hisse)
            n0 = yakin[0][1]
            cikti.append(f"Ek satır denemesi ({n0}): " + " | ".join(ek_satirlar(n0, fiyat.get(n0), veri[n0].Close, veri["XU100"].Close if "XU100" in veri else None) or ["(boş)"]))
        say = []
        for k in range(1, 21):
            n = 0
            for s_, d_ in veri.items():
                if s_.startswith("XU") or len(d_) < 255 + k:
                    continue
                C_, H_, V_ = d_.Close.to_numpy()[:-k], d_.High.to_numpy()[:-k], (d_.Close * d_.Volume).to_numpy()[:-k]
                if C_[-1] > H_[-253:-1].max() and C_[-2] <= H_[-254:-2].max() and V_[-21:-1].mean() >= LIK_MIN:
                    n += 1
            say.append(n)
        cikti.append("Son 20 gün (dünden geriye) günlük ham 🏔 sayısı (likit, 💪/soğuma öncesi): " + " ".join(map(str, say))
                     + f" · ort {np.mean(say):.1f}")
    mesajlar = []
    ozel = [uyari] if uyari else []   # 24 Ara: portföyü belli eden mesajlar (⚠️ / ⭐ 🛡 ⌛) → gruba DEĞİL, ozel_gonder ile kullanıcıya
    # 🚪 çıkış / ⌛ süre
    for p in d.get("acik", []):
        if p.get("bitti"):
            continue
        f = fiyat.get(p["sembol"])
        if f is None:
            continue
        gecen = _isgunu(p["gun"], str(bugun))
        r = (f / p["giris"] - 1) * 100
        if f < p["seviye"]:
            mesajlar.append(f"🚪 ÇIKIŞ · {p['sembol']} {_t(f)} TL: zirve seviyesi {_t(p['seviye'])} altında. "
                            f"Kural: kapanışta hâlâ altındaysa SAT (🏔 {p['gun'][8:10]}.{p['gun'][5:7]}, girişten %{_t(r, 1)}, {gecen}. gün)")
            p.update(bitti=True, cikis_gun=str(bugun), cikis=f, neden="seviye")
        elif gecen >= TUTMA_IS_GUNU:
            mesajlar.append(f"⌛ SÜRE DOLDU · {p['sembol']} {_t(f)} TL: {gecen}. iş günü. Kural: bugün kapanışta SAT "
                            f"(🏔 {p['gun'][8:10]}.{p['gun'][5:7]}, girişten %{_t(r, 1)})")
            p.update(bitti=True, cikis_gun=str(bugun), cikis=f, neden="sure")
    # 🏔 giriş
    yeni = []
    for a in sorted(aday, key=lambda a: -a["gg"]):
        son = d.get("soguma", {}).get(a["sembol"])
        neden = None
        if not a["likit"]:
            neden = "likidite"
        elif a["bozuk"]:
            neden = "veri"
        elif son and _isgunu(son, str(bugun)) <= SOGUMA_IS_GUNU:
            neden = "soguma"
        elif a["degisim"] >= TAVAN_ESIK:
            neden = "tavan"
        elif a["gg"] < GG_ESIK:
            neden = "guclu_degil"
        kay = dict(a, gun=str(bugun), surum=KURAL_SURUMU, sessiz=neden is not None, eleme=neden)
        d.setdefault("kayitlar", []).append(kay)
        if neden in (None, "tavan", "guclu_degil"):
            d.setdefault("soguma", {})[a["sembol"]] = str(bugun)
        if neden is None:
            yeni.append(a)
    for a in yeni[:MAX_MESAJ]:
        son_gun = _son_gun(bugun)
        df_ = veri.get(a["sembol"])
        xu_ = veri.get("XU100")
        ek = ek_satirlar(a["sembol"], a["fiyat"], None if df_ is None else df_.Close, None if xu_ is None else xu_.Close,
                          geri_alim=True)   # 27 Ara: 🟢 geri alım satırı yalnız 🏔 mesajında
        mesajlar.append(giris_mesaji(a, son_gun, ek))
        d.setdefault("acik", []).append(dict(sembol=a["sembol"], gun=str(bugun), giris=a["fiyat"], seviye=a["seviye"], gg=a["gg"]))
    if len(yeni) > MAX_MESAJ:
        mesajlar.append("🏔 Ayrıca (mesaj sınırı): " + ", ".join(f"{a['sembol']} {_t(a['fiyat'])}" for a in yeni[MAX_MESAJ:]))
    if GORELI_SINYAL:   # 20 Ara: 📈 ayrı bölüm; hata 🏔'yi etkilemez
        try:
            gm, gc = goreli_calistir(d, veri, bugun, xu_g, fiyat)
            mesajlar += gm
            cikti += gc
        except Exception as e:  # noqa: BLE001
            cikti.append(f"📈 göreli hata: {e!r}")
    if GENC_SINYAL:   # 27 Ara: 👶 ayrı bölüm; hata 🏔'yi etkilemez
        try:
            ym_, yc_ = genc_calistir(d, veri, bugun, len(gfiyat), g_aday)
            mesajlar += ym_
            cikti += yc_
        except Exception as e:  # noqa: BLE001
            cikti.append(f"👶 genç hata: {e!r}")
    if ZAYIF_UYARI:   # 20 Ara: ayrı bölüm; hata 🏔'yi etkilemez
        try:
            zm, zs, zk = zayif_kontrol(veri, bugun, xu_g)
            ozel += zm
            cikti.append("⚠️ zayıf kontrolü (portföy): " + (" · ".join(zs) if zs else "—"))
            d.setdefault("zayif", []).extend(zk)
            d["zayif"] = d["zayif"][-500:]
        except Exception as e:  # noqa: BLE001
            cikti.append(f"⚠️ zayıf kontrolü hata: {e!r}")
    if YILDIZ_CIKIS:   # 24 Ara: ayrı bölüm; hata 🏔'yi etkilemez
        try:
            ym, ys = yildiz_cikis_kontrol({**fiyat, **gfiyat}, bugun)   # 27 Ara: 1 yıldan yeni ⭐ hisseler de kontrol edilsin
            ozel += ym
            cikti.append("⭐ çıkış kontrolü (portföy): " + (" · ".join(ys) if ys else "—"))
        except Exception as e:  # noqa: BLE001
            cikti.append(f"⭐ çıkış kontrolü hata: {e!r}")
    if IZLE_OZET:   # 21 Ara: ayrı bölüm; hata 🏔'yi etkilemez
        try:
            om = izle_ozeti(d, bugun)
            if om:
                mesajlar.append(om)
        except Exception as e:  # noqa: BLE001
            cikti.append(f"👀 izleme özeti hata: {e!r}")
    elenen = [k for k in d["kayitlar"] if k["gun"] == str(bugun) and k["sessiz"]]
    cikti.append(f"gönderilecek 🏔 {min(len(yeni), MAX_MESAJ)} · sessiz {len(elenen)} ("
                 + ", ".join(f"{k['sembol']}:{k['eleme']}" for k in elenen[:30]) + ")")
    cikti += ["", *mesajlar] if mesajlar else ["(bugün mesaj yok)"]
    if ozel:
        cikti += ["🔒 yalnız kullanıcıya:", *ozel]
    if not deneme:
        if gonder and ozel:
            giden = 0
            for m in ozel:
                giden += bool(ozel_gonder(m))
                time.sleep(0.6)
            if giden < len(ozel):   # gruba yalnız genel uyarı: hisse adı / portföy bilgisi YAZILMAZ
                gonder("⚠️ Bot: bir bilgi mesajı iletilemedi, kayıtlara bakılmalı.")
            cikti.append(f"🔒 özel mesaj: {giden}/{len(ozel)} gönderildi")
        for m in mesajlar:
            if gonder:
                gonder(m)
                time.sleep(0.6)
        d["son_tarama"] = str(bugun)
        d["kayitlar"] = d["kayitlar"][-3000:]
        yaz(d)
    return "\n".join(cikti)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ozel-deneme":   # tek deneme mesajı, yalnız kullanıcının sohbetine
        sys.exit(0 if ozel_gonder("🔒 Deneme: portföy mesajların (⚠️ zayıfa düştü, 🛡 stop altında, ⌛ süre doldu) artık buraya gelecek. Gruba gitmeyecek.") else 1)
    if len(sys.argv) > 1 and sys.argv[1] == "deneme":
        metin = calistir(deneme=True)
        print(metin)
        Path("raporlar").mkdir(exist_ok=True)
        Path("raporlar/zirve_deneme.txt").write_text(metin + "\n", encoding="utf-8")
