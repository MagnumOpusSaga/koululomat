"""Yhdistää moottorin tulokset (out*/<kunta>.json) sivuston dataksi data/fi.json.

Puuttuvat kunnat/lukuvuodet saavat ARVION (maakunnan yleisin varmistettu arvo), selvästi merkittynä.
Arviota ei koskaan esitetä varmana.

Käyttö: python3 build/consolidate.py out out_hold ... > data/fi.json
"""
import re
import json
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOFT = re.compile(r"^(loppu ei pe/la|alku viikolla (30|35))$")  # vain yksittäinen lievä poikkeama
YEARS = ("2026-2027", "2027-2028")
FIELDS = ("start", "syys", "joulu", "talvi", "end")


def _extra(f):
    """Lisätiedot artikkeleille ja kuntasivulle: lukukausien rajat, lauantaikoulupäivät, vapaapäivät, pääsiäinen."""
    def d(x, k):
        return x.get(k) if isinstance(x, dict) else None
    e = {"term1_end": d(f.get("term1"), "end") or d(f.get("term1_end"), "start"),
         "term2_start": d(f.get("term2"), "start") or d(f.get("term2_start"), "start"),
         "saturdays": sorted({x["start"] for x in (f.get("saturday") or []) if isinstance(x, dict) and x.get("start")}),
         "free": sorted({x["start"] for x in (f.get("free") or []) if isinstance(x, dict) and x.get("start")}),
         "paasiainen": [d(f.get("paasiainen"), "start"), d(f.get("paasiainen"), "end")] if f.get("paasiainen") else None}
    return {k: v for k, v in e.items() if v}


def _sane(f):
    """Kieliversiolle tiukempi: lomat vähintään 3 (syys/talvi) tai 5 (joulu) päivää, muuten luettu väärin (Turku sv)."""
    from datetime import date as _d
    ln = lambda k: (_d.fromisoformat(f[k]["end"]) - _d.fromisoformat(f[k]["start"])).days + 1
    return ln("syys") >= 3 and ln("talvi") >= 3 and ln("joulu") >= 5


def _accept(v, m, y, review, now, strict=False):
    if v and v["checks"].get("plausibility"):
        issues = v["checks"]["plausibility"]
        if review is not None:
            review.append({"id": m["id"], "name": m["fi"], "year": y, "issues": issues, "source": v.get("primary")})
        if len(issues) == 1 and SOFT.match(issues[0]):
            # lievä poikkeama (esim. päättyy torstaina): näytetään, mutta enintään "yksi lähde"
            if v["confidence"] == "varmistettu":
                v = dict(v, confidence="yksi_lähde")
        else:
            return None  # selvä järkevyyspoikkeama: ei näytetä luettuna, vaan arviona kunnes tarkistettu
    if v and v["confidence"] == "varmistettu" and any(str(x.get("quote", "")).startswith("[vaihdettu]") for x in v["fields"].values() if isinstance(x, dict)):
        v = dict(v, confidence="yksi_lähde")  # syys/talvi vaihdettu ruudukon palstoista -> ei koskaan varmistettu
    if not (v and all(f in v["fields"] for f in ("syys", "joulu", "talvi"))):
        return None
    f = v["fields"]
    if strict and not _sane(f):
        return None
    return {"status": v["status"], "confidence": v["confidence"],
            "days_calc": v["checks"]["calc_days"], "days_expected": v["checks"]["expected_days"], "days_doc": v["checks"].get("doc_days"),
            "source": v["primary"], "updated": now,
            "fields": {k: {"start": f[k]["start"], "end": f[k]["end"], "quote": f[k].get("quote", "")[:160],
                           "sources": f[k].get("sources", [])} for k in FIELDS if k in f},
            "extra": _extra(f)}


def _host(u):
    m = re.match(r"^https?://(?:www\.)?([^/:?#]+)", u or "")
    return m.group(1).lower() if m else ""


def home_hosts():
    """Kuntien viralliset verkkotunnukset (Wikidata + kuntalista): verkkotunnus -> kuntanumerot."""
    hosts = {}
    wd = json.loads((ROOT / "wd_sites_map.json").read_text())
    for m in json.loads((ROOT / "fi_municipalities.json").read_text()):
        for u in (wd.get(m["id"]) or []) + [m.get("website") or ""]:
            if _host(u):
                hosts.setdefault(_host(u), set()).add(m["id"])
    return hosts


