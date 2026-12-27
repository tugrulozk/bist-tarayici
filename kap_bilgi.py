# -*- coding: utf-8 -*-
"""
📰 KAP bilgi modülü (kap1, 29 Kasım 2026) — kırılım ve destek botlarının ORTAK modülü.

Sinyal çıkan hisse için son günlerin KAP bildirimlerinden kısa BİLGİ satırları üretir (filtre değil):
  ⚠️ kötü haber  : son 14 günde bir KAP haberi ve tepki günü endekse göre ≤ −%3
                    (KAP laboratuvarı: sert olumsuz tepkili haberlerden sonra düşüş 5-10 gün sürdü)
  📉 bedelli     : son 30 günde bedelli sermaye artırımı bildirimi (lab: sonraki 10 günde ort. −2,7 puan)
  ⚡ devre kesici: son 30 günde kaç kez (lab: bu hisselerde sinyaller belirgin daha zayıf)
  📊 bilanço     : son 30 günde açıklandıysa tarih + tepki
  🟢 geri alım   : son 5 günde şirket kendi payını geri aldı (lab: sonraki 10 günde ort. +1,2 puan); 27 Ara: yalnız 🏔 mesajında yazılır
  📰 diğer       : son 7 günün yeni iş / ihale / varlık edinimi / özel durum başlıkları (en fazla 2)

Veri: KAP'ın sitesinin kullandığı sorgu (tek sorguda bir günün tüm bildirimleri). Ek kütüphane gerekmez.
Önbellek: son 35 gün; bugün 5 dakikada bir, geçmiş günler bir kez (gün bitmeden çekildiyse bir kez daha) çekilir.
Her şey hata korumalı: KAP'a ulaşılamazsa boş döner, bot etkilenmez.
"""
import datetime as dt
import json
import re
import threading
import time
import urllib.request

KAP_URL = "https://www.kap.org.tr/tr/api/disclosure/members/byCriteria"
_BASLIK = {
    "Origin": "https://www.kap.org.tr",
    "Referer": "https://www.kap.org.tr/tr/bildirim-sorgu",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
    "Content-Type": "application/json",
}
GUN_SAYI = 35            # önbellekteki gün sayısı
YENILE_SN = 300          # bugünün bildirimleri bu sıklıkla yenilenir
SURE_ILK = 90            # ilk yüklemede en fazla bu kadar saniye harcanır (kalan günler sonraki çağrılarda)
SURE_SONRA = 20
KOTU_ESIK = -3.0         # tepki günü hisse − BIST100 (puan)
KAPANIS_SAATI = 18

_GUNLER = {}             # tarih -> (çekilme zamanı, [olay...])
_SON_HATA = {"t": 0.0}
_KILIT = threading.RLock()     # kırılım botu hisseleri paralel tarar: önbelleğe aynı anda tek kol dokunsun


def _tr_simdi():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=3)


def _kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def tur_bul(konu, ozet):
    """laboratuvar_kap.py ile aynı sınıflama (kısaltılmış)."""
    k, o = _kucuk(konu), _kucuk(ozet)
    ko = k + " | " + o
    if "fon" in k and "finansal rapor" in k:
        return "diger"
    if k.startswith("finansal rapor"):
        return "bilanco"
    if "devre kesici" in k:
        return "devre_kesici"
    if "pazar değişikliği" in k:
        return "yakin_izleme" if "yakın izleme" in o else "diger"
    if any(t in ko for t in ("brüt takas", "tek fiyat", "kredili işlem", "açığa satış yasa", "emir paketi", "tedbir")):
        return "tedbir"
    if "olağan dışı fiyat" in k or "olağandışı fiyat" in k:
        return "olagandisi"
    if "geri alın" in k or "geri alım" in k:
        return "geri_alim_bitti" if any(t in o for t in ("sonlandır", "tamamlan", "bitiş")) else "geri_alim"
    if "pay alım satım bildirimi" in k:
        return "iceriden"
    if "yeni iş ilişkisi" in k:
        return "yeni_is"
    if "ihale süreci" in k:
        return "ihale"
    if "sermaye artırımı" in k:
        if "bedelsiz" in o or "iç kaynak" in o:
            return "bedelsiz"
        if "tahsisli" in o:
            return "tahsisli"
        if "bedelli" in o or "rüçhan" in o:
            return "bedelli"
        return "sermaye_diger"
    if "haber ve söylenti" in k:
        return "haber_soylenti"
    if "finansal duran varlık" in k or "maddi duran varlık" in k:
        return "varlik_edinimi"
    if "birleşme" in ko:
        return "birlesme"
    if "özel durum açıklaması" in k:
        return "ozel_durum"
    return "diger"


