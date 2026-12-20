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
ZAYIF_UYARI = True    # 20 Ara (GÖRÜNÜM/BİLGİ, kullanıcı onayı 16 Ara): portföydeki hisse güç sırasında en zayıf beşte bire düşerse ⚠️ mesajı.
ZAYIF_YUZDE = 20.0    # lab-g1 (16 Ara, GEÇTİ): güçlüyken alınıp en zayıf beşte bire düşen hisse sonraki 20 günde −1,85 puan (t −4,8).
PORTFOY_DOSYA = Path("portfoy.txt")   # Claude her akşam ekran görüntülerinden günceller; bir satıra bir hisse, # sonrası not.
UST_GUC_ESIK = 79.0   # 13 Ara (GÖRÜNÜM): 🥇 = 💪 🏔 içinde 6 ay gücü (BIST100'e göre) ≥ 79 (lab-z5 H1 + lab-z5 ek). Mesaj sayısı/kuralı değişmez.


def _t(x, b=2):
    return f"{x:,.{b}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _isgunu(a, b):
    return int(np.busday_count(a, b))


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


def ek_satirlar(sembol, fiyat, kapanis=None, xu_kapanis=None):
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
        k, _ = kap_bilgi.bilgi(sembol, kapanis, xu_kapanis)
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
    d["seviyeler"], d["seviye_gun"], d["izlenen"] = sev, str(bugun), []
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
    return f"👀 izle: {', '.join(gonderilen) or '—'}"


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
    if veri is None and (acik or bit):
        try:
            veri = indir(sorted({p["sembol"] for p in acik + bit} | {"XU100"}))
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
                   f"(piyasaya göre, maliyet dahil) · kazanan {kaz}/{len(olc)} · test beklentisi ~+2,2, kazanan ~%30"
                   + (" · 30'a ulaşınca karar" if len(olc) < 30 else (" → SÜRER" if ort > 0 else " → hafta sonu gözden geçir")))
    else:
        sat.append("📏 Canlı ölçüt (ilk 30 💪 🏔): henüz kapanan işlem yok")
    # 13 Ara (ÖLÇÜM, karar vermez): aynı ilk 30 içinde 🥇 / diğer. Ön kayıt: 30 dolunca 🥇 ort > diğer ort ise 🥇 işareti sürer.
    if olc:
        u = [x[3] for x in olc if (x[0].get("gg") or 0) >= UST_GUC_ESIK]
        o = [x[3] for x in olc if (x[0].get("gg") or 0) < UST_GUC_ESIK]
        f = lambda xs: (f"{'+' if np.mean(xs) >= 0 else ''}{_t(float(np.mean(xs)), 2)}" if xs else "—")
        sat.append(f"🥇 ayrımı (aynı 30 içinde): 🥇 🏔 {len(u)} işlem ort {f(u)} · diğer 💪 🏔 {len(o)} işlem ort {f(o)} "
                   f"(test: 🥇 ~+4,1 / diğer ~+1,3)")
    return sat


def portfoy_oku():
    try:
        return [x.split("#")[0].strip().upper() for x in PORTFOY_DOSYA.read_text(encoding="utf-8").splitlines() if x.split("#")[0].strip()]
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


def giris_mesaji(a, son_gun, ek=()):
    ust = a["gg"] >= UST_GUC_ESIK
    return "\n".join([(f"{'🥇 ' if ust else ''}🏔 ZİRVE KIRILIMI · {a['sembol']} {_t(a['fiyat'])} TL (bugün %{_t(a['degisim'], 1)})\n"
            f"52 haftalık zirve {_t(a['seviye'])} aşıldı (ilk gün) · 💪 6 ay: endeksten {a['gg']:+.0f} puan\n"
            f"⏳ Giriş: kapanışta hâlâ {_t(a['seviye'])} üstündeyse kapanış seansında al (testte gün içi giriş daha kötü)\n"
            f"🚪 Çıkış: herhangi bir gün kapanış {_t(a['seviye'])} altına inerse sat · inmezse en geç {son_gun:%d.%m} kapanışı\n"
            f"🧪 Testte (2019-26, ~5.000 sinyal): işlem başına ~+2,2 puan (piyasaya göre, maliyet dahil); "
            f"kazanan ~%30, ort. 9-10 gün. Art arda zararlar normal; kurala sadık kal."
            + (f"\n🥇 En güçlü üçte bir (6 ay ≥ +{UST_GUC_ESIK:.0f}): testte işlem başına ~+4,1 puan (diğer 🏔 ~+1,3); öncelik bunda" if ust else "")), *ek])


