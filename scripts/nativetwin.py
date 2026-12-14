#!/usr/bin/env python3
import argparse
import copy
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(ROOT, "spec.schema.json")
PRIMITIVES = {"String", "Int", "Double", "Decimal", "Bool", "Date", "URL", "UUID"}
RTL = {"ar", "he", "fa", "ur", "ps", "sd", "ug", "yi", "dv", "ckb"}
THIRD_PARTY_AUTH = {"google"}
KINDS = ["list", "detail", "form", "settings", "custom"]
AUTH_KINDS = {"login": "Login", "register": "Register", "forgot": "Forgot Password"}
PERMISSION_TYPES = ["camera", "photos", "location", "microphone", "contacts", "notifications", "bluetooth", "calendar"]
W = 27
C = W - 3

DEFAULTS = {
    "schema": 1,
    "app": {"platforms": ["ios", "android"], "languages": ["en"], "minOS": {"ios": "17.0", "android": 26}},
    "settings": {"level": "beginner", "chatLanguages": ["en"], "tests": False},
    "theme": {"primary": None, "secondary": None, "tertiary": None, "dark": "system"},
    "data": {"source": "mock", "baseUrl": None, "auth": "token", "offlineWrites": False},
    "auth": {"type": "none", "register": False, "forgot": False, "guest": False},
    "capabilities": [],
    "permissions": [],
    "models": {},
    "enums": {},
    "endpoints": [],
    "components": {},
    "pages": [],
    "removedPages": [],
}
ORDER = list(DEFAULTS.keys())
PAGE_ORDER = ["n", "name", "kind", "tab", "icon", "status", "description", "model", "load", "args", "empty", "elements"]


class Fail(Exception):
    pass


def emit(obj, code=0):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    return code


def jarg(text, what, example):
    try:
        return json.loads(text)
    except ValueError:
        raise Fail(f"{what}: must be JSON, for example: {what} '{example}'") from None


def load_json(path):
    if not os.path.exists(path):
        raise Fail(f"{path}: not found")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError as e:
        raise Fail(f"{path}: invalid JSON ({e})") from e


def save_spec(path, spec):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def is_type(v, t):
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "null":
        return v is None
    return False


