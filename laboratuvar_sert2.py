# lab-t4b · KEŞİF (kural testi değil), 7 Ara 2026 20:05. Kullanıcı sorusu 19:58: sert düşüş günü uyarısı (lab-t4, gün ≤ −%5 →
# 5 günde tüm hisselere göre −2,4) endeks de sert düştüğü günlerde de geçerli mi? Hisseye özgü düşüş mü, piyasayla birlikte düşüş mü?
# Ölçü fe_k5 (tüm hisselere göre). Gruplar (önceden yazıldı):
#   S1 hisse ≤ −5 ve endeks ≤ −2 (piyasayla birlikte sert)  · S2 hisse ≤ −5 ve endeks > −2 (hisseye özgü)
#   R  hisse − endeks ≤ −5 (endekse göre sert; endeks ne olursa olsun) · kıyas: hisse > −5 olan diğer sinyaller.
# Çıktı yalnız bilgi: uyarının tanımı değişecekse ayrıca kullanıcıya sunulur, canlı takiple doğrulanır.
import os
import numpy as np, pandas as pd, yfinance as yf

RAPOR = "raporlar"


def gun_farki(a, b):
    ga, gb = a.groupby("gun")["fe_k5"].mean(), b.groupby("gun")["fe_k5"].mean()
    o = ga.index.intersection(gb.index)
    f = ga[o] - gb[o]
    return (f.mean(), f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) > 2 else np.nan, len(f))


def main():
    d = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False,
                    usecols=["gun", "gun_get", "gg126", "fe_k5"]).dropna(subset=["gun_get", "fe_k5"])
    x = yf.Ticker("XU100.IS").history(start="2025-05-01", interval="1d", auto_adjust=True)["Close"]
    x.index = x.index.tz_localize(None).normalize().strftime("%Y-%m-%d")
    xr = (x.pct_change() * 100).rename("xu")
    d = d.merge(xr, left_on="gun", right_index=True, how="left").dropna(subset=["xu"])
    d["rel"] = d["gun_get"] - d["xu"]
    kiyas = d[d.gun_get > -5]
    s = [f"🧪 lab-t4b keşif · sert düşüş: endekse göre mi? · {len(d)} sinyal (endeks verisi eşleşen)"]
    for ad, m in (("S1 hisse ≤ −5 VE endeks ≤ −2 (piyasayla birlikte)", (d.gun_get <= -5) & (d.xu <= -2)),
                  ("S2 hisse ≤ −5 VE endeks > −2 (hisseye özgü)", (d.gun_get <= -5) & (d.xu > -2)),
                  ("R  hisse − endeks ≤ −5 (endekse göre sert)", d.rel <= -5),
                  ("R2 hisse − endeks ≤ −5 VE endeks ≤ −2", (d.rel <= -5) & (d.xu <= -2))):
        g = d[m]
        mm, tt, nn = gun_farki(g, kiyas)
        don = []
        for b0, b1 in (("2025-06-12", "2025-09-05"), ("2025-09-06", "2025-11-30"), ("2025-12-01", "2099")):
            gg, kk = g[(g.gun >= b0) & (g.gun <= b1)], kiyas[(kiyas.gun >= b0) & (kiyas.gun <= b1)]
            don.append(gun_farki(gg, kk)[0] if len(gg) > 5 else np.nan)
        s.append(f"{ad}: n {len(g)} · {g.gun.nunique()} gün · 5 gün tüm hisselere göre {g.fe_k5.mean():+.2f} · "
                 f"diğerlerine göre fark {mm:+.2f} (t {tt:+.1f}, {nn} gün) · dönemler " + " / ".join(f"{v:+.2f}" for v in don))
    metin = "\n".join(s)
    print(metin)
    open(os.path.join(RAPOR, "lab_sert2_ozet.txt"), "w").write(metin + "\n")


if __name__ == "__main__":
    main()
