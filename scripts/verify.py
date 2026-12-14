import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from gen_common import norm_hash

NAMED = "red|blue|green|orange|yellow|pink|purple|black|white|gray|brown|cyan|mint|indigo|teal"

IOS_RULES = [
    ("hard-coded-color", re.compile(r"\bColor\(\s*(red|hue|white|\.sRGB|#colorLiteral|hex)\b|\bUIColor\(\s*(red|white|hue)|\bColor\.(" + NAMED + r")\b|\(\s*\.(" + NAMED + r")\s*\)"),
     "use theme colors or semantic styles"),
    ("hard-coded-font", re.compile(r"\.system\(\s*size\s*:|\bFont\.custom\(|\.custom\([^)]*size\s*:|\bUIFont\.systemFont\(ofSize"),
     "use text styles (.body, .headline) for Dynamic Type"),
    ("left-right", re.compile(r'systemName:\s*"(chevron|arrow)\.(left|right)[^"]*"(?!.*flipsForRightToLeftLayoutDirection)|\bNSTextAlignment\.(left|right)\b|textAlignment\s*=\s*\.(left|right)\b|\.(leftToRight|rightToLeft)\b'),
     "use leading/trailing and mirrored symbols"),
]
IOS_LAYER = re.compile(r"\b(ApiClient|URLSession|LocalStore|ModelContext|FetchDescriptor|CachedRecord)\b|^\s*import\s+SwiftData\b|@Query\b|\bstatic\s+(let|var)\s+shared\b")
IOS_IMAGE = re.compile(r"(?<![A-Za-z])Image\(")

ANDROID_RULES = [
    ("hard-coded-color", re.compile(r"\bColor\(\s*0x|\bColor\(\s*(red|alpha)\s*=|\bColor\.(Red|Blue|Green|Yellow|Black|White|Gray|Cyan|Magenta|LightGray|DarkGray)\b|\bandroid\.graphics\.Color\."),
     "use MaterialTheme.colorScheme"),
    ("hard-coded-font", re.compile(r"\b\d+(\.\d+)?\.sp\b|\bfontSize\s*=\s*\d"),
     "use MaterialTheme.typography"),
    ("left-right", re.compile(r"\bTextAlign\.(Left|Right)\b|\bAbsoluteAlignment\.|\bArrangement\.Absolute\b|\babsolute(Padding|Offset)\(|\bIcons\.(Filled|Default|Outlined|Rounded|Sharp|TwoTone)\.(ArrowBack|ArrowForward|KeyboardArrowLeft|KeyboardArrowRight|List|Send)\b|\bLayoutDirection\.(Ltr|Rtl)\b"),
     "use start/end and AutoMirrored icons"),
]
ANDROID_LAYER = re.compile(r"\b(ApiService|CachedRecordDao|AppDatabase|Retrofit|OkHttpClient|GlobalScope)\b|^\s*import\s+(retrofit2|okhttp3|androidx\.room)\.")
ANDROID_A11Y = re.compile(r"contentDescription\s*=\s*null")


def issue(rel, line, rule, msg):
    return {"file": rel, "line": line, "rule": rule, "msg": msg}


def scan_ios(rel, text, is_page):
    out = []
    lines = text.splitlines()
    for i, ln in enumerate(lines, 1):
        for rule, rx, msg in IOS_RULES:
            if rx.search(ln):
                out.append(issue(rel, i, rule, msg))
        if is_page and IOS_LAYER.search(ln):
            out.append(issue(rel, i, "layer", "views and page models use repositories through AppServices only"))
        if IOS_IMAGE.search(ln) and "Label" not in ln:
            window = " ".join(lines[i - 1:i + 4])
            if not re.search(r"accessibilityLabel|accessibilityHidden|Label\(", window):
                out.append(issue(rel, i, "a11y", "image without accessibilityLabel"))
    return out


def scan_android(rel, text, is_page):
    out = []
    for i, ln in enumerate(text.splitlines(), 1):
        for rule, rx, msg in ANDROID_RULES:
            if rx.search(ln):
                out.append(issue(rel, i, rule, msg))
        if is_page and ANDROID_LAYER.search(ln):
            out.append(issue(rel, i, "layer", "screens and view models use repositories only"))
        if ANDROID_A11Y.search(ln) and "icon = {" not in ln:
            out.append(issue(rel, i, "a11y", "icon or image without contentDescription"))
    return out