def schema_check(v, s, root, path, errs):
    if "$ref" in s:
        node = root
        for part in s["$ref"][2:].split("/"):
            node = node[part]
        schema_check(v, node, root, path, errs)
        return
    if "anyOf" in s:
        for sub in s["anyOf"]:
            e = []
            schema_check(v, sub, root, path, e)
            if not e:
                break
        else:
            errs.append(f"{path}: invalid value {json.dumps(v, ensure_ascii=False)[:40]}")
            return
    if "type" in s:
        types = s["type"] if isinstance(s["type"], list) else [s["type"]]
        if not any(is_type(v, t) for t in types):
            errs.append(f"{path}: expected {'/'.join(types)}")
            return
    if "const" in s and v != s["const"]:
        errs.append(f"{path}: must be {json.dumps(s['const'])}")
    if "enum" in s and v not in s["enum"]:
        errs.append(f"{path}: must be one of {', '.join(str(x) for x in s['enum'])}")
        return
    if isinstance(v, str):
        if len(v) < s.get("minLength", 0):
            errs.append(f"{path}: empty")
        if "pattern" in s and not re.search(s["pattern"], v):
            if re.fullmatch(r"enums\.\w+\[\d+\]", path):
                errs.append(f"{path}: {json.dumps(v, ensure_ascii=False)} must start with a small letter and use only English letters "
                            "and digits, like jod or likeNew; the text users see comes from the page")
            elif re.fullmatch(r"pages\[\d+\]\.name", path):
                errs.append(f"{path}: {json.dumps(v, ensure_ascii=False)} must use English letters, digits and spaces, "
                            "because it names the code; the title users see is a title element and can be in any language")
            else:
                errs.append(f"{path}: bad format {json.dumps(v, ensure_ascii=False)}")
    if is_type(v, "number"):
        if "minimum" in s and v < s["minimum"]:
            errs.append(f"{path}: must be >= {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            errs.append(f"{path}: must be <= {s['maximum']}")
    if isinstance(v, list):
        if len(v) < s.get("minItems", 0):
            errs.append(f"{path}: needs at least {s['minItems']} item(s)")
        if s.get("uniqueItems"):
            seen = [json.dumps(x, sort_keys=True) for x in v]
            if len(seen) != len(set(seen)):
                errs.append(f"{path}: duplicate items")
        if "items" in s:
            for i, x in enumerate(v):
                schema_check(x, s["items"], root, f"{path}[{i}]", errs)
    if isinstance(v, dict):
        for k in s.get("required", []):
            if k not in v:
                errs.append(f"{path}: missing {k}")
        props = s.get("properties", {})
        extra = s.get("additionalProperties", True)
        for k, x in v.items():
            sub = f"{path}.{k}" if path else k
            if "propertyNames" in s:
                schema_check(k, s["propertyNames"], root, f"{sub} (name)", errs)
            if k in props:
                schema_check(x, props[k], root, sub, errs)
            elif extra is False:
                errs.append(f"{sub}: unknown key")
            elif isinstance(extra, dict):
                schema_check(x, extra, root, sub, errs)


def base_type(t):
    return t[1:-1] if t.startswith("[") else t


def type_ok(t, spec):
    b = base_type(t)
    return b in PRIMITIVES or b in spec["models"] or b in spec["enums"]


def resolve_bind(model, path, spec):
    cur = model
    parts = path.split(".")
    for i, p in enumerate(parts):
        fields = spec["models"].get(cur)
        if fields is None or p not in fields:
            return None
        t = fields[p]["type"]
        if i == len(parts) - 1:
            return t
        cur = base_type(t)
        if cur not in spec["models"]:
            return None
    return None


def route_name(name):
    return "".join(w[:1].upper() + w[1:] for w in name.split())


def auth_types(spec):
    t = spec["auth"]["type"]
    return t if isinstance(t, list) else [t]


def edges(page, spec):
    out = []
    for e in page["elements"]:
        lk = e.get("link")
        if lk:
            out.append((e["id"], lk["kind"], lk.get("to"), lk))
        if e["type"] == "list" and e.get("of") in spec["components"]:
            tap = spec["components"][e["of"]].get("tap")
            if tap is not None:
                out.append((f"{e['id']} {e['of']}", "push", tap, None))
    if page.get("empty", {}).get("action") is not None:
        to = page["empty"]["action"]
        kind = next((k for _, k, t, _ in out if t == to), "push")
        out.append(("empty", kind, to, None))
    return out


def cross(spec):
    E, Wn = [], []
    app = spec["app"]
    models, enums, comps = spec["models"], spec["enums"], spec["components"]
    if app["defaultLanguage"] not in app["languages"]:
        E.append("app.defaultLanguage: not in app.languages")
    for name in models:
        if name in enums or name in PRIMITIVES:
            E.append(f"model {name}: name clashes with an enum or built-in type")
        for f, d in models[name].items():
            if not type_ok(d["type"], spec):
                E.append(f"model {name}.{f}: unknown type {d['type']}")
    for name in enums:
        if name in PRIMITIVES:
            E.append(f"enum {name}: name clashes with a built-in type")
    eids = set()
    for ep in spec["endpoints"]:
        if ep["id"] in eids:
            E.append(f"endpoint {ep['id']}: duplicate id")
        eids.add(ep["id"])
        for k in ("body", "returns"):
            if ep.get(k) and not type_ok(ep[k], spec):
                E.append(f"endpoint {ep['id']}.{k}: unknown type {ep[k]}")
    pages, names = {}, {}
    removed = set(spec["removedPages"])
    for p in spec["pages"]:
        n = p["n"]
        if n in pages:
            E.append(f"page {n}: duplicate number")
        if n in removed:
            E.append(f"page {n}: number was removed and cannot be reused")
        pages[n] = p
        key = route_name(p["name"]).lower()
        if key in names:
            E.append(f"page {n}: name '{p['name']}' clashes with page {names[key]}")
        names[key] = n
    reached = set()

    def target(where, to):
        if to in removed:
            E.append(f"{where}: links to removed page {to}")
            return None
        if to not in pages:
            E.append(f"{where}: links to missing page {to}")
            return None
        reached.add(to)
        return pages[to]

    for cname, c in comps.items():
        if c["model"] not in models:
            E.append(f"component {cname}: unknown model {c['model']}")
        nums = set()
        for fl in c["fields"]:
            if fl["n"] in nums:
                E.append(f"component {cname}: duplicate field {fl['n']}")
            nums.add(fl["n"])
            if c["model"] in models and resolve_bind(c["model"], fl["bind"], spec) is None:
                E.append(f"component {cname} field {fl['n']}: {c['model']} has no {fl['bind']}")
        if c.get("tap") is not None:
            tp = target(f"component {cname} tap", c["tap"])
            if tp and c["model"] in models:
                miss = [a for a in tp["args"] if a not in models[c["model"]]]
                if miss:
                    E.append(f"component {cname} tap: page {c['tap']} needs args {', '.join(miss)} not in {c['model']}")
    tabs = [p for p in spec["pages"] if p["tab"]]
    if len(tabs) == 1:
        Wn.append(f"page {tabs[0]['n']}: only one tab page; tabs need 2 or more")
    if len(tabs) > 5:
        Wn.append("more than 5 tab pages; both platforms show at most 5")
    for p in spec["pages"]:
        n = p["n"]
        for a, t in p["args"].items():
            if not type_ok(t, spec):
                E.append(f"page {n} arg {a}: unknown type {t}")
        if p.get("model") and p["model"] not in models:
            E.append(f"page {n}: unknown model {p['model']}")
        if p.get("load") and p["load"] not in eids:
            E.append(f"page {n}: unknown endpoint {p['load']}")
        if p.get("icon") and not p["tab"]:
            Wn.append(f"page {n}: icon is only used on tab pages")
        if p["kind"] == "detail" and not p["args"]:
            Wn.append(f"page {n}: detail page without args")
        if p.get("empty", {}).get("action") is not None:
            target(f"page {n} empty action", p["empty"]["action"])
        ids = set()
        for el in p["elements"]:
            w = f"page {n} element {el['id']}"
            if el["id"] in ids:
                E.append(f"{w}: duplicate id")
            ids.add(el["id"])
            if el["type"] == "list":
                if not el.get("of"):
                    E.append(f"{w}: list needs 'of' (a component)")
                elif el["of"] not in comps:
                    E.append(f"{w}: unknown component {el['of']}")
            elif el.get("of"):
                E.append(f"{w}: 'of' is only for lists")
            if el.get("load") and el["load"] not in eids:
                E.append(f"{w}: unknown endpoint {el['load']}")
            if el.get("bind"):
                if not p.get("model"):
                    E.append(f"{w}: bind needs a page model")
                elif p["model"] in models and resolve_bind(p["model"], el["bind"], spec) is None:
                    E.append(f"{w}: {p['model']} has no {el['bind']}")
            if el.get("platform") and el["platform"] not in app["platforms"]:
                Wn.append(f"{w}: {el['platform']}-only but app has no {el['platform']}")
            if el.get("sameOnBoth"):
                Wn.append(f"{w}: same-on-both breaks platform guidelines")
            lk = el.get("link")
            if not lk:
                continue
            if lk["kind"] == "back":
                if "to" in lk:
                    E.append(f"{w}: back link takes no page")
                continue
            if "to" not in lk:
                E.append(f"{w}: {lk['kind']} link needs 'to'")
                continue
            if lk["to"] == n:
                E.append(f"{w}: links to its own page")
            tp = target(w, lk["to"])
            if not tp:
                continue
            if lk["kind"] == "tab" and not tp["tab"]:
                E.append(f"{w}: tab link to page {lk['to']} which is not a tab")
            given = lk.get("args", {})
            miss = [a for a in tp["args"] if a not in given]
            if miss:
                E.append(f"{w}: page {lk['to']} needs args {', '.join(miss)}")
            extra = [a for a in given if a not in tp["args"]]
            if extra:
                Wn.append(f"{w}: page {lk['to']} has no args {', '.join(extra)}")
    for i, pm in enumerate(spec["permissions"]):
        target(f"permissions[{i}]", pm["page"])
    first = spec["pages"][0]["n"] if spec["pages"] else None
    for p in spec["pages"]:
        if not p["tab"] and p["n"] != first and p["n"] not in reached and p["kind"] not in AUTH_KINDS:
            Wn.append(f"page {p['n']}: orphan, nothing links to it")
    if not spec["pages"]:
        Wn.append("no pages yet")
    if spec["data"]["source"] == "api" and not spec["data"]["baseUrl"]:
        E.append("data.baseUrl: required when source is api")
    if spec["data"]["offlineWrites"]:
        Wn.append("data.offlineWrites: not supported in v1")
    at = auth_types(spec)
    if "none" in at and len(at) > 1:
        E.append("auth.type: 'none' cannot be combined")
    if "ios" in app["platforms"] and THIRD_PARTY_AUTH & set(at) and "apple" not in at:
        Wn.append("auth: Apple requires Sign in with Apple when third-party sign-in exists")
    kinds = [p["kind"] for p in spec["pages"]]
    on = "none" not in at
    want = {"login": on, "register": on and spec["auth"]["register"], "forgot": on and spec["auth"]["forgot"]}
    for k, need in want.items():
        c = kinds.count(k)
        if c > 1:
            E.append(f"pages: only one {k} page allowed")
        elif need and c == 0:
            E.append(f"auth: missing {k} page (run set-auth)")
        elif not need and c:
            E.append(f"auth: {k} page exists but auth does not use it (run set-auth)")
    if on and spec["data"]["auth"] != "token":
        E.append("data.auth: must be 'token' when login is enabled")
    for p in spec["pages"]:
        if p["kind"] in AUTH_KINDS and p["tab"]:
            E.append(f"page {p['n']}: {p['kind']} page cannot be a tab")
    seen = set()
    for i, pm in enumerate(spec["permissions"]):
        if pm["type"] in seen:
            E.append(f"permissions[{i}]: {pm['type']} listed twice")
        seen.add(pm["type"])
        if isinstance(pm["reason"], dict):
            miss = [l for l in app["languages"] if l not in pm["reason"]]
            if miss:
                Wn.append(f"permissions[{i}] {pm['type']}: reason missing for {', '.join(miss)}")
            extra = [l for l in pm["reason"] if l not in app["languages"]]
            if extra:
                E.append(f"permissions[{i}] {pm['type']}: reason for unknown language {', '.join(extra)}")
        elif len(app["languages"]) > 1:
            Wn.append(f"permissions[{i}] {pm['type']}: reason only in one language")
    return E, Wn


def schema_errors(spec):
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        schema = json.load(f)
    errs = []
    schema_check(spec, schema, schema, "", errs)
    return errs


def validate(spec):
    errs = schema_errors(spec)
    if errs:
        return errs, []
    return cross(spec)


def is_rtl(spec):
    return any(l.split("-")[0] in RTL for l in spec["app"]["languages"])


def letters(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def letter_index(s):
    i = 0
    for ch in s:
        i = i * 26 + ord(ch) - 64
    return i - 1


def next_id(page):
    used = [letter_index(e["id"]) for e in page["elements"] if re.fullmatch(r"[A-Z]{1,2}", e.get("id", ""))]
    return letters(max(used) + 1 if used else 0)


def norm_page(p, n):
    q = {"n": n, "name": p["name"], "kind": p.get("kind", "custom"), "tab": bool(p.get("tab", False)), "status": p.get("status", "todo")}
    for k in ("icon", "description", "model", "load"):
        if p.get(k):
            q[k] = p[k]
    q["args"] = p.get("args", {})
    if p.get("empty"):
        q["empty"] = p["empty"]
    q["elements"] = []
    for e in p.get("elements", []):
        e = dict(e)
        if "id" not in e:
            e["id"] = next_id(q)
        q["elements"].append({"id": e.pop("id"), **e})
    for k in p:
        if k not in q and k not in ("n",):
            q[k] = p[k]
    return {k: q[k] for k in PAGE_ORDER if k in q} | {k: v for k, v in q.items() if k not in PAGE_ORDER}


def next_page_n(spec):
    used = [p["n"] for p in spec["pages"] if isinstance(p.get("n"), int)] + list(spec["removedPages"])
    return max(used + [0]) + 1


def get_page(spec, n):
    for p in spec["pages"]:
        if p["n"] == n:
            return p
    raise Fail(f"page {n}: not found")


def get_element(page, eid):
    for e in page["elements"]:
        if e["id"] == eid.upper():
            return e
    raise Fail(f"page {page['n']} element {eid}: not found")


def find_sdk():
    for c in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
              os.path.expanduser("~/Library/Android/sdk"), os.path.expanduser("~/Android/Sdk")):
        if c and os.path.isdir(c):
            return c
    return None


def find_java_home():
    env = os.environ.get("JAVA_HOME")
    if env and os.path.isfile(os.path.join(env, "bin", "java")):
        return env
    studio = "/Applications/Android Studio.app/Contents/jbr/Contents/Home"
    if os.path.isfile(os.path.join(studio, "bin", "java")):
        return studio
    if os.path.isfile("/usr/libexec/java_home"):
        try:
            p = subprocess.run(["/usr/libexec/java_home"], capture_output=True, text=True, timeout=30)
            if p.returncode == 0 and p.stdout.strip():
                return p.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def cmd_check(a):
    r: dict = {"python": platform.python_version()}
    missing = []
    platforms = ["ios", "android"]
    if os.path.exists(a.spec):
        try:
            platforms = load_json(a.spec)["app"]["platforms"]
        except (Fail, KeyError, TypeError):
            pass
    if sys.version_info < (3, 9):
        missing.append("python>=3.9")
    if "ios" in platforms:
        r["xcode"] = None
        if shutil.which("xcodebuild"):
            try:
                p = subprocess.run(["xcodebuild", "-version"], capture_output=True, text=True, timeout=30)
                if p.returncode == 0:
                    r["xcode"] = p.stdout.splitlines()[0].replace("Xcode ", "")
            except (OSError, subprocess.TimeoutExpired):
                pass
        if not r["xcode"]:
            missing.append("xcode")
        elif int(r["xcode"].split(".")[0]) < 16:
            missing.append("xcode>=16")
    if "android" in platforms:
        r["jdk"] = None
        javas = [os.path.join(os.environ.get("JAVA_HOME", ""), "bin", "java"), shutil.which("java"),
                 "/Applications/Android Studio.app/Contents/jbr/Contents/Home/bin/java"]
        for j in javas:
            if not j or not os.path.isfile(j):
                continue
            try:
                p = subprocess.run([j, "-version"], capture_output=True, text=True, timeout=30)
                m = re.search(r'version "(\d+)(?:\.(\d+))?', p.stderr + p.stdout)
                if m:
                    major = int(m.group(1))
                    r["jdk"] = major if major > 1 else int(m.group(2) or 0)
                    r["java"] = j
                    break
            except (OSError, subprocess.TimeoutExpired):
                pass
        if not r["jdk"]:
            missing.append("jdk")
        elif r["jdk"] < 17:
            missing.append("jdk>=17")
        sdk = find_sdk()
        r["androidSdk"] = sdk
        if not sdk:
            missing.append("android-sdk")
    r["ok"] = not missing
    r["missing"] = missing
    return emit(r, 0 if not missing else 1)


def merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("models", "enums", "components"):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def cmd_init(a):
    if os.path.exists(a.spec) and not a.force:
        raise Fail(f"{a.spec}: already exists (use --force)")
    ans = load_json(a.answers)
    if not isinstance(ans, dict):
        raise Fail("answers: must be a JSON object")
    spec = merge(DEFAULTS, ans)
    app = spec["app"]
    if "defaultLanguage" not in app and isinstance(app.get("languages"), list) and app["languages"]:
        app["defaultLanguage"] = app["languages"][0]
    if isinstance(app.get("minOS"), dict):
        app["minOS"] = {"ios": app["minOS"].get("ios", "17.0"), "android": app["minOS"].get("android", 26)}
    raw = spec["pages"]
    spec["pages"] = []
    for p in raw:
        if not isinstance(p, dict) or "name" not in p:
            raise Fail("pages: each page needs a name")
        n = p["n"] if isinstance(p.get("n"), int) else next_page_n(spec)
        spec["pages"].append(norm_page(p, n))
    spec = {k: spec[k] for k in ORDER if k in spec} | {k: v for k, v in spec.items() if k not in ORDER}
    ed_set_auth(spec, argparse.Namespace(type=None, register=None, forgot=None, guest=None))
    errs, warns = validate(spec)
    if errs and not a.force:
        return emit({"ok": False, "saved": False, "errors": errs}, 1)
    save_spec(a.spec, spec)
    return emit({"ok": not errs, "saved": a.spec, "pages": len(spec["pages"]), "rtl": is_rtl(spec), "errors": errs, "warnings": warns})


def cmd_validate(a):
    spec = load_json(a.spec)
    errs, warns = validate(spec)
    r = {"ok": not errs, "errors": errs, "warnings": warns}
    if not errs:
        r["pages"] = len(spec["pages"])
        r["rtl"] = is_rtl(spec)
    return emit(r, 0 if not errs else 1)


def run_edit(a, fn):
    spec = load_json(a.spec)
    e0, w0 = validate(spec)
    result = fn(spec, a) or {}
    e1, w1 = validate(spec)
    new_e = [e for e in e1 if e not in e0]
    new_w = [w for w in w1 if w not in w0]
    if new_e and not a.force:
        return emit({"ok": False, "saved": False, "errors": new_e}, 1)
    save_spec(a.spec, spec)
    r = {"ok": not e1, **result}
    if new_e:
        r["newErrors"] = new_e
    if new_w:
        r["newWarnings"] = new_w
    if e1:
        r["openErrors"] = len(e1)
    return emit(r)


def place(lst, item, spec_pages, after, before):
    if after is not None or before is not None:
        ref = after if after is not None else before
        idx = next((i for i, p in enumerate(lst) if p["n"] == ref), None)
        if idx is None:
            raise Fail(f"page {ref}: not found")
        lst.insert(idx + 1 if after is not None else idx, item)
    else:
        lst.append(item)


def ed_add_page(spec, a):
    n = next_page_n(spec)
    p = {"name": a.name, "kind": a.kind, "tab": boolarg(a.tab) if a.tab else False}
    if a.icon:
        p["icon"] = a.icon
    if a.description:
        p["description"] = a.description
    if a.model:
        p["model"] = a.model
    if a.load:
        p["load"] = a.load
    if a.args:
        p["args"] = jarg(a.args, "--args", '{"id": "String"}')
    page = norm_page(p, n)
    place(spec["pages"], page, spec["pages"], a.after, a.before)
    return {"page": n}


AUTH_CHECKLIST = {
    "email": ["Backend: POST /auth/login, /auth/register, /auth/forgot, /auth/refresh returning {accessToken, refreshToken}"],
    "phone": ["Backend: POST /auth/otp/request {phone} and /auth/otp/verify {phone, code}; an SMS provider for the codes"],
    "google": ["Google Cloud console: create OAuth client IDs (iOS, Android with SHA-1, web)",
               "iOS: add the GoogleSignIn package and return the ID token from SocialSignIn.googleIDToken() in Extras",
               "Android: add androidx.credentials + googleid and return the ID token from SocialSignIn.googleIdToken() in extras",
               "Backend: POST /auth/google {idToken} verifies the token with Google"],
    "apple": ["Apple Developer: enable Sign in with Apple for the App ID; add the capability in Xcode (Signing & Capabilities)",
              "Android: Apple sign-in is web based; return an identity token from SocialSignIn.appleIdToken() in extras or hide it",
              "Backend: POST /auth/apple {idToken} verifies the token with Apple"],
}


def auth_page_name(spec, kind):
    names = {p["name"] for p in spec["pages"]}
    base = AUTH_KINDS[kind]
    name, i = base, 2
    while name in names:
        name = f"{base} {i}"
        i += 1
    return name


def ed_set_auth(spec, a):
    au = spec["auth"]
    if a.type is not None:
        types = [t.strip() for t in a.type.split(",") if t.strip()]
        bad = [t for t in types if t not in ("none", "email", "phone", "google", "apple")]
        if bad or not types:
            raise Fail(f"--type: unknown {', '.join(bad) or 'empty'}")
        au["type"] = types[0] if len(types) == 1 else types
    for k in ("register", "forgot", "guest"):
        v = getattr(a, k)
        if v is not None:
            au[k] = v == "true"
    at = auth_types(spec)
    on = "none" not in at
    if on:
        spec["data"]["auth"] = "token"
    want = {"login": on, "register": on and au["register"], "forgot": on and au["forgot"]}
    added, removed = [], []
    for kind, need in want.items():
        have = [p for p in spec["pages"] if p["kind"] == kind]
        if need and not have:
            n = next_page_n(spec)
            page = norm_page({"name": auth_page_name(spec, kind), "kind": kind, "tab": False}, n)
            spec["pages"].append(page)
            added.append(n)
        if not need:
            for p in have:
                spec["pages"].remove(p)
                spec["removedPages"].append(p["n"])
                removed.append(p["n"])
    out = {"auth": au}
    if added:
        out["added"] = added
    if removed:
        out["removed"] = removed
    if on:
        out["checklist"] = [x for t in at for x in AUTH_CHECKLIST.get(t, [])]
    return out


def ed_add_permission(spec, a):
    if a.page is not None:
        get_page(spec, a.page)
    pm = next((x for x in spec["permissions"] if x["type"] == a.type), None)
    if pm is None:
        if a.page is None:
            raise Fail("--page is required for a new permission")
        pm = {"type": a.type, "page": a.page, "reason": {}}
        spec["permissions"].append(pm)
    if a.page is not None:
        pm["page"] = a.page
    lang = a.lang or spec["app"]["defaultLanguage"]
    if not isinstance(pm["reason"], dict):
        pm["reason"] = {spec["app"]["defaultLanguage"]: pm["reason"]}
    pm["reason"][lang] = a.reason
    miss = [l for l in spec["app"]["languages"] if l not in pm["reason"]]
    out = {"permission": pm}
    if miss:
        out["missingLanguages"] = miss
    return out


def ed_remove_permission(spec, a):
    before = len(spec["permissions"])
    spec["permissions"] = [x for x in spec["permissions"] if x["type"] != a.type]
    if len(spec["permissions"]) == before:
        raise Fail(f"permission {a.type}: not found")
    return {"removed": a.type}


def ed_set_icon(spec, a):
    if a.path.lower() == "none":
        spec["app"]["icon"] = None
        return {"icon": None, "note": "a temporary letter icon will be used"}
    base = os.path.dirname(os.path.abspath(a.spec))
    src = os.path.abspath(a.path)
    if not os.path.isfile(src) or not src.lower().endswith(".png"):
        raise Fail(f"{a.path}: PNG file not found")
    import icons
    w, h = icons.png_size(src)
    if (w, h) != (1024, 1024):
        raise Fail(f"{a.path}: must be 1024x1024, got {w}x{h}")
    rel = os.path.relpath(src, base)
    spec["app"]["icon"] = rel
    return {"icon": rel, "note": "Android crops icons to a circle or squircle: keep the logo inside the center 66%"}


def ed_remove_page(spec, a):
    p = get_page(spec, a.n)
    spec["pages"].remove(p)
    spec["removedPages"].append(a.n)
    unlinked = []
    if a.unlink:
        for q in spec["pages"]:
            for e in q["elements"]:
                if e.get("link", {}).get("to") == a.n:
                    del e["link"]
                    unlinked.append(f"page {q['n']} element {e['id']}")
            if q.get("empty", {}).get("action") == a.n:
                del q["empty"]["action"]
                unlinked.append(f"page {q['n']} empty")
        for cname, c in spec["components"].items():
            if c.get("tap") == a.n:
                c["tap"] = None
                unlinked.append(f"component {cname}")
        before = len(spec["permissions"])
        spec["permissions"] = [x for x in spec["permissions"] if x["page"] != a.n]
        if len(spec["permissions"]) != before:
            unlinked.append("permissions")
    return {"removed": a.n, "unlinked": unlinked} if unlinked else {"removed": a.n}


def ed_rename_page(spec, a):
    get_page(spec, a.n)["name"] = a.name
    return {"page": a.n, "name": a.name}


def ed_move_page(spec, a):
    p = get_page(spec, a.n)
    if a.after == a.n or a.before == a.n:
        raise Fail("cannot move a page relative to itself")
    spec["pages"].remove(p)
    if a.first:
        spec["pages"].insert(0, p)
    elif a.last:
        spec["pages"].append(p)
    else:
        place(spec["pages"], p, spec["pages"], a.after, a.before)
    return {"order": [q["n"] for q in spec["pages"]]}


def boolarg(v):
    return {"true": True, "false": False}[v]


def ed_set_page(spec, a):
    p = get_page(spec, a.n)
    for k in ("kind", "status", "description", "model", "load", "icon"):
        v = getattr(a, k)
        if v is not None:
            if v == "":
                p.pop(k, None)
            else:
                p[k] = v
    if a.tab is not None:
        p["tab"] = boolarg(a.tab)
    if a.args is not None:
        p["args"] = jarg(a.args, "--args", '{"id": "String"}')
    if a.empty_text is not None:
        if a.empty_text == "":
            p.pop("empty", None)
        else:
            p.setdefault("empty", {})["text"] = a.empty_text
    if a.empty_action is not None:
        if "empty" not in p:
            raise Fail("set --empty-text first")
        if a.empty_action == 0:
            p["empty"].pop("action", None)
        else:
            p["empty"]["action"] = a.empty_action
    spec["pages"][spec["pages"].index(p)] = norm_page(p, p["n"])
    return {"page": a.n}


def el_fields(a, e):
    for k, attr in (("text", "text"), ("bind", "bind"), ("of", "of"), ("load", "load"), ("platform", "platform"), ("note", "note")):
        v = getattr(a, attr, None)
        if v is not None:
            if v == "":
                e.pop(k, None)
            else:
                e[k] = v
    for k, attr in (("offline", "offline"), ("sameOnBoth", "same_on_both")):
        v = getattr(a, attr, None)
        if v is not None:
            if boolarg(v):
                e[k] = True
            else:
                e.pop(k, None)


def ed_add_element(spec, a):
    p = get_page(spec, a.page)
    e = {"id": next_id(p), "type": a.type}
    el_fields(a, e)
    if a.before:
        idx = p["elements"].index(get_element(p, a.before))
        p["elements"].insert(idx, e)
    else:
        p["elements"].append(e)
    return {"page": a.page, "element": e["id"]}


def ed_remove_element(spec, a):
    p = get_page(spec, a.page)
    p["elements"].remove(get_element(p, a.id))
    return {"page": a.page, "removed": a.id.upper()}


def ed_set_element(spec, a):
    p = get_page(spec, a.page)
    e = get_element(p, a.id)
    if a.type:
        e["type"] = a.type
    el_fields(a, e)
    return {"page": a.page, "element": e["id"]}


def ed_add_field(spec, a):
    if a.model:
        m = spec["models"].get(a.model)
        if m is None:
            raise Fail(f"model {a.model}: not found")
        if not a.name or not a.type:
            raise Fail("--model needs --name and --type")
        if a.name in m:
            raise Fail(f"model {a.model}.{a.name}: exists")
        f = {"type": a.type}
        if a.required:
            f["required"] = True
        if a.default is not None:
            f["default"] = jarg(a.default, "--default", '"text"')
        m[a.name] = f
        return {"model": a.model, "field": a.name}
    if a.component:
        c = spec["components"].get(a.component)
        if c is None:
            raise Fail(f"component {a.component}: not found")
        if not a.bind:
            raise Fail("--component needs --bind")
        n = a.n or max([x["n"] for x in c["fields"]] + [0]) + 1
        f = {"n": n, "bind": a.bind}
        if a.rule:
            f["rule"] = a.rule
        c["fields"].append(f)
        c["fields"].sort(key=lambda x: x["n"])
        return {"component": a.component, "field": n}
    raise Fail("give --model or --component")


def ed_remove_field(spec, a):
    if a.model:
        m = spec["models"].get(a.model)
        if m is None or a.name not in m:
            raise Fail(f"model {a.model}.{a.name}: not found")
        del m[a.name]
        return {"model": a.model, "removed": a.name}
    if a.component:
        c = spec["components"].get(a.component)
        if c is None:
            raise Fail(f"component {a.component}: not found")
        keep = [x for x in c["fields"] if x["n"] != a.n]
        if len(keep) == len(c["fields"]):
            raise Fail(f"component {a.component} field {a.n}: not found")
        c["fields"] = keep
        return {"component": a.component, "removed": a.n}
    raise Fail("give --model or --component")


def ed_set_link(spec, a):
    if a.component:
        c = spec["components"].get(a.component)
        if c is None:
            raise Fail(f"component {a.component}: not found")
        c["tap"] = None if a.clear else a.to
        return {"component": a.component, "tap": c["tap"]}
    if a.page is None or not a.id:
        raise Fail("give PAGE ELEMENT or --component")
    e = get_element(get_page(spec, a.page), a.id)
    if a.clear:
        e.pop("link", None)
        return {"page": a.page, "element": e["id"], "link": None}
    if not a.kind:
        raise Fail("--kind is required")
    lk = {}
    if a.to is not None:
        lk["to"] = a.to
    lk["kind"] = a.kind
    if a.args:
        lk["args"] = jarg(a.args, "--args", '{"id": "id"}')
    if a.result:
        lk["result"] = a.result
    e["link"] = lk
    return {"page": a.page, "element": e["id"], "link": lk}


def ed_set_theme(spec, a):
    t = spec["theme"]
    for k in ("primary", "secondary", "tertiary"):
        v = getattr(a, k)
        if v is not None:
            t[k] = None if v.lower() == "none" else (v if v.startswith("#") else "#" + v).upper()
    if a.dark:
        t["dark"] = a.dark
    import theme_gen
    out = {"theme": t}
    w = theme_gen.warnings(t)
    if w:
        out["contrast"] = w
    return out


def ed_add_model(spec, a):
    if a.name in spec["models"]:
        raise Fail(f"model {a.name}: exists")
    spec["models"][a.name] = jarg(a.fields, "--fields", '{"id": {"type": "String", "required": true}, "title": {"type": "String"}}') if a.fields else {}
    return {"model": a.name}


def ed_remove_model(spec, a):
    if spec["models"].pop(a.name, None) is None:
        raise Fail(f"model {a.name}: not found")
    return {"removed": a.name}


def ed_set_translations(spec, a):
    try:
        with open(a.file, encoding="utf-8") as fh:
            pairs = json.load(fh)
    except (OSError, ValueError) as e:
        raise Fail(f"{a.file}: {e}") from e
    if not isinstance(pairs, dict) or not all(isinstance(k, str) and isinstance(v, str) and v for k, v in pairs.items()):
        raise Fail(f"{a.file}: must be a JSON object of source text to translated text")
    if a.lang not in spec["app"]["languages"]:
        raise Fail(f"{a.lang}: not one of app.languages {spec['app']['languages']}")
    spec.setdefault("translations", {}).setdefault(a.lang, {}).update(pairs)
    return {"lang": a.lang, "added": len(pairs), "total": len(spec["translations"][a.lang])}


def missing_translations(spec):
    import gen_android
    import gen_ios
    import i18n
    out = {}
    if "ios" in spec["app"]["platforms"]:
        gen_ios.generate(spec, "App")
        out = i18n.merge_missing(out, i18n.LAST_MISSING.get("ios", {}))
    if "android" in spec["app"]["platforms"]:
        gen_android.generate(spec)
        out = i18n.merge_missing(out, i18n.LAST_MISSING.get("android", {}))
    return out


def cmd_translations(a):
    spec = load_json(a.spec)
    errs, _ = validate(spec)
    if errs:
        return emit({"ok": False, "error": "spec is not valid; run validate", "errors": errs[:5]}, 1)
    miss = missing_translations(spec)
    if a.lang:
        miss = {a.lang: miss.get(a.lang, [])}
    return emit({"ok": True, "complete": not any(miss.values()), "missing": miss,
                 "next": "write {\"source text\": \"translation\"} to a file, then: set-translations --lang <lang> --file <file>"}, 0)


def ed_set_enum(spec, a):
    spec["enums"][a.name] = [v.strip() for v in a.values.split(",") if v.strip()]
    return {"enum": a.name}


def ed_remove_enum(spec, a):
    if spec["enums"].pop(a.name, None) is None:
        raise Fail(f"enum {a.name}: not found")
    return {"removed": a.name}


def ed_add_endpoint(spec, a):
    if any(e["id"] == a.id for e in spec["endpoints"]):
        raise Fail(f"endpoint {a.id}: exists")
    ep = {"id": a.id, "method": a.method.upper(), "path": a.path}
    if a.body:
        ep["body"] = a.body
    if a.returns:
        ep["returns"] = a.returns
    spec["endpoints"].append(ep)
    return {"endpoint": a.id}


def ed_remove_endpoint(spec, a):
    keep = [e for e in spec["endpoints"] if e["id"] != a.id]
    if len(keep) == len(spec["endpoints"]):
        raise Fail(f"endpoint {a.id}: not found")
    spec["endpoints"] = keep
    return {"removed": a.id}


def ed_add_component(spec, a):
    if a.name in spec["components"]:
        raise Fail(f"component {a.name}: exists")
    fields = [{"n": i + 1, "bind": b.strip()} for i, b in enumerate(a.binds.split(",")) if b.strip()]
    spec["components"][a.name] = {"model": a.model, "fields": fields, "tap": a.tap}
    return {"component": a.name}


def ed_remove_component(spec, a):
    if spec["components"].pop(a.name, None) is None:
        raise Fail(f"component {a.name}: not found")
    return {"removed": a.name}


def fit(s, n):
    return s if len(s) <= n else s[: n - 1] + "~"


def tag(e):
    t = e.get("text")
    if t is None and e.get("bind"):
        return "{" + e["bind"] + "}"
    if t is None:
        return ""
    return t if t.isascii() else "*" + e["id"]


def render(e, plat, spec):
    t, s = e["type"], tag(e)
    ios = plat == "ios"
    if t == "text":
        return [s], 0
    if t == "section":
        return ["-- " + (s.upper() if ios else s) + " --"], 0
    if t == "divider":
        return ["-" * C], 0
    if t == "image":
        return ["+----------+", "|  image   |", "+----------+"], 1
    if t == "button":
        return [(f"[ {s} ]" if ios else f"( {s} )").center(C)], 0
    if t == "input":
        return ([f"{s}  " + "_" * max(3, C - len(s) - 2)] if ios else [f"[{s}" + " " * max(1, C - len(s) - 2) + "]"]), 0
    if t == "toggle":
        sw = "( o)" if ios else "[=o]"
        return [fit(s, C - 5).ljust(C - 4) + sw], 0
    if t == "date":
        ctl = "[Picker]" if ios else "[Dialog]"
        return [fit(s, C - 9).ljust(C - len(ctl)) + ctl], 0
    if t == "options":
        ctl = "[Menu v]" if ios else "[Sheet v]"
        return [fit(s, C - 10).ljust(C - len(ctl)) + ctl], 0
    if t == "confirm":
        return [("{Alert: " if ios else "{Dialog: ") + s + "}"], 0
    if t == "search":
        return [(f"[Q {s or 'Search'}]" if ios else f"(Q {s or 'Search'})")], 0
    if t == "tabs":
        items = [x.strip() for x in (s or "One|Two").split("|")]
        return (["[ " + " | ".join(items) + " ]"] if ios else ["  ".join(items), "-" * min(C, len(items[0]))]), 0
    if t == "list":
        c = e.get("of", "?")
        tap = spec["components"].get(c, {}).get("tap") is not None
        row = (f"{c}" + (" " * max(1, C - len(c) - 2) + ">" if tap else "")) if ios else f"[ {c} ]"
        sep = ["-" * C] if ios else []
        return [row] + sep + [row] + sep + ["..."], 0
    if t == "custom":
        return ["{" + (s or "custom") + "}"], 0
    return [s], 0


def row(content, label=""):
    return "|" + fit(content, C).ljust(C) + (" " + label.rjust(2))[-3:] + "|"


def panel(page, plat, spec, mode):
    style_els = []
    for e in page["elements"]:
        if e.get("platform") and e["platform"] != plat:
            continue
        style_els.append(e)
    title = next((e for e in style_els if e["type"] == "title"), None)
    actions = [e for e in style_els if e["type"] == "primary-action"]
    backs = [e for e in style_els if e["type"] == "back"]
    show_back = mode == "push" or bool(backs)
    close = mode == "sheet" and not backs
    top, bottom = [], []
    act_label = "".join(x["id"] for x in actions)[:2]
    if plat == "ios" or (title and title.get("sameOnBoth")):
        left = "<" if show_back else ("Cancel" if close else "")
        right = " ".join(f"[{tag(x)}]" for x in actions) if plat == "ios" else ""
        lab = act_label if plat == "ios" and actions else (backs[0]["id"] if backs else "")
        top.append(row(left + " " * max(1, C - len(left) - len(right)) + right, lab))
        if title:
            top.append(row(fit(tag(title), C).center(C), title["id"]))
    else:
        left = ("← " if show_back else ("x " if close else "")) + (tag(title) if title else "")
        lab = title["id"] if title else (backs[0]["id"] if backs else "")
        top.append(row(left, lab))
        top.append(row("-" * C))
    for e in style_els:
        if e["type"] in ("title", "primary-action", "back"):
            continue
        st = "ios" if e.get("sameOnBoth") else plat
        lines, li = render(e, st, spec)
        for i, ln in enumerate(lines):
            top.append(row(ln, e["id"] if i == li else ""))
    if plat == "android" and actions and not (actions[0].get("sameOnBoth")):
        fab = " ".join(f"({tag(x)})" for x in actions)
        bottom.append(row(" " * (C - len(fab)) + fab, act_label))
    if page["tab"]:
        tabs = [p for p in spec["pages"] if p["tab"]]
        room = max(3, (C - (len(tabs) - 1)) // max(1, len(tabs)) - 2)
        if plat == "ios":
            bar = " ".join(("*" if p is page else " ") + fit(p["name"], room) for p in tabs)
        else:
            bar = " ".join(("(" + fit(p["name"], room) + ")") if p is page else " " + fit(p["name"], room) + " " for p in tabs)
        bottom.append(row("-" * C))
        bottom.append(row(bar))
    return top, bottom


def incoming(spec):
    kinds = {}
    for p in spec["pages"]:
        for _via, kind, to, _lk in edges(p, spec):
            if to is not None:
                kinds.setdefault(to, set()).add(kind)
    return kinds


def page_notes(page, spec):
    names = {p["n"]: p["name"] for p in spec["pages"]}
    notes = []
    for e in page["elements"]:
        t = e.get("text")
        if t and not t.isascii():
            notes.append(f'{e["id"]} text: "{t}"')
        if e["type"] == "list":
            s = f"{e['id']} list of {e.get('of')}"
            if e.get("load"):
                s += f" <- {e['load']}"
            if e.get("offline"):
                s += ", offline"
            notes.append(s)
        elif e.get("load"):
            notes.append(f"{e['id']} <- {e['load']}")
        lk = e.get("link")
        if lk:
            if lk["kind"] == "back":
                notes.append(f"{e['id']} -> back" + (f" with {lk['result']}" if lk.get("result") else ""))
            else:
                s = f"{e['id']} -> {lk['kind']} [{lk.get('to')}] {names.get(lk.get('to'), '?')}"
                if lk.get("args"):
                    s += " (" + ", ".join(f"{k}={v}" for k, v in lk["args"].items()) + ")"
                notes.append(s)
        if e.get("platform"):
            notes.append(f"{e['id']} {e['platform']} only")
        if e.get("sameOnBoth"):
            notes.append(f"{e['id']} same on both (guideline warning)")
        if e.get("note"):
            notes.append(f"{e['id']} {e['note']}")
    if page.get("load"):
        notes.append(f"page <- {page['load']}" + (f" as {page['model']}" if page.get("model") else ""))
    if page.get("empty"):
        em = page["empty"]
        notes.append(f'empty: "{em["text"]}"' + (f" -> [{em['action']}] {names.get(em['action'], '?')}" if em.get("action") else ""))
    if page.get("load") or any(e.get("load") for e in page["elements"]):
        notes.append("states: loading (shimmer) | empty | error + retry | data")
    return notes


def draw_component(name, spec):
    c = spec["components"][name]
    names = {p["n"]: p["name"] for p in spec["pages"]}
    head = f"{name} ({c['model']})"
    if c.get("tap") is not None:
        head += f"  tap -> push [{c['tap']}] {names.get(c['tap'], '?')}"
    out = [head, "+" + "-" * W + "+"]
    for f in c["fields"]:
        out.append("|" + fit(f" {f['n']} {f['bind']}" + (f"  {f['rule']}" if f.get("rule") else ""), W).ljust(W) + "|")
    out.append("+" + "-" * W + "+")
    return out


def draw_page(page, spec, plats, stacked, inc):
    kinds = inc.get(page["n"], set())
    pushed = "push" if "push" in kinds else ("sheet" if "sheet" in kinds else None)
    head = f"[{page['n']}] {page['name']}  {page['kind']}, {page['status']}" + (", tab" if page["tab"] else "")
    panels = []
    for pl in plats:
        top, bottom = panel(page, pl, spec, pushed)
        panels.append((pl, top, bottom))
    if len(panels) == 2 and not stacked:
        h = max(len(t) for _, t, _ in panels)
        hb = max(len(b) for _, _, b in panels)
        cols = []
        for _pl, t, b in panels:
            blank = row("")
            cols.append(["+" + "-" * W + "+"] + t + [blank] * (h - len(t)) + [blank] * (hb - len(b)) + b + ["+" + "-" * W + "+"])
        lines = [head, "iOS".ljust(W + 4) + "Android"]
        lines += [l + "  " + r for l, r in zip(cols[0], cols[1])]
    else:
        lines = [head]
        for pl, t, b in panels:
            lines += ["iOS" if pl == "ios" else "Android", "+" + "-" * W + "+"] + t + b + ["+" + "-" * W + "+"]
    lines += page_notes(page, spec)
    return lines


def draw_map(spec):
    pages = {p["n"]: p for p in spec["pages"]}
    tabs = [p for p in spec["pages"] if p["tab"]]
    lines = ["Navigation map"]
    if tabs:
        lines.append("tabs: " + " | ".join(f"[{p['n']}] {p['name']}" for p in tabs))
    roots = [p["n"] for p in tabs] or ([spec["pages"][0]["n"]] if spec["pages"] else [])
    seen = set()

    def walk(n, depth):
        seen.add(n)
        for via, kind, to, lk in edges(pages[n], spec):
            pad = "  " * depth
            if kind == "back":
                lines.append(f"{pad}{via} back" + (f" with {lk['result']}" if lk and lk.get("result") else ""))
                continue
            if to not in pages:
                lines.append(f"{pad}{via} {kind} -> [{to}] MISSING")
                continue
            again = to in seen
            lines.append(f"{pad}{via} {kind} -> [{to}] {pages[to]['name']}" + (" ^" if again else ""))
            if not again:
                walk(to, depth + 1)

    for r in roots:
        if r in seen:
            continue
        lines.append(f"[{r}] {pages[r]['name']}")
        walk(r, 1)
    auth = [p for p in spec["pages"] if p["n"] not in seen and p["kind"] in ("login", "register", "forgot")]
    rest = [p for p in spec["pages"] if p["n"] not in seen and p not in auth]
    if auth:
        lines.append("before sign-in: " + ", ".join(f"[{p['n']}] {p['name']}" for p in auth))
    if rest:
        lines.append("unreached: " + ", ".join(f"[{p['n']}] {p['name']}" for p in rest))
    if spec["removedPages"]:
        lines.append("removed: " + ", ".join(str(n) for n in spec["removedPages"]))
    return lines


def cmd_draw(a):
    spec = load_json(a.spec)
    errs = schema_errors(spec)
    if errs:
        return emit({"ok": False, "errors": errs[:10]}, 1)
    errs, _ = cross(spec)
    plats = [a.platform] if a.platform else spec["app"]["platforms"]
    target = a.target
    lines = []
    if target == "map":
        lines = draw_map(spec)
    else:
        inc = incoming(spec)
        if target == "all":
            pages = spec["pages"]
        elif target in spec["components"]:
            sys.stdout.write("\n".join(draw_component(target, spec)) + "\n")
            return 0
        else:
            try:
                pages = [get_page(spec, int(target))]
            except ValueError:
                raise Fail(f"draw: unknown target {target}") from None
        drawn = set()
        for p in pages:
            if lines:
                lines.append("")
            lines += draw_page(p, spec, plats, a.stacked, inc)
            for e in p["elements"]:
                if e["type"] == "list" and e.get("of") in spec["components"] and e["of"] not in drawn:
                    drawn.add(e["of"])
                    lines.append("")
                    lines += draw_component(e["of"], spec)
    sys.stdout.write("\n".join(lines) + "\n")
    if errs:
        sys.stdout.write(f"({len(errs)} validation error(s); run validate)\n")
    return 0


def versions():
    return load_json(os.path.join(ROOT, "versions.json"))


def render_toml(v):
    out = ["[versions]"]
    out += [f'{k} = "{x}"' for k, x in v["versions"].items()]
    out += ["", "[libraries]"]
    for k, x in v["libraries"].items():
        parts = x.split(":")
        if len(parts) == 3:
            out.append(f'{k} = {{ group = "{parts[0]}", name = "{parts[1]}", version.ref = "{parts[2]}" }}')
        else:
            out.append(f'{k} = {{ group = "{parts[0]}", name = "{parts[1]}" }}')
    out += ["", "[plugins]"]
    for k, x in v["plugins"].items():
        pid, ref = x.split(":")
        out.append(f'{k} = {{ id = "{pid}", version.ref = "{ref}" }}')
    return "\n".join(out) + "\n"


def compile_sdk(value):
    major, _, minor = str(value).partition(".")
    if minor and minor != "0":
        return f"release({major}) {{ minorApiLevel = {minor} }}"
    return f"release({major})"


def xml_escape(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "\\'").replace('"', '\\"')


def res_qualifier(lang):
    parts = lang.split("-")
    if len(parts) == 1:
        return parts[0]
    return "b+" + "+".join(parts)


def target_name(name):
    t = route_name(re.sub(r"[^A-Za-z0-9 ]", " ", name))
    if not t:
        return "App"
    return "App" + t if t[0].isdigit() else t


def pbx_quote(v):
    if re.fullmatch(r"[A-Za-z0-9_./]+", v):
        return v
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def scaffold_ios(spec, out, force):
    v = versions()["ios"]
    app = spec["app"]
    target = target_name(app["name"])
    langs = [app["defaultLanguage"]] + [l for l in app["languages"] if l != app["defaultLanguage"]]
    esc = app["name"].replace("\\", "\\\\").replace('"', '\\"')
    tokens = {
        "{{TARGET}}": target,
        "{{BUNDLE_ID}}": app["id"],
        "{{APP_NAME_PBX}}": esc,
        "{{APP_NAME_SWIFT}}": esc,
        "{{IOS_MIN}}": app["minOS"]["ios"],
        "{{IOS_MAJOR}}": app["minOS"]["ios"].split(".")[0],
        "{{DEV_REGION}}": pbx_quote(app["defaultLanguage"]),
        "{{KNOWN_REGIONS}}": "".join(pbx_quote(x) + ", " for x in ["Base"] + langs),
        "{{SWIFT_VERSION}}": v["swift"],
    }
    written = copy_template("ios", out, force, tokens, lambda rel: rel.replace("__APP__", target))
    extra = extra_files(spec, "ios", target)
    written += write_plain(out, extra)
    record_generated(out, extra)
    res = {"path": out, "project": f"{target}.xcodeproj", "files": written}
    if not re.search(r"[A-Za-z]", app["name"]):
        res["warning"] = (f"app name has no English letters, so the Xcode project and target are named {target}; "
                          f"the name on the home screen stays {app['name']}")
    return res


def android_tokens(spec):
    v = versions()["android"]
    app = spec["app"]
    return {
        "{{PACKAGE}}": app["id"],
        "{{PROJECT_NAME}}": target_name(app["name"]),
        "{{APP_NAME_XML}}": xml_escape(app["name"]),
        "{{COMPILE_SDK}}": compile_sdk(v["compileSdk"]),
        "{{TARGET_SDK}}": str(v["targetSdk"]),
        "{{MIN_SDK}}": str(app["minOS"]["android"]),
        "{{JVM_TARGET}}": str(v["jvmTarget"]),
        "{{DEFAULT_LOCALE}}": app["defaultLanguage"],
    }


IOS_CORE_LINES = [
    r"\t\t4E5401000000000000000001 = \{isa = PBXBuildFile; productRef = 4E5401000000000000000002; \};\n",
    r"\t\t4E540100000000000000000E = \{isa = XCLocalSwiftPackageReference; relativePath = Core; \};\n",
    r"\t\t4E5401000000000000000002 = \{isa = XCSwiftPackageProductDependency;[^\n]*\n",
]


def retire_ios_core(root, target):
    pkg = os.path.join(root, "Core", "Package.swift")
    app_core = os.path.join(root, target, "Core")
    if not os.path.isfile(pkg):
        return False
    proj = os.path.join(root, f"{target}.xcodeproj", "project.pbxproj")
    if os.path.isfile(proj):
        with open(proj, encoding="utf-8") as h:
            text = h.read()
        for line in IOS_CORE_LINES:
            text = re.sub(line, "", text)
        text = text.replace("(4E5401000000000000000001, )", "( )").replace("(4E5401000000000000000002, )", "( )")
        text = text.replace("(4E540100000000000000000E, )", "( )")
        with open(proj, "w", encoding="utf-8") as h:
            h.write(text)
    src = os.path.join(root, "Core", "Sources", "Core")
    for base, _, names in os.walk(src):
        for name in names:
            if not name.endswith(".swift") or name == "AppError.swift":
                continue
            dest = os.path.join(app_core, os.path.relpath(os.path.join(base, name), src))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if not os.path.exists(dest):
                shutil.move(os.path.join(base, name), dest)
    error = os.path.join(app_core, "AppError.swift")
    if not os.path.exists(error):
        os.makedirs(app_core, exist_ok=True)
        shutil.copy(os.path.join(ROOT, "templates", "ios", "__APP__", "Core", "AppError.swift"), error)
    shutil.rmtree(os.path.join(root, "Core"))
    return True


def retire_android_core(root):
    core = os.path.join(root, "core")
    if not os.path.isfile(os.path.join(core, "build.gradle.kts")):
        return False
    src = os.path.join(core, "src")
    for base, _, names in os.walk(src):
        for name in names:
            if not name.endswith((".kt", ".java")):
                continue
            path = os.path.join(base, name)
            dest = os.path.join(root, "app", "src", os.path.relpath(path, src))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if not os.path.exists(dest):
                shutil.move(path, dest)
    shutil.rmtree(core)
    settings = os.path.join(root, "settings.gradle.kts")
    with open(settings, encoding="utf-8") as h:
        text = h.read()
    text = re.sub(r'\s*,\s*":core"', "", text)
    with open(settings, "w", encoding="utf-8") as h:
        h.write(text)
    app = os.path.join(root, "app", "build.gradle.kts")
    with open(app, encoding="utf-8") as h:
        text = h.read()
    text = re.sub(r'[ \t]*implementation\(project\(":core"\)\)\n', "", text)
    with open(app, "w", encoding="utf-8") as h:
        h.write(text)
    return True


def user_string_names(root):
    names = set()
    for base, _, fs in os.walk(os.path.join(root, "app", "src")):
        if os.sep + "res" + os.sep not in base + os.sep or "values" not in os.path.basename(base):
            continue
        for f in fs:
            if f.endswith(".xml") and f != "nt_strings.xml":
                with open(os.path.join(base, f), encoding="utf-8") as h:
                    names.update(re.findall(r'<string\s+name="([^"]+)"', h.read()))
    return names


def ensure_uitests_module(spec, root):
    settings = os.path.join(root, "settings.gradle.kts")
    with open(settings, encoding="utf-8") as fh:
        text = fh.read()
    if '":uitests"' in text:
        return False
    src = os.path.join(ROOT, "templates", "android", "uitests")
    tokens = android_tokens(spec)
    for base, _, names in os.walk(src):
        for name in names:
            if name == ".DS_Store":
                continue
            dest = os.path.join(root, "uitests", os.path.relpath(os.path.join(base, name), src))
            if os.path.exists(dest):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(os.path.join(base, name), encoding="utf-8") as fh:
                content = fh.read()
            for k, val in tokens.items():
                content = content.replace(k, val)
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(content)
    text = re.sub(r'include\(([^)]*)\)', lambda m: f'include({m.group(1)}, ":uitests")', text, count=1)
    with open(settings, "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(os.path.join(root, "gradle", "libs.versions.toml"), "w", encoding="utf-8") as fh:
        fh.write(render_toml(versions()["android"]))
    build = os.path.join(root, "build.gradle.kts")
    with open(build, encoding="utf-8") as fh:
        text = fh.read()
    if "libs.plugins.android.test" not in text:
        text = text.replace("plugins {\n", "plugins {\n    alias(libs.plugins.android.test) apply false\n", 1)
        with open(build, "w", encoding="utf-8") as fh:
            fh.write(text)
    return True


def copy_template(name, out, force, tokens, rename):
    src = os.path.join(ROOT, "templates", name)
    if not os.path.isdir(src):
        raise Fail(f"templates/{name}: missing")
    if os.path.exists(out) and os.listdir(out) and not force:
        raise Fail(f"{out}: not empty (use --force to overwrite template files)")
    written = 0
    for base, _, files in os.walk(src):
        for f in files:
            if f == ".DS_Store":
                continue
            sp = os.path.join(base, f)
            rel = os.path.relpath(sp, src)
            rel = rename(rel)
            if rel == "gitignore":
                rel = ".gitignore"
            dp = os.path.join(out, rel)
            os.makedirs(os.path.dirname(dp), exist_ok=True)
            if f.endswith(".jar"):
                shutil.copyfile(sp, dp)
            else:
                with open(sp, encoding="utf-8") as fh:
                    text = fh.read()
                for k, x in tokens.items():
                    text = text.replace(k, x)
                with open(dp, "w", encoding="utf-8") as fh:
                    fh.write(text)
            shutil.copymode(sp, dp)
            written += 1
    return written


def project_dir(a, spec_path, plat):
    if getattr(a, "out", None):
        return os.path.abspath(a.out)
    return os.path.join(os.path.dirname(os.path.abspath(spec_path)), plat)


def scaffold_android(spec, out, force):
    v = versions()["android"]
    app = spec["app"]
    pkg = app["id"]
    tokens = android_tokens(spec)
    written = copy_template("android", out, force, tokens, lambda rel: rel.replace("__PACKAGE_PATH__", pkg.replace(".", os.sep)))
    extra = extra_files(spec, "android")
    written += write_plain(out, extra)
    wp = os.path.join(out, "gradle", "wrapper", "gradle-wrapper.properties")
    with open(wp, encoding="utf-8") as fh:
        text = re.sub(r"gradle-[0-9.]+-bin\.zip", f"gradle-{v['gradle']}-bin.zip", fh.read())
    with open(wp, "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(os.path.join(out, "gradle", "libs.versions.toml"), "w", encoding="utf-8") as fh:
        fh.write(render_toml(v))
    written += 1
    for lang in app["languages"]:
        if lang == app["defaultLanguage"]:
            continue
        d = os.path.join(out, "app", "src", "main", "res", "values-" + res_qualifier(lang))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "strings.xml"), "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0" encoding="utf-8"?>\n<resources />\n')
        written += 1
    record_generated(out, extra)
    sdk = find_sdk()
    if sdk:
        with open(os.path.join(out, "local.properties"), "w", encoding="utf-8") as fh:
            fh.write("sdk.dir=" + sdk.replace("\\", "\\\\").replace(":", "\\:") + "\n")
    os.chmod(os.path.join(out, "gradlew"), 0o755)
    return {"path": out, "files": written, "sdk": bool(sdk)}


MANIFEST = os.path.join(".nativetwin", "generated.json")


def read_manifest(root):
    path = os.path.join(root, MANIFEST)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("files", {})
    except (ValueError, AttributeError):
        return {}


def write_manifest(root, files):
    path = os.path.join(root, MANIFEST)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"files": dict(sorted(files.items()))}, fh, indent=2)
        fh.write("\n")


def extra_files(spec, plat, target=None):
    import perm_gen
    import theme_gen
    if plat == "ios":
        files = theme_gen.ios_files(spec, target)
        files.update(perm_gen.ios_files(spec, target))
    else:
        files = theme_gen.android_files(spec)
        files.update(perm_gen.android_files(spec))
    return files


def write_icons(spec, spec_path, plat, root, target=None):
    import icons
    base = os.path.dirname(os.path.abspath(spec_path))
    try:
        if plat == "ios":
            return icons.write_ios(root, target, spec, base)
        return icons.write_android(root, spec, base)
    except (RuntimeError, OSError, ValueError) as e:
        return {"icon": "failed", "error": str(e)}


def write_plain(root, files):
    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    return len(files)


def record_generated(root, extra=None):
    from gen_common import norm_hash
    files = {rel: norm_hash(c) for rel, c in (extra or {}).items()}
    for base, _, names in os.walk(root):
        rel_base = os.path.relpath(base, root)
        parts = rel_base.split(os.sep)
        if "Generated" not in parts and "generated" not in parts:
            continue
        if "build" in parts:
            continue
        for n in names:
            rel = os.path.normpath(os.path.join(rel_base, n))
            with open(os.path.join(base, n), encoding="utf-8") as fh:
                files[rel] = norm_hash(fh.read())
    write_manifest(root, files)


def write_generated(root, files, once, force):
    from gen_common import norm_hash
    old = read_manifest(root)
    conflicts, plan = [], []
    for rel, content in files.items():
        path = os.path.join(root, rel)
        new_hash = norm_hash(content)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                cur = norm_hash(fh.read())
            if cur == new_hash:
                plan.append((rel, content, False))
                continue
            if old.get(rel) != cur:
                conflicts.append(rel)
        plan.append((rel, content, True))
    stale = []
    for rel, h in old.items():
        if rel in files:
            continue
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            if norm_hash(fh.read()) != h:
                conflicts.append(rel)
                continue
        stale.append(rel)
    if conflicts and not force:
        return {"ok": False, "error": "hand-edited generated files; move changes to Extras files or pass --force", "changed": conflicts[:20]}
    written = 0
    for rel, content, changed in plan:
        if not changed:
            continue
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        written += 1
    for rel in stale:
        os.remove(os.path.join(root, rel))
        folder = os.path.dirname(os.path.join(root, rel))
        while os.path.realpath(folder) != os.path.realpath(root) and os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)
            folder = os.path.dirname(folder)
    created = []
    for rel, content in once.items():
        path = os.path.join(root, rel)
        if os.path.exists(path):
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        created.append(rel)
    write_manifest(root, {rel: norm_hash(c) for rel, c in files.items()})
    r = {"ok": True, "files": len(files), "written": written}
    if stale:
        r["removed"] = stale
    if created:
        r["created"] = created
    return r


