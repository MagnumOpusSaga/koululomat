"""Kattavuus edelliseen ajoon verrattuna ajon yhteenvetoon: python3 scripts/coverage_diff.py prev/0/fi.json data/fi.json"""
import json, sys

def own(path):
    try:
        d = json.load(open(path))
    except Exception:
        return {}, 0
    return {r["name"]: r["years"].get("2026-2027", {}) for r in d}, sum(r["pop"] for r in d)

old, _ = own(sys.argv[1])
new, tot = own(sys.argv[2])
ok = lambda y: y.get("confidence") not in (None, "arvio")
n_old = sum(ok(y) for y in old.values())
n_new = sum(ok(y) for y in new.values())
kept = sorted(n for n, y in new.items() if y.get("kept"))
lost = sorted(n for n in new if ok(old.get(n, {})) and not ok(new[n]))
gain = sorted(n for n in new if ok(new[n]) and not ok(old.get(n, {})))
print(f"## Kattavuus 2026–27\n\nKunnan oma tieto: {n_old} → **{n_new}** / {len(new)}\n")
print(f"- Uusia: {', '.join(gain) or '–'}\n- Pudonneet arvioksi: {', '.join(lost) or '–'}")
print(f"- Pidetty aiemmasta ajosta (sivu ei vastannut tällä kertaa): {len(kept)} – {', '.join(kept) or '–'}")
if lost:
    print(f"\n::warning::Kunnan oma tieto putosi arvioksi: {', '.join(lost)}", file=sys.stderr)
