import hashlib
import json
import re

PRIMITIVES = {"String", "Int", "Double", "Decimal", "Bool", "Date", "URL", "UUID"}
WRITE_METHODS = {"POST", "PUT", "PATCH"}
ICONS = {
    "home": ("house", "Icons.Filled.Home"),
    "list": ("list.bullet", "Icons.AutoMirrored.Filled.List"),
    "search": ("magnifyingglass", "Icons.Filled.Search"),
    "settings": ("gearshape", "Icons.Filled.Settings"),
    "person": ("person", "Icons.Filled.Person"),
    "cart": ("cart", "Icons.Filled.ShoppingCart"),
    "favorite": ("heart", "Icons.Filled.Favorite"),
    "star": ("star", "Icons.Filled.Star"),
    "notifications": ("bell", "Icons.Filled.Notifications"),
    "info": ("info.circle", "Icons.Filled.Info"),
    "email": ("envelope", "Icons.Filled.Email"),
    "phone": ("phone", "Icons.Filled.Phone"),
    "place": ("mappin.and.ellipse", "Icons.Filled.Place"),
    "calendar": ("calendar", "Icons.Filled.DateRange"),
    "edit": ("pencil", "Icons.Filled.Edit"),
    "share": ("square.and.arrow.up", "Icons.Filled.Share"),
    "lock": ("lock", "Icons.Filled.Lock"),
    "build": ("wrench.and.screwdriver", "Icons.Filled.Build"),
}


def split_type(t):
    if t.startswith("["):
        return True, t[1:-1]
    return False, t


def kind(base, spec):
    if base in PRIMITIVES:
        return "prim"
    if base in spec["models"]:
        return "model"
    if base in spec["enums"]:
        return "enum"
    return "prim"


def pascal(name):
    return "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", name) if w)


def camel(name):
    p = pascal(name)
    return p[:1].lower() + p[1:]


