# -*- coding: utf-8 -*-
"""
🧪🎯 lab-p2 (23 Ara 2026) — SİNYAL BAŞINA FIRSAT (bilgi; karar vermez). Portföy büyüklüğü, nema, aynı anda kaç pozisyon YOK.
Kullanıcı 15:16: "portföyden ve endeks getirisinden bağımsız ortalama aylık % kaç kâr fırsatı doğuyor? En az 36 ay bak."
Sinyaller ve çıkışlar lab-p1 / lab-kk1 ile aynı (⭐ 2025-06 →, 🏔 ve 📈 2019 →). Her işlem: (çıkış/giriş − 1) − %0,3 maliyet = MUTLAK %;
  ayrıca piyasaya göre (aynı süre evren ortalaması düşülmüş). Ay = sinyalin geldiği ay.
Çıktı: son 36 ay ve 2019 → ; işlem başına ort./ortanca %, kazanan oranı, ort. kazanç / ort. kayıp, ayda sinyal sayısı (lab) ve
  "ayda ~14 onaylı sinyal × işlem başı ortalama" = aylık toplam fırsat (her sinyale eşit 1 birim; birimler toplanır), aylara göre dağılım.
"""
import os
import numpy as np
import pandas as pd
import laboratuvar_kk1 as K
import laboratuvar_portfoy as P
import laboratuvar_zirve as Z
SAT = []
def yaz(s=""):
    print(s, flush=True); SAT.append(str(s))
def y(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")
def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    T = P.islemler(C, H, L, V, X)
    Cn = pd.DataFrame(C.to_numpy()).ffill().to_numpy()
    idx = C.index
    temiz = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    T["mut"] = [(Cn[e, j] / Cn[i, j] - 1) * 100 - 0.3 for i, j, e in zip(T.i, T.j, T.e)]
    T["rel"] = [m - U[e - i][i] for m, i, e in zip(T.mut, T.i, T.e)]
    T["gun"] = idx[T.i.to_numpy()]
    T["ay"] = T.gun.dt.to_period("M")
    T["tut"] = T.e - T.i
    yaz("🧪🎯 lab-p2 · sinyal başına fırsat (23 Ara 2026) — BİLGİ")
    yaz("Her işlem: kapanışta al, stop/çıkış kuralı ya da en geç 20. iş günü kapanışında sat; %0,3 maliyet düşüldü. Portföy/nema/pozisyon sayısı yok.")
    son = idx[-22]
    for ad, bas in (("SON 36 AY", son - pd.DateOffset(months=36)), ("2019 →", pd.Timestamp("2019-01-01"))):
        yaz(f"\n━━ {ad} ({bas.date()} → {son.date()})")
        for tur in ("🏔", "📈", "⭐", "HEPSİ (🏔+📈)"):
            g = T[(T.gun >= bas) & (T.gun <= son)]
            g = g[g.tur.isin(["🏔", "📈"])] if tur.startswith("HEPSİ") else g[g.tur == tur]
            if len(g) < 30:
                continue
            aylar = g.groupby("ay")
            ay_ort = aylar.mut.mean()
            ilk = g.gun.min().date()
            kz, ky = g.mut[g.mut > 0], g.mut[g.mut <= 0]
            yaz(f"  {tur}: {len(g)} işlem ({ilk} →) · işlem başına MUTLAK ort {y(g.mut.mean())}% · ortanca {y(g.mut.median())}% · piyasaya göre {y(g.rel.mean())} puan"
                f" · kazanan %{(g.mut > 0).mean()*100:.0f} (ort {y(kz.mean(),1)}%) · kaybeden ort {y(ky.mean(),1)}% · ort. tutma {g.tut.mean():.1f} gün")
            yaz(f"     aylara göre işlem başı ortalama: ort {y(ay_ort.mean())}% · ortanca {y(ay_ort.median())}% · eksi ay %{(ay_ort < 0).mean()*100:.0f}"
                f" · en kötü ay {y(ay_ort.min(),1)}% · en iyi ay {y(ay_ort.max(),1)}% · {len(ay_ort)} ay")
            yaz(f"     ayda ~14 onaylı sinyal × işlem başı ortalama = aylık toplam fırsat ≈ {y(14 * g.mut.mean(), 0)}% (her sinyale 1 birim, birimler toplanır)")
        g = T[(T.gun >= bas) & (T.gun <= son) & T.tur.isin(["🏔", "📈"])]
        yl = g.groupby(g.gun.dt.year).mut.agg(["mean", "count"])
        yaz("  Yıllara göre (🏔+📈, işlem başı mutlak ort): " + " · ".join(f"{a}: {y(r['mean'],1)}% (n {int(r['count'])})" for a, r in yl.iterrows()))
if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback; yaz("⚠️ HATA:\n" + traceback.format_exc()); raise
    finally:
        if os.environ.get("SAHTE") != "1":
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_firsat_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
