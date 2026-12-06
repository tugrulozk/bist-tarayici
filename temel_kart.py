# -*- coding: utf-8 -*-
"""
📋 Temel analiz kartı satırı (7 Aralık 2026) — BİLGİ satırı, kural/filtre DEĞİL.

Kullanıcının isteği: sinyal gelen hissenin altında şirketin durumu bir bakışta görünsün.
Veri: raporlar/lab_temel_veri.csv.gz (İş Yatırım çeyreklik mali tablolar, 5 Ara'da toplandı; 509 şirket, 2023Q1-2026Q3).
      Bankalar/sigorta (UFRS) yok → satır çıkmaz. Kâr verisi her bilanço döneminde yenilenmeli (Şubat'ta otomatik hale gelecek).
Hesap: piyasa değeri = anlık fiyat × ödenmiş sermaye (pay adedi, nominal 1 TL)
       F/K   = piyasa değeri / son 4 çeyrek net kâr toplamı (toplam ≤ 0 ise "zarar")
       PD/DD = piyasa değeri / son çeyrek özkaynak
       kâr   = son çeyrek net kâr, geçen yılın aynı çeyreğine göre
Not: lab-t1 (5 Ara) — kâr büyümesi ve PD/DD birkaç günlük sinyalleri iyileştirmedi. Satır "daha iyi gider" demez.
İnternete bağlanmaz; dosya yoksa ya da hisse yoksa boş döner, hata vermez.
"""
import os

_VERI = {"yuklendi": False, "tablo": None}
DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raporlar", "lab_temel_veri.csv.gz")


def _tablo():
    if not _VERI["yuklendi"]:
        _VERI["yuklendi"] = True
        try:
            import pandas as pd
            d = pd.read_csv(DOSYA)
            d = d.dropna(subset=["ceyrek"]).sort_values(["sembol", "ceyrek"])
            _VERI["tablo"] = {s: g.reset_index(drop=True) for s, g in d.groupby("sembol")}
        except Exception as e:  # noqa: BLE001
            print(f"Temel veri okunamadı ({type(e).__name__}: {str(e)[:80]})")
            _VERI["tablo"] = {}
    return _VERI["tablo"]


def _t(x, n=1):
    return f"{x:.{n}f}".replace(".", ",")


def _gecerli(x):
    try:
        return x == x and x is not None
    except Exception:  # noqa: BLE001
        return False


def hesap(sembol, fiyat):
    """Sözlük (fk, pddd, kar_degisim, kar_durum, ceyrek) ya da None."""
    g = _tablo().get(sembol)
    if g is None or not len(g) or not fiyat or fiyat <= 0:
        return None
    son = g.iloc[-1]
    sermaye = son.get("sermaye")
    if not _gecerli(sermaye) or sermaye <= 0:
        return None
    pd_deger = float(fiyat) * float(sermaye)
    sonuc = dict(ceyrek=str(son["ceyrek"]), fk=None, fk_zarar=False, pddd=None, kar_degisim=None, kar_durum=None)
    son4 = g["kar_q"].tail(4)
    if len(son4) == 4 and son4.notna().all():
        top = float(son4.sum())
        if top > 0:
            sonuc["fk"] = pd_deger / top
        else:
            sonuc["fk_zarar"] = True
    oz = son.get("oz")
    if _gecerli(oz) and oz > 0:
        sonuc["pddd"] = pd_deger / float(oz)
    yil, c = str(son["ceyrek"])[:4], str(son["ceyrek"])[4:]
    onceki = g[g["ceyrek"] == f"{int(yil) - 1}{c}"]
    k1 = son.get("kar_q")
    if len(onceki) and _gecerli(k1):
        k0 = onceki.iloc[0]["kar_q"]
        if _gecerli(k0):
            if k0 > 0 and k1 > 0:
                sonuc["kar_degisim"] = (k1 / k0 - 1) * 100
            elif k0 <= 0 < k1:
                sonuc["kar_durum"] = "zarardan kâra geçti"
            elif k1 <= 0 < k0:
                sonuc["kar_durum"] = "kârdan zarara geçti"
            else:
                sonuc["kar_durum"] = "zarar sürüyor"
    return sonuc


def satir(sembol, fiyat):
    """Mesaja eklenecek tek satır ('' olabilir). Örnek: 📋 F/K 8,4 · PD/DD 1,2 · 2026Q3 kârı geçen yılın aynı çeyreğine göre +%35"""
    try:
        h = hesap(sembol, fiyat)
    except Exception as e:  # noqa: BLE001
        print(f"Temel kart hatası: {sembol} ({type(e).__name__})")
        return ""
    if not h:
        return ""
    parca = []
    if h["fk"] is not None:
        parca.append(f"F/K {_t(h['fk'])}")
    elif h["fk_zarar"]:
        parca.append("F/K yok (son 4 çeyrek zarar)")
    if h["pddd"] is not None:
        parca.append(f"PD/DD {_t(h['pddd'])}")
    if h["kar_degisim"] is not None:
        d = h["kar_degisim"]
        parca.append(f"{h['ceyrek']} kârı geçen yılın aynı çeyreğine göre {'+' if d >= 0 else '−'}%{_t(abs(d), 0)}")
    elif h["kar_durum"]:
        parca.append(f"{h['ceyrek']}: {h['kar_durum']}")
    return ("📋 " + " · ".join(parca)) if parca else ""
