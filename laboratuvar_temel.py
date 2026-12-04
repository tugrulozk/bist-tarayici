# -*- coding: utf-8 -*-
"""
🧪📑 Temel veri laboratuvarı (lab-t1, 5 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (5 Ara 2026 00:55'te, sonuç görülmeden yazıldı; kullanıcı 00:52'de "doğrudan deneyelim" diyerek onayladı;
    sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : Sabancı CEF raporu (Atılgan, 153 anomali BIST'te): fiyat temelli yöntemlerin çoğu tutmuyor; DEĞER, YATIRIM, KÂR BÜYÜMESİ ve
          kazanç sürprizi en güçlüler. Botların sinyallerinde "temel olarak iyi" hisseler daha iyi gidiyor mu?
Veri    : İş Yatırım çeyreklik mali tablolar (borsapy, sanayi formatı XI_29; banka/sigorta formatı hariç), 2023Q1 → 2026Q3.
          Gelir tablosu yılbaşından kümülatif → çeyreklik kâr = fark. Yayın tarihi: lab_kap_olaylar'daki KAP bilanço bildirimi
          (çeyrek sonundan 20-160 gün sonraki ilk bildirim); yoksa çeyrek sonu + 75 gün (Q4: + 100 gün). Sinyal günü yalnız o günden
          ÖNCE yayınlanmış son bilanço kullanılır (geleceği görme yok).
Ölçü A — 📈 KÂR BÜYÜMESİ: son yayınlanmış çeyrekte net dönem kârı > 0 VE geçen yılın aynı çeyreğinden büyük.
          Karşılaştırma: diğerleri (kâr düşen ya da zarar eden; geçen yıl verisi olmayan hesaba girmez).
Ölçü B — 💎 UCUZ (PD/DD): piyasa değeri = dünkü kapanış (düzeltilmiş) × en güncel ödenmiş sermaye; PD/DD = piyasa değeri / son
          yayınlanmış özkaynak (özkaynak ≤ 0 olan hesaba girmez). O gün verisi olan bütün hisseler içinde en ucuz üçte birde = 💎.
          Karşılaştırma: diğer üçte iki.
Sinyaller: destek = lab_destek_sinyaller (güçlü + nötr) · kırılım = lab_kirilim_sinyaller (🚀 + 🔸, zayıf hariç). Botlar ayrı sınanır.
Sonuç ölçüsü: fe_k5 = sinyal günü kapanışından 5. işlem günü kapanışına, tüm hisselere göre (🎰 testiyle aynı). 10. gün bilgi.
Dönemler: geliştirme = sinyal başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (her ölçü × bot için üçü birden; 4 test birden yapıldığı için t eşiği 2 yerine 2,5):
  Ö1 grup diğerlerinden iyi: tüm dönemde VE üç dönemin en az ikisinde
  Ö2 iki grubun da olduğu günlerde gün içi fark (grup − diğer), günlerin t ≥ 2,5 (tüm dönem)
  Ö3 tüm dönemde grupta en az 100 sinyal
Karar   : geçen ölçü, o botun mesajına BİLGİ satırı olarak eklenir (filtre değil). Geçmezse elenir; eşikler (üçte bir, aynı çeyrek
          karşılaştırması, 75 gün) değiştirilip yeniden denenmez.
Çıktı: raporlar/lab_temel_ozet.txt + raporlar/lab_temel_veri.csv.gz (çeyreklik kâr/özkaynak/sermaye/yayın tarihi, sonraki işler için)
"""
import datetime as dt
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
DONEMLER = [(y, p) for y in range(2026, 2022, -1) for p in (12, 9, 6, 3) if (y, p) <= (2026, 9)]
GECIKME = {3: 75, 6: 75, 9: 75, 12: 100}
T_MIN = 2.5
N_MIN = 100
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


# ------------------------------------------------------------------ veri
def _satir(df, adlar):
    for a in adlar:
        m = [i for i in df.index if isinstance(i, str) and i.strip().lower() == a.lower()]
        if m:
            return df.loc[m[0]] if not isinstance(df.loc[m[0]], pd.DataFrame) else df.loc[m[0]].iloc[0]
    for a in adlar:
        m = [i for i in df.index if isinstance(i, str) and i.strip().lower().startswith(a.lower())]
        if m:
            x = df.loc[m[0]]
            return x.iloc[0] if isinstance(x, pd.DataFrame) else x
    return None


