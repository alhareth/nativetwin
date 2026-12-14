import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import colors as C


def main():
    ref = json.load(open(os.path.join(HERE, "colors_reference.json"), encoding="utf-8"))
    fails, n = [], 0
    for s in ref["schemes"]:
        sch = C.Scheme(C.parse_hex(s["seed"]), s["dark"], s["contrast"])
        for role, want in s["expect"].items():
            n += 1
            got = sch.hex(role)
            if got != want:
                fails.append(f"scheme {s['seed']} dark={s['dark']} {role}: {got} != {want}")
    for p in ref["palettes"]:
        pal = C.TonalPalette.from_argb(C.parse_hex(p["seed"]))
        for t, want in p["tones"].items():
            n += 1
            got = C.to_hex(pal.tone(int(t)))
            if got != want:
                fails.append(f"palette {p['seed']} tone {t}: {got} != {want}")
    for c in ref["cam"]:
        hue, chroma, j = C.cam16(C.parse_hex(c["seed"]))
        got = {"hue": hue, "chroma": chroma, "j": j}
        for k, want in c["expect"].items():
            n += 1
            if abs(got[k] - want) > 0.001:
                fails.append(f"cam {c['seed']} {k}: {got[k]:.3f} != {want}")
    for f in ref["fixedTones"]:
        sch = C.Scheme(C.parse_hex(f["seed"]), f["dark"], f["contrast"])
        for role, want in f["expect"].items():
            n += 1
            got = C.Hct(sch.argb(role)).tone
            if abs(got - want) > f["tolerance"]:
                fails.append(f"fixed {f['seed']} {role}: {got:.2f} != {want}")
    fns = {"ratioOfTones": C.ratio_of_tones, "lighter": C.lighter, "darker": C.darker,
           "lighterUnsafe": C.lighter_unsafe, "darkerUnsafe": C.darker_unsafe}
    for c in ref["contrast"]:
        n += 1
        got = fns[c["fn"]](*c["args"])
        if abs(got - c["expect"]) > 0.001:
            fails.append(f"contrast {c['fn']}{tuple(c['args'])}: {got} != {c['expect']}")
    rt = ref["roundTrip"]
    for h in rt["gamutMap"]:
        n += 1
        argb = C.parse_hex(h)
        hct = C.Hct(argb)
        got = C.solve(hct.hue, hct.chroma, C.lstar_from_argb(argb))
        if got != argb:
            fails.append(f"gamut map {h}: {C.to_hex(got)}")
    g = rt["grid"]
    for hue in range(g["hue"][0], g["hue"][1], g["hue"][2]):
        for chroma in range(g["chroma"][0], g["chroma"][1] + 1, g["chroma"][2]):
            for tone in range(g["tone"][0], g["tone"][1] + 1, g["tone"][2]):
                n += 1
                x = C.Hct.of(hue, chroma, tone)
                bad = (chroma > 0 and abs(x.hue - hue) > g["hueTol"]) or not (0 <= x.chroma <= chroma + g["chromaOver"]) or abs(x.tone - tone) > g["toneTol"]
                if x.chroma < chroma - g["chromaOver"]:
                    r, gg, b = C.rgb(x.argb)
                    if not any(v in (0, 255) for v in (r, gg, b)):
                        bad = True
                if bad:
                    fails.append(f"grid H{hue} C{chroma} T{tone}")
    seeds = sorted({s["seed"] for s in ref["schemes"]} | {p["seed"] for p in ref["palettes"]} | {c["seed"] for c in ref["cam"]} | {f["seed"] for f in ref["fixedTones"]} | set(rt["gamutMap"]))
    print(json.dumps({"ok": not fails, "checks": n, "failed": len(fails), "seeds": seeds, "fails": fails[:20]}))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
