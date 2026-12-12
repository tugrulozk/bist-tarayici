# -*- coding: utf-8 -*-
"""
🧪🐸 lab-f1 (12 Aralık 2026) — "Sessiz yükseliş" (Frog in the Pan, Da-Gurun-Warachka 2014). Canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (12 Ara 2026, veri İNMEDEN ve sonuç GÖRÜLMEDEN yazıldı; geçerli saat = commit saati) ━━━
Fikir   : Güçlü hisseler içinde gücünü çok sayıda küçük artı günle kazananlar ("sessiz", 🐸), gücünü az sayıda büyük
          sıçramayla kazananlardan sonraki günlerde daha iyi gider (yatırımcı küçük adımları geç fark eder).
Ölçü ID : Sinyal gününden ÖNCEKİ 126 iş günü (≈6 ay, 💪 ile aynı pencere), her gün hissenin getirisi − o gün tüm hisselerin
          medyan getirisi (fazla getiri). |günlük getiri| > %11 olan gün (bedelsiz/veri hatası) sayılmaz; en az 100 geçerli gün.
          ID = (eksi gün sayısı − artı gün sayısı) / geçerli gün. 💪 hissede fazla getiri artı olduğu için işaret çarpanı +1.
          Düşük ID = sessiz (çok sayıda küçük artı gün).
Evren   : ⭐ = 💪 (gg126 ≥ +10) + 🌊 NW alt bant + 🚨 değil (lab-d3 ile birebir aynı; raporlar/lab_destek_sinyaller.csv.gz).
🐸      : ⭐ içinde ID en düşük üçte bir (tüm ⭐ havuzunda, sınır önceden bilinmiyor).
Sonuç   : fe_k5 = 5 gün fazla getiri (tüm hisselere göre). Karşılaştırma aynı günlerde (gün ortalaması farkı), t gün bazında.
KARAR (hepsi gerekli, yoksa GEÇMEDİ):
  1) fark (🐸 − diğer ⭐) ≥ +1,0 puan
  2) t ≥ 2,6  (bu hafta 6. test; protokol 3-4 test → 2,5, daha fazlası → daha yüksek)
  3) üç dönemde de fark > 0
  4) güç kontrolü: 🥇 (gg126 ≥ 66) içinde VE 🥇 olmayan ⭐ içinde 🐸 ortalaması > diğerleri (fark yalnız güç farkı olmasın)
  5) plasebo: ⭐'ler 300 kez rastgele üçte bire bölünür; gerçek t bu 300 t'nin %95'inden büyük olmalı
     (sahte veri denemesinde ilk yazılan "3 tohumda |t|<2" şartı saf şansla bozulabildiği için, GERÇEK VERİ GÖRÜLMEDEN değiştirildi)
Geçerse yalnız ÖNERİ: ⭐ mesajına 🐸 bilgi satırı / öncelik (canlı değişiklik ayrıca onayla, hafta sonu kuralına göre).
Bilgi (karar vermez): 1/3/10 gün; ID ile 6 ay gücü ilişkisi; 💪 🏔 sinyallerinde (lab_zirve_sinyaller) aynı bölme g5/g20.
Deneme  : SAHTE=1 rastgele yürüyüş fiyatı (fark ≈ 0 çıkmalı) · ETKI=1 sahte fiyata yapay etki eklenir (kod etkiyi bulmalı).
Çıktı   : raporlar/lab_fip_ozet.txt
Teknik not (12 Ara, sonuç görülmeden): ilk çalışma bilgi satırındaki Spearman (scipy yok) yüzünden çöktü; sıra korelasyonu
          scipy'siz hesaplanacak şekilde değiştirildi, hata olursa dosyaya yazılır. Karar kuralları aynı.
"""
import os

import numpy as np
import pandas as pd

RAPOR = "raporlar"
BAS = "2018-01-01"
PENCERE, MIN_GUN = 126, 100
T_ESIK, FARK_ESIK = 2.6, 1.0
SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def fiyatlar(semboller):
    if SAHTE:
        rng = np.random.default_rng(5)
        g = pd.bdate_range(BAS, "2026-12-11")
        r = rng.normal(0, 0.025, (len(g), len(semboller)))
        return pd.DataFrame(10 * np.exp(np.cumsum(r, axis=0)), index=g, columns=semboller)
    from laboratuvar_sistem import fiyat_indir, matrisle
    return matrisle(fiyat_indir(semboller, BAS))[3]


