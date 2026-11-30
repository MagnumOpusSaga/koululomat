"""Naapurikunnat (rajanaapurit) Wikidatasta -> data/naapurit.json (N52, 30.11.2026).

Kuntasivun 'Lyhyesti'-osio vertaa kunnan lomia rajanaapureihin ("Naapurikunnissa eri aikaan: Nurmes …").
Rajat muuttuvat vain kuntaliitoksissa, joten tiedosto on staattinen ja ajetaan uudelleen käsin tarvittaessa:
    python3 scripts/naapurit.py
Lähde: Wikidata P47 (shares border with) + P1203 (Tilastokeskuksen kuntanumero), lisenssi CC0. Suhde tehdään symmetriseksi.
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

Q = """SELECT ?code ?ncode WHERE {
  ?k wdt:P31 wd:Q856076; wdt:P1203 ?code; wdt:P47 ?n.
  ?n wdt:P31 wd:Q856076; wdt:P1203 ?ncode.
}"""

root = Path(__file__).resolve().parent.parent
ids = {m["id"] for m in json.loads((root / "fi_municipalities.json").read_text())}
req = urllib.request.Request("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": Q}),
                             headers={"Accept": "application/sparql-results+json", "User-Agent": "koululomat-build/1.0 (BR Entertainment)"})
rows = json.load(urllib.request.urlopen(req, timeout=120))["results"]["bindings"]
nb = {i: set() for i in ids}
for b in rows:
    a, c = b["code"]["value"], b["ncode"]["value"]
    if a in ids and c in ids and a != c:
        nb[a].add(c)
        nb[c].add(a)
missing = sorted(i for i, s in nb.items() if not s)
if len(missing) > 5:
    sys.exit(f"Liian monelta kunnalta puuttuu naapurit ({len(missing)}): {missing[:10]} – ei kirjoiteta")
out = {"source": "Wikidata P47 + P1203 (CC0)", "neighbours": {i: sorted(s) for i, s in sorted(nb.items())}}
(root / "data" / "naapurit.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")
print(f"{len(nb)} kuntaa, {sum(len(s) for s in nb.values()) // 2} rajaa, ilman naapuria: {missing}")