def mali_indir(sembol):
    from borsapy._providers.isyatirim import IsYatirimProvider
    p = IsYatirimProvider()
    parcalar = []
    for tablo in ("GELIR_TABLOSU", "BILANCO_PASIF"):
        for i in range(0, len(DONEMLER), 4):
            for deneme in range(2):
                try:
                    df = p._fetch_financial_table(symbol=sembol, table_name=tablo, financial_group="XI_29", periods=DONEMLER[i:i + 4])
                    if df is not None and not df.empty:
                        parcalar.append(df)
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(1 + deneme)
        if tablo == "GELIR_TABLOSU" and parcalar:
            birlesik = pd.concat(parcalar, axis=1)
            if _satir(birlesik, ["Özkaynaklar"]) is not None:
                break                                   # yanıt bilançoyu da içeriyor -> ikinci tabloya gerek yok
    if not parcalar:
        return sembol, None
    df = pd.concat(parcalar, axis=1)
    df = df.T.groupby(level=0).first().T                   # aynı çeyrek iki kez gelirse ilk dolu değer
    kar = _satir(df, ["DÖNEM KARI (ZARARI)", "Dönem Karı (Zararı)"])
    oz = _satir(df, ["Özkaynaklar", "ÖZKAYNAKLAR"])
    ser = _satir(df, ["Ödenmiş Sermaye"])
    if kar is None or oz is None:
        return sembol, None
    t = pd.DataFrame({"kar_kum": pd.to_numeric(kar, errors="coerce"), "oz": pd.to_numeric(oz, errors="coerce"),
                      "sermaye": pd.to_numeric(ser, errors="coerce") if ser is not None else np.nan})
    t = t[t.index.str.match(r"^\d{4}Q[1-4]$")]
    t["yil"], t["c"] = t.index.str[:4].astype(int), t.index.str[-1].astype(int)
    t = t.sort_values(["yil", "c"])
    onceki = t.groupby("yil")["kar_kum"].shift(1)
    t["kar_q"] = np.where(t["c"] == 1, t["kar_kum"], t["kar_kum"] - onceki)
    t["ceyrek_sonu"] = [pd.Timestamp(y, c * 3, 1) + pd.offsets.MonthEnd(0) for y, c in zip(t["yil"], t["c"])]
    t["sembol"] = sembol
    return sembol, t.reset_index(names="ceyrek")


def yayin_tarihleri(t, kap):
    ev = np.sort(kap.get(t["sembol"].iloc[0], np.array([], dtype="datetime64[ns]")))
    out = []
    for qe, c in zip(t["ceyrek_sonu"], t["c"]):
        lo, hi = np.datetime64(qe + pd.Timedelta(days=20)), np.datetime64(qe + pd.Timedelta(days=160))
        j = np.searchsorted(ev, lo)
        if j < len(ev) and ev[j] <= hi:
            out.append((pd.Timestamp(ev[j]).normalize(), "kap"))
        else:
            out.append((qe + pd.Timedelta(days=GECIKME[c * 3]), "tahmin"))
    t["yayin"] = [x[0] for x in out]
    t["yayin_kaynak"] = [x[1] for x in out]
    return t


# ------------------------------------------------------------------ test
def gun_fark_t(d, kol):
    g = d.groupby(["gun", kol])["fe_k5"].mean().unstack()
    if True not in g.columns or False not in g.columns:
        return np.nan, 0
    f = (g[True] - g[False]).dropna()
    if len(f) < 3 or f.std(ddof=1) == 0:
        return np.nan, len(f)
    return f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def blok(d, kol):
    m, o = d[d[kol]], d[~d[kol]]
    t, ng = gun_fark_t(d, kol)
    return dict(n_m=len(m), n_o=len(o), ort_m=m["fe_k5"].mean(), ort_o=o["fe_k5"].mean(), fark=m["fe_k5"].mean() - o["fe_k5"].mean(),
                t=t, ng=ng, k10_m=m["fe_k10"].mean(), k10_o=o["fe_k10"].mean())