def platform_root(a, plat, plats):
    if a.out:
        return os.path.abspath(a.out) if len(plats) == 1 else os.path.join(os.path.abspath(a.out), plat)
    return project_dir(a, a.spec, plat)


def cmd_generate(a):
    spec = load_json(a.spec)
    errs, _ = validate(spec)
    if errs:
        return emit({"ok": False, "error": "spec is not valid; run validate", "errors": errs[:5]}, 1)
    plats = [a.platform] if a.platform else spec["app"]["platforms"]
    r: dict = {"ok": True}
    for pl in plats:
        root = platform_root(a, pl, plats)
        target = None
        added_module = False
        if pl == "ios":
            import gen_ios
            projs = [f for f in os.listdir(root) if f.endswith(".xcodeproj")] if os.path.isdir(root) else []
            if not projs:
                raise Fail(f"{root}: no iOS project (run scaffold)")
            target = projs[0][: -len(".xcodeproj")]
            files, once = gen_ios.generate(spec, target)
            files.update(extra_files(spec, "ios", target))
        else:
            import gen_android
            if not os.path.isfile(os.path.join(root, "settings.gradle.kts")):
                raise Fail(f"{root}: no Android project (run scaffold)")
            gen_android.RESERVED = user_string_names(root)
            files, once = gen_android.generate(spec)
            gen_android.RESERVED = set()
            files.update(extra_files(spec, "android"))
            added_module = ensure_uitests_module(spec, root)
        res = write_generated(root, files, once, a.force)
        if res["ok"]:
            import gen_l10n
            merged = retire_ios_core(root, target) if pl == "ios" else retire_android_core(root)
            migrated = gen_l10n.migrate_android(spec, root, files) if pl == "android" else gen_l10n.migrate_ios(spec, root, target, files)
            if migrated:
                res["migrated"] = migrated
            if pl == "android" and added_module:
                res["addedModule"] = "uitests"
            if merged:
                res["mergedCore"] = f"{target}/Core" if pl == "ios" else "app"
        if res["ok"]:
            res.update(write_icons(spec, a.spec, pl, root, target))
            import i18n
            miss = {k: len(v) for k, v in i18n.LAST_MISSING.get(pl, {}).items() if v}
            if miss:
                res["missingTranslations"] = miss
                res["warning"] = "some texts have no translation and show in another language; run: translations"
        r[pl] = res
        if not res["ok"]:
            r["ok"] = False
    return emit(r, 0 if r["ok"] else 1)


