#!/usr/bin/env python3
"""IndexNow: ilmoittaa Bingille (ja muille IndexNow-hakukoneille) sivukartan muutokset.

Ei omaa tilatiedostoa: vertailukohta on julkaisua edeltävä sivukartta verkosta.

  python3 build/indexnow.py snapshot old_sitemap.xml          # ennen julkaisua
  python3 build/indexnow.py ping site/sitemap.xml old_sitemap.xml [--all] [--dry]

Ilmoitetaan uudet, lastmod-muuttuneet ja sivukartasta poistuneet osoitteet
(poistuneet ovat 301/noindex, joten hakukone päivittää ne). Avain on julkinen
tiedosto build/static/<avain>.txt. Esikatselutilassa (robots Disallow) ei tehdä mitään.
"""
import json, re, sys, urllib.request
from pathlib import Path

HOST = "koululomat.fi"
BASE = f"https://{HOST}"
STATIC = Path(__file__).resolve().parent / "static"
ENDPOINT = "https://api.indexnow.org/indexnow"
LOC_RX = re.compile(r"<url><loc>([^<]+)</loc>(?:<lastmod>([^<]+)</lastmod>)?</url>")


def parse(xml: str) -> dict:
    return {u: lm or "" for u, lm in LOC_RX.findall(xml)}


def key() -> str:
    keys = [f.stem for f in STATIC.glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", f.stem)]
    if len(keys) != 1:
        sys.exit(f"IndexNow: odotettiin yksi avaintiedosto, löytyi {len(keys)}")
    return keys[0]


def snapshot(dest: str):
    try:
        req = urllib.request.Request(f"{BASE}/sitemap.xml", headers={"User-Agent": "koululomat-indexnow"})
        xml = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    except Exception as e:  # ensimmäinen kerta tai verkkovirhe → kaikki ilmoitetaan
        print(f"IndexNow: verkon sivukarttaa ei saatu ({e}); kaikki osoitteet ilmoitetaan")
        xml = ""
    Path(dest).write_text(xml, encoding="utf-8")


def changed(new: dict, old: dict) -> list:
    out = [u for u, lm in new.items() if u not in old or (lm and lm != old[u])]
    out += [u for u in old if u not in new]
    return sorted(set(out))


def ping(site_map: str, old_map: str, everything=False, dry=False):
    robots = Path(site_map).with_name("robots.txt")
    if robots.exists() and "Disallow: /\n" in robots.read_text():
        print("IndexNow: esikatselutila, ei ilmoiteta")
        return
    new = parse(Path(site_map).read_text(encoding="utf-8"))
    old = parse(Path(old_map).read_text(encoding="utf-8")) if Path(old_map).exists() else {}
    urls = sorted(new) if everything or not old else changed(new, old)
    urls = [u for u in urls if u.startswith(BASE + "/")]
    print(f"IndexNow: sivukartassa {len(new)}, ennen {len(old)}, ilmoitetaan {len(urls)}")
    if not urls or dry:
        for u in urls[:20]:
            print("  ", u)
        return
    k = key()
    for i in range(0, len(urls), 10000):
        body = json.dumps({"host": HOST, "key": k, "keyLocation": f"{BASE}/{k}.txt",
                           "urlList": urls[i:i + 10000]}).encode()
        req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                print(f"IndexNow: vastaus {r.status}")
        except urllib.error.HTTPError as e:
            # 200/202 = ok; 403 = avainta ei löydy; 422 = osoite ei kuulu hostiin; 429 = liikaa
            print(f"IndexNow: vastaus {e.code} {e.read()[:200]!r}")
            if e.code not in (200, 202):
                sys.exit(1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["snapshot"] and len(a) == 2:
        snapshot(a[1])
    elif a[:1] == ["ping"] and len(a) >= 3:
        ping(a[1], a[2], "--all" in a, "--dry" in a)
    else:
        sys.exit(__doc__)