def sina(ad, d, kol, etiket):
    d = d[d[kol].notna() & d["fe_k5"].notna()].copy()
    d[kol] = d[kol].astype(bool)
    if d.empty:
        yaz(f"████ {ad} · {etiket}: veri yok ████")
        return False
    bas, bit = d["gun"].min(), d["gun"].max()
    orta = bas + (GELISTIRME_BIT - bas) / 2
    dn = {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}
    yaz("")
    yaz(f"████ {ad} · {etiket} ████")
    r = {}
    for k, bsl in (("Y1", "GELİŞTİRME 1. yarı"), ("Y2", "GELİŞTİRME 2. yarı"), ("TUM", "TÜM DÖNEM"), ("KL", "🔒 KİLİTLİ (en sonda okunur)")):
        x = d if k == "TUM" else d[(d["gun"] >= dn[k][0]) & (d["gun"] <= dn[k][1])]
        r[k] = blok(x, kol)
        b = r[k]
        aralik = f"{bas:%Y-%m-%d} → {bit:%Y-%m-%d}" if k == "TUM" else f"{dn[k][0]:%Y-%m-%d} → {dn[k][1]:%Y-%m-%d}"
        yaz(f"  {bsl} {aralik}: {etiket.split()[0]} {b['n_m']} sinyal {yz(b['ort_m'])} · diğer {b['n_o']} {yz(b['ort_o'])}"
            f" · fark {yz(b['fark'])} (t={yz(b['t'], 1)}, {b['ng']} gün) · bilgi 10. gün {yz(b['k10_m'])} / {yz(b['k10_o'])}")
    iyi = [bool(r[k]["fark"] > 0) for k in ("Y1", "Y2", "KL")]
    o1 = bool(r["TUM"]["fark"] > 0) and sum(iyi) >= 2
    o2 = bool(r["TUM"]["t"] >= T_MIN)
    o3 = r["TUM"]["n_m"] >= N_MIN
    gecti = o1 and o2 and o3
    yaz(f"  KARAR: Ö1 daha iyi: tüm {'✅' if r['TUM']['fark'] > 0 else '❌'}, dönem {sum(iyi)}/3 "
        f"(Y1 {'✅' if iyi[0] else '❌'} Y2 {'✅' if iyi[1] else '❌'} kilitli {'✅' if iyi[2] else '❌'}) {'✅' if o1 else '❌'} · "
        f"Ö2 t={yz(r['TUM']['t'], 1)} ≥ 2,5 {'✅' if o2 else '❌'} · Ö3 n={r['TUM']['n_m']} ≥ {N_MIN} {'✅' if o3 else '❌'}"
        f" → {'GEÇTİ (bilgi satırı adayı)' if gecti else 'GEÇMEDİ (elendi)'}")
    return gecti


