# -*- coding: utf-8 -*-
"""
🧪🔻 Destek + sert düşüş laboratuvarı (lab-d2, 1 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (1 Ara 2026 öğlen yazıldı, kullanıcı 18:50'de onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : lab-u1'in tutarlı bulgusu — normal piyasada son 5 günde en çok düşen likit %10, sonraki 5 günde de −0,55 puan
          (t −5,6, 10 yıl) ve kilitli dönemde de −1,64. "Hareket devam ediyor." Destek sinyali düşen hisseye gelir;
          sert düşüşteki destek sinyali kötü mü?
Veri    : raporlar/lab_destek_sinyaller.csv.gz (44.121 sinyal, Haz 2025 → Kas 2026). Aynı gün aynı hisse tek sinyal (ilki).
"Sert"  : hissenin 5 günlük getirisi (sinyal günü kapanışı / 5 işlem günü önceki kapanış) o gün EN LİKİT 150 hissenin
          (önceki 20 günün ort. işlem tutarına göre) aynı getirisinin en kötü %10'unda (≤ 10. yüzdelik).
Ölçü    : fe_k5 = sinyal günü kapanışından 5 gün, tüm hisselerin ortalamasına fark (puan). t-değeri HAFTA bazında
          (önce hafta ortalaması, sonra haftalar arası t; sinyaller çakıştığı için).
Dönemler: GELİŞTİRME 2025-06-12 → 2025-11-30 · KİLİTLİ 2025-12-01 → sonu (en sonda, ayrı bölümde okunur).

A) Sert düşüşteki destek sinyalleri diğerlerinden kötü mü? Geliştirmede HEPSİ:
   A1 sert − diğer farkı < 0 ve hafta-t ≤ −2
   A2 sert grubun kendi fe_k5 ortalaması < 0
   A3 geliştirmenin iki yarısında (Haz–Ağu / Eyl–Kas 2025) fark < 0
   A4 rastgele: her gün o günün sinyallerinden aynı sayıda rastgele "sert" seçilir, 500 kez; gerçek fark rastgelelerin
      en az %95'inden kötü (daha negatif)
   A5 karıştırıcı kontrolü: aynı günlük düşüş kovası (fk_k5) ve aynı güç grubu (fp_k5) içinde de fark < 0 (yalnız yön)
   A6 portföy (IZ8, K=10, tavan/taban kilidi, maliyetli; geliştirme dönemi): sert çıkarılınca "destek tümü" ve "güçlü destek"
      portföylerinin ikisinde de toplam getiri düşmez VE en büyük düşüş kötüleşmez
   Kilitli: A1 yönü (fark < 0) ve A2 yönü (sert < 0) tutmalı.
B) Sert grubunda 💪 güçlü + 🌊 NW sinyalleri yine iyi mi?
   B1 fe_k5 ortalaması > 0 · B2 geliştirmede n ≥ 100 (azsa "veri yetersiz", karar yok) · B3 iki yarıda > 0 · kilitli > 0
Karar   : A geçerse hafta sonu filtre adayı "sert düşüşteki desteği bildirme"; B de geçerse güçlü+NW muaf.
          A geçmezse fikir elenir; eşik/ufuk/tanım değiştirilip yeniden DENENMEZ.
Bilgi (karar vermez): 10 günlük ufuk (fe_k10) ve mutlak getiri (s_k5).
Uyarılar: geliştirme dönemi yalnız 6 ay (asıl sınav kilitli 12 ay). Canlıda 5g getiri sinyal anı fiyatıyla hesaplanır (küçük fark).
          Bugünkü hisse listesi (borsadan çıkanlar yok).
Çıktı: raporlar/lab_d2_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
EVREN_N = 150
SERT_DILIM = 0.10
GEL_BAS = pd.Timestamp("2025-06-12")
GEL_BIT = pd.Timestamp("2025-11-30")
GEL_ORTA = pd.Timestamp("2025-09-01")
RASTGELE_N = 500
B_MIN_N = 100
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def hafta_ort(d, kol):
    x = d[[kol, "hafta"]].dropna()
    return x.groupby("hafta")[kol].mean()


def t_tek(d, kol):
    """Grup ortalaması, hafta-t, n."""
    w = hafta_ort(d, kol)
    n = int(d[kol].notna().sum())
    if len(w) < 3 or w.std() == 0:
        return d[kol].mean(), np.nan, n
    return d[kol].mean(), w.mean() / (w.std() / np.sqrt(len(w))), n


def fark(d, kol, maske):
    """sert − diğer: haftalık ortalamaların farkı (iki grubun da bulunduğu haftalar); döner (fark, t, hafta sayısı)."""
    a = hafta_ort(d[maske], kol)
    b = hafta_ort(d[~maske], kol)
    f = (a - b).dropna()
    if len(f) < 3 or f.std() == 0:
        return (f.mean() if len(f) else np.nan), np.nan, len(f)
    return f.mean(), f.mean() / (f.std() / np.sqrt(len(f))), len(f)


def rastgele_farklar(d, kol, n_sert_gun, tohum=7):
    """Her gün o günün sinyallerinden gerçek sert sayısı kadarını rastgele 'sert' say; fark dağılımı."""
    rng = np.random.default_rng(tohum)
    d = d[d[kol].notna()].reset_index(drop=True)
    gruplar = [(np.flatnonzero(d["gun"].to_numpy() == g), k) for g, k in n_sert_gun.items() if k > 0]
    sonuc = []
    for _ in range(RASTGELE_N):
        m = np.zeros(len(d), dtype=bool)
        for idx, k in gruplar:
            if len(idx) and k <= len(idx):
                m[rng.choice(idx, k, replace=False)] = True
        sonuc.append(fark(d, kol, pd.Series(m, index=d.index))[0])
    return np.array(sonuc)


def bolum(d, etiket):
    s = d["sert"]
    yaz(f"  {etiket}: sinyal {len(d)} · sert {int(s.sum())} (%{s.mean() * 100:.0f}) · gün {d['gun'].nunique()}")
    m, t, n = t_tek(d[s], "fe_k5")
    yaz(f"    sert grup  fe_k5: ort {yz(m)} (hafta-t {yz(t, 1)}, n={n})")
    m2, t2, n2 = t_tek(d[~s], "fe_k5")
    yaz(f"    diğer grup fe_k5: ort {yz(m2)} (hafta-t {yz(t2, 1)}, n={n2})")
    f, tf, nh = fark(d, "fe_k5", s)
    yaz(f"    FARK (sert − diğer) fe_k5: {yz(f)} puan (hafta-t {yz(tf, 1)}, {nh} hafta)")
    return m, f, tf


def portfoy(s, O, H, L, C, ATR, bas, bit):
    seri, isl = LS.simule(s[["gun", "sembol", "oncelik"]], O, H, L, C, ATR, 10, LS.CIKISLAR["IZ8"], bas, bit)
    return LS.olc(seri), seri, isl


def main(veri_fonk=None):
    t0 = time.time()
    d = LS.sinyaller_oku(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"))
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()) | set(d["sembol"]))
    veri = (veri_fonk or LS.fiyat_indir)(semboller + ["XU100.IS"], dt.date(2025, 1, 1))
    veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = LS.matrisle(veri)
    yaz(f"Destek + sert düşüş laboratuvarı (lab-d2) — {dt.date.today()} · {C.shape[1]} hisse fiyatı · veri {time.time() - t0:.0f} sn")
    yaz(f"Geliştirme {GEL_BAS:%Y-%m-%d} → {GEL_BIT:%Y-%m-%d} · KİLİTLİ {GEL_BIT + pd.Timedelta(days=1):%Y-%m-%d} → sonu")

    # 5 günlük getiri ve likit 150 içindeki %10 eşiği
    R5 = (C / C.shift(5) - 1).where(lambda x: x.abs() <= 0.6)
    sira = V.rolling(20, min_periods=15).mean().shift(1).rank(axis=1, ascending=False)
    evren = (sira <= EVREN_N) & R5.notna()
    esik = R5.where(evren).quantile(SERT_DILIM, axis=1).where(evren.sum(axis=1) >= 50)
    r5_uzun = R5.stack().rename("r5").reset_index()
    r5_uzun.columns = ["gun", "sembol", "r5"]
    d = d.merge(r5_uzun, on=["gun", "sembol"], how="left")
    d["esik"] = d["gun"].map(esik)
    once = len(d)
    d = d[d["r5"].notna() & d["esik"].notna()].copy()
    d["sert"] = d["r5"] <= d["esik"]
    d["hafta"] = d["gun"].dt.to_period("W")
    d["gnw"] = (d["grup"] == "guclu") & (d["a_NW_alt_bant"] == True)  # noqa: E712
    yaz(f"Sinyal (gün+hisse tekil) {once} · 5g getirisi hesaplanabilen {len(d)} · ort. eşik (likit 150'nin 10. yüzdeliği) %{esik.mean() * 100:.1f}")

    gel = d[(d["gun"] >= GEL_BAS) & (d["gun"] <= GEL_BIT)].copy()
    kil = d[d["gun"] > GEL_BIT].copy()

    # ━━━ A ━━━
    yaz("")
    yaz("━━━ A) Sert düşüşteki destek sinyalleri diğerlerinden kötü mü? (GELİŞTİRME) ━━━")
    m_sert, f, tf = bolum(gel, "geliştirme")
    A1 = (f < 0) and (tf <= -2)
    A2 = m_sert < 0
    y1 = gel[gel["gun"] < GEL_ORTA]
    y2 = gel[gel["gun"] >= GEL_ORTA]
    f1, t1, _ = fark(y1, "fe_k5", y1["sert"])
    f2, t2, _ = fark(y2, "fe_k5", y2["sert"])
    yaz(f"    yarılar: Haz–Ağu {yz(f1)} (t {yz(t1, 1)}) · Eyl–Kas {yz(f2)} (t {yz(t2, 1)})")
    A3 = (f1 < 0) and (f2 < 0)
    n_sert_gun = gel.groupby("gun")["sert"].sum().astype(int)
    rf = rastgele_farklar(gel, "fe_k5", n_sert_gun)
    kotu = (rf > f).mean() * 100
    yaz(f"    🎲 rastgele ({RASTGELE_N} kez, her gün aynı sayıda): %5-%95 aralığı {yz(np.nanpercentile(rf, 5))} / {yz(np.nanpercentile(rf, 95))} · gerçek fark rastgelelerin %{kotu:.0f}'inden kötü")
    A4 = kotu >= 95
    fk, tk, _ = fark(gel, "fk_k5", gel["sert"])
    fp, tp, _ = fark(gel, "fp_k5", gel["sert"])
    yaz(f"    karıştırıcı kontrolü: aynı günlük düşüş kovasına göre (fk_k5) fark {yz(fk)} (t {yz(tk, 1)}) · aynı güç grubuna göre (fp_k5) fark {yz(fp)} (t {yz(tp, 1)})")
    A5 = (fk < 0) and (fp < 0)

    yaz("    Portföy (IZ8, K=10, tavan/taban kilidi, maliyet %0,15 tek yön; geliştirme dönemi):")
    A6 = True
    for ad, maske in (("destek tümü", pd.Series(True, index=gel.index)), ("💪 güçlü destek", gel["grup"] == "guclu")):
        s_hep = gel[maske]
        s_fil = gel[maske & ~gel["sert"]]
        m_h, seri_h, isl_h = portfoy(s_hep, O, H, L, C, ATR, GEL_BAS, GEL_BIT)
        m_f, seri_f, isl_f = portfoy(s_fil, O, H, L, C, ATR, GEL_BAS, GEL_BIT)
        if m_h is None or m_f is None:
            yaz(f"      {ad}: veri az")
            A6 = False
            continue
        ok = (m_f["top"] >= m_h["top"]) and (m_f["dd"] >= m_h["dd"])
        A6 = A6 and ok
        yaz(f"      {ad:<16} hepsi: toplam %{yz(m_h['top'], 1)} · düşüş %{yz(m_h['dd'], 1)} · işlem {len(isl_h)}"
            f"  ||  sert çıkarılınca: toplam %{yz(m_f['top'], 1)} · düşüş %{yz(m_f['dd'], 1)} · işlem {len(isl_f)}  → {'✅' if ok else '❌'}")
    yaz("      (not: portföy her gün göreli gücü en yüksek adayları önce aldığı için iki portföy aynı çıkabilir)")
    ok = lambda x: "✅" if x else "❌"  # noqa: E731
    A_gecti = all([A1, A2, A3, A4, A5, A6])
    yaz(f"  KARAR A (geliştirme): A1 {ok(A1)} · A2 {ok(A2)} · A3 {ok(A3)} · A4 {ok(A4)} · A5 {ok(A5)} · A6 {ok(A6)}"
        + (" → geliştirmede GEÇTİ (kilitli döneme bakılacak)" if A_gecti else " → GEÇMEDİ: ayar yapılmaz, fikir elenir"))

    # ━━━ B ━━━
    yaz("")
    yaz("━━━ B) Sert grubunda 💪 güçlü + 🌊 NW sinyalleri yine iyi mi? (GELİŞTİRME) ━━━")
    gb = gel[gel["sert"] & gel["gnw"]]
    mb, tb, nb = t_tek(gb, "fe_k5")
    b1 = gb[gb["gun"] < GEL_ORTA]["fe_k5"].mean()
    b2 = gb[gb["gun"] >= GEL_ORTA]["fe_k5"].mean()
    yaz(f"    sert + güçlü + NW: n={nb} · fe_k5 ort {yz(mb)} (hafta-t {yz(tb, 1)}) · yarılar {yz(b1)} / {yz(b2)}")
    mo, _, no = t_tek(gel[~gel["sert"] & gel["gnw"]], "fe_k5")
    yaz(f"    (karşılaştırma: sert OLMAYAN güçlü + NW: n={no} · fe_k5 ort {yz(mo)})")
    if nb < B_MIN_N:
        B_durum = "yetersiz"
        yaz(f"  KARAR B: veri yetersiz (n={nb} < {B_MIN_N}) → karar yok")
    else:
        B_gecti = (mb > 0) and (b1 > 0) and (b2 > 0)
        B_durum = "gecti" if B_gecti else "gecmedi"
        yaz(f"  KARAR B (geliştirme): B1 {ok(mb > 0)} · B3 {ok((b1 > 0) and (b2 > 0))} → {'geliştirmede GEÇTİ' if B_gecti else 'GEÇMEDİ'}")

    # ━━━ Bilgi ━━━
    yaz("")
    yaz("━━━ Bilgi (karar vermez; geliştirme) ━━━")
    f10, t10, _ = fark(gel, "fe_k10", gel["sert"])
    fs, ts, _ = fark(gel, "s_k5", gel["sert"])
    yaz(f"    10 gün (fe_k10) fark {yz(f10)} (t {yz(t10, 1)}) · mutlak 5g (s_k5) fark {yz(fs)} (t {yz(ts, 1)})")

    # ━━━ KİLİTLİ ━━━
    yaz("")
    yaz("━━━ KİLİTLİ DÖNEM (son 12 ay; geliştirmede hiç bakılmadı) ━━━")
    mk, fkl, tkl = bolum(kil, "kilitli")
    kA = (fkl < 0) and (mk < 0)
    yaz(f"    kilitli koşul (fark < 0 ve sert < 0): {ok(kA)}")
    for ad, maske in (("destek tümü", pd.Series(True, index=kil.index)), ("💪 güçlü destek", kil["grup"] == "guclu")):
        m_h, _, isl_h = portfoy(kil[maske], O, H, L, C, ATR, GEL_BIT + pd.Timedelta(days=1), C.index[-1])
        m_f, _, isl_f = portfoy(kil[maske & ~kil["sert"]], O, H, L, C, ATR, GEL_BIT + pd.Timedelta(days=1), C.index[-1])
        if m_h and m_f:
            yaz(f"    portföy (bilgi) {ad:<16} hepsi: toplam %{yz(m_h['top'], 1)} · düşüş %{yz(m_h['dd'], 1)}"
                f"  ||  sert çıkarılınca: toplam %{yz(m_f['top'], 1)} · düşüş %{yz(m_f['dd'], 1)}")
    kb = kil[kil["sert"] & kil["gnw"]]
    mkb, tkb, nkb = t_tek(kb, "fe_k5")
    yaz(f"    B kilitli: sert + güçlü + NW n={nkb} · fe_k5 ort {yz(mkb)} (hafta-t {yz(tkb, 1)})")
    f10k, t10k, _ = fark(kil, "fe_k10", kil["sert"])
    yaz(f"    bilgi: 10 gün fark {yz(f10k)} (t {yz(t10k, 1)})")

    # ━━━ SONUÇ ━━━
    yaz("")
    yaz("━━━ SONUÇ ━━━")
    if A_gecti and kA:
        sonuc = "A GEÇTİ → hafta sonu filtre adayı: 'sert düşüşteki desteği bildirme' (onayla)"
        if B_durum == "gecti" and nkb > 0 and mkb > 0:
            sonuc += " · B de GEÇTİ → 💪 güçlü + 🌊 NW sinyalleri muaf"
        elif B_durum == "yetersiz":
            sonuc += " · B veri yetersiz → muafiyet yok"
        else:
            sonuc += " · B geçmedi → muafiyet yok"
    elif A_gecti:
        sonuc = "A geliştirmede geçti ama KİLİTLİ dönemde tutmadı → GEÇMEDİ, fikir elenir"
    else:
        sonuc = "A GEÇMEDİ → fikir elenir; eşik/ufuk/tanım değiştirilip yeniden denenmez"
    yaz("  " + sonuc)
    yaz("")
    yaz("Uyarı: geliştirme dönemi 6 ay; bugünkü hisse listesi; canlıda 5g getiri sinyal anı fiyatıyla hesaplanır.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_d2_ozet.txt"), "w", encoding="utf-8") as f_:
        f_.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": f"🧪🔻 lab-d2 bitti: {sonuc}. Ayrıntı: raporlar/lab_d2_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
