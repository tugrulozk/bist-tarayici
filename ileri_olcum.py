# -*- coding: utf-8 -*-
"""İleri getiri ölçümü (iki bot için ortak modül).

Soru: sinyalden sonraki günlerde ne oluyor? Gün sonu raporu yalnız aynı günün kapanışına bakar; destek ve kırılımın etkisi
bir-iki günde görünüyorsa o raporlar yanıltıcı olur. Bu modül, sinyal gününün KAPANIŞINDAN itibaren şunları ölçer
(hisse ve BIST100 için ayrı ayrı, yüzde):
    a   : ertesi işlem günü açılışı
    s12 : ertesi gün saat 12:00 (saatlik 11:00 mumunun kapanışı)
    k1  : ertesi gün kapanışı
    k3  : 3. işlem günü kapanışı
    k5  : 5. işlem günü kapanışı
Endekse göre fark = hisse − BIST100 (aynı aralık). Sonuç kayda yazılır; veri gelmemiş ufuklar boş kalır ve sonraki raporlarda tamamlanır.
Dikkat: Yahoo'ya geliştirme ortamından erişilemediği için bu modül gerçek veride denenmedi (yalnız sentetik veriyle).
"""
import time

import numpy as np
import pandas as pd
import yfinance as yf

ACILIS_SURUM = 2   # 2: açılış = ilk saatlik mumun açılışı (28 Kasım). Eski kayıtlar bir kez yeniden ölçülür (Yahoo ~1 ay geriye verir).
UFUKLAR = (("a", "ertesi gün açılış"), ("s12", "ertesi gün 12:00"), ("k1", "ertesi gün kapanış"), ("k3", "3. gün kapanış"), ("k5", "5. gün kapanış"))


def _tr(d):
    if d.index.tz is None:
        d.index = d.index.tz_localize("UTC")
    d.index = d.index.tz_convert("Europe/Istanbul")
    return d


def _indir(semboller, aralik, donem, parca=40):
    """{sembol: DataFrame(Open, Close)} (İstanbul saatiyle). Alınamayan sembol sonuçta yoktur."""
    sonuc = {}
    for i in range(0, len(semboller), parca):
        grup = semboller[i:i + parca]
        veri = None
        for deneme in range(2):
            try:
                veri = yf.download(" ".join(x + ".IS" for x in grup), period=donem, interval=aralik,
                                   auto_adjust=False, group_by="ticker", progress=False, threads=True)
            except Exception:
                veri = None
            if veri is not None and not veri.empty:
                break
            time.sleep(1.5)
        if veri is None or veri.empty:
            continue
        for x in grup:
            try:
                if isinstance(veri.columns, pd.MultiIndex):
                    if (x + ".IS") not in veri.columns.get_level_values(0):
                        continue
                    d = veri[x + ".IS"]
                else:
                    d = veri
                d = d[["Open", "Close"]].dropna()
                if len(d):
                    sonuc[x] = _tr(d.copy())
            except Exception:
                pass
    return sonuc


def _tamam(tarih, simdi):
    """O gün bitti mi (kapanış kesinleşmiş sayılır)?"""
    return tarih < simdi.date() or (tarih == simdi.date() and simdi.hour * 60 + simdi.minute >= 18 * 60 + 15)


def _getiriler(dg, hs, tarih, simdi):
    """Tek varlık için sinyal günü kapanışından sonraki getiriler (%). Veri yoksa ilgili anahtar None."""
    cikti = {k: None for k, _ in UFUKLAR}
    if dg is None or len(dg) == 0:
        return cikti
    gunler = np.array([x.date() for x in dg.index])
    konum = np.flatnonzero(gunler == tarih)
    if not len(konum):
        return cikti
    i = int(konum[0])
    ref = float(dg["Close"].iloc[i])
    if ref <= 0:
        return cikti
    sonra = [j for j in range(i + 1, len(dg)) if _tamam(gunler[j], simdi)]
    if sonra:
        j1 = sonra[0]
        acilis = float(dg["Open"].iloc[j1])
        cikti["k1"] = (float(dg["Close"].iloc[j1]) / ref - 1) * 100
        if hs is not None and len(hs):
            hg = np.array([x.date() for x in hs.index])
            hh = np.array([x.hour for x in hs.index])
            # Açılış: Yahoo'nun GÜNLÜK açılışı (özellikle XU100'de) çoğu zaman önceki kapanışa eşit geliyor ve "ertesi gün açılış"
            # ölçüsünü %0,0'a çekiyordu. Varsa o günün ilk saatlik mumunun açılışı kullanılır (28 Kasım düzeltmesi).
            ilk = np.flatnonzero(hg == gunler[j1])
            if len(ilk):
                o = float(hs["Open"].iloc[int(ilk[0])])
                if o > 0:
                    acilis = o
            m = np.flatnonzero((hg == gunler[j1]) & (hh == 11))
            if len(m):
                cikti["s12"] = (float(hs["Close"].iloc[int(m[0])]) / ref - 1) * 100
        cikti["a"] = (acilis / ref - 1) * 100
    for n, anahtar in ((3, "k3"), (5, "k5")):
        if len(sonra) >= n:
            cikti[anahtar] = (float(dg["Close"].iloc[sonra[n - 1]]) / ref - 1) * 100
    return cikti