def foreign(src, mid, hosts):
    """Lähde on toisen kunnan virallisella verkkotunnuksella eikä tämän kunnan omalla (Brändö -> hel.fi:n Brändö gymnasium)."""
    h = _host(src)
    if not h:
        return False
    ids = set().union(*(v for dom, v in hosts.items() if h == dom or h.endswith("." + dom)))
    return bool(ids) and mid not in ids


def drop_foreign(recs, hosts=None):
    """Poistaa lukuvuodet ja kieliversiot, joiden lähde on toisen kunnan sivulla (data aina kunnan omasta lähteestä). -> [(kunta, vuosi)]"""
    hosts = hosts or home_hosts()
    gone = []
    for rec in recs:
        for y in list(rec["years"]):
            if rec["years"][y].get("confidence") != "arvio" and foreign(rec["years"][y].get("source"), rec["id"], hosts):
                gone.append((rec["name"], y, rec["years"].pop(y)["source"]))
        for lg, ys in list((rec.get("alt") or {}).items()):
            for y in list(ys):
                if foreign(ys[y].get("source"), rec["id"], hosts):
                    gone.append((rec["name"], f"{y} {lg}", ys.pop(y)["source"]))
            if not ys:
                rec["alt"].pop(lg)
    return gone


def fill_estimates(out, now):
    """Arviot: maakunnan yleisin arvo varmistetuista ja yhden lähteen kunnista."""
    for y in YEARS:
        by_region = {}
        for rec in out:
            v = rec["years"].get(y)
            if v and v["confidence"] in ("varmistettu", "yksi_lähde"):
                for k, x in v["fields"].items():
                    by_region.setdefault((rec["region"], k), Counter())[(x["start"], x["end"])] += 1
        for rec in out:
            if y in rec["years"]:
                continue
            est = {}
            for k in FIELDS:
                c = by_region.get((rec["region"], k))
                if c:
                    (a, b), n = c.most_common(1)[0]
                    est[k] = {"start": a, "end": b, "quote": "", "sources": [], "basis": f"{n} kuntaa maakunnassa"}
            if est:
                rec["years"][y] = {"status": "arvio", "confidence": "arvio", "source": None,
                                   "updated": now, "fields": est}


KEEP_DAYS = 60  # näin kauan edellisen ajon kunnan oma tieto pidetään, jos haku epäonnistuu


def keep_previous(out, prev_paths, now):
    """Jos kunnan oma tieto löytyi aiemmalla ajolla mutta ei tällä (sivu ei vastannut, haku ei osunut),
    pidetään uusin aiempi oma tieto alkuperäisellä tarkistuspäivällä, enintään KEEP_DAYS päivää.
    prev_paths: aiempien ajojen fi.json-tiedostot, uusin ensin. -> [(kunta, vuosi, pvm)]"""
    prevs = []
    for pp in prev_paths:
        try:
            prevs.append({r["id"]: r for r in json.loads(Path(pp).read_text())})
        except Exception as e:
            print(f"Aiempaa ajoa {pp} ei saatu ({e})", file=sys.stderr)
    today = date.fromisoformat(now)
    kept = []
    for rec in out:
        n0 = len(kept)
        for y in YEARS:
            if y in rec["years"]:
                continue
            for prev in prevs:
                p = prev.get(rec["id"]) or {}
                py = (p.get("years") or {}).get(y)
                if not py or py.get("confidence") in (None, "arvio"):
                    continue
                try:
                    age = (today - date.fromisoformat(py.get("updated") or "")).days
                except ValueError:
                    continue
                if age > KEEP_DAYS:
                    continue
                rec["years"][y] = dict(py, kept=True)
                kept.append((rec["name"], y, py.get("updated")))
                for lg, ys in (p.get("alt") or {}).items():
                    if y in ys and y not in (rec.get("alt") or {}).get(lg, {}):
                        rec.setdefault("alt", {}).setdefault(lg, {})[y] = ys[y]
                for F, ys in (p.get("forms") or {}).items():
                    if y in ys and y not in (rec.get("forms") or {}).get(F, {}):
                        rec.setdefault("forms", {}).setdefault(F, {})[y] = ys[y]
                rec["home"] = rec.get("home") or p.get("home")
                if rec.get("variant", "fi") == "fi" and p.get("variant"):
                    rec["variant"] = p["variant"]
                break
    return kept