def cmd_verify(a):
    import verify as vf
    from gen_common import page_type
    spec = load_json(a.spec)
    errs, _ = validate(spec)
    if errs:
        return emit({"ok": False, "error": "spec is not valid; run validate", "errors": errs[:5]}, 1)
    page = None
    if a.page is not None:
        page = page_type(get_page(spec, a.page))
    plats = [a.platform] if a.platform else spec["app"]["platforms"]
    r: dict = {"ok": True}
    listed = []
    for pl in plats:
        root = platform_root(a, pl, plats)
        manifest = read_manifest(root)
        target = ""
        if pl == "ios":
            projs = [f for f in os.listdir(root) if f.endswith(".xcodeproj")] if os.path.isdir(root) else []
            if not projs:
                raise Fail(f"{root}: no iOS project (run scaffold)")
            target = projs[0][: -len(".xcodeproj")]
            found = vf.verify_ios(root, target, manifest, page)
        else:
            if not os.path.isfile(os.path.join(root, "settings.gradle.kts")):
                raise Fail(f"{root}: no Android project (run scaffold)")
            found = vf.verify_android(root, spec["app"]["id"], manifest, page)
        res: dict = {"issues": len(found)}
        rules = {}
        for f in found:
            rules[f["rule"]] = rules.get(f["rule"], 0) + 1
        if rules:
            res["byRule"] = rules
        listed += [f"{pl} {f['file']}:{f['line']} {f['rule']}: {f['msg']}" for f in found]
        if a.lint:
            if pl == "ios":
                res["lint"] = vf.lint_ios(root, target)
            else:
                env = dict(os.environ)
                jh = find_java_home()
                if jh:
                    env["JAVA_HOME"] = jh
                res["lint"] = vf.lint_android(root, env, a.timeout)
                if not res["lint"].get("ok", True):
                    r["ok"] = False
        if a.build:
            b = run_build(argparse.Namespace(platform=pl, out=root, spec=a.spec, task=None, timeout=a.timeout))
            res["build"] = {k: v for k, v in b.items() if k in ("ok", "seconds", "errors", "error")}
            if not b["ok"]:
                r["ok"] = False
        if found:
            r["ok"] = False
        r[pl] = res
    if listed:
        r["issues"] = listed[:30]
    return emit(r, 0 if r["ok"] else 1)


