"""Gün içi kayıt yedeği (6 Ara, altyapı — kural değil).

Sorun: botların "bugün kimi bildirdim" kaydı (durum/ ve durum_destek/ klasörleri) yalnız çalışma SONUNDA
actions/cache ile saklanıyordu. 1-2 Ara'da çalışma ~4 saatte "runner lost communication" ile öldü; kayıt
saklanamadı. Yeniden başlayınca bot o an kırılımda olan hisseleri "yeni" sanıp yığın halinde gönderdi
ve sabahki sinyaller gün sonu raporundan düştü.

Çözüm: her taramadan sonra klasör (değiştiyse) depodaki ayrı bir dala tek commit olarak zorla yazılır
(geçmiş birikmez, main'e dokunulmaz). Başlangıçta o daldaki yedek, önbellekten gelen kayıttan YENİYSE
geri yüklenir. Hiçbir hata botu durdurmaz.
"""
import hashlib
import io
import os
import subprocess
import tarfile
import time

DAMGA = ".yedek_zamani"          # klasör içinde: son yedeğin zamanı (epoch sn)
EN_AZ_ARA_SN = 120               # iki yedek arasında en az bu kadar süre
_SON = {}                        # klasör -> (özet, zaman)


def _git(args, girdi=None, ortam=None, zaman_asimi=60):
    e = dict(os.environ)
    if ortam:
        e.update(ortam)
    return subprocess.run(["git"] + args, input=girdi, env=e, capture_output=True, timeout=zaman_asimi)


def _ozet(klasor):
    h = hashlib.sha1()
    if not os.path.isdir(klasor):
        return None
    for kok, _, dosyalar in sorted(os.walk(klasor)):
        for ad in sorted(dosyalar):
            if ad == DAMGA:
                continue
            yol = os.path.join(kok, ad)
            h.update(yol.encode())
            try:
                with open(yol, "rb") as f:
                    h.update(f.read())
            except OSError:
                pass
    return h.hexdigest()


def _damga_oku(metin):
    try:
        return float(str(metin).strip() or 0)
    except ValueError:
        return 0.0


def yedekle(klasor, dal, zorla=False):
    """Klasör son yedekten beri değiştiyse 'dal' dalına yazar. True/False döner, hata vermez."""
    try:
        if not os.environ.get("GITHUB_ACTIONS"):
            return False                                   # yalnız GitHub'da çalışır
        oz = _ozet(klasor)
        if oz is None:
            return False
        eski = _SON.get(klasor)
        if eski and not zorla and (eski[0] == oz or time.time() - eski[1] < EN_AZ_ARA_SN):
            return False
        simdi = time.time()
        with open(os.path.join(klasor, DAMGA), "w", encoding="utf-8") as f:
            f.write(f"{simdi:.0f}")
        idx = {"GIT_INDEX_FILE": f"/tmp/yedek_index_{dal}",
               "GIT_AUTHOR_NAME": "bist-bot", "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
               "GIT_COMMITTER_NAME": "bist-bot", "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
        if _git(["read-tree", "--empty"], ortam=idx).returncode != 0:
            return False
        if _git(["add", "-f", klasor], ortam=idx).returncode != 0:
            return False
        agac = _git(["write-tree"], ortam=idx)
        if agac.returncode != 0:
            return False
        commit = _git(["commit-tree", agac.stdout.decode().strip(), "-m", f"kayıt yedeği {klasor}"], ortam=idx)
        if commit.returncode != 0:
            return False
        it = _git(["push", "-q", "-f", "origin", f"{commit.stdout.decode().strip()}:refs/heads/{dal}"], zaman_asimi=90)
        if it.returncode != 0:
            print(f"Kayıt yedeği gönderilemedi ({it.stderr.decode(errors='ignore')[:120].strip()})")
            return False
        _SON[klasor] = (oz, simdi)
        return True
    except Exception as e:
        print(f"Kayıt yedeği hatası ({type(e).__name__}: {str(e)[:80]})")
        return False


def geri_yukle(klasor, dal):
    """Daldaki yedek, yereldeki (önbellekten gelen) kayıttan yeniyse klasörü onunla değiştirir."""
    try:
        if not os.environ.get("GITHUB_ACTIONS"):
            return False
        if _git(["fetch", "-q", "--depth", "1", "origin", f"+refs/heads/{dal}:refs/remotes/yedek/{dal}"], zaman_asimi=90).returncode != 0:
            print(f"Kayıt yedeği bulunamadı ({dal}); önbellekteki kayıtla devam.")
            return False
        ref = f"refs/remotes/yedek/{dal}"
        uzak = _git(["show", f"{ref}:{klasor}/{DAMGA}"])
        t_uzak = _damga_oku(uzak.stdout.decode()) if uzak.returncode == 0 else 0.0
        t_yerel = 0.0
        try:
            with open(os.path.join(klasor, DAMGA), encoding="utf-8") as f:
                t_yerel = _damga_oku(f.read())
        except OSError:
            pass
        if t_uzak <= t_yerel:
            print(f"Kayıt: önbellekteki kayıt güncel ({klasor}).")
            return False
        arsiv = _git(["archive", "--format=tar", ref, klasor])
        if arsiv.returncode != 0:
            return False
        with tarfile.open(fileobj=io.BytesIO(arsiv.stdout)) as tf:
            uyeler = [m for m in tf.getmembers() if m.name.startswith(klasor + "/") and ".." not in m.name
                      and (m.isfile() or m.isdir())]
            tf.extractall(".", members=uyeler)
        print(f"Kayıt yedekten geri yüklendi ({klasor}, {time.strftime('%d.%m %H:%M', time.localtime(t_uzak))} UTC): "
              f"önceki çalışma kaydı saklayamadan kapanmış.")
        return True
    except Exception as e:
        print(f"Kayıt geri yükleme hatası ({type(e).__name__}: {str(e)[:80]})")
        return False