def main(mali_fonk=None, veri_fonk=None):
    t0 = time.time()
    ds = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False)
    ks = pd.read_csv(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    ds = ds[ds["grup"].isin(["guclu", "notr"])].copy()
    ks = ks[ks["kademe"].isin(["guclu", "hacimsiz"]) & (ks["grup"] != "zayif")].copy()
    semboller = sorted(set(ds["sembol"]) | set(ks["sembol"]))

    kapd = pd.read_csv(os.path.join(RAPOR, "lab_kap_olaylar.csv.gz"), low_memory=False)
    kapd = kapd[kapd["tur"] == "bilanco"]
    kap = {h: pd.to_datetime(g["zaman"]).to_numpy(dtype="datetime64[ns]") for h, g in kapd.groupby("hisse")}

    tablolar = []
    with ThreadPoolExecutor(4) as ex:
        for n, (s, t) in enumerate(ex.map(mali_fonk or mali_indir, semboller), 1):
            if t is not None and len(t):
                tablolar.append(yayin_tarihleri(t, kap))
            if n % 50 == 0:
                print(f"  mali tablo {n}/{len(semboller)} · {len(tablolar)} dolu · {time.time() - t0:.0f} sn", flush=True)
    M = pd.concat(tablolar, ignore_index=True)
    os.makedirs(RAPOR, exist_ok=True)
    M.to_csv(os.path.join(RAPOR, "lab_temel_veri.csv.gz"), index=False)
    t_mali = time.time() - t0

    veri = (veri_fonk or LS.fiyat_indir)(semboller, dt.date(2024, 6, 1))
    C = pd.DataFrame({s: d["Close"] for s, d in veri.items()}).sort_index()
    gunler = C.index

    # her gün için "o güne kadar yayınlanmış" son özkaynak ve son kâr büyümesi (adım fonksiyonu; yayın günü DAHİL DEĞİL)
    OZ = pd.DataFrame(index=gunler, columns=C.columns, dtype=float)
    BUY = pd.DataFrame(index=gunler, columns=C.columns, dtype=float)
    SER = {}
    for s, t in M.groupby("sembol"):
        if s not in C.columns:
            continue
        t = t.sort_values(["yil", "c"]).reset_index(drop=True)
        t["kar_q_gy"] = t.set_index(["yil", "c"])["kar_q"].reindex(list(zip(t["yil"] - 1, t["c"]))).to_numpy()
        t["buyume"] = np.where(t["kar_q"].notna() & t["kar_q_gy"].notna(),
                               ((t["kar_q"] > 0) & (t["kar_q"] > t["kar_q_gy"])).astype(float), np.nan)
        etkin = t["yayin"] + pd.Timedelta(days=1)            # yayın gününün ertesinden itibaren biliniyor
        for kol, hedef in (("oz", OZ), ("buyume", BUY)):
            seri = pd.Series(t[kol].to_numpy(), index=etkin).dropna()
            seri = seri[~seri.index.duplicated(keep="last")].sort_index()
            if len(seri):
                hedef[s] = seri.reindex(gunler.union(seri.index)).ffill().reindex(gunler)
        sr = t["sermaye"].dropna()
        if len(sr):
            SER[s] = float(sr.iloc[-1])
    ser = pd.Series(SER).reindex(C.columns)
    PDDD = (C.shift(1) * ser) / OZ.where(OZ > 0)
    UCUZ = PDDD.le(PDDD.quantile(1 / 3, axis=1), axis=0).where(PDDD.notna())

    yaz(f"Temel veri laboratuvarı (lab-t1) — {dt.date.today()} · mali tablo {M['sembol'].nunique()}/{len(semboller)} hisse ({t_mali:.0f} sn)"
        f" · fiyat {C.shape[1]} hisse")
    yaz(f"  yayın tarihi kaynağı: KAP {int((M['yayin_kaynak'] == 'kap').sum())} çeyrek · tahmin (çeyrek sonu + 75/100 gün) "
        f"{int((M['yayin_kaynak'] == 'tahmin').sum())} çeyrek")
    yaz("  📈 kâr büyümesi = son yayınlanmış çeyrek kârı > 0 ve geçen yılın aynı çeyreğinden büyük · 💎 ucuz = PD/DD o gün en ucuz üçte birde")
    yaz("  ölçü: sinyal günü kapanışından 5. gün, tüm hisselere göre · t eşiği 2,5 (4 test)")

    def ekle(d):
        d = d.copy()
        d["gun"] = pd.to_datetime(d["gun"])
        b = BUY.stack(future_stack=True).rename("b").reset_index().rename(columns={"level_0": "gun", "level_1": "sembol"})
        u = UCUZ.stack(future_stack=True).rename("u").reset_index().rename(columns={"level_0": "gun", "level_1": "sembol"})
        b.columns, u.columns = ["gun", "sembol", "b"], ["gun", "sembol", "u"]
        d = d.merge(b, on=["gun", "sembol"], how="left").merge(u, on=["gun", "sembol"], how="left")
        d["kar_buyuyen"] = d["b"].map({1.0: True, 0.0: False})
        d["ucuz"] = d["u"].map({1.0: True, 0.0: False, True: True, False: False})
        return d

    sonuc = {}
    for ad, d in (("DESTEK", ds), ("KIRILIM", ks)):
        d = ekle(d)
        yaz("")
        yaz(f"{ad}: {len(d)} sinyal · kâr büyümesi bilinen {int(d['kar_buyuyen'].notna().sum())} (büyüyen %"
            f"{d['kar_buyuyen'].dropna().astype(float).mean() * 100:.0f}) · PD/DD bilinen {int(d['ucuz'].notna().sum())}"
            f" (ucuz %{d['ucuz'].dropna().astype(float).mean() * 100:.0f})")
        sonuc[(ad, "kar")] = sina(ad, d, "kar_buyuyen", "📈 kâr büyüyen")
        sonuc[(ad, "ucuz")] = sina(ad, d, "ucuz", "💎 ucuz (PD/DD)")
    yaz("")
    yaz("ÖZET: " + " · ".join(f"{a} {'📈' if b == 'kar' else '💎'} {'✅' if v else '❌'}" for (a, b), v in sonuc.items()))
    yaz("Not: banka/sigorta (farklı tablo düzeni) hariç. Bugünkü hisse listesi. Piyasa değeri = düzeltilmiş fiyat × güncel sermaye (yaklaşık).")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    with open(os.path.join(RAPOR, "lab_temel_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪📑 Temel veri laboratuvarı bitti. Ayrıntı: raporlar/lab_temel_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