def cmd_scaffold(a):
    spec = load_json(a.spec)
    errs, _ = validate(spec)
    if errs:
        return emit({"ok": False, "error": "spec is not valid; run validate", "errors": errs[:5]}, 1)
    plats = [a.platform] if a.platform else spec["app"]["platforms"]
    r: dict = {"ok": True}
    for pl in plats:
        if pl not in spec["app"]["platforms"]:
            raise Fail(f"{pl}: not in app.platforms")
        out = project_dir(a, a.spec, pl) if not a.out or len(plats) == 1 else os.path.join(os.path.abspath(a.out), pl)
        if pl == "ios":
            r["ios"] = scaffold_ios(spec, out, a.force)
            r["ios"].update(write_icons(spec, a.spec, "ios", out, target_name(spec["app"]["name"])))
            continue
        r["android"] = scaffold_android(spec, out, a.force)
        r["android"].update(write_icons(spec, a.spec, "android", out))
    return emit(r)


ERROR_PATTERNS = (re.compile(r"^e: "), re.compile(r"error:", re.I), re.compile(r"^\* What went wrong"),
                  re.compile(r"^\s*> "), re.compile(r"^\s+\d+\.\s+\S"), re.compile(r"^Execution failed"), re.compile(r"Could not (resolve|find|get)"), re.compile(r"^FAILURE"))