def apply_corrections(out):
    """Korjaukset kunnan omasta lähteestä (data/corrections.json), kun lähteet ovat ristiriidassa.
    Korjaus koskee vain täsmälleen kirjattua väärää arvoa ('was'): jos kunnan data muuttuu, korjaus ei enää osu."""
    p = ROOT / "data" / "corrections.json"
    if not p.exists():
        return []
    done = []
    by_id = {r["id"]: r for r in out}
    for c in json.loads(p.read_text()):
        f = (((by_id.get(c["id"]) or {}).get("years") or {}).get(c["year"]) or {}).get("fields", {}).get(c["field"])
        if not f or [f.get("start"), f.get("end")] != c["was"]:
            continue
        f.update(start=c["start"], end=c["end"], quote=c["quote"], sources=[c["source"]] + [s for s in f.get("sources") or [] if s != c["source"]],
                 correction=c["reason"])
        done.append((by_id[c["id"]]["name"], c["year"], c["field"]))
    return done


def main(dirs, prev=None):
    muns = json.loads((ROOT / "fi_municipalities.json").read_text())
    res = {}
    for d in dirs:
        for p in Path(d).glob("*.json"):
            r = json.loads(p.read_text())
            res[r["municipality"]] = r
    now = datetime.now(timezone.utc).date().isoformat()
    out = []
    review = []
    for m in muns:
        r = res.get(m["id"])
        rec = {"id": m["id"], "name": m["fi"], "name_sv": m.get("sv"), "region": m["region"],
               "pop": m["pop"], "home": (r or {}).get("home"), "years": {}}
        for y in YEARS:
            yr = _accept(((r or {}).get("years") or {}).get(y), m, y, review, now)
            if yr:
                rec["years"][y] = yr
        # kaksikieliset: toisen kieliversion päivät (esim. Vantaan ruotsinkieliset koulut: höstlov 14.–16.10.)
        rec["variant"] = (r or {}).get("variant") or "fi"
        for lg, ys in ((r or {}).get("variants") or {}).items():
            alt = {y: a for y in YEARS if (a := _accept((ys or {}).get(y), m, y, None, now, strict=True))}
            if alt:
                rec.setdefault("alt", {})[lg] = alt
        forms = (r or {}).get("forms") or {}
        if forms:
            rec["forms"] = {F: {y: {k: {kk: x[kk] for kk in ("start", "end", "quote", "sources", "conflict") if kk in x}
                                    for k, x in fy.items()} for y, fy in ys.items() if y in YEARS}
                            for F, ys in forms.items()}
        out.append(rec)
    # sivu ei vastannut tällä kertaa -> edellisen ajon oma tieto pysyy (ei pudota arvioksi)
    if prev:
        kept = keep_previous(out, prev, now)
        for name, y, d in kept:
            print(f"Pidetty edellisestä ajosta: {name} {y} (tarkistettu {d})", file=sys.stderr)
        print(f"Pidetty edellisestä ajosta: {len(kept)} kunta-vuotta", file=sys.stderr)
    for name, y, k in apply_corrections(out):
        print(f"Korjattu kunnan omasta lähteestä: {name} {y} {k}", file=sys.stderr)
    # toisen kunnan sivulta luettu lähde ei ole kunnan oma lähde -> pois (ja arvioksi alla)
    for name, y, src in drop_foreign(out):
        print(f"Hylätty lähde (toisen kunnan sivu): {name} {y} {src}", file=sys.stderr)
    # arviot: maakunnan yleisin arvo varmistetuista
    fill_estimates(out, now)
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "review_queue.json").write_text(json.dumps(review, ensure_ascii=False, indent=1))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=0)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--prev=")]
    prev = [x for a in sys.argv[1:] if a.startswith("--prev=") for x in a[7:].split(",") if x]
    main(args or [str(ROOT / "out")], prev)