def id_matris(C):
    r = C.pct_change(fill_method=None)
    r = r.where(r.abs() <= 0.11)
    ex = r.sub(r.median(axis=1), axis=0)
    gecerli = ex.notna().astype(float)
    pos = (ex > 0).astype(float).where(ex.notna(), 0.0)
    neg = (ex < 0).astype(float).where(ex.notna(), 0.0)
    n = gecerli.rolling(PENCERE, min_periods=1).sum()
    I = (neg.rolling(PENCERE, min_periods=1).sum() - pos.rolling(PENCERE, min_periods=1).sum()) / n
    return I.where(n >= MIN_GUN)


def id_bul(I, df):
    """Sinyal gününden ÖNCEKİ son işlem gününün ID'si (sinyal günü pencereye girmez)."""
    tarih = pd.to_datetime(df.gun).to_numpy()
    sira = np.searchsorted(I.index.to_numpy(), tarih, side="left") - 1
    kol = {s: k for k, s in enumerate(I.columns)}
    A = I.to_numpy()
    out = np.full(len(df), np.nan)
    for k, (i, s) in enumerate(zip(sira, df.sembol)):
        if i >= 0 and s in kol:
            out[k] = A[i, kol[s]]
    return out


def karsi(a, b, c="fe_k5"):
    ga, gb = a.groupby("gun")[c].mean(), b.groupby("gun")[c].mean()
    o = ga.index.intersection(gb.index)
    f = ga[o] - gb[o]
    t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) > 2 else np.nan
    return f.mean(), t, len(f)


