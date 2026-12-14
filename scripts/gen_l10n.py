import os
import re

import i18n
from gen_common import page_label, page_type

CALLS = re.compile(r'(\b(?:Text|Button|Label|LabeledContent|TextField|SecureField|Toggle|DatePicker|Section|Picker|NavigationLink|Link|Menu)\(|\.(?:navigationTitle|alert)\(|'
                   r'EmptyStateView\(text: |actionTitle: |prompt: |case \.\w+: )"((?:[^"\\\n]|\\.)+)"')
STRING = re.compile(r'String\(localized: "((?:[^"\\\n]|\\.)+)"\)')
SWIFT_WORDS = {"default", "case", "class", "func", "import", "in", "is", "let", "return", "self", "static", "struct", "switch", "var", "while",
               "for", "if", "else", "enum", "true", "false", "nil", "init", "protocol", "extension", "try", "throw", "where", "do", "repeat"}


def snake(text):
    return re.sub(r"[^a-z0-9]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text).lower()).strip("_")


LAST_KEYS = {}


def page_key(page, suffix=""):
    base = snake(page_type(page))
    tail = snake(suffix)
    return f"{base}_{tail}" if tail else base


def words(spec, text):
    english = text if text.isascii() else (i18n.translate(spec, text, "en", i18n.default(spec)) or "")
    return [w.lower() for w in re.findall(r"[A-Za-z0-9]+", english)[:5]]


def text_key(spec, page, text, fallback):
    return page_key(page, "_".join(words(spec, text)) or fallback)


def legacy_screen_key(page, e):
    old = snake(e.get("id") or "") or snake(e.get("text") or "")[:24].strip("_") or e["type"]
    return f"screen_{snake(page_type(page))}_{old}"


def _member(spec, text, taken):
    ws = words(spec, text)
    name = (ws[0] + "".join(w[:1].upper() + w[1:] for w in ws[1:])) if ws else "text"
    if name[0].isdigit():
        name = "text" + name
    if name in SWIFT_WORDS:
        name += "Text"
    base, n = name, 2
    while name in taken and taken[name] != text:
        name, n = f"{base}{n}", n + 1
    taken[name] = text
    return name


def _scope(path, target):
    m = re.match(re.escape(target) + r"/Generated/Scenes/([A-Za-z0-9]+)/", path)
    return m.group(1) if m else "Common"


def ios(spec, files, target):
    LAST_KEYS.clear()
    table = {}
    for path in sorted(files):
        if not path.startswith(f"{target}/Generated/") or not path.endswith(".swift"):
            continue
        scope = _scope(path, target)
        taken = table.setdefault(scope, {})

        def ref(text, taken=taken, scope=scope):
            return f"L10n.{scope}.{_member(spec, text, taken)}"

        text = files[path]
        text = CALLS.sub(lambda m: m.group(0) if "\\(" in m.group(2) else f"{m.group(1)}{ref(m.group(2))}", text)
        text = STRING.sub(lambda m: m.group(0) if "\\(" in m.group(1) else ref(m.group(1)), text)
        files[path] = text
    tabs = {}
    for p in spec["pages"]:
        if p["tab"]:
            name = page_type(p)[:1].lower() + page_type(p)[1:]
            tabs[name] = (page_label(p), page_key(p, "tab"))
    out = ["import Foundation", "", "enum L10n {"]
    if tabs:
        out.append("    enum Tabs {")
        for name, (value, key) in sorted(tabs.items()):
            LAST_KEYS[key] = value
            out.append(f'        static var {name}: String {{ String(localized: "{key}") }}')
        out += ["    }", ""]
    for scope in sorted(s for s in table if table[s]):
        out.append(f"    enum {scope} {{")
        for name, value in sorted(table[scope].items()):
            key = f"{snake(scope)}_{snake(name)}"
            LAST_KEYS[key] = value
            out.append(f'        static var {name}: String {{ String(localized: "{key}") }}')
        out += ["    }", ""]
    if out[-1] == "":
        out.pop()
    out.append("}")
    files[f"{target}/Generated/L10n.swift"] = "\n".join(out) + "\n"


def legacy_android_keys(spec):
    out = {}
    for p in spec["pages"]:
        n = p["n"]
        for old in ("tab", "title", "empty", "empty_action"):
            out[f"p{n}_{old}"] = page_key(p, old)
            out[f"screen_{snake(page_type(p))}_{old}"] = page_key(p, old)
        for e in p["elements"]:
            new = text_key(spec, p, e.get("text") or "", snake(e.get("bind") or "") or snake(e["type"]))
            out.setdefault(f"p{n}_{e['id']}", new)
            out.setdefault(legacy_screen_key(p, e), new)
    return out


def migrate_android(spec, root, generated):
    keys = legacy_android_keys(spec)
    pattern = re.compile(r"\bR\.string\.(p\d+_\w*)\b")
    changed = []
    for folder, _, names in os.walk(os.path.join(root, "app", "src")):
        for name in names:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root)
            if not name.endswith(".kt") or rel in generated:
                continue
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            new = pattern.sub(lambda m: f"R.string.{keys[m.group(1)]}" if m.group(1) in keys else m.group(0), text)
            new = _move_imports(spec, rel, new)
            new = _relocate_imports(new)
            if new != text:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)
                changed.append(rel)
    return changed


def _move_imports(spec, rel, text):
    import gen_android_features
    gp = spec["app"]["id"] + ".generated"
    names = set(gen_android_features.symbols(spec))
    old = re.compile(r"^import " + re.escape(gp) + r"\.(?:model\.(?:\*|\w+)|data\.(\w+))\n", re.M)
    new = old.sub(lambda m: "" if m.group(1) is None or m.group(1) in names else m.group(0), text)
    if new == text:
        return text
    box = {rel: new}
    gen_android_features.add_imports(spec, box)
    import gen_android
    return gen_android.tidy_imports(box[rel])


def migrate_ios(spec, root, target, generated):
    changed = []
    for folder, _, names in os.walk(os.path.join(root, target)):
        for name in names:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root)
            if not name.endswith(".swift") or rel in generated:
                continue
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            new = re.sub(r"^(?:@testable )?import Core\n", "", text, flags=re.M)
            if new == text:
                continue
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new)
            changed.append(rel)
    return changed


def _relocate_imports(text):
    import gen_android
    import gen_android_features
    moves = gen_android_features.LAST_MOVES
    if not moves:
        return text
    own = re.match(r"package ([\w.]+)", text)
    new = gen_android_features.rewrite_imports(text, moves["moves"], moves["packages"], own.group(1) if own else "")
    return text if new == text else gen_android.tidy_imports(new)
