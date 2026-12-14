import html

import colors as C
import theme_gen

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:#f4f4f6;color:#1b1b1f}
header{padding:24px 32px}h1{margin:0 0 4px;font-size:22px}header p{margin:0;color:#555;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(560px,1fr));gap:24px;padding:0 32px 40px}
.card{background:#fff;border-radius:16px;padding:16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.top{display:flex;align-items:center;gap:10px;margin-bottom:12px}.sw{width:28px;height:28px;border-radius:50%}
.top b{font-size:16px}.top code{font-size:12px;background:#eee;padding:2px 6px;border-radius:6px;margin-inline-start:auto}
.pair{display:flex;gap:12px}.phone{flex:1;border-radius:22px;overflow:hidden;border:1px solid #ddd;background:var(--surface);color:var(--onSurface);font-size:13px}
.bar{padding:14px 14px 8px;font-size:18px;font-weight:600}.search{margin:0 12px 10px;padding:9px 12px;border-radius:20px;background:var(--surfaceContainerHigh);color:var(--onSurfaceVariant)}
.chips{display:flex;gap:6px;padding:0 12px 10px}.chip{padding:5px 10px;border-radius:8px;border:1px solid var(--outlineVariant);color:var(--onSurfaceVariant)}
.chip.on{background:var(--secondaryContainer);color:var(--onSecondaryContainer);border-color:transparent}
.item{margin:0 12px 8px;padding:10px 12px;border-radius:12px;background:var(--surfaceContainerLow)}.item small{display:block;color:var(--onSurfaceVariant)}
.btns{display:flex;gap:8px;padding:6px 12px 12px;align-items:center}.btn{padding:8px 14px;border-radius:20px;background:var(--primary);color:var(--onPrimary);font-weight:600}
.tonal{background:var(--secondaryContainer);color:var(--onSecondaryContainer)}.link{color:var(--primary);font-weight:600}
.fab{margin-inline-start:auto;width:44px;height:44px;border-radius:14px;background:var(--primaryContainer);color:var(--onPrimaryContainer);display:flex;align-items:center;justify-content:center;font-size:22px}
.nav{display:flex;justify-content:space-around;padding:10px 0 14px;background:var(--surfaceContainer);color:var(--onSurfaceVariant)}
.nav span{padding:4px 14px;border-radius:14px}.nav .on{background:var(--secondaryContainer);color:var(--onSecondaryContainer)}
.ios{display:flex;gap:12px;margin-top:10px}.ios div{flex:1;border-radius:12px;padding:10px 12px;font-size:13px;display:flex;justify-content:space-between;align-items:center}
.ios .l{background:#f2f2f7;color:#000}.ios .d{background:#1c1c1e;color:#fff}.ios i{font-style:normal;padding:5px 12px;border-radius:14px;color:#fff;font-weight:600}
.warn{margin-top:8px;font-size:12px;color:#8a4b00}.label{font-size:11px;color:#777;margin:10px 0 4px}
"""


def _vars(sch):
    return ";".join(f"--{k}:{v}" for k, v in sch.items())


def _phone(sch, title):
    return (f'<div class="phone" style="{_vars(sch)}"><div class="bar">{title}</div><div class="search">Search products</div>'
            '<div class="chips"><span class="chip on">All</span><span class="chip">New</span><span class="chip">Sale</span></div>'
            '<div class="item">Running shoes<small>In stock · $89</small></div><div class="item">Canvas bag<small>2 colors · $35</small></div>'
            '<div class="btns"><span class="btn">Buy now</span><span class="btn tonal">Save</span><span class="link">Details</span><span class="fab">+</span></div>'
            '<div class="nav"><span class="on">Home</span><span>Cart</span><span>Orders</span></div></div>')


def _card(name, seed, sec=None, ter=None):
    spec = {"primary": seed, "secondary": sec, "tertiary": ter}
    t = theme_gen.schemes(spec)
    if not t:
        return ""
    cmd = f"set-theme --primary {seed}" + (f" --secondary {sec}" if sec else "") + (f" --tertiary {ter}" if ter else "")
    acc = t["iosAccent"]
    warn = "".join(f'<div class="warn">{html.escape(w.get("role", ""))} {w["color"]} as text on {w["on"]} background: {w["ratio"]}:1, use {w["suggest"]}</div>'
                   for w in t["warnings"] if "color" in w)
    return (f'<div class="card"><div class="top"><span class="sw" style="background:{seed}"></span><b>{html.escape(name)}</b><code>{html.escape(cmd)}</code></div>'
            f'<div class="label">Android (Material 3)</div><div class="pair">{_phone(t["light"], "Shop")}{_phone(t["dark"], "Shop")}</div>'
            f'<div class="label">iOS (system backgrounds, brand accent)</div><div class="ios"><div class="l">Light<i style="background:{acc["light"]}">Buy now</i></div>'
            f'<div class="d">Dark<i style="background:{acc["dark"]}">Buy now</i></div></div>{warn}</div>')


def render(current=None):
    cards = []
    if current and current.get("primary"):
        cards.append(_card("Current theme", current["primary"], current.get("secondary"), current.get("tertiary")))
    cards += [_card(n, h) for n, h in C.PRESETS]
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>Color palettes</title><style>{CSS}</style></head><body><header><h1>Pick a palette</h1>"
            "<p>Each palette comes from one brand color. Tell the assistant the name, or any hex color you like.</p></header>"
            f'<div class="grid">{"".join(cards)}</div></body></html>\n')