def ios_files(root, target):
    base = os.path.join(root, target)
    keep = {"Components.swift", "StateViews.swift", "AppRoot.swift"}
    for d, _, names in os.walk(base):
        rel_d = os.path.relpath(d, root)
        parts = rel_d.split(os.sep)
        for n in names:
            if not n.endswith(".swift"):
                continue
            rel = os.path.join(rel_d, n)
            if ("Generated" in parts and "Pages" not in parts and n not in keep) or parts[1:2] == ["Core"]:
                continue
            yield rel, "Pages" in parts or "Features" in parts


def android_files(root, pkg):
    base = os.path.join(root, "app", "src", "main", "java", *pkg.split("."))
    for d, _, names in os.walk(base):
        rel_d = os.path.relpath(d, root)
        parts = os.path.relpath(d, base).split(os.sep)
        if parts[:2] in (["generated", "data"], ["generated", "model"]) or parts[0] == "core":
            continue
        for n in names:
            if n.endswith(".kt"):
                yield os.path.join(rel_d, n), "pages" in parts or "features" in parts


def hash_issues(root, manifest):
    out = []
    for rel, h in manifest.items():
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            out.append(issue(rel, 0, "generated-missing", "run generate"))
            continue
        with open(path, encoding="utf-8") as fh:
            if norm_hash(fh.read()) != h:
                out.append(issue(rel, 0, "generated-edited", "move the change to an Extras file, then run generate"))
    for d, _, names in os.walk(root):
        parts = os.path.relpath(d, root).split(os.sep)
        if "build" in parts or not ({"Generated", "generated"} & set(parts)):
            continue
        for n in names:
            rel = os.path.normpath(os.path.join(os.path.relpath(d, root), n))
            if rel not in manifest and n != ".DS_Store":
                out.append(issue(rel, 0, "generated-unknown", "file in a generated folder that generate did not write"))
    return out


def lint_ios(root, target):
    if not shutil.which("xcrun"):
        return {"tool": None}
    try:
        p = subprocess.run(["xcrun", "swift-format", "lint", "--recursive", os.path.join(root, target)],
                           capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return {"tool": None}
    if p.returncode != 0 and "unable to find utility" in p.stderr:
        return {"tool": None}
    lines = [l.replace(root + os.sep, "") for l in p.stderr.splitlines() if "warning:" in l or "error:" in l]
    return {"tool": "swift-format", "findings": len(lines), "first": lines[:10]}


def lint_android(root, env, timeout):
    gw = os.path.join(root, "gradlew")
    try:
        p = subprocess.run([gw, "lintDebug", "--console=plain", "--warning-mode=none"], cwd=root, env=env,
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"tool": "android-lint", "error": "timeout"}
    report = os.path.join(root, "app", "build", "reports", "lint-results-debug.xml")
    errors, warnings = [], 0
    if os.path.exists(report):
        for el in ET.parse(report).getroot().iter("issue"):
            sev = el.get("severity", "")
            if sev in ("Error", "Fatal"):
                loc = el.find("location")
                where = ""
                if loc is not None:
                    where = os.path.relpath(loc.get("file", ""), root) + ":" + loc.get("line", "0")
                errors.append(f"{el.get('id')}: {el.get('message', '')[:160]} {where}")
            else:
                warnings += 1
    return {"tool": "android-lint", "ok": p.returncode == 0 and not errors, "errors": errors[:10], "warnings": warnings}


def verify_ios(root, target, manifest, page=None):
    found = []
    for rel, is_page in ios_files(root, target):
        if page and not os.path.basename(rel).startswith(page):
            continue
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            found += scan_ios(rel, fh.read(), is_page)
    return found + hash_issues(root, manifest)


def verify_android(root, pkg, manifest, page=None):
    found = []
    for rel, is_page in android_files(root, pkg):
        if page and not os.path.basename(rel).startswith(page):
            continue
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            found += scan_android(rel, fh.read(), is_page)
    return found + hash_issues(root, manifest)
