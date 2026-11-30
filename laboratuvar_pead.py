# -*- coding: utf-8 -*-
"""
🧪📈 Bilanço sonrası sürüklenme laboratuvarı (lab-p1, 1 Aralık 2026) — canlı botlara DOKUNMAZ.

Fikir dışarıdan: Borsa İstanbul'da bilanço sonrası sürüklenme (Ahlatcıoğlu & Okay 2021, Borsa Istanbul Review:
yüksek/düşük sürpriz arası 60 günde %2,9; sürpriz duyuru günü fiyat tepkisiyle ölçülünce %2,2).
Bizim KAP laboratuvarı (lab-kap2) da aynı yönü gördü (en iyi tepki %20'si 10g +1,75, t 2,3) ama girişi tepki
günü KAPANIŞINDA varsaydı (en iyi tepkiler çoğu zaman tavanda kilitli → o fiyattan alınamaz) ve 10 günle sınırlıydı.

━━━ ÖNCEDEN KAYITLI ANA KURAL (1 Ara 2026 gece yazıldı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
  Olay    : KAP bilanço bildirimi, "ilk" (aynı hissede önceki 30 günde bilanço yok), likit hisse
            (önceki 20 gün ort. işlem ≥ 5 milyon TL).
  Sürpriz : tepki günü (r) hisse getirisi − aynı gün tüm hisselerin ortalaması ≥ +3 puan.
  Giriş   : r'den sonraki işlem günü (r+1) AÇILIŞI.
  Çıkış   : r+20. işlem günü KAPANIŞI (≈ 1 ay).
  Ölçü    : hisse getirisi − aynı aralıkta tüm likit hisselerin eşit ağırlıklı ortalaması.
  Geçme ölçütleri (dördü birden):
    1) ortalama fark > 0 ve haftalara kümelenmiş t ≥ 2
    2) bilanço dönemlerinin en az %70'inde ortalama fark pozitif
    3) aynı günlerde rastgele likit hisse (200 kez): gerçek ortalama rastgelelerin ≥ %95'ini geçer
    4) portföy (K=10, 20 gün tut, tavan/taban kilidi, maliyet): BIST100'ü ve tüm hisseleri geçer, iki yarıda da pozitif
Her şey dışındaki satırlar BİLGİDİR (başka ufuklar, olumsuz taraf, haber dışı sıçrama kontrolü); karar onlara göre verilmez.

Kontrol (bilgi): aynı büyüklükte sıçrama ama yakında bilanço YOK → onlar da sürükleniyorsa etki "bilanço"dan değil
kısa vadeli momentumdan gelir.
Çıktı: raporlar/lab_pead_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
ESIK = 3.0             # sürpriz eşiği (puan)
TUT = 20               # ana ufuk (işlem günü)
UFUKLAR = (5, 10, 20, 40, 60)
LIK = 5e6
PLASEBO = 200
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def donem(t):
    m, y = t.month, t.year
    if m == 1:
        return f"{y - 1} 3.çeyrek"
    if m <= 4:
        return f"{y - 1} yıl sonu"
    if m <= 6:
        return f"{y} 1.çeyrek"
    if m <= 9:
        return f"{y} 2.çeyrek"
    return f"{y} 3.çeyrek"


def t_hafta(x, r):
    """Haftalara kümelenmiş t: önce hafta ortalaması, sonra haftalar arası t."""
    d = pd.DataFrame({"x": x, "h": pd.DatetimeIndex(r).to_period("W")}).dropna()
    h = d.groupby("h")["x"].mean()
    if len(h) < 3 or h.std() == 0:
        return np.nan, len(h)
    return h.mean() / (h.std() / np.sqrt(len(h))), len(h)


def ileri_matris(O, C, n):
    """r günü için: r+1 açılış -> r+n kapanış getirisi (%)."""
    giris = O.shift(-1)
    cikis = C.shift(-n)
    g = (cikis / giris - 1) * 100
    return g.where(g.abs() < 300)


def main(veri_fonk=None):
    t0 = time.time()
    ol = pd.read_csv(os.path.join(RAPOR, "lab_kap_olaylar.csv.gz"))
    b = ol[(ol["tur"] == "bilanco") & (ol["ilk"] == True)].dropna(subset=["tepki_fark"]).copy()  # noqa: E712
    b["r"] = pd.to_datetime(b["r"])
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()))
    veri = (veri_fonk or LS.fiyat_indir)(semboller + ["XU100.IS"], dt.date(2024, 6, 1))
    xu_df = veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = LS.matrisle(veri)
    XU = xu_df["Close"].reindex(C.index).ffill() if xu_df is not None else C.mean(axis=1)
    lik = (V.rolling(20, min_periods=10).mean().shift(1) >= LIK)
    R1 = (C / C.shift(1) - 1) * 100
    R1 = R1.where(R1.abs() < 25)
    tepki_piyasa = R1.where(lik).sub(R1.where(lik).mean(axis=1), axis=0)

    b = b[b["hisse"].isin(C.columns) & b["r"].isin(C.index)]
    ri = C.index.get_indexer(b["r"])
    ci = C.columns.get_indexer(b["hisse"])
    b["likit"] = lik.to_numpy()[ri, ci]
    b = b[b["likit"] == True].copy()  # noqa: E712
    ri = C.index.get_indexer(b["r"])
    ci = C.columns.get_indexer(b["hisse"])
    b["tepki_dosya"] = b["tepki_fark"]
    b["tepki_fark"] = tepki_piyasa.to_numpy()[ri, ci]          # tepki aynı fiyat verisinden (likit hisselere göre)
    b = b.dropna(subset=["tepki_fark"]).copy()
    ri = C.index.get_indexer(b["r"])
    ci = C.columns.get_indexer(b["hisse"])

    ileri, bench = {}, {}
    for n in UFUKLAR:
        M = ileri_matris(O, C, n)
        Ml = M.where(lik)
        bench[n] = Ml.mean(axis=1)
        ileri[n] = M
        b[f"g{n}"] = M.to_numpy()[ri, ci]
        b[f"f{n}"] = b[f"g{n}"] - bench[n].reindex(b["r"]).to_numpy()
    # tepki günü tavan kilitli mi (kapanıştan alınamazdı)
    pc = C.shift(1).to_numpy()[ri, ci]
    b["tavan"] = (C.to_numpy()[ri, ci] >= pc * 1.095) & (C.to_numpy()[ri, ci] >= H.to_numpy()[ri, ci] * 0.999)
    # r kapanışından giriş (karşılaştırma)
    Mk = (C.shift(-TUT) / C - 1) * 100
    b["fk"] = Mk.to_numpy()[ri, ci] - Mk.where(lik).mean(axis=1).reindex(b["r"]).to_numpy()
    b["donem"] = b["r"].map(donem)

    yaz(f"Bilanço sonrası sürüklenme (lab-p1) — {dt.date.today()} · {C.shape[1]} hisse · veri {time.time() - t0:.0f} sn")
    yaz(f"İlk + likit bilanço olayı: {len(b)} ({b['r'].min():%Y-%m-%d} → {b['r'].max():%Y-%m-%d}) · "
        f"tepki eşiği +{ESIK:g} puan olay oranı %{(b['tepki_fark'] >= ESIK).mean() * 100:.0f} "
        f"(en iyi %20'nin alt sınırı {b['tepki_fark'].quantile(0.8):+.2f}) · KAP dosyasındaki tepkiyle uyum r={b['tepki_fark'].corr(b['tepki_dosya']):.2f}")
    yaz("Ölçü: r+1 açılış → r+N kapanış, aynı aralıkta tüm likit hisselerin ortalamasına FARK (puan). t: haftalara kümelenmiş.")
    yaz("")

    def satir(ad, d, n=TUT, kol=None):
        kol = kol or f"f{n}"
        x = d[kol].dropna()
        if len(x) < 5:
            return f"  {ad}: n={len(x)} (az)"
        t, nh = t_hafta(d.loc[x.index, kol], d.loc[x.index, "r"])
        return (f"  {ad}: n={len(x)} ({nh} hafta) · ort {yz(x.mean())} (t={yz(t, 1)}) · medyan {yz(x.median())} · "
                f"pozitif %{(x > 0).mean() * 100:.0f}")

    ana = b[b["tepki_fark"] >= ESIK]
    yaz("━━━ ANA KURAL (önceden kayıtlı): tepki ≥ +3 → r+1 açılış al, r+20 kapanış sat ━━━")
    yaz(satir("ANA", ana))
    x = ana[f"f{TUT}"].dropna()
    t1, _ = t_hafta(x, ana.loc[x.index, "r"])
    s1 = x.mean() > 0 and t1 >= 2

    yaz("")
    yaz("  Bilanço dönemlerine göre (ölçüt 2: en az %70'i pozitif):")
    poz, top = 0, 0
    for dn, g in sorted(ana.groupby("donem"), key=lambda kv: kv[1]["r"].min()):
        xx = g[f"f{TUT}"].dropna()
        if len(xx) < 10:
            yaz(f"    {dn}: n={len(xx)} (az, sayılmadı)")
            continue
        top += 1
        poz += xx.mean() > 0
        yaz(f"    {dn}: n={len(xx)} · ort {yz(xx.mean())} · medyan {yz(xx.median())}")
    s2 = top >= 3 and poz / top >= 0.7
    yaz(f"    → {poz}/{top} dönem pozitif")

    # ölçüt 3: rastgele
    rng = np.random.default_rng(7)
    Mf = ileri[TUT].sub(bench[TUT], axis=0).where(lik)
    havuz = {g: np.flatnonzero(Mf.loc[g].notna().to_numpy()) for g in ana["r"].unique()}
    Mfn = Mf.to_numpy()
    gi = {g: i for i, g in enumerate(C.index)}
    ana_v = ana.dropna(subset=[f"f{TUT}"])
    pl = []
    for _ in range(PLASEBO):
        v = []
        for g in ana_v["r"]:
            h = havuz[g]
            if len(h):
                v.append(Mfn[gi[g], rng.choice(h)])
        pl.append(np.nanmean(v))
    pl = np.array(pl)
    yuzde = (pl < x.mean()).mean() * 100
    s3 = yuzde >= 95
    yaz("")
    yaz(f"  Rastgele (aynı günler, rastgele likit hisse, {PLASEBO} kez): medyan {yz(np.median(pl))} · "
        f"%5-%95 aralığı {yz(np.percentile(pl, 5))} / {yz(np.percentile(pl, 95))} · gerçek, rastgelelerin %{yuzde:.0f}'ini geçti")

    # ölçüt 4: portföy
    yaz("")
    yaz("  Portföy (K=10, 20 gün tut, tavan/taban kilidi, maliyet %0,15 tek yön; giriş r+1 KAPANIŞI — simülatör kapanışta alır,")
    yaz("  açılış girişinden biraz kötümser):")
    gun_sonra = pd.Series(C.index[1:], index=C.index[:-1])
    ad = ana.assign(gun=ana["r"].map(gun_sonra), sembol=ana["hisse"], oncelik=ana["tepki_fark"]).dropna(subset=["gun"])
    bas, bit = ad["gun"].min(), C.index[-1]
    orta = bas + (bit - bas) / 2
    xu_seri = XU[XU.index >= bas]
    LS.SATIRLAR.clear()
    seri, isl = LS.simule(ad[["gun", "sembol", "oncelik"]], O, H, L, C, ATR, 10, dict(gun=TUT), bas, bit)
    yaz(LS.satir("bilanço sürüklenme K=10 T20", seri, isl, xu_seri, orta))
    ew = (1 + (C / C.shift(1) - 1).where(lambda z: z.abs() <= 0.25)[C.index >= bas].mean(axis=1).fillna(0)).cumprod()
    yaz(LS.satir("BIST100", xu_seri.to_frame("deger").assign(n=1), None, xu_seri, orta))
    yaz(LS.satir("tüm hisseler eşit ağırlık", ew.to_frame("deger").assign(n=1), None, xu_seri, orta))
    m, mx, me = LS.olc(seri), LS.olc(xu_seri.to_frame("deger").assign(n=1)), LS.olc(ew.to_frame("deger").assign(n=1))
    a, bb = seri[seri.index < orta], seri[seri.index >= orta]
    ma, mb = LS.olc(a), LS.olc(bb)
    s4 = bool(m and ma and mb and m["top"] > mx["top"] and m["top"] > me["top"] and ma["top"] > 0 and mb["top"] > 0)
    yaz(f"  Not: portföy çoğu zaman yarı boş (bilanço dönemleri dışında olay yok); boş para faizsiz sayıldı.")

    yaz("")
    yaz(f"━━━ KARAR: ölçüt 1 {'✅' if s1 else '❌'} · ölçüt 2 {'✅' if s2 else '❌'} · ölçüt 3 {'✅' if s3 else '❌'} · "
        f"ölçüt 4 {'✅' if s4 else '❌'} → {'GEÇTİ: canlı takibe aday' if all((s1, s2, s3, s4)) else 'GEÇMEDİ: ayar yapılmaz'} ━━━")

    # ---------------------------------------------------------------- BİLGİ
    yaz("")
    yaz("━━━ BİLGİ (karar bunlara göre verilmez) ━━━")
    yaz("  Ana grup, başka ufuklar:")
    for n in UFUKLAR:
        yaz(satir(f"r+1 açılış → r+{n}", ana, n))
    yaz(satir("r KAPANIŞINDAN giriş → r+20 (eski ölçüm tarzı)", ana, kol="fk"))
    yaz(satir("  bunlardan tepki günü tavanda kilitli olanlar (kapanıştan alınamazdı)", ana[ana["tavan"]]))
    yaz(satir("  tavanda kilitli olmayanlar", ana[~ana["tavan"]]))
    yaz("")
    yaz("  Tepki büyüklüğüne göre (r+1 açılış → r+20):")
    for ad_, k in (("tepki ≤ −3 (olumsuz sürpriz)", b["tepki_fark"] <= -ESIK), ("−3 < tepki < +3", b["tepki_fark"].abs() < ESIK),
                   ("+3 ≤ tepki < +7", (b["tepki_fark"] >= ESIK) & (b["tepki_fark"] < 7)), ("tepki ≥ +7", b["tepki_fark"] >= 7)):
        yaz(satir(ad_, b[k]))
    olumsuz = b[b["tepki_fark"] <= -ESIK]
    yaz(satir("olumsuz sürpriz, 40 gün", olumsuz, 40))

    # kontrol: bilanço OLMAYAN aynı büyüklükte sıçramalar
    yaz("")
    yaz("  KONTROL — aynı büyüklükte sıçrama (tepki ≥ +3) ama ±10 gün içinde KAP bilançosu YOK:")
    tum_bil = ol[ol["tur"] == "bilanco"].copy()
    tum_bil["r"] = pd.to_datetime(tum_bil["r"])
    yakin = pd.DataFrame(False, index=C.index, columns=C.columns)
    for h, g in tum_bil.groupby("hisse"):
        if h not in yakin.columns:
            continue
        for r in g["r"]:
            i = C.index.searchsorted(r)
            yakin.iloc[max(0, i - 10): i + 11, yakin.columns.get_loc(h)] = True
    donem_mask = (C.index >= b["r"].min()) & (C.index <= b["r"].max())
    sic = (tepki_piyasa >= ESIK) & lik & ~yakin
    sic.loc[~donem_mask] = False
    st = sic.stack()
    st = st[st].reset_index()
    st.columns = ["r", "hisse", "_"]
    kr = C.index.get_indexer(st["r"])
    kc = C.columns.get_indexer(st["hisse"])
    st[f"f{TUT}"] = (ileri[TUT].sub(bench[TUT], axis=0)).to_numpy()[kr, kc]
    yaz(satir("haber dışı sıçrama → r+20", st))
    yaz("  (Bu da benzer pozitifse etki bilançoya özgü değil, kısa vadeli momentumdur.)")

    yaz("")
    yaz("Uyarı: hisse listesi bugünkü (borsadan çıkanlar yok) → biraz iyimser. Dönem kısa (~2 yıl, 7 bilanço dönemi).")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_pead_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪📈 Bilanço sürüklenme laboratuvarı bitti. Ayrıntı: raporlar/lab_pead_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
