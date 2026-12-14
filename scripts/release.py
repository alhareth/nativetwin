import fnmatch
import os
import re
from urllib.parse import urlparse

LOG = re.compile(r"\b(print|debugPrint|NSLog|os_log|logger\.\w+|Logger\(\)\.\w+|Log\.[vdiwe]|println|Timber\.\w)\s*\(", re.I)
SECRET = re.compile(r"token|password|passwd|secret|authorization|bearer|otp|apikey|api_key", re.I)
TEST_HOSTS = re.compile(r"(^localhost$|^127\.|^10\.0\.2\.2$|^192\.168\.|^10\.|\.local$|(^|\.)example\.(com|org|net)$|\.invalid$|\.test$|(^|[.-])(staging|stage|dev|test|qa|sandbox)([.-]|$))", re.I)


def issue(level, check, message):
    return {"level": level, "check": check, "message": message}


def check_spec(spec):
    out = []
    if not spec["app"].get("icon"):
        out.append(issue("error", "icon", "app uses the temporary letter icon; run set-icon with a 1024x1024 PNG"))
    d = spec["data"]
    if d["source"] == "mock":
        out.append(issue("error", "mock", "data.source is mock: release builds have no mock server, so the app would show errors"))
    base = d.get("baseUrl")
    if d["source"] == "api" and base:
        u = urlparse(base)
        if u.scheme != "https":
            out.append(issue("error", "test-url", f"{base}: release needs https"))
        if TEST_HOSTS.search(u.hostname or ""):
            out.append(issue("error", "test-url", f"{base}: looks like a test or placeholder server"))
    langs = spec["app"]["languages"]
    for pm in spec["permissions"]:
        r = pm["reason"]
        have = set(r) if isinstance(r, dict) else {spec["app"]["defaultLanguage"]}
        miss = [l for l in langs if l not in have]
        if miss:
            out.append(issue("error", "permission-text", f"{pm['type']}: reason missing in {', '.join(miss)}"))
    return out


def _sources(root, exts, skip_parts):
    for base, dirs, files in os.walk(root):
        parts = set(os.path.relpath(base, root).split(os.sep))
        dirs[:] = [x for x in dirs if x not in ("build", ".gradle", "DerivedData", ".build")]
        if parts & skip_parts:
            continue
        for f in files:
            if f.endswith(exts):
                yield os.path.join(base, f)


def check_logs(root, exts, skip_parts):
    out = []
    for path in _sources(root, exts, skip_parts):
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for i, line in enumerate(fh, 1):
                if LOG.search(line) and SECRET.search(line):
                    out.append(issue("error", "sensitive-log", f"{os.path.relpath(path, root)}:{i}: log may print a secret"))
    return out


def check_gitignore(android_root):
    out = []
    gi = os.path.join(android_root, ".gitignore")
    pats = []
    if os.path.exists(gi):
        with open(gi, encoding="utf-8") as fh:
            pats = [l.strip() for l in fh if l.strip() and not l.startswith("#")]
    for need in ("*.jks", "*.keystore", "keystore.properties"):
        if need not in pats:
            out.append(issue("error", "keystore", f".gitignore: add {need} so the signing key is never committed"))
    for base, dirs, files in os.walk(android_root):
        dirs[:] = [x for x in dirs if x not in ("build", ".gradle")]
        for f in files:
            if f.endswith((".jks", ".keystore")) and not any(fnmatch.fnmatch(f, p) for p in pats):
                out.append(issue("error", "keystore", f"{os.path.relpath(os.path.join(base, f), android_root)}: not ignored"))
    return out


def run(spec, roots):
    out = check_spec(spec)
    if roots.get("ios"):
        out += check_logs(roots["ios"], (".swift",), {"Generated"})
    if roots.get("android"):
        out += check_logs(os.path.join(roots["android"], "app", "src"), (".kt",), {"generated"})
        out += check_gitignore(roots["android"])
    return out
