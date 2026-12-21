# -*- coding: utf-8 -*-
"""🧭 Piyasa Nabzı (iki bot için ortak modül, 28 Kasım).

Gün içinde belirli saatlerde (NABIZ_SAATLER) botun kendi odasına kısa bir piyasa özeti yollar:
    BIST100 gün içi değişimi · taranan tüm hisselerin medyan değişimi · yükselen hisse oranı ·
    hangi grup önde (büyük hisseler = BIST100 / küçük-orta hisseler = medyan) · BIST100'ün 50/200 günlük ortalamaya göre durumu.
Gün içinde liderlik el değiştirirse (fark +LIDER_ESIK'ten −LIDER_ESIK'e ya da tersine) ayrıca "🔀 liderlik değişti" mesajı gelir
(günde en fazla DEGISIM_MAX kez).

Girdileri botlar zaten her turda hesaplıyor; bu modül yalnız biçimlendirir, zamanlar ve gönderir.
Durum (hangi saatin mesajı gitti, son lider) botun durum klasöründe nabiz.json'da tutulur; zincirleme çalışmada tekrar göndermez.
Bilgi amaçlıdır: "küçükler önde" rejiminin sinyalleri iyileştirip iyileştirmediği henüz ölçülmedi.
"""
import json
import os
import time

NABIZ_SAATLER = ("11:00", "13:00", "15:00", "17:00")   # 21 Ara (kullanıcı isteği 17:32): 2 saatte bir. Önceki: 10:45, 12:00, 13:00, 14:30, 16:00, 17:30
GEC_KALMA_DK = 20       # bot o saatte çalışmıyorduysa en fazla bu kadar dakika geç gönderilir; daha geçse o saat atlanır
LIDER_ESIK = 1.0        # medyan − BIST100 farkı bu kadar puanı geçince "önde" sayılır (liderlik değişimi için)
DEGISIM_MAX = 3         # günde en fazla bu kadar "liderlik değişti" mesajı
ILK_DEGISIM = "10:45"   # bundan önce liderlik değişimi bildirilmez (açılış gürültüsü)

_REJIM = {"tarih": None, "satir": None}


def _yz(x, n=1):
    return f"{round(x, n) + 0.0:+.{n}f}".replace(".", ",")


def _dk(saat):
    s, d = saat.split(":")
    return int(s) * 60 + int(d)


def lider_metni(fark):
    """fark = medyan − BIST100 (puan)."""
    a = abs(fark)
    if a < 0.5:
        return f"⚖️ Dengeli: büyük ve küçük hisseler benzer ({_yz(fark)} puan)"
    grup = "Küçük/orta hisseler" if fark > 0 else "Büyük hisseler (BIST100)"
    kuvvet = "belirgin önde" if a >= 1.5 else "önde"
    return f"👉 {grup} {kuvvet} ({_yz(a)} puan)"


def rejim_satiri(bugun):
    """BIST100'ün son kapanışının 50 ve 200 günlük basit ortalamaya göre yeri (günde bir kez hesaplanır)."""
    if _REJIM["tarih"] == bugun:
        return _REJIM["satir"]
    satir = None
    try:
        import yfinance as yf
        d = yf.Ticker("XU100.IS").history(period="14mo", interval="1d", auto_adjust=False)
        if d is not None and len(d):
            k = d["Close"].dropna()
            k = k[[x.date() < bugun for x in k.index]]          # yalnız tamamlanmış günler
            if len(k) >= 200:
                son = float(k.iloc[-1])
                o50, o200 = float(k.iloc[-50:].mean()), float(k.iloc[-200:].mean())
                yer = lambda o: "üstünde" if son > o else "altında"
                isaret = "📈" if son > o50 and son > o200 else ("📉" if son < o50 and son < o200 else "↔️")
                satir = (f"{isaret} BIST100 (dünkü kapanış): 50 günlük ortalamanın {yer(o50)} ({_yz((son / o50 - 1) * 100)}%), "
                         f"200 günlüğün {yer(o200)} ({_yz((son / o200 - 1) * 100)}%)")
    except Exception as e:
        print(f"  nabız: BIST100 ortalamaları alınamadı ({type(e).__name__})")
    _REJIM.update(tarih=bugun, satir=satir)
    return satir


def _oku(yol, bugun_str):
    try:
        with open(yol, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("tarih") == bugun_str:
            return d
    except Exception:
        pass
    return {"tarih": bugun_str, "gonderilen": [], "lider": None, "degisim": 0}


def _yaz(yol, d):
    try:
        os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except Exception as e:
        print(f"  nabız durumu yazılamadı ({type(e).__name__})")


def nabiz_isle(durum_klasoru, simdi, endeks, medyan, genislik, gonder):
    """Her tarama turunda çağrılır. endeks/medyan: dünkü kapanışa göre % (gün içi), genislik: 0-1.
    gonder(metin) -> bool. Gönderilecek bir şey yoksa sessizce döner. Hiçbir hata botu durdurmaz."""
    try:
        if endeks is None or medyan is None or simdi.weekday() >= 5:
            return
        yol = os.path.join(str(durum_klasoru), "nabiz.json")
        bugun_str = f"{simdi:%Y-%m-%d}"
        d = _oku(yol, bugun_str)
        dk = simdi.hour * 60 + simdi.minute
        fark = float(medyan) - float(endeks)
        guclu = "kucuk" if fark >= LIDER_ESIK else ("buyuk" if fark <= -LIDER_ESIK else None)
        satir_veri = f"BIST100: {_yz(endeks)}% · tüm hisseler (medyan): {_yz(medyan)}%"
        satir_gen = f"Yükselen hisse oranı: %{round(genislik * 100)}" if genislik is not None else None

        # 1) sabit saat mesajı
        for saat in NABIZ_SAATLER:
            if saat in d["gonderilen"]:
                continue
            if _dk(saat) <= dk < _dk(saat) + GEC_KALMA_DK:
                satirlar = [f"🧭 PİYASA NABZI · {simdi:%H:%M}", satir_veri]
                if satir_gen:
                    satirlar.append(satir_gen)
                satirlar.append(lider_metni(fark))
                r = rejim_satiri(simdi.date())
                if r:
                    satirlar.append(r)
                if gonder("\n".join(satirlar)):
                    d["gonderilen"].append(saat)
                    if guclu:
                        d["lider"] = guclu
                    _yaz(yol, d)
                return
            if dk >= _dk(saat) + GEC_KALMA_DK:          # kaçırılmış saat: atla, bir daha deneme
                d["gonderilen"].append(saat)
                _yaz(yol, d)

        # 2) liderlik değişimi
        if guclu and d.get("lider") and guclu != d["lider"]:
            if d.get("degisim", 0) < DEGISIM_MAX and dk >= _dk(ILK_DEGISIM):
                kim = "küçük/orta hisseler" if guclu == "kucuk" else "büyük hisseler (BIST100)"
                metin = (f"🔀 LİDERLİK DEĞİŞTİ · {simdi:%H:%M}\nArtık {kim} önde.\n{satir_veri} (fark {_yz(fark)} puan)")
                if gonder(metin):
                    d["degisim"] = d.get("degisim", 0) + 1
                    d["lider"] = guclu
                    _yaz(yol, d)
            else:
                d["lider"] = guclu
                _yaz(yol, d)
        elif guclu and not d.get("lider"):
            d["lider"] = guclu
            _yaz(yol, d)
    except Exception as e:
        print(f"  nabız hatası ({type(e).__name__}: {str(e)[:80]})")
