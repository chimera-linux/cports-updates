import json
import pathlib
import sys

vers = pathlib.Path(sys.argv[1]).read_text()
verlist = json.loads(vers)
namelen = 0

for v in verlist:
    namelen = max(namelen, len(v[0]))


def _print_upd(pn, pv, nv):
    # align name
    s = f"{pn}: "
    s += " " * (namelen - len(pn))
    # add version
    vs = f"{pv} -> {nv}"
    s += vs
    print(s)


for pn, pv, nvs, err in verlist:
    if err:
        print(f"CAUTION: no versions found for '{pn}':")
        for u, st in err:
            print(f"  * {u} {st}")
        continue
    for nv in nvs:
        _print_upd(pn, pv, nv)
