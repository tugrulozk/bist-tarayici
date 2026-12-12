# -*- coding: utf-8 -*-
# SONUÇ (12 Ara ~21:26): GEÇMEDİ — 🔻 YENİ +1,03 / ilk +0,64; aynı günlerde fark +0,02 (t 0,1), dönemler −0,51/+0,20/+0,43. Fikir 8 elendi, değişiklik yok.
# lab-d5 (12 Ara 2026) — Fikir 8: "🔻 YENİ DESTEK" ⭐ sinyalleri ilk desteklerden daha mı zayıf?
#
# ÖN KAYIT (sonuç görülmeden yazıldı, 12 Ara ~21:22; commit d1bd2d7 21:24):
#   Evren   : ⭐ = 💪 gg126 ≥ +10 · 🌊 NW alt bant ana destekte · 🚨 değil (gün getirisi − günün medyanı > −5). lab-d3 ile aynı.
#   Grup    : 🔻 YENİ = aynı gün, aynı hissede DAHA ÖNCE kaydedilmiş bir sinyal var ve o sinyalin destek_alt'ı bu sinyalin
#             destek_ust'ünden yüksek (yani üstteki destek bozuldu, fiyat alttaki desteğe geldi). Botun 🔻 YENİ DESTEK mantığı
#             (günlük kayıt, f < önceki destek_alt) ile aynı. Karşı grup: geri kalan ⭐'ler.
#   DÜZELTME (12 Ara ~21:25, sonuç görülmeden; commit fd5e2b5; sahte veri yakaladı): veri seti hisse başına günde YALNIZ İLK sinyali tutuyor
#             (laboratuvar_destek.py satır ~239) → aynı gün tanımıyla 🔻 YENİ hiç yok. Tanım şöyle değişti:
#             🔻 YENİ = aynı hissede SON 5 İŞ GÜNÜ İÇİNDE (bugün hariç) bir sinyal var ve onun destek_alt'ı bu sinyalin
#             destek_ust'ünden yüksek. Bu, botun gün içi 🔻 YENİ DESTEK'inin birebir aynısı değil, yakın bir vekili
#             ("üstteki desteği yakın zamanda bozulmuş hissenin alttaki desteği"). Diğer her şey (ölçü, eşik, ≥100) aynı.
#   Ölçü    : fe_k5 (5 gün, tüm hisselere göre fazla getiri), günlük ortalamaların farkı (lab-d3 ile aynı karşılaştırma).
#   GEÇME   : 🔻 YENİ "zayıf" sayılır ancak: fark ≤ −1,0 puan VE t ≤ −2,4 VE üç dönemin üçünde de fark < 0
#             VE 🔻 YENİ grubunda en az 100 sinyal. Bu haftanın 1. testi → t eşiği 2,4.
#   Sonuç   : GEÇERSE 🔻 YENİ ⭐'ler sessize alınması hafta sonu kullanıcıya önerilir (yeni sürüm). GEÇMEZSE değişiklik yok,
#             fikir 8 elenir. Örnek < 100 ise "karar yok". Sonuca göre eşik/tanım DEĞİŞTİRİLMEZ.
#   Bilgi   : 1/3/10 gün; son 5 günde sinyal vermiş ama desteği bozulmamış ⭐'ler — karar vermez.
#   Önce    : sahte veriyle (etiket karıştırma → fark ~0; yapay −2 etki → yakalanmalı) denenir.
import sys, numpy as np, pandas as pd

KOLON = ["sembol", "zaman", "gun", "gun_get", "gg126", "a_NW_alt_bant", "destek_alt", "destek_ust",
         "fe_k1", "fe_k3", "fe_k5", "fe_k10"]


