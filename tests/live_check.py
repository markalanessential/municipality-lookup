"""Live end-to-end check against the running server (default http://127.0.0.1:8077).
Expected values come from the county assessment roll attributes (the same data Beacon displays:
CITYTOWN_NAME = town/city, MUNI_NAME = village if different) or from documented public facts.
Run:  python tests/live_check.py [base_url]
"""
import sys, time, json, urllib.parse, urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8077"
# (label, address, expected town/city, expected village or None, expected county)
CASES = [
 ("N.Syracuse mailing - inside village, Clay part", "105 N Main St, North Syracuse NY 13212", "Clay", "North Syracuse", "Onondaga"),
 ("N.Syracuse mailing - inside village, Clay part", "305 Helen St, North Syracuse NY 13212", "Clay", "North Syracuse", "Onondaga"),
 ("N.Syracuse mailing - inside village, Cicero part", "148 Grove St, North Syracuse NY 13212", "Cicero", "North Syracuse", "Onondaga"),
 ("N.Syracuse mailing - inside village, Cicero part", "600 S Bay Rd, North Syracuse NY 13212", "Cicero", "North Syracuse", "Onondaga"),
 ("N.Syracuse mailing - Cicero, outside village", "110 Bel Air Dr, North Syracuse NY 13212", "Cicero", None, "Onondaga"),
 ("N.Syracuse mailing - Cicero, outside village", "6098 Kenneth Dr, North Syracuse NY 13212", "Cicero", None, "Onondaga"),
 ("N.Syracuse mailing - Clay, outside village", "5337 Bear Rd, North Syracuse NY 13212", "Clay", None, "Onondaga"),
 ("N.Syracuse mailing - Clay, outside village", "212 Williams St, North Syracuse NY 13212", "Clay", None, "Onondaga"),
 ("Brewerton mailing -> Cicero", "9478 Chestnut St, Brewerton NY 13029", "Cicero", None, "Onondaga"),
 ("Syracuse city", "233 E Washington St, Syracuse NY 13202", "Syracuse", None, "Onondaga"),
 ("Syracuse city", "175 Dorwin Ave, Syracuse NY 13205", "Syracuse", None, "Onondaga"),
 ("Syracuse mailing -> Town of Onondaga", "205 Brookside Dr, Syracuse NY 13205", "Onondaga", None, "Onondaga"),
 ("Syracuse mailing -> Town of Camillus", "4600 W Genesee St, Syracuse NY 13219", "Camillus", None, "Onondaga"),
 ("Liverpool village (Salina)", "310 Oswego St, Liverpool NY 13088", "Salina", "Liverpool", "Onondaga"),
 ("Liverpool 13090 mailing -> Clay", "8115 Balsamwood Ln, Liverpool NY 13090", "Clay", None, "Onondaga"),
 ("Camillus village", "25 First St, Camillus NY 13031", "Camillus", "Camillus", "Onondaga"),
 ("Camillus town, outside village", "317 Crestwood Dr, Camillus NY 13031", "Camillus", None, "Onondaga"),
 ("Rome city", "198 W Dominick St, Rome NY 13440", "Rome", None, "Oneida"),
 ("Rome mailing -> Town of Floyd", "7727 Starlane Dr, Rome NY 13440", "Floyd", None, "Oneida"),
 ("Utica city", "314 Jefferson Ave, Utica NY 13501", "Utica", None, "Oneida"),
 ("Utica city", "1 Kennedy Plaza, Utica NY 13502", "Utica", None, "Oneida"),
 ("County w/o public parcels (Madison): Chittenango village/Sullivan", "222 Genesee St, Chittenango NY 13037", "Sullivan", "Chittenango", "Madison"),
 ("County w/o public parcels (Herkimer): Little Falls city", "659 E Main St, Little Falls NY 13365", "Little Falls", None, "Herkimer"),
]

def get(addr):
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(BASE + "/api/lookup?address=" + urllib.parse.quote(addr), timeout=30) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        return None, (time.perf_counter() - t) * 1000, e.read().decode()[:100]
    return d, (time.perf_counter() - t) * 1000, None

ok = 0; lat = []
print(f"{'#':>2} {'address':44} {'returned':26} {'village':16} {'county':9} {'ms':>5} ok  parcel/xcheck")
for i, (label, a, town, vil, county) in enumerate(CASES, 1):
    d, ms, err = get(a); lat.append(ms)
    if not d:
        print(f"{i:>2} {a[:44]:44} ERROR {err}"); continue
    m = d["municipality"]
    good = (m["name"] == town and (d["village"]["name"] if d["village"]["inside"] else None) == vil and d["county"] == county)
    ok += good
    chk = "".join("Y" if c["agrees"] else "N" for c in d["checks"])
    print(f"{i:>2} {a[:44]:44} {m['display']:26} {str(d['village']['name']):16} {d['county']:9} {ms:5.0f} {'PASS' if good else 'FAIL'} parcel={'yes' if d['parcel'] else 'no '} checks={chk} {d['geocode_type']}")
print(f"\n{ok}/{len(CASES)} passed; latency ms: min {min(lat):.0f} median {sorted(lat)[len(lat)//2]:.0f} max {max(lat):.0f}")
# cached call
d, ms, _ = get(CASES[0][1]); print(f"repeat (cached) {ms:.0f} ms cached={d['cached']}")