def calistir(gonder=None, simdi=None, deneme=False):
    simdi = simdi or dt.datetime.now(TR)
    bugun = simdi.date()
    d = oku()
    if not deneme and d.get("son_tarama") == str(bugun):
        return "bugün yapıldı"
    semboller = open("hisseler.txt", encoding="utf-8").read().split()
    veri = indir(semboller + ["XU100"])
    aday, fiyat, xu_g = tara(veri, bugun)
    cikti = [f"🏔 zirve taraması {simdi:%Y-%m-%d %H:%M} · veri {len(veri)} hisse · bugün fiyatı olan {len(fiyat)} · aday {len(aday)}"]
    if len(fiyat) < 50:
        cikti.append("⚠️ bugünkü veri yetersiz; tarama yapılmadı")
        if deneme and ZAYIF_UYARI:   # 20 Ara: hafta sonu denemesi → zayıf kontrolü son işlem gününün verisiyle
            try:
                son = max(df.index[-1].date() for df in veri.values())
                _, _, xu_s = tara(veri, son)
                zm, zs, _ = zayif_kontrol(veri, son, xu_s)
                cikti += [f"⚠️ zayıf kontrolü (deneme, {son}): " + " · ".join(zs), *zm]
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
        son_gun = np.busday_offset(str(bugun), TUTMA_IS_GUNU, roll="forward").item()
        df_ = veri.get(a["sembol"])
        xu_ = veri.get("XU100")
        ek = ek_satirlar(a["sembol"], a["fiyat"], None if df_ is None else df_.Close, None if xu_ is None else xu_.Close)
        mesajlar.append(giris_mesaji(a, son_gun, ek))
        d.setdefault("acik", []).append(dict(sembol=a["sembol"], gun=str(bugun), giris=a["fiyat"], seviye=a["seviye"], gg=a["gg"]))
    if len(yeni) > MAX_MESAJ:
        mesajlar.append("🏔 Ayrıca (mesaj sınırı): " + ", ".join(f"{a['sembol']} {_t(a['fiyat'])}" for a in yeni[MAX_MESAJ:]))
    if ZAYIF_UYARI:   # 20 Ara: ayrı bölüm; hata 🏔'yi etkilemez
        try:
            zm, zs, zk = zayif_kontrol(veri, bugun, xu_g)
            mesajlar += zm
            cikti.append("⚠️ zayıf kontrolü (portföy): " + (" · ".join(zs) if zs else "—"))
            d.setdefault("zayif", []).extend(zk)
            d["zayif"] = d["zayif"][-500:]
        except Exception as e:  # noqa: BLE001
            cikti.append(f"⚠️ zayıf kontrolü hata: {e!r}")
    elenen = [k for k in d["kayitlar"] if k["gun"] == str(bugun) and k["sessiz"]]
    cikti.append(f"gönderilecek 🏔 {min(len(yeni), MAX_MESAJ)} · sessiz {len(elenen)} ("
                 + ", ".join(f"{k['sembol']}:{k['eleme']}" for k in elenen[:30]) + ")")
    cikti += ["", *mesajlar] if mesajlar else ["(bugün mesaj yok)"]
    if not deneme:
        for m in mesajlar:
            if gonder:
                gonder(m)
                time.sleep(0.6)
        d["son_tarama"] = str(bugun)
        d["kayitlar"] = d["kayitlar"][-3000:]
        yaz(d)
    return "\n".join(cikti)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "deneme":
        metin = calistir(deneme=True)
        print(metin)
        Path("raporlar").mkdir(exist_ok=True)
        Path("raporlar/zirve_deneme.txt").write_text(metin + "\n", encoding="utf-8")