def trim_errors(text, root):
    out = []
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or not any(p.search(s) for p in ERROR_PATTERNS):
            continue
        if s.startswith("* What went wrong") and i + 1 < len(lines):
            continue
        s = s.replace(root + os.sep, "").replace("file://", "")
        if s.startswith(("> Run with", "> Get more help", "> Task ", "> Configure ", "> Transform ")):
            continue
        if s not in out:
            out.append(s[:300])
    return out[:15]


def build_ios(a):
    root = os.path.abspath(a.out) if a.out else project_dir(a, a.spec, "ios")
    projs = [f for f in os.listdir(root) if f.endswith(".xcodeproj")] if os.path.isdir(root) else []
    if not projs:
        raise Fail(f"{root}: no iOS project (run scaffold)")
    if not shutil.which("xcodebuild"):
        raise Fail("xcodebuild not found (run check)")
    scheme = projs[0][: -len(".xcodeproj")]
    config = "Release" if a.task == "release" else "Debug"
    cmd = ["xcodebuild", "-project", projs[0], "-scheme", scheme, "-configuration", config,
           "-destination", "generic/platform=iOS Simulator", "-derivedDataPath", os.path.join(root, "build", "DerivedData"),
           "CODE_SIGNING_ALLOWED=NO", "build-for-testing" if a.task == "tests" else "build", "-quiet"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout after {a.timeout}s"}
    secs = round(time.time() - t0)
    if p.returncode == 0:
        app = os.path.join("build", "DerivedData", "Build", "Products", f"{config}-iphonesimulator", f"{scheme}.app")
        return {"ok": True, "configuration": config, "seconds": secs, "outputs": [app] if os.path.isdir(os.path.join(root, app)) else []}
    errs = []
    for ln in (p.stdout + "\n" + p.stderr).splitlines():
        t = ln.strip()
        if "error:" in t or t.startswith("** BUILD FAILED"):
            for prefix in {root, os.path.realpath(root), root.replace("/private/", "/", 1)}:
                t = t.replace(prefix + os.sep, "")
            if t not in errs:
                errs.append(t[:300])
    return {"ok": False, "configuration": config, "seconds": secs, "errors": errs[:15] or (p.stderr or p.stdout).strip().splitlines()[-10:]}


def run_build(a):
    if a.platform == "ios":
        return build_ios(a)
    root = os.path.abspath(a.out) if a.out else project_dir(a, a.spec, "android")
    gw = os.path.join(root, "gradlew")
    if not os.path.isfile(gw):
        raise Fail(f"{root}: no Android project (run scaffold)")
    env = dict(os.environ)
    jh = find_java_home()
    if not jh:
        raise Fail("JDK not found (run check)")
    env["JAVA_HOME"] = jh
    sdk = find_sdk()
    if sdk:
        env.setdefault("ANDROID_HOME", sdk)
    t0 = time.time()
    try:
        a.task = a.task or "assembleDebug"
        p = subprocess.run([gw, *a.task.split(), "--console=plain", "--warning-mode=none"], cwd=root, env=env,
                           capture_output=True, text=True, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout after {a.timeout}s"}
    secs = round(time.time() - t0)
    if p.returncode == 0:
        apks = []
        for base, _, files in os.walk(os.path.join(root, "app", "build", "outputs")):
            apks += [os.path.relpath(os.path.join(base, f), root) for f in files if f.endswith((".apk", ".aab"))]
        return {"ok": True, "task": a.task, "seconds": secs, "outputs": apks}
    errs = trim_errors(p.stdout + "\n" + p.stderr, root)
    return {"ok": False, "task": a.task, "seconds": secs, "errors": errs or (p.stderr or p.stdout).strip().splitlines()[-10:]}


def cmd_build(a):
    r = run_build(a)
    return emit(r, 0 if r["ok"] else 1)


def add_el_opts(sp):
    sp.add_argument("--text")
    sp.add_argument("--bind")
    sp.add_argument("--of")
    sp.add_argument("--load")
    sp.add_argument("--offline", choices=["true", "false"])
    sp.add_argument("--platform", choices=["ios", "android", ""])
    sp.add_argument("--same-on-both", choices=["true", "false"])
    sp.add_argument("--note")


def cmd_preview(a):
    if a.what != "colors":
        raise Fail("preview: only 'colors' is supported")
    import preview
    cur = None
    if os.path.exists(a.spec):
        cur = load_json(a.spec).get("theme")
    out = os.path.abspath(a.out) if a.out else os.path.join(os.path.dirname(os.path.abspath(a.spec)), "preview.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(preview.render(cur))
    if a.open:
        subprocess.run(["open", out], check=False)
    import colors
    return emit({"ok": True, "path": out, "palettes": [{"name": n, "primary": h} for n, h in colors.PRESETS]})


def cmd_colors(a):
    import theme_gen
    try:
        theme = {"primary": a.primary, "secondary": a.secondary, "tertiary": a.tertiary}
        t = theme_gen.schemes(theme)
    except ValueError as e:
        raise Fail(str(e)) from e
    if not t:
        raise Fail("theme: --primary is required")
    keys = ["primary", "onPrimary", "primaryContainer", "onPrimaryContainer", "secondary", "tertiary", "surface", "onSurface", "error"]
    out = {"ok": True, "light": {k: t["light"][k] for k in keys}, "dark": {k: t["dark"][k] for k in keys}, "iosAccent": t["iosAccent"]}
    if a.all:
        out["light"], out["dark"] = t["light"], t["dark"]
    if t["warnings"]:
        out["contrast"] = t["warnings"]
    return emit(out)


def cmd_release_check(a):
    import release
    spec = load_json(a.spec)
    roots = {}
    for pl in spec["app"]["platforms"]:
        root = project_dir(a, a.spec, pl) if not a.out else os.path.join(os.path.abspath(a.out), pl)
        if os.path.isdir(root):
            roots[pl] = root
    issues = release.run(spec, roots)
    for lang, texts in missing_translations(spec).items():
        if texts:
            issues.append({"level": "error", "check": "translations",
                           "message": f"{len(texts)} texts have no {lang} translation, so users with {lang} see another language; run: translations --lang {lang}"})
    errors = [i for i in issues if i["level"] == "error"]
    return emit({"ok": not errors, "errors": len(errors), "issues": issues, "checked": sorted(roots)}, 0 if not errors else 1)


def _step(args, timeout):
    cmd = [sys.executable, os.path.abspath(__file__)] + args
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (r.stderr or r.stdout).strip()[-600:]}


def _code_block(path, lang):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"```" + lang + r"\n(.*?)```", text, re.S)
    return m.group(1) if m else None


def _install_patterns(work, spec):
    target = target_name(spec["app"]["name"])
    pkg_path = spec["app"]["id"].replace(".", "/")
    sw = _code_block(os.path.join(ROOT, "references", "ios-patterns.md"), "swift")
    kt = _code_block(os.path.join(ROOT, "references", "android-patterns.md"), "kotlin")
    if not sw or not kt:
        raise Fail("references: Cart example code block missing")
    with open(os.path.join(work, "ios", target, "Features", "CartView.swift"), "w", encoding="utf-8") as fh:
        fh.write(sw)
    with open(os.path.join(work, "android", "app", "src", "main", "java", pkg_path, "features", "CartScreen.kt"), "w", encoding="utf-8") as fh:
        fh.write(kt)
    with open(os.path.join(work, "android", "app", "src", "main", "res", "values", "strings_cart.xml"), "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
                 '    <string name="cart_title">Cart</string>\n    <string name="cart_empty">Your cart is empty</string>\n'
                 '    <string name="cart_browse">Browse products</string>\n    <string name="cart_qty">Qty %1$d</string>\n'
                 '    <string name="cart_remove">Remove</string>\n    <string name="cart_total">Total</string>\n</resources>\n')


def cmd_versions(a):
    import versions_check as vc
    path = os.path.join(ROOT, "versions.json")
    versions = load_json(path)
    report = vc.check(versions)
    rows = report["android"] + report["ios"]
    out = {"ok": True, "outdated": [r["name"] for r in rows if r["status"] == "outdated"],
           "unknown": [r["name"] for r in rows if r["status"] == "unknown"], "android": report["android"], "ios": report["ios"]}
    if a.apply:
        changed = vc.apply(versions, report)
        if changed:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(versions, indent=2, ensure_ascii=False) + "\n")
        out["applied"] = changed
        out["next"] = "run: selftest (new versions must build before use)" if changed else "nothing to update"
    elif out["outdated"]:
        out["next"] = "run: versions --apply, then selftest"
    return emit(out, 0)


