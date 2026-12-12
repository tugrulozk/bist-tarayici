# -*- coding: utf-8 -*-
"""
# SONUÇ (12 Ara ~21:46): ÜÇÜ DE GEÇMEDİ — T1 −0,27 (t −1,1) · T3 +0,03 (t 0,2; düşmüş rastgele hisseden 19/20 iyi ama fark küçük) · T2 −0,18, fark −0,29. Karıştırılmış kontrol ~0. Elendi; eşik/pencere değiştirilip yeniden denenmez.
🧪📈 Düşen trend dönüşü laboratuvarı (lab-t1/t2/t3, 12 Aralık 2026) — canlı botlara DOKUNMAZ. 🏔 sistemine dokunmaz.

━━━ ÖNCEDEN KAYITLI KURALLAR (12 Ara 2026 ~21:40, veri İNMEDEN yazıldı [saat düzeltmesi: commit acd9c98 21:43]; kullanıcı 21:40 "üçünü de deneyelim") ━━━
Neden   : mevcut düşen trend kırılımı (4 saatlik çizgi) canlıda ve testte zayıf; ~15 süzgeçten yalnız 💪 işe yaradı. Kullanıcının
          hedefi: "dip yapıp trendi bozup yukarı dönen" hisseyi yakalamak. Üç kural tanımı sınanıyor (günlük grafik):
Veri    : lab-z1 ile aynı (Yahoo günlük, hisseler.txt, 2018-01 → bugün; |günlük getiri| > %11 gün bozuk; ileri 20 günde bozuk gün
          olan sinyal atılır) + XU100.IS (T2 için; inmezse evren ortalaması endeksi kullanılır ve yazılır).
Evren   : önceki 20 gün ort. işlem tutarı ≥ 10 mn TL ve ≥ 260 gün geçmiş (lab-z1).
Tepe/dip: günlük "dönüm noktası" = H[p], p'nin 5 gün öncesi ve sonrasının en yükseği (dip: L, en düşüğü). Ancak p+5'te KESİNLEŞİR;
          t günü yalnız t−1'e kadar kesinleşmiş noktalar kullanılır (ileriye bakma yok).
D (düşüş yapısı, t−1'de): kapanış son 126 günün en yükseğinin en az %15 altında VE 63 gün önceki kapanıştan düşük.
Giriş   : t KAPANIŞI. Aynı hissede aynı türden sinyal sonrası 20 iş günü yeni sinyal yok.
  T3 📉➚ günlük düşen trend çizgisi kırılımı: p1 = son 120 günün (t−120..t−6) en yüksek kesin tepesi; p2 = p1'den sonraki en son kesin
          tepe, H[p2] < H[p1], p2 − p1 ≥ 10 gün. Çizgi (p1,H[p1])→(p2,H[p2]). Geçerli: p1..t−1 arasında hiçbir kapanış çizginin üstünde
          değil. Sinyal: D ve C[t] > çizgi(t) ve C[t−1] ≤ çizgi(t−1).
  T1 🔄 Dow dönüşü (yükselen dip + son tepeyi aşma): L1 = son 120 günün en düşük kesin dibi; L2 = L1'den sonraki en son kesin dip,
          L[L2] > L[L1]; T = L1'den sonraki en son kesin tepe. Sinyal: D ve C[t] > H[T] ve C[t−1] ≤ H[T].
  T2 📊 göreli güç önce döner (T3'ün içinde): RS = C / endeks. T3 sinyalinde RS[t] ≥ 0,97 × max(RS[t−63..t−1]) olanlar ("RS dönmüş")
          ile olmayanlar.
Ölçü    : lab-z1 ile aynı: 5 günlük getiri, aynı gün evrenin ORTALAMASINA göre (puan); t-değeri gün bazında. Maliyet hariç.
GEÇME   : bu haftanın 3.-5. testleri → t eşiği 2,5.
  T1, T3 (altısı birden): Ö1 ort ≥ +1,0 puan ve t ≥ 2,5 · Ö2 üç eşit zaman diliminin üçünde > 0 · Ö3 son 12 ay > 0 ·
          Ö4 evrenden rastgele 20 setin ≥ 18'inden iyi · Ö5 n ≥ 100 ·
          Ö6 (YENİ, daha sıkı) aynı gün D yapısındaki (düşüşteki) hisselerden rastgele 20 setin ≥ 18'inden iyi
          (kırılım, "düşmüş hisse" olmanın ötesinde bir şey katıyor mu?).
  T2: RS dönmüş grup T3 ölçütlerinin altısını da geçer VE RS dönmüş − dönmemiş fark ≥ +1,0 puan, t ≥ 2,5 (gün ortalamaları
          üzerinden, Welch), üç zaman diliminde fark > 0, RS dönmüş n ≥ 100.
Karar   : geçen tür → canlı RADAR'ın yerini alacak aday (önce canlı takip, kullanıcı onayı). Geçmeyen ELENİR; pencere/eşik
          (5 gün, %15, 120 gün, 0,97 …) değiştirilip yeniden denenmez.
İkincil (bilgi, karar vermez): 10/20 gün; ertesi açılış girişi; 💪 içinde/dışında; hacim ≥ 1,5×; 2×ATR stoplu 10 gün işlem.
Deneme  : SAHTE=1 rastgele yürüyüş (~0 çıkmalı) · KARISTIR=1 ileri getiriler gün içinde karıştırılır (~0 çıkmalı).
Çıktı   : raporlar/lab_donus_ozet.txt · raporlar/lab_donus_sinyaller.csv.gz
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as LZ

RAPOR = "raporlar"
K_PIV = 5
PENCERE = 120
D_ALT = 0.85
RS_TOL = 0.97
SAT = LZ.SAT          # lab-z1 yazdırma tamponunu paylaş
yaz, v = LZ.yaz, LZ.v


def pivotlar(X, yuksek=True):
    """Dönüm noktası maskesi (p günü), kesinleşme p+K_PIV."""
    w = 2 * K_PIV + 1
    r = X.rolling(w, center=True, min_periods=w)
    return (X == (r.max() if yuksek else r.min())) & X.notna()


def endeks_al(C, evren):
    if os.environ.get("SAHTE") == "1":
        return None, "evren ortalaması (sahte veri)"
    try:
        from laboratuvar_sistem import fiyat_indir
        x = fiyat_indir(["XU100.IS"], LZ.BAS).get("XU100.IS")
        if x is not None and len(x) > 500:
            return x["Close"].reindex(C.index).ffill(), "XU100"
    except Exception:  # noqa: BLE001
        pass
    return None, "evren ortalaması (XU100 inmedi)"


def tara(H, L, C):
    """Her hisse için T1 ve T3 sinyal maskeleri (D şartı sonra eklenir)."""
    PH, PL = pivotlar(H, True).to_numpy(), pivotlar(L, False).to_numpy()
    Hn, Ln, Cn = H.to_numpy(), L.to_numpy(), C.to_numpy()
    T1 = np.zeros(C.shape, bool)
    T3 = np.zeros(C.shape, bool)
    n = C.shape[0]
    for j in range(C.shape[1]):
        ph, pl = np.flatnonzero(PH[:, j]), np.flatnonzero(PL[:, j])
        c, h, lo = Cn[:, j], Hn[:, j], Ln[:, j]
        for t in range(PENCERE + K_PIV + 2, n):
            if not np.isfinite(c[t]) or not np.isfinite(c[t - 1]):
                continue
            kes = t - 1 - K_PIV                       # t−1'de kesinleşmiş son nokta indeksi
            # ---- T3
            a = ph[(ph >= t - PENCERE) & (ph <= kes)]
            if len(a) >= 2:
                p1 = a[np.argmax(h[a])]
                sonra = a[(a > p1) & (h[a] < h[p1]) & (a - p1 >= 10)]
                if len(sonra):
                    p2 = sonra[-1]
                    egim = (h[p2] - h[p1]) / (p2 - p1)
                    cz = lambda i: h[p1] + egim * (i - p1)
                    if c[t] > cz(t) and c[t - 1] <= cz(t - 1):
                        ara = np.arange(p1, t)
                        cc = c[ara]
                        if np.all(~np.isfinite(cc) | (cc <= cz(ara) + 1e-12)):
                            T3[t, j] = True
            # ---- T1
            b = pl[(pl >= t - PENCERE) & (pl <= kes)]
            if len(b) >= 2:
                l1 = b[np.argmin(lo[b])]
                sonra = b[b > l1]
                if len(sonra) and lo[sonra[-1]] > lo[l1]:
                    tp = ph[(ph > l1) & (ph <= kes)]
                    if len(tp):
                        seviye = h[tp[-1]]
                        if c[t] > seviye and c[t - 1] <= seviye:
                            T1[t, j] = True
    return (pd.DataFrame(T1, index=C.index, columns=C.columns), pd.DataFrame(T3, index=C.index, columns=C.columns))


def tablo(m, ileri, acilis, gg_rel, hacim, C, a14, RS, temiz, ad):
    m = LZ.soguma(m.fillna(False) & temiz, 20)
    st = m.stack()
    st = st[st]
    idx = st.index
    df = pd.DataFrame({"gun": idx.get_level_values(0), "sembol": idx.get_level_values(1)})
    for k in LZ.UFUKLAR:
        df[f"g{k}"] = ileri[k].stack().reindex(idx).to_numpy()
    df["acilis5"] = acilis.stack().reindex(idx).to_numpy()
    df["med5"] = ileri["med5"].stack().reindex(idx).to_numpy()
    df["gg126"] = gg_rel.stack().reindex(idx).to_numpy()
    df["hacim_x"] = hacim.stack().reindex(idx).to_numpy()
    df["giris"] = C.stack().reindex(idx).to_numpy()
    df["atr"] = a14.stack().reindex(idx).to_numpy()
    rs_tepe = RS.rolling(63, min_periods=50).max().shift(1)
    df["rs_donmus"] = (RS >= RS_TOL * rs_tepe).stack().reindex(idx).to_numpy()
    df["tur"] = ad
    return df.dropna(subset=["g5"])


def plasebo_D(df, ileri5, Dm, n=20, tohum=17):
    """Ö6: aynı gün D yapısındaki (düşüşteki) hisselerden rastgele seçim."""
    return LZ.plasebo(df, ileri5, Dm, n=n, tohum=tohum)


def welch(a, b):
    a, b = a.dropna(), b.dropna()
    if len(a) < 3 or len(b) < 3:
        return np.nan, np.nan
    f = a.mean() - b.mean()
    return f, f / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))


def main():
    O, H, L, C, V = LZ.veri()
    sahte = os.environ.get("SAHTE") == "1"
    yaz("🧪📈 lab-t1/t2/t3 · Düşen trend dönüşü (12 Ara 2026) — 🏔'ye dokunmaz")
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}" + (" · ⚠️ SAHTE VERİ" if sahte else ""))
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    tut = V.rolling(20, min_periods=15).mean().shift(1)
    evren = (tut >= LZ.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    bozuk_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~bozuk_ileri & ~bozuk
    ileri = {}
    for k in LZ.UFUKLAR:
        g = (C.shift(-k) / C - 1).where(temiz)
        ileri[k] = g.sub(g.mean(axis=1), axis=0) * 100
        if k == 5:
            ileri["med5"] = g.sub(g.median(axis=1), axis=0) * 100
    acilis = (C.shift(-5) / O.shift(-1) - 1).where(temiz)
    acilis = acilis.sub(acilis.mean(axis=1), axis=0) * 100
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(temiz).median(axis=1), axis=0)
    hacim = V / V.rolling(20, min_periods=15).mean().shift(1)
    a14 = LZ.atr(H, L, C, 14)
    D = ((C.shift(1) <= D_ALT * H.rolling(126, min_periods=120).max().shift(1)) & (C.shift(1) < C.shift(64))).fillna(False)
    Dm = D & temiz
    XU, ek = endeks_al(C, evren)
    if XU is None:
        XU = (1 + r1.where(temiz & ~bozuk).mean(axis=1).fillna(0)).cumprod()
    RS = C.div(XU, axis=0)
    yaz(f"Endeks (T2): {ek} · D yapısındaki hisse-gün oranı %{Dm.to_numpy().sum() / max(1, temiz.to_numpy().sum()) * 100:.0f}")

    T1, T3 = tara(H, L, C)
    tab = {ad: tablo(m & D, ileri, acilis, gg_rel, hacim, C, a14, RS, temiz, ad) for ad, m in (("T1", T1), ("T3", T3))}
    if os.environ.get("KARISTIR") == "1":
        yaz("⚠️ KARIŞTIRILMIŞ: ileri getiriler her gün kendi içinde karıştırıldı (sonuç ~0 olmalı)")
        rng = np.random.default_rng(3)
        for ad, df in tab.items():
            for k in LZ.UFUKLAR:
                E = ileri[k].where(temiz)
                df[f"g{k}"] = [(lambda a: rng.choice(a) if len(a) else np.nan)(E.loc[g].dropna().to_numpy()) for g in df.gun]
            tab[ad] = df.dropna(subset=["g5"])
    son = C.index[-1]
    sonuc = {}

    def ek_olcut(df):
        pl = plasebo_D(df, ileri[5], Dm)
        m = LZ.tst(LZ.gun_ort(df, "g5"))[0]
        k = int((m > pl).sum())
        yaz(f"  Ö6 düşüşteki hisselerden rastgele 20 setin {k}'inden iyi (rastgele ort {v(pl.mean())}): {'✅' if k >= 18 else '❌'}")
        return k >= 18

    for ad, bas in (("T1", "🔄 Dow dönüşü: yükselen dip + son tepeyi aşma"), ("T3", "📉➚ günlük düşen trend çizgisi kırılımı")):
        df = tab[ad]
        g = LZ.degerlendir(ad, bas, df, ileri, temiz, son)
        g6 = ek_olcut(df) if len(df) else False
        sonuc[ad] = g and g6
        yaz(f"  NİHAİ ({ad}, Ö1-Ö6): {'✅ GEÇTİ' if sonuc[ad] else '❌ GEÇMEDİ'}")
        if len(df):
            isl = LZ.atr_islem(df, O, H, L, C, a14)
            isl = isl[np.isfinite(isl)]
            if len(isl):
                yaz(f"  · bilgi: 2×ATR stoplu 10 günlük işlem (maliyet dahil, mutlak): ort %{v(isl.mean())} · kazanan %{(isl > 0).mean() * 100:.0f}")

    # ---- T2: T3 içinde RS dönmüş / dönmemiş
    df = tab["T3"]
    rs, nrs = df[df.rs_donmus == True], df[df.rs_donmus == False]  # noqa: E712
    gA = LZ.degerlendir("T2", "📊 göreli güç önce dönmüş T3 kırılımları", rs, ileri, temiz, son) if len(rs) else False
    gA = gA and (ek_olcut(rs) if len(rs) else False)
    sa, sb = LZ.gun_ort(rs, "g5"), LZ.gun_ort(nrs, "g5")
    f, t = welch(sa, sb)
    gunler = sorted(set(df.gun))
    parca = np.array_split(np.array(gunler), 3)
    don = [LZ.gun_ort(rs[rs.gun.isin(p)], "g5").mean() - LZ.gun_ort(nrs[nrs.gun.isin(p)], "g5").mean() for p in parca]
    gB = (f >= 1.0) and (t >= 2.5) and all(np.isfinite(d) and d > 0 for d in don) and len(rs) >= 100
    yaz(f"  T2 fark (RS dönmüş n {len(rs)} − dönmemiş n {len(nrs)}): {v(f)} puan (t {v(t, 1)}) · dönemler {' / '.join(v(d) for d in don)} → {'✅' if gB else '❌'}")
    sonuc["T2"] = gA and gB
    yaz(f"  NİHAİ (T2): {'✅ GEÇTİ' if sonuc['T2'] else '❌ GEÇMEDİ'}")

    yaz("\nÖzet: " + " · ".join(f"{a} {'GEÇTİ' if g else 'geçmedi'}" for a, g in sonuc.items()))
    yaz("Kıyas: 🏔 lab-z1 5 gün +1,10 (t 4,5) · mevcut radar (💪, 4 saatlik çizgi) ~+0,3 (medyana göre).")
    os.makedirs(RAPOR, exist_ok=True)
    if not sahte and os.environ.get("KARISTIR") != "1":
        pd.concat(tab.values()).to_csv(f"{RAPOR}/lab_donus_sinyaller.csv.gz", index=False)
    adi = "lab_donus_ozet.txt" if not sahte else "lab_donus_sahte.txt"
    if os.environ.get("KARISTIR") == "1":
        adi = "lab_donus_karistir.txt"
    with open(f"{RAPOR}/{adi}", "w", encoding="utf-8") as fh:
        fh.write("\n".join(SAT) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet and not sahte:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪📈 Düşen trend dönüşü laboratuvarı bitti. Ayrıntı: raporlar/" + adi}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
