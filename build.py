"""channels.csv içindeki yayınları kontrol eder, playlist.m3u üretir."""
import csv, json, re, sys, datetime, urllib.request, urllib.error
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor

YEDEK = "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"
SILME_GUNU = 3  # art arda bu kadar gün çalışmazsa listeden çıkar

def getir(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 VLC/3.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.geturl(), r.read(300000).decode("utf-8", "ignore")

def kontrol(url, derin=False):
    try:
        son, metin = getir(url)
        if not metin.lstrip().startswith("#EXTM3U"):
            return "hata"
        if not derin and "#EXT-X-STREAM-INF" in metin:
            alt = next(s for s in metin.splitlines() if s.strip() and not s.startswith("#"))
            return kontrol(urljoin(son, alt.strip()), True)
        return "ok"
    except urllib.error.HTTPError as e:
        return "kisitli" if e.code in (403, 451) else "hata"
    except Exception:
        return "hata"

def yedekler():
    try:
        s = getir(YEDEK)[1].splitlines()
    except Exception:
        return {}
    sonuc = {}
    for i, satir in enumerate(s[:-1]):
        m = re.search(r'tvg-id="([^"@]+)', satir)
        if m and ".m3u8" in s[i + 1]:
            sonuc.setdefault(m.group(1), s[i + 1])
    return sonuc

def main(kontrolsuz):
    kanallar = list(csv.DictReader(open("channels.csv", encoding="utf-8")))
    try:
        durum = json.load(open("state.json", encoding="utf-8"))
    except FileNotFoundError:
        durum = {}
    yedek = {} if kontrolsuz else yedekler()
    bugun = datetime.date.today()

    def incele(k):
        adresler = k["adresler"].split()
        if k["id"] in yedek and yedek[k["id"]] not in adresler:
            adresler.append(yedek[k["id"]])
        if kontrolsuz:
            return "ok", adresler[0]
        kisitli = None
        for u in adresler:
            sonuc = kontrol(u)
            if sonuc == "ok":
                return "ok", u
            if sonuc == "kisitli" and not kisitli:
                kisitli = u
        return ("kisitli", kisitli) if kisitli else ("hata", adresler[0])

    with ThreadPoolExecutor(8) as havuz:
        sonuclar = list(havuz.map(incele, kanallar))

    liste, rapor = ["#EXTM3U"], []
    for k, (sonuc, url) in zip(kanallar, sonuclar):
        ad = k["ad"]
        if sonuc == "hata":
            ilk = durum.setdefault(ad, bugun.isoformat())
            gun = (bugun - datetime.date.fromisoformat(ilk)).days + 1
            cikti = gun >= SILME_GUNU
            rapor.append(f"{ad}: {gun}. gündür çalışmıyor" + (" (çıkarıldı)" if cikti else ""))
            if cikti:
                continue
        else:
            durum.pop(ad, None)
            if sonuc == "kisitli":
                rapor.append(f"{ad}: ülke/erişim kısıtlı olabilir (listede tutuldu)")
        liste.append(f'#EXTINF:-1 tvg-id="{k["id"]}" tvg-logo="{k["logo"]}" '
                     f'group-title="{k["ulke"]} - {k["kategori"]}",{ad}')
        liste.append(url)

    def yaz(dosya, metin):
        open(dosya, "w", encoding="utf-8").write(metin + "\n")

    yaz("playlist.m3u", "\n".join(liste))
    yaz("state.json", json.dumps(durum, ensure_ascii=False, indent=1))
    yaz("rapor.txt", "\n".join(rapor) or "Sorun yok.")

if __name__ == "__main__":
    main("--kontrolsuz" in sys.argv)