def main():
    D = pd.read_csv(f"{RAPOR}/lab_destek_sinyaller.csv.gz", low_memory=False,
                    usecols=["sembol", "gun", "gun_get", "gg126", "a_NW_alt_bant", "fe_k1", "fe_k3", "fe_k5", "fe_k10"]).dropna(subset=["fe_k5", "gg126"])
    Zs = pd.read_csv(f"{RAPOR}/lab_zirve_sinyaller.csv.gz")
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()) | set(D.sembol) | set(Zs.sembol))
    C = fiyatlar(semboller)
    yaz("🧪🐸 lab-f1 · Sessiz yükseliş (Frog in the Pan) ⭐ içinde (12 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    I = id_matris(C)

    D["rel"] = D.gun_get - D.groupby("gun").gun_get.transform("median")
    Y = D[(D.gg126 >= 10) & (D.a_NW_alt_bant.astype(str) == "True") & ~(D.rel <= -5)].copy()
    Y["ID"] = id_bul(I, Y)
    eksik = Y.ID.isna().sum()
    Y = Y.dropna(subset=["ID"]).copy()
    if ETKI:  # deneme: düşük ID'ye yapay +3 puan → kod bulmalı
        Y["fe_k5"] = Y.fe_k5 + np.where(Y.ID <= Y.ID.quantile(1 / 3), 3.0, 0.0)
    gs = sorted(Y.gun.unique())
    p = np.array_split(gs, 3)
    Y["dn"] = Y.gun.map({g: i for i, a in enumerate(p) for g in a})
    q = Y.ID.quantile(1 / 3)
    m = Y.ID <= q
    a, b = Y[m], Y[~m]
    yaz(f"⭐ (🚨 hariç): {len(Y)} sinyal, {Y.gun.nunique()} gün (ID hesaplanamayan {eksik} atıldı) · 🐸 sınırı ID ≤ {q:.3f} · ID aralığı {Y.ID.min():.2f} … {Y.ID.max():.2f}")
    f, t, n = karsi(a, b)
    don = [karsi(a[a.dn == i], b[b.dn == i])[0] for i in range(3)]
    ust = Y.gg126 >= 66
    guc = [(Y[k & m].fe_k5.mean() - Y[k & ~m].fe_k5.mean(), (k & m).sum(), (k & ~m).sum()) for k in (ust, ~ust)]
    kar = []
    for tohum in range(300):
        mk = pd.Series(np.random.default_rng(tohum).permutation(m.to_numpy()), index=Y.index)
        kar.append(karsi(Y[mk], Y[~mk])[1])
    p95 = np.nanpercentile(kar, 95)
    sart = [f >= FARK_ESIK, t >= T_ESIK, all(d > 0 for d in don), all(g[0] > 0 for g in guc), t > p95]
    gec = all(sart)
    yaz("")
    yaz(f"KARAR · 🐸 n {len(a)} 5g {v(a.fe_k5.mean())} | diğer ⭐ n {len(b)} 5g {v(b.fe_k5.mean())} | fark {v(f)} (t {v(t, 1)}, {n} gün)")
    yaz("  dönemler: " + " / ".join(v(d) for d in don))
    yaz(f"  güç kontrolü: 🥇 içinde fark {v(guc[0][0])} (n {guc[0][1]}/{guc[0][2]}) · 🥇 dışı fark {v(guc[1][0])} (n {guc[1][1]}/{guc[1][2]})")
    yaz(f"  plasebo (300 rastgele bölme): t ortalama {v(np.nanmean(kar), 2)}, %95 sınırı {v(p95, 2)}")
    yaz("  şartlar (fark ≥ +1 · t ≥ 2,6 · 3 dönem + · güç kontrolü + · t > plasebo %95): " + " ".join("✅" if s else "❌" for s in sart))
    yaz(f"SONUÇ: {'GEÇTİ → öneri: ⭐ mesajına 🐸 bilgisi/öncelik (onayla)' if gec else 'GEÇMEDİ → değişiklik yok, fikir 14 elenir'}")
    yaz("")
    yaz("Bilgi (karar vermez):")
    for c, k in (("fe_k1", 1), ("fe_k3", 3), ("fe_k10", 10)):
        fb, tb, _ = karsi(a.dropna(subset=[c]), b.dropna(subset=[c]), c)
        yaz(f"  {k} gün: 🐸 {v(a[c].mean())} / diğer {v(b[c].mean())} · fark {v(fb)} (t {v(tb, 1)})")
    yaz(f"  ID ile 6 ay gücü sıra ilişkisi (Spearman): {Y.ID.rank().corr(Y.gg126.rank()):+.2f}".replace(".", ","))
    for etiket, lo, hi in (("ID en düşük üçte bir", -9, q), ("orta", q, Y.ID.quantile(2 / 3)), ("en yüksek üçte bir", Y.ID.quantile(2 / 3), 9)):
        s = Y[(Y.ID > lo) & (Y.ID <= hi)] if lo > -9 else Y[Y.ID <= hi]
        yaz(f"  {etiket}: n {len(s)} 5g {v(s.fe_k5.mean())} · 6 ay gücü medyan {s.gg126.median():.0f}")
    # 🏔 bilgi
    Zs["ID"] = id_bul(I, Zs)
    G = Zs[(Zs.gg126 >= 10)].dropna(subset=["ID", "g5", "g20"]).copy()
    if len(G) > 30:
        qz = G.ID.quantile(1 / 3)
        za, zb = G[G.ID <= qz], G[G.ID > qz]
        for c in ("g5", "g20"):
            d = za[c].mean() - zb[c].mean()
            se = np.sqrt(za[c].var() / len(za) + zb[c].var() / len(zb))
            yaz(f"  💪 🏔 {c}: 🐸 n {len(za)} {v(za[c].mean())} / diğer n {len(zb)} {v(zb[c].mean())} · fark {v(d)} (t {v(d / se, 1)}) — 🏔'ye dokunulmaz, yalnız bilgi")
    if not SAHTE:
        os.makedirs(RAPOR, exist_ok=True)
        open(f"{RAPOR}/lab_fip_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  (teknik: çökse de o ana kadarki satırlar + hata dosyaya yazılsın)
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        if not SAHTE:
            os.makedirs(RAPOR, exist_ok=True)
            open(f"{RAPOR}/lab_fip_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
        raise