KOD_RE = re.compile(r"\b([A-Z0-9]{3,6})\.E\b")
KISA_AD = {"bilanco": "Bilanço", "yeni_is": "Yeni iş ilişkisi", "ihale": "İhale", "varlik_edinimi": "Varlık edinimi",
           "ozel_durum": "Özel durum", "bedelli": "Bedelli sermaye artırımı", "tahsisli": "Tahsisli sermaye artırımı",
           "bedelsiz": "Bedelsiz", "haber_soylenti": "Haber/söylenti açıklaması", "iceriden": "İçeriden pay alım-satımı",
           "birlesme": "Birleşme", "tedbir": "Borsa tedbiri", "yakin_izleme": "Yakın İzleme Pazarı", "sermaye_diger": "Sermaye işlemi",
           "geri_alim": "Pay geri alımı", "geri_alim_bitti": "Geri alım programı bitti", "olagandisi": "Olağandışı fiyat hareketi"}


def _gun_cek(gun):
    govde = {"fromDate": str(gun), "toDate": str(gun), "memberType": "", "mkkMemberOidList": [], "inactiveMkkMemberOidList": [],
             "disclosureClass": "", "subjectList": [], "isLate": "", "mainSector": "", "sector": "", "subSector": "", "marketOid": "",
             "index": "", "bdkReview": "", "bdkMemberOidList": [], "year": "", "term": "", "ruleType": "", "period": "",
             "fromSrc": False, "srcCategory": "", "disclosureIndexList": []}
    istek = urllib.request.Request(KAP_URL, data=json.dumps(govde).encode(), headers=_BASLIK, method="POST")
    with urllib.request.urlopen(istek, timeout=25) as y:
        return ayikla(json.load(y) or [])


def ayikla(satirlar):
    """KAP satırlarından sınıflanmış olaylar."""
    olaylar = []
    for x in satirlar:
        konu, ozet = x.get("subject") or "", (x.get("summary") or "").strip()
        tur = tur_bul(konu, ozet)
        if tur == "diger":
            continue
        try:
            zaman = dt.datetime.strptime((x.get("publishDate") or "")[:19], "%d.%m.%Y %H:%M:%S")
        except ValueError:
            continue
        kodlar = [c.strip().upper() for c in re.split(r"[,;\s]+", x.get("stockCodes") or "") if c.strip()] or KOD_RE.findall(ozet)
        for c in dict.fromkeys(kodlar):
            olaylar.append(dict(zaman=zaman, hisse=c, tur=tur, konu=konu[:60], ozet=ozet[:80]))
    return olaylar


def _guncelle(butce):
    """Eksik ya da bayat günleri sırayla çeker; bütçe (sn) dolunca bırakır."""
    if time.time() - _SON_HATA["t"] < 120:          # KAP az önce hata verdiyse 2 dk dinlen
        return
    simdi = _tr_simdi()
    bugun = simdi.date()
    t0 = time.time()
    for i in range(GUN_SAYI + 1):
        gun = bugun - dt.timedelta(days=i)
        kayit = _GUNLER.get(gun)
        if kayit is not None:
            cekildi = kayit[0]                                   # İstanbul saatiyle çekilme anı
            if gun == bugun and (simdi - cekildi).total_seconds() < YENILE_SN:
                continue
            if gun < bugun and cekildi >= dt.datetime.combine(gun + dt.timedelta(days=1), dt.time(0, 0)):
                continue                                         # gün bittikten sonra çekilmiş: tamam
        if time.time() - t0 > butce:
            break
        try:
            _GUNLER[gun] = (_tr_simdi(), _gun_cek(gun))
        except Exception as e:  # noqa: BLE001
            print(f"KAP alınamadı ({gun}): {type(e).__name__}")
            _SON_HATA["t"] = time.time()
            break
        time.sleep(0.2)
    for g in [g for g in _GUNLER if g < bugun - dt.timedelta(days=GUN_SAYI + 2)]:
        _GUNLER.pop(g, None)