def snake_upper(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def path_params(path):
    return re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", path)


def field_info(spec, model):
    out = []
    for name, f in spec["models"][model].items():
        is_list, base = split_type(f["type"])
        out.append({
            "name": name,
            "type": f["type"],
            "list": is_list,
            "base": base,
            "kind": kind(base, spec),
            "required": bool(f.get("required")),
            "default": f.get("default"),
            "has_default": "default" in f,
        })
    return out


def has_id(spec, model):
    f = spec["models"].get(model, {}).get("id")
    return bool(f and f.get("required") and not f["type"].startswith("["))


def endpoint_model(ep, spec):
    for k in ("returns", "body"):
        if ep.get(k):
            _, base = split_type(ep[k])
            if base in spec["models"]:
                return base
    seg = re.sub(r"[^a-z0-9]", "", ep["path"].strip("/").split("/")[0].lower()) if ep["path"].strip("/") else ""
    for m in spec["models"]:
        if seg.startswith(m.lower()):
            return m
    return None


def repositories(spec):
    repos = {}
    for ep in spec["endpoints"]:
        m = endpoint_model(ep, spec)
        repos.setdefault(m, []).append(ep)
    return repos


def repo_name(model):
    return f"{model}Repository" if model else "AppRepository"


def repo_prop(model):
    return camel(model) if model else "app"


def endpoint_by_id(spec):
    return {e["id"]: e for e in spec["endpoints"]}


def returns_info(ep, spec):
    if not ep.get("returns"):
        return None
    is_list, base = split_type(ep["returns"])
    return {"list": is_list, "base": base, "kind": kind(base, spec)}


SAMPLE_WORD = {"ar": "مثال", "fr": "Exemple", "es": "Ejemplo", "de": "Beispiel", "tr": "Örnek"}


def field_label(spec, model, fname):
    for page in spec.get("pages", []):
        for e in page.get("elements", []):
            if e.get("bind") == fname and e.get("text") and e["type"] not in ("title", "button"):
                return e["text"]
    return None


def mock_text(spec, model, fname, i):
    low = fname.lower()
    if "email" in low:
        return f"user{i + 1}@example.com"
    if "phone" in low or "mobile" in low:
        return f"+1 555 010 {i + 1:04d}"
    lang = spec["app"]["defaultLanguage"].split("-")[0]
    if lang == "en":
        return f"{pascal(fname)} {i + 1}"
    label = (field_label(spec, model, fname) if model else None) or SAMPLE_WORD.get(lang) or pascal(fname)
    return f"{label} {i + 1}"


def mock_value(spec, base, k, fname, i, depth, model=None):
    if k == "model":
        return mock_object(spec, base, i, depth + 1, full=True) if depth < 2 else None
    if k == "enum":
        vals = spec["enums"][base]
        return vals[i % len(vals)]
    if base == "String":
        if fname == "id" or fname.endswith("Id"):
            return str(i + 1)
        return mock_text(spec, model, fname, i)
    if base == "Int":
        return i + 1
    if base == "Double":
        return i + 1.5
    if base == "Decimal":
        return round((i + 1) * 10.25, 2)
    if base == "Bool":
        return i % 2 == 0
    if base == "Date":
        return f"2026-01-{i + 1:02d}T10:00:00Z"
    if base == "URL":
        return f"https://example.com/{fname}/{i + 1}"
    if base == "UUID":
        return f"00000000-0000-4000-8000-{i + 1:012d}"
    return None


def mock_object(spec, model, i, depth=0, full=True, drop_required=False):
    obj = {}
    for f in field_info(spec, model):
        if not full and not f["required"]:
            continue
        if drop_required and f["required"] and f["name"] != "id":
            continue
        if f["list"]:
            vals = [mock_value(spec, f["base"], f["kind"], f["name"], i + j, depth, model) for j in range(2)]
            obj[f["name"]] = [v for v in vals if v is not None]
        else:
            v = mock_value(spec, f["base"], f["kind"], f["name"], i, depth, model)
            if v is not None:
                obj[f["name"]] = v
    return obj


def mock_payload(spec, ep):
    r = returns_info(ep, spec)
    if not r:
        return None, None
    if r["kind"] == "model":
        if r["list"]:
            items = [mock_object(spec, r["base"], 0), mock_object(spec, r["base"], 1),
                     mock_object(spec, r["base"], 2, full=False), mock_object(spec, r["base"], 3, drop_required=True)]
            return items, []
        return mock_object(spec, r["base"], 0), None
    v = mock_value(spec, r["base"], r["kind"], "value", 0, 0)
    return ([v, mock_value(spec, r["base"], r["kind"], "value", 1, 0)] if r["list"] else v), ([] if r["list"] else None)


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def norm_hash(text):
    return hashlib.sha256(re.sub(r"\s+", "", text).encode("utf-8")).hexdigest()


def page_type(page):
    return pascal(page["name"]) or f"Page{page['n']}"


def pages_by_n(spec):
    return {p["n"]: p for p in spec["pages"]}


def page_data(page, spec):
    eps = endpoint_by_id(spec)
    if page["kind"] == "list":
        lst = next((e for e in page["elements"] if e["type"] == "list"), None)
        if lst and lst.get("of") in spec["components"]:
            comp = spec["components"][lst["of"]]
            ep = eps.get(lst.get("load")) if lst.get("load") else None
            return {"model": comp["model"], "endpoint": ep, "component": lst["of"], "element": lst}
        return None
    if page.get("model"):
        ep = eps.get(page.get("load")) if page.get("load") else None
        return {"model": page["model"], "endpoint": ep}
    return None


def bind_steps(spec, model, path):
    steps = []
    cur = model
    for p in path.split("."):
        f = spec["models"][cur][p]
        is_list, base = split_type(f["type"])
        optional = not f.get("required") and "default" not in f
        steps.append({"name": p, "list": is_list, "base": base, "kind": kind(base, spec), "optional": optional})
        cur = base
    return steps


def rule_lines(rule):
    m = re.search(r"(\d+)\s*lines?", rule or "")
    return int(m.group(1)) if m else None


def rule_first(rule):
    m = re.search(r"first\s+(\d+)", rule or "")
    return int(m.group(1)) if m else None


def rule_relative(rule):
    return bool(rule and "relative" in rule)


def tap_args(spec, target, model):
    page = pages_by_n(spec).get(target)
    if not page:
        return []
    return [(a, t) for a, t in page["args"].items() if a in spec["models"].get(model, {})]


def detail_lists(page, spec):
    eps = endpoint_by_id(spec)
    out = []
    for e in page["elements"]:
        if e["type"] != "list" or e.get("of") not in spec["components"] or e.get("load") not in eps:
            continue
        ep = eps[e["load"]]
        r = returns_info(ep, spec)
        comp = spec["components"][e["of"]]
        if r and r["list"] and r["base"] == comp["model"] and ep["method"] == "GET":
            out.append((e, ep, comp))
    return out


def page_label(page):
    title = next((e for e in page["elements"] if e["type"] == "title" and e.get("text")), None)
    return title["text"] if title else page["name"]


IMAGE_NAME = re.compile(r"(image|photo|picture|avatar|thumb|logo|cover|icon|img)", re.I)


def image_steps(spec, model, bind):
    steps = bind_steps(spec, model, bind)
    last = steps[-1] if steps else None
    if last and last["base"] == "URL" and not last["list"] and IMAGE_NAME.search(last["name"]):
        return steps
    return None


MONEY_NAME = re.compile(r"(price|amount|cost|total|fee|salary|balance)", re.I)


def money_currency(spec, model, steps):
    last = steps[-1]
    if last["base"] not in ("Decimal", "Double") or last["list"] or not MONEY_NAME.search(last["name"]):
        return None
    owner = model if len(steps) == 1 else steps[-2]["base"]
    cur = next((f for f in field_info(spec, owner) if f["name"].lower() == "currency" and not f["list"]), None)
    if not cur or (cur["kind"] != "enum" and cur["base"] != "String"):
        return None
    return cur


def enum_label(value, enum=""):
    if len(value) <= 3 and re.search(r"(currency|code|unit)", enum, re.I):
        return value.upper()
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value).split()
    text = " ".join(words).lower()
    return text[:1].upper() + text[1:]