def hazirla(D):
    D = D.dropna(subset=["fe_k5", "gg126", "destek_alt", "destek_ust"]).copy()
    D["rel"] = D.gun_get - D.groupby("gun").gun_get.transform("median")
    D = D.sort_values(["sembol", "gun"]).reset_index(drop=True)
    gunler = sorted(D.gun.unique()); gi = {g: i for i, g in enumerate(gunler)}
    D["gi"] = D.gun.map(gi)
    # aynı hisse, son 5 iş günü (bugün hariç): önceki sinyallerin en yüksek destek_alt'ı
    onceki = []
    for _, g in D.groupby("sembol", sort=False):
        gi_, alt = g.gi.values, g.destek_alt.values
        for k in range(len(g)):
            m = (gi_[:k] >= gi_[k] - 5) & (gi_[:k] < gi_[k])
            onceki.append(alt[:k][m].max() if m.any() else np.nan)
    D["onceki_max_alt"] = onceki                     # gruplar sıralı ve bitişik → sıra D ile aynı
    D["yeni"] = D.onceki_max_alt > D.destek_ust
    Y = D[(D.gg126 >= 10) & (D.a_NW_alt_bant.astype(str) == "True") & ~(D.rel <= -5)].copy()
    gs = sorted(Y.gun.unique())
    p = np.array_split(gs, 3)
    Y["dn"] = Y.gun.map({g: i for i, a in enumerate(p) for g in a})
    return Y


def karsi(a, b, c="fe_k5"):
    ga, gb = a.groupby("gun")[c].mean(), b.groupby("gun")[c].mean()
    o = ga.index.intersection(gb.index)
    f = ga[o] - gb[o]
    t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) > 2 else np.nan
    return f.mean(), t, len(f)


def test(Y, baslik):
    a, b = Y[Y.yeni], Y[~Y.yeni]
    f, t, n = karsi(a, b)
    don = [karsi(a[a.dn == i], b[b.dn == i])[0] for i in range(3)]
    if len(a) < 100:
        karar = "KARAR YOK (🔻 YENİ < 100 sinyal)"
    elif f <= -1.0 and t <= -2.4 and all(d < 0 for d in don):
        karar = "GEÇTİ → 🔻 YENİ ⭐'ler zayıf"
    else:
        karar = "geçmedi → fikir 8 elenir, değişiklik yok"
    print(f"{baslik}: ⭐ {len(Y)} sinyal, {Y.gun.nunique()} gün · 🔻 YENİ n {len(a)} 5g {a.fe_k5.mean():+.2f} | ilk destek n {len(b)} "
          f"5g {b.fe_k5.mean():+.2f} | fark {f:+.2f} (t {t:+.1f}, {n} gün) · dönem " + " / ".join(f"{d:+.2f}" for d in don) + f" → {karar}")
    return a, b


if __name__ == "__main__":
    D = pd.read_csv(sys.argv[1], low_memory=False, usecols=KOLON)
    Y = hazirla(D)
    if len(sys.argv) > 2 and sys.argv[2] == "sahte":
        rng = np.random.default_rng(7)
        S = Y.copy(); S["yeni"] = rng.permutation(S.yeni.values)
        test(S, "SAHTE-1 etiket karıştırma (fark ~0 olmalı)")
        S = Y.copy(); S.loc[S.yeni, "fe_k5"] = S.loc[S.yeni, "fe_k5"] - 2.0
        test(S, "SAHTE-2 🔻 YENİ'ye yapay −2 etki (yakalanmalı)")
        sys.exit(0)
    a, b = test(Y, "lab-d5 GERÇEK")
    print("Bilgi (karar vermez): " + " · ".join(f"{k} gün 🔻 {a[c].mean():+.2f} / ilk {b[c].mean():+.2f}"
                                               for k, c in ((1, "fe_k1"), (3, "fe_k3"), (10, "fe_k10"))))
    yak = Y[Y.onceki_max_alt.notna()]
    print(f"Bilgi: son 5 günde de sinyal vermiş ama desteği bozulmamış ⭐ n {(yak.yeni == False).sum()} 5g {yak[~yak.yeni].fe_k5.mean():+.2f}")
