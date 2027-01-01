# -*- coding: utf-8 -*-
"""🧪🔒 lab-tv1 (1 Oca 2027) — tavanda zirve kıranı ertesi gün almak. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_tv1_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y


def sahte(C):
    rng = np.random.default_rng(5)
    n, k = C.shape
    O, H, L, K_ = (np.empty((n, k)) for _ in range(4))
    son, kalan = np.full(k, 10.0), np.zeros(k, int)
    for t in range(n):
        ek = np.where((kalan > 0) & (kalan <= 10), 0.008, 0.0) if ETKI else 0.0
        g = rng.normal(0, 0.008, k)
        r = np.clip(g + rng.standard_t(4, k) * 0.022 + ek, -0.0999, 0.0999)
        O[t], K_[t] = son * (1 + np.clip(g, -.09, .09)), son * (1 + r)
        H[t], L[t] = np.maximum(O[t], K_[t]), np.minimum(O[t], K_[t])
        son = K_[t].copy()
        kalan = np.where(r >= 0.095, 11, np.maximum(kalan - 1, 0))
    return tuple(pd.DataFrame(z, index=C.index, columns=C.columns) for z in (O, H, L, K_))


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        O, H, L, C = sahte(C)
    X = K.xu100(C)
    idx, N = C.index, len(C)
    yaz("🧪🔒 lab-tv1 · tavan yaparak zirveyi kıranı ertesi gün almak (1 Oca 2027) · ön kayıt raporlar/lab_tv1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    Cn, On, r, R, xn = D["Cn"], O.to_numpy(), D["r1"].to_numpy(), D["R"], X.to_numpy()
    tav = D["r1"] >= DN.TAVAN
    sin = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    ay12 = idx[-1] - pd.DateOffset(months=12)
    karar = []
    for tur in ("🏔", "📈"):
        G = {"A": [], "B": [], "kapanis": []}
        alinmaz = {"A": [], "B": []}
        bosluk, say, atla = [], 0, 0
        for i, j in np.argwhere(sin[tur].to_numpy()):
            if i < 252 or i + 27 >= N or not np.isfinite(Cn[i:i + 27, j]).all() or not np.isfinite(On[i + 1, j]) or np.abs(r[i + 1:i + 27, j]).max() > 0.11:
                atla += 1
                continue
            s = D["z"][i, j] if tur == "🏔" else D["rz"][i, j]
            if not np.isfinite(s):
                continue
            alt = (lambda t: Cn[t, j] < s) if tur == "🏔" else (lambda t: R[t, j] < s)
            say += 1

            def islem(giris, fiyat, ilk, xbas):
                e = next((t for t in range(ilk, giris + 21) if alt(t)), giris + 20)
                for _ in range(5):
                    if r[e, j] <= DN.TABAN and e + 1 < N and np.isfinite(Cn[e + 1, j]):
                        e += 1
                    else:
                        break
                m = (Cn[e, j] / fiyat - 1) * 100 - 0.3
                return idx[i], m, m - (xn[e] / xn[xbas] - 1) * 100
            k0 = islem(i, Cn[i, j], i + 1, i)
            G["kapanis"].append(k0)
            o = On[i + 1, j]
            bosluk.append((o / Cn[i, j] - 1) * 100)
            ust = o > s if tur == "🏔" else o / xn[i] > s
            if o / Cn[i, j] - 1 < DN.TAVAN and ust:
                G["A"].append(islem(i + 1, o, i + 1, i))
            else:
                alinmaz["A"].append(k0)
            if DN.TABAN < r[i + 1, j] < DN.TAVAN and not alt(i + 1):
                G["B"].append(islem(i + 1, Cn[i + 1, j], i + 2, i + 1))
            else:
                alinmaz["B"].append(k0)
        yaz(f"\n━━ {tur} · tavanda kıran {say} sinyal (veri eksik/bozuk atlanan {atla}) · ertesi açılış boşluğu ort {y(np.mean(bosluk), 2)}%")
        q = pd.DataFrame(G["kapanis"], columns=["gun", "mut", "xe"])
        DN.satir("(bilgi) tavandan alınabilseydi", q)
        for v, ad in (("A", "A · ertesi AÇILIŞ"), ("B", "B · ertesi KAPANIŞ")):
            d = pd.DataFrame(G[v], columns=["gun", "mut", "xe"])
            if len(d) < 60:
                yaz(f"    {ad}: n {len(d)} (az) → ❌")
                continue
            DN.satir(ad, d, False, True)
            m, t = E.tkum(d.xe, d.gun)
            gs = np.array_split(sorted(d.gun.unique()), 3)
            dn = [d.xe[d.gun.isin(g)].mean() for g in gs]
            b5, son = d.xe.sort_values()[:-5].mean(), d.xe[d.gun > ay12].mean()
            sart = [m >= 2, t >= 3, min(dn) > 0, b5 > 0, son > 0]
            ok = all(sart)
            karar.append(f"{tur} {v}: {'✅ GEÇTİ' if ok else '❌ GEÇMEDİ'}")
            az = np.mean([a[2] for a in alinmaz[v]]) if alinmaz[v] else np.nan
            yaz(f"       en iyi 5 hariç {y(b5, 2)} · son 12 ay {y(son, 2)} (n {(d.gun > ay12).sum()}) · en kötü %10 {y(np.sort(d.mut)[:len(d) // 10].mean())}% · alınamayan %{len(alinmaz[v]) / say * 100:.0f} (alınabilseydi XE {y(az, 2)}) · ayda ~{len(d) / d.gun.dt.to_period('M').nunique():.1f}")
            yaz("       şartlar (≥ +2 · t ≥ 3 · 3 dönem · en iyi 5 hariç · son 12 ay): " + " ".join("✅" if z else "❌" for z in sart) + f" → {'✅ GEÇTİ' if ok else '❌ GEÇMEDİ'}")
    yaz("\nKARAR: " + " · ".join(karar))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_tv1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