def _tepki(zaman, kap_h, kap_x, bugun):
    """Haberin tepki günü getirisi (hisse − BIST100, puan). Tepki günü bugünden önce bitmemişse None.
    kap_h / kap_x: tamamlanmış günlerin kapanış serileri (index: tarih)."""
    try:
        gunler = [d.date() if hasattr(d, "date") else d for d in kap_h.index]
        hedef = zaman.date() if zaman.hour < KAPANIS_SAATI else zaman.date() + dt.timedelta(days=1)
        r = next((i for i, d in enumerate(gunler) if d >= hedef), None)
        if r is None or r == 0 or gunler[r] >= bugun:
            return None
        th = (float(kap_h.iloc[r]) / float(kap_h.iloc[r - 1]) - 1) * 100
        tx = 0.0
        if kap_x is not None:
            xg = {(d.date() if hasattr(d, "date") else d): float(v) for d, v in kap_x.items()}
            gr, gp = gunler[r], gunler[r - 1]
            if gr in xg and gp in xg:
                tx = (xg[gr] / xg[gp] - 1) * 100
        return th - tx
    except Exception:  # noqa: BLE001
        return None


def _tarihli(seri):
    """Kapanış serisinin index'ini saat diliminden arındırılmış tarihe çevirir."""
    if seri is None:
        return None
    s = seri.dropna().copy()
    idx = s.index
    try:
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_localize(None)
        s.index = idx.normalize()
    except Exception:  # noqa: BLE001
        pass
    return s


def _gg(z):
    return f"{z:%d.%m}"


def _t(x, n=1):
    return f"{x:+.{n}f}".replace(".", ",").replace("-", "−")