def cmd_selftest(a):
    import tempfile
    samples = a.samples or ["notes", "shop", "rtl"]
    base = os.path.abspath(a.out) if a.out else os.path.join(tempfile.gettempdir(), "nativetwin-selftest")
    plats = [a.platform] if a.platform else ["ios", "android"]
    report, ok = {}, True
    for name in samples:
        src = os.path.join(ROOT, "samples", name + ".json")
        if not os.path.isfile(src):
            raise Fail(f"samples/{name}.json: not found")
        work = os.path.join(base, name)
        os.makedirs(work, exist_ok=True)
        spec_path = os.path.join(work, "spec.json")
        shutil.copyfile(src, spec_path)
        spec = load_json(spec_path)
        res = {}
        steps = [("validate", ["validate", "--spec", spec_path]),
                 ("scaffold", ["scaffold", "--spec", spec_path, "--force"]),
                 ("generate", ["generate", "--spec", spec_path, "--force"])]
        for label, args in steps:
            r = _step(args, 600)
            res[label] = r.get("ok", False)
            if not r.get("ok"):
                res[label + "Error"] = r.get("errors") or r.get("error") or r
                break
        else:
            if name == "shop":
                _install_patterns(work, spec)
                r = _step(["generate", "--spec", spec_path], 600)
                res["patterns"] = r.get("ok", False)
            for pl in plats:
                v = _step(["verify", "--spec", spec_path, "--platform", pl], 600)
                pv = v.get(pl, {})
                res[pl] = {"verify": pv.get("issues", "?") == 0}
                if pv.get("issues"):
                    res[pl]["verifyIssues"] = v.get("issues", [])[:5]
                task = ["--task", "assembleDebug assembleDebugUnitTest assembleDebugAndroidTest" if pl == "android" else "tests"]
                b = _step(["build", pl, "--spec", spec_path, "--timeout", str(a.timeout)] + task, a.timeout + 60)
                res[pl]["build"] = b.get("ok", False)
                if not b.get("ok"):
                    res[pl]["buildErrors"] = (b.get("errors") or [b.get("error")])[:8]
                res[pl]["ok"] = res[pl]["verify"] and res[pl]["build"]
        res["ok"] = all(res.get(s) for s in ("validate", "scaffold", "generate")) and all(res.get(pl, {}).get("ok") for pl in plats)
        ok = ok and res["ok"]
        report[name] = res
    return emit({"ok": ok, "dir": base, "samples": report}, 0 if ok else 1)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--spec", default="spec.json")
    common.add_argument("--force", action="store_true")
    ap = argparse.ArgumentParser(prog="nativetwin")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, edit=False):
        sp = sub.add_parser(name, parents=[common])
        sp.set_defaults(fn=fn, edit=edit)
        return sp

    cmd("check", cmd_check)
    sp = cmd("init", cmd_init)
    sp.add_argument("answers")
    cmd("validate", cmd_validate)
    sp = cmd("draw", cmd_draw)
    sp.add_argument("target", nargs="?", default="all")
    sp.add_argument("--stacked", action="store_true")
    sp.add_argument("--platform", choices=["ios", "android"])

    sp = cmd("preview", cmd_preview)
    sp.add_argument("what", choices=["colors"])
    sp.add_argument("--out")
    sp.add_argument("--open", action="store_true")
    sp = cmd("colors", cmd_colors)
    sp.add_argument("primary")
    sp.add_argument("--secondary")
    sp.add_argument("--tertiary")
    sp.add_argument("--all", action="store_true")

    sp = cmd("scaffold", cmd_scaffold)
    sp.add_argument("--platform", choices=["ios", "android"])
    sp.add_argument("--out")
    sp = cmd("generate", cmd_generate)
    sp.add_argument("--platform", choices=["ios", "android"])
    sp.add_argument("--out")
    sp = cmd("verify", cmd_verify)
    sp.add_argument("page", type=int, nargs="?")
    sp.add_argument("--platform", choices=["ios", "android"])
    sp.add_argument("--out")
    sp.add_argument("--build", action="store_true")
    sp.add_argument("--lint", action="store_true")
    sp.add_argument("--timeout", type=int, default=1800)
    sp = cmd("build", cmd_build)
    sp.add_argument("platform", choices=["ios", "android"])
    sp.add_argument("--out")
    sp.add_argument("--task", default=None)
    sp.add_argument("--timeout", type=int, default=1800)

    sp = cmd("release-check", cmd_release_check)
    sp.add_argument("--out")
    sp = cmd("versions", cmd_versions)
    sp.add_argument("--check", action="store_true")
    sp.add_argument("--apply", action="store_true")
    sp = cmd("selftest", cmd_selftest)
    sp.add_argument("samples", nargs="*")
    sp.add_argument("--platform", choices=["ios", "android"])
    sp.add_argument("--out")
    sp.add_argument("--timeout", type=int, default=1800)

    sp = cmd("set-auth", ed_set_auth, True)
    sp.add_argument("--type")
    sp.add_argument("--register", choices=["true", "false"])
    sp.add_argument("--forgot", choices=["true", "false"])
    sp.add_argument("--guest", choices=["true", "false"])
    sp = cmd("add-permission", ed_add_permission, True)
    sp.add_argument("type", choices=PERMISSION_TYPES)
    sp.add_argument("--page", type=int)
    sp.add_argument("--reason", required=True)
    sp.add_argument("--lang")
    sp = cmd("remove-permission", ed_remove_permission, True)
    sp.add_argument("type", choices=PERMISSION_TYPES)
    sp = cmd("set-icon", ed_set_icon, True)
    sp.add_argument("path")

    sp = cmd("add-page", ed_add_page, True)
    sp.add_argument("--name", required=True)
    sp.add_argument("--kind", default="custom", choices=KINDS)
    sp.add_argument("--tab", nargs="?", const="true", choices=["true", "false"])
    sp.add_argument("--icon")
    sp.add_argument("--description")
    sp.add_argument("--model")
    sp.add_argument("--load")
    sp.add_argument("--args")
    g = sp.add_mutually_exclusive_group()
    g.add_argument("--after", type=int)
    g.add_argument("--before", type=int)

    sp = cmd("remove-page", ed_remove_page, True)
    sp.add_argument("n", type=int)
    sp.add_argument("--unlink", action="store_true")

    sp = cmd("rename-page", ed_rename_page, True)
    sp.add_argument("n", type=int)
    sp.add_argument("--name", required=True)

    sp = cmd("move-page", ed_move_page, True)
    sp.add_argument("n", type=int)
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--after", type=int)
    g.add_argument("--before", type=int)
    g.add_argument("--first", action="store_true")
    g.add_argument("--last", action="store_true")

    sp = cmd("set-page", ed_set_page, True)
    sp.add_argument("n", type=int)
    sp.add_argument("--kind", choices=KINDS)
    sp.add_argument("--status", choices=["todo", "built", "failed"])
    sp.add_argument("--tab", choices=["true", "false"])
    sp.add_argument("--icon")
    sp.add_argument("--description")
    sp.add_argument("--model")
    sp.add_argument("--load")
    sp.add_argument("--args")
    sp.add_argument("--empty-text")
    sp.add_argument("--empty-action", type=int)

    sp = cmd("add-element", ed_add_element, True)
    sp.add_argument("page", type=int)
    sp.add_argument("--type", required=True)
    sp.add_argument("--before")
    add_el_opts(sp)

    sp = cmd("remove-element", ed_remove_element, True)
    sp.add_argument("page", type=int)
    sp.add_argument("id")

    sp = cmd("set-element", ed_set_element, True)
    sp.add_argument("page", type=int)
    sp.add_argument("id")
    sp.add_argument("--type")
    add_el_opts(sp)

    sp = cmd("add-field", ed_add_field, True)
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--model")
    g.add_argument("--component")
    sp.add_argument("--name")
    sp.add_argument("--type")
    sp.add_argument("--required", action="store_true")
    sp.add_argument("--default")
    sp.add_argument("--n", type=int)
    sp.add_argument("--bind")
    sp.add_argument("--rule")

    sp = cmd("remove-field", ed_remove_field, True)
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--model")
    g.add_argument("--component")
    sp.add_argument("--name")
    sp.add_argument("--n", type=int)

    sp = cmd("set-link", ed_set_link, True)
    sp.add_argument("page", type=int, nargs="?")
    sp.add_argument("id", nargs="?")
    sp.add_argument("--component")
    sp.add_argument("--to", type=int)
    sp.add_argument("--kind", choices=["push", "sheet", "replace", "tab", "back"])
    sp.add_argument("--args")
    sp.add_argument("--result")
    sp.add_argument("--clear", action="store_true")

    sp = cmd("set-theme", ed_set_theme, True)
    sp.add_argument("--primary")
    sp.add_argument("--secondary")
    sp.add_argument("--tertiary")
    sp.add_argument("--dark", choices=["system", "light", "dark"])

    sp = cmd("add-model", ed_add_model, True)
    sp.add_argument("name")
    sp.add_argument("--fields")
    sp = cmd("remove-model", ed_remove_model, True)
    sp.add_argument("name")
    sp = cmd("translations", cmd_translations)
    sp.add_argument("--lang")
    sp = cmd("set-translations", ed_set_translations, True)
    sp.add_argument("--lang", required=True)
    sp.add_argument("--file", required=True)
    sp = cmd("set-enum", ed_set_enum, True)
    sp.add_argument("name")
    sp.add_argument("--values", required=True)
    sp = cmd("remove-enum", ed_remove_enum, True)
    sp.add_argument("name")

    sp = cmd("add-endpoint", ed_add_endpoint, True)
    sp.add_argument("--id", required=True)
    sp.add_argument("--method", required=True)
    sp.add_argument("--path", required=True)
    sp.add_argument("--body")
    sp.add_argument("--returns")
    sp = cmd("remove-endpoint", ed_remove_endpoint, True)
    sp.add_argument("id")

    sp = cmd("add-component", ed_add_component, True)
    sp.add_argument("name")
    sp.add_argument("--model", required=True)
    sp.add_argument("--binds", required=True)
    sp.add_argument("--tap", type=int)
    sp = cmd("remove-component", ed_remove_component, True)
    sp.add_argument("name")
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        if a.edit:
            return run_edit(a, a.fn)
        return a.fn(a)
    except Fail as e:
        return emit({"ok": False, "error": str(e)}, 1)


if __name__ == "__main__":
    sys.exit(main())