def ileri_hesapla(istekler, simdi):
    """istekler: [(sembol, 'YYYY-MM-DD')]. Dönüş: {(sembol, tarih_str): {a, s12, k1, k3, k5, ea, es12, ek1, ek3, ek5}}
    (e-önekli değerler BIST100). Veri gelmeyen ufuk None. Yahoo alınamazsa boş sözlük."""
    istekler = [(s, t) for s, t in istekler if s and t]
    if not istekler:
        return {}
    semboller = sorted({s for s, _ in istekler} | {"XU100"})
    gun = _indir(semboller, "1d", "1mo")
    saat = _indir(semboller, "60m", "1mo")
    sonuc = {}
    for s, t in set(istekler):
        try:
            tarih = pd.Timestamp(t).date()
        except Exception:
            continue
        if s not in gun:
            continue
        h = _getiriler(gun.get(s), saat.get(s), tarih, simdi)
        e = _getiriler(gun.get("XU100"), saat.get("XU100"), tarih, simdi)
        r = dict(h)
        for k, v in e.items():
            r["e" + k] = v
        r["av"] = ACILIS_SURUM
        sonuc[(s, t)] = r
    return sonuc


def birlestir(eski, yeni):
    """Kayıttaki ileri sözlüğüne yeni gelen (None olmayan) değerleri ekler; eski dolu değer değişmez.
    İstisna: açılış ölçüsü eski yöntemle (günlük açılış) yazılmışsa yeni yöntemle gelen değer üstüne yazılır."""
    r = dict(eski or {})
    yeni = dict(yeni or {})
    if yeni.pop("av", None) == ACILIS_SURUM and r.get("av") != ACILIS_SURUM:
        for k in ("a", "ea"):
            if yeni.get(k) is not None:
                r[k] = round(float(yeni[k]), 2)
        r["av"] = ACILIS_SURUM
    for k, v in yeni.items():
        if v is not None and r.get(k) is None:
            r[k] = round(float(v), 2)
    return r


def eksik_mi(ileri):
    """Kayıtta henüz dolmamış ufuk var mı (ya da açılış eski yöntemle mi ölçülmüş)?"""
    return not ileri or ileri.get("av") != ACILIS_SURUM or any(ileri.get(k) is None for k, _ in UFUKLAR)


def _ort(x):
    return sum(x) / len(x)


def _yz(x, n=1):
    return f"{round(x, n) + 0.0:+.{n}f}".replace(".", ",")


def ileri_satirlari(gruplar):
    """gruplar: [(ad, [(ileri_sözlüğü, sinyal_günü_getirisi_% veya None), ...]), ...]. Telegram satırları (liste)."""
    sat = ["⏭ ERTESİ GÜNLER (sinyal günü KAPANIŞINDAN sonrası; fark = hisse − BIST100; bilgi amaçlı, örnek az olabilir)"]
    toplam_n = 0
    for ad, liste in gruplar:
        liste = [(i, k) for i, k in liste if i]
        if not liste:
            continue
        sat.append(f"{ad} ({len(liste)} sinyal):")
        for anahtar, etiket in UFUKLAR:
            v = [(i[anahtar], i.get("e" + anahtar)) for i, _ in liste if i.get(anahtar) is not None]
            if not v:
                continue
            h = [a for a, _ in v]
            ef = [a - b for a, b in v if b is not None]
            ek = f" · endeksten fark {_yz(_ort(ef))}%" if ef else ""
            sat.append(f"  {etiket} (n={len(v)}): ort {_yz(_ort(h))}%{ek} · artıda {sum(1 for x in h if x > 0)}/{len(v)}")
        t = [k + i["k1"] for i, k in liste if k is not None and i.get("k1") is not None]
        if t:
            sat.append(f"  sinyal anından ertesi kapanışa toplam (n={len(t)}): ort {_yz(_ort(t))}% · artıda {sum(1 for x in t if x > 0)}/{len(t)}")
        toplam_n += len(liste)
    if toplam_n == 0:
        return []
    sat.append("ℹ️ Ufuklar veri geldikçe dolar (5. gün için sinyalden bir hafta sonra). 12:00 değeri saatlik 11:00 mumunun kapanışı (gerçek veride doğrulanmadı).")
    return sat