def bilgi(sembol, kapanis=None, xu_kapanis=None, simdi=None, geri_alim_goster=False):
    """(satırlar, kayıt) döner. kapanis / xu_kapanis: hisse ve BIST100 günlük kapanış serileri (bugün dahil olabilir).
    geri_alim_goster (27 Ara, kullanıcı kararı 20:51): 🟢 geri alım satırı yalnız 🏔 mesajında yazılır (lab-ga1: 🏔 VAR +6,32 n 46;
    ⭐ VAR −0,84 / YOK +2,40). Kayıt (kap_geri5) her durumda tutulur.
    Hata olursa ([], {"kap_ok": False})."""
    try:
        with _KILIT:
            ilk = not _GUNLER
            _guncelle(SURE_ILK if ilk else SURE_SONRA)
            simdi = simdi or _tr_simdi()
            bugun = simdi.date()
            if not _GUNLER:
                return [], {"kap_ok": False}
            ol = [o for g, (_, lst) in list(_GUNLER.items()) for o in lst if o["hisse"] == sembol and o["zaman"] <= simdi]
        ol.sort(key=lambda o: o["zaman"], reverse=True)
        kh = _tarihli(kapanis)
        kx = _tarihli(xu_kapanis)
        if kh is not None:
            kh = kh[[d.date() < bugun for d in kh.index]]
        if kx is not None:
            kx = kx[[d.date() < bugun for d in kx.index]]

        def gun_once(o):
            return (simdi - o["zaman"]).total_seconds() / 86400

        satirlar, kayit = [], {"kap_ok": True}
        # ⚠️ kötü haber (devre kesici / olağandışı hareket hariç; tepki bilinen)
        kotu = None
        for o in ol:
            if gun_once(o) > 14 or o["tur"] in ("devre_kesici", "olagandisi", "geri_alim"):
                continue
            tp = _tepki(o["zaman"], kh, kx, bugun) if kh is not None and len(kh) > 5 else None
            if tp is not None and tp <= KOTU_ESIK:
                kotu = (o, tp)
                break
        if kotu:
            o, tp = kotu
            satirlar.append(f"⚠️ Kötü haber: {_gg(o['zaman'])} {KISA_AD.get(o['tur'], o['tur'])} · tepki endekse göre %{_t(tp)} "
                            f"(testte sert olumsuz tepkili haberden sonra düşüş genelde sürdü)")
            kayit["kap_kotu"] = round(tp, 1)
        # 📉 bedelli
        b = next((o for o in ol if o["tur"] == "bedelli" and gun_once(o) <= 30), None)
        if b:
            satirlar.append(f"📉 Bedelli sermaye artırımı bildirimi {_gg(b['zaman'])} (testte sonraki 10 günde ortalama zayıf)")
            kayit["kap_bedelli"] = 1
        # ⚡ devre kesici
        dk = [o for o in ol if o["tur"] == "devre_kesici" and gun_once(o) <= 30]
        if dk:
            satirlar.append(f"⚡ Devre kesici: son 30 günde {len(dk)} kez (son {_gg(dk[0]['zaman'])}) · oynak hisse; testte bu hisselerde sinyaller daha zayıftı")
        kayit["kap_dk30"] = len(dk)
        # 📊 bilanço
        bl = next((o for o in ol if o["tur"] == "bilanco" and gun_once(o) <= 30), None)
        if bl:
            tp = _tepki(bl["zaman"], kh, kx, bugun) if kh is not None and len(kh) > 5 else None
            ek = f" · tepki endekse göre %{_t(tp)}" if tp is not None else " · tepki henüz belli değil"
            satirlar.append(f"📊 Bilanço {_gg(bl['zaman'])} açıklandı{ek}")
            kayit["kap_bil_gun"] = round(gun_once(bl), 1)
            if tp is not None:
                kayit["kap_bil_tepki"] = round(tp, 1)
        # 🟢 geri alım
        ga = [o for o in ol if o["tur"] == "geri_alim" and gun_once(o) <= 5]
        if ga:
            if geri_alim_goster:
                satirlar.append(f"🟢 Şirket kendi payını geri alıyor (son {_gg(ga[0]['zaman'])}) · testte sonraki günler ortalama olumlu")
            kayit["kap_geri5"] = 1
        # 🚫 risk başlıkları
        rk = next((o for o in ol if o["tur"] in ("yakin_izleme", "tedbir") and gun_once(o) <= 30), None)
        if rk:
            satirlar.append(f"🚫 {KISA_AD[rk['tur']]}: {_gg(rk['zaman'])} {rk['ozet'][:50]}")
            kayit["kap_risk"] = rk["tur"]
        # 📰 diğer (son 7 gün)
        diger = [o for o in ol if o["tur"] in ("yeni_is", "ihale", "varlik_edinimi", "ozel_durum", "bedelsiz", "tahsisli", "birlesme",
                                               "haber_soylenti", "iceriden") and gun_once(o) <= 7]
        if diger:
            parca = [f"{_gg(o['zaman'])} {KISA_AD.get(o['tur'], o['tur'])}" + (f" ({o['ozet'][:35]})" if o["tur"] in ("ozel_durum", "yeni_is", "ihale") and o["ozet"] else "")
                     for o in diger[:2]]
            satirlar.append("📰 KAP (7 gün): " + " · ".join(parca) + (f" · +{len(diger) - 2} daha" if len(diger) > 2 else ""))
            kayit["kap_7g"] = len(diger)
        return satirlar, kayit
    except Exception as e:  # noqa: BLE001
        print(f"KAP bilgisi üretilemedi: {sembol} ({type(e).__name__}: {str(e)[:80]})")
        return [], {"kap_ok": False}


def isindir():
    """Döngü başında çağrılabilir: önbelleği önceden doldurur (hata vermez)."""
    try:
        with _KILIT:
            _guncelle(SURE_ILK)
    except Exception:  # noqa: BLE001
        pass
