import json
import os
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor

GOOGLE = "https://dl.google.com/android/maven2"
CENTRAL = "https://repo1.maven.org/maven2"
GRADLE = "https://services.gradle.org/versions/current"
STABLE = re.compile(r"^\d+(?:\.\d+)*$")
PLUGIN_ARTIFACTS = {
    "agp": "com.android.tools.build:gradle",
    "kotlin": "org.jetbrains.kotlin:kotlin-gradle-plugin",
    "ksp": "com.google.devtools.ksp:symbol-processing-gradle-plugin",
}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "nativetwin-versions"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8")


def _key(v):
    return tuple(int(x) for x in v.split("."))


def latest_maven(coord):
    group, artifact = coord.split(":")[:2]
    path = f"{group.replace('.', '/')}/{artifact}/maven-metadata.xml"
    for repo in (GOOGLE, CENTRAL):
        try:
            text = _get(f"{repo}/{path}")
        except Exception:
            continue
        found = [v for v in re.findall(r"<version>([^<]+)</version>", text) if STABLE.match(v)]
        if found:
            return max(found, key=_key)
    return None


def artifacts(android):
    out = {}
    for coord in android["libraries"].values():
        parts = coord.split(":")
        if len(parts) == 3:
            out.setdefault(parts[2], f"{parts[0]}:{parts[1]}")
    for key, coord in PLUGIN_ARTIFACTS.items():
        out.setdefault(key, coord)
    return {k: out[k] for k in android["versions"] if k in out}


def latest_gradle():
    try:
        return json.loads(_get(GRADLE)).get("version")
    except Exception:
        return None


def _status(current, latest):
    if not latest:
        return "unknown"
    try:
        return "latest" if _key(current) >= _key(latest) else "outdated"
    except ValueError:
        return "unknown"


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def installed_android_platform():
    home = os.environ.get("ANDROID_HOME") or os.path.expanduser("~/Library/Android/sdk")
    base = os.path.join(home, "platforms")
    if not os.path.isdir(base):
        return None
    nums = [re.sub(r"^android-", "", d) for d in os.listdir(base)]
    nums = [n for n in nums if re.match(r"^\d+(?:\.\d+)?$", n)]
    return max(nums, key=lambda n: tuple(int(x) for x in n.split("."))) if nums else None


def ios_report(ios):
    xcode = re.search(r"Xcode ([\d.]+)", _run(["xcodebuild", "-version"]))
    sdk = _run(["xcrun", "--sdk", "iphoneos", "--show-sdk-version"])
    swift = re.search(r"Swift version ([\d.]+)", _run(["xcrun", "swift", "--version"]))
    installed = xcode.group(1) if xcode else None
    compiler = swift.group(1) if swift else None
    rows = [
        {"name": "xcode", "current": installed, "latest": None, "required": ios["xcodeMin"],
         "status": "too-old" if installed and _key(installed) < _key(ios["xcodeMin"]) else ("ok" if installed else "unknown")},
        {"name": "swift language mode", "current": ios["swift"], "latest": compiler,
         "status": "outdated" if compiler and int(compiler.split(".")[0]) > int(ios["swift"].split(".")[0]) else "latest"},
        {"name": "iOS SDK", "current": sdk or None, "latest": None, "status": "ok" if sdk else "unknown"},
    ]
    return rows


def check(versions):
    android = versions["android"]
    arts = artifacts(android)
    with ThreadPoolExecutor(max_workers=8) as pool:
        latest = dict(zip(arts, pool.map(latest_maven, arts.values())))
        gradle = pool.submit(latest_gradle).result()
    rows = [{"name": k, "artifact": arts[k], "current": android["versions"][k], "latest": latest[k],
             "status": _status(android["versions"][k], latest[k])} for k in arts]
    rows.append({"name": "gradle", "current": android["gradle"], "latest": gradle, "status": _status(android["gradle"], gradle)})
    platform = installed_android_platform()
    rows.append({"name": "compileSdk (installed)", "current": str(android["compileSdk"]), "latest": platform,
                 "status": _status(str(android["compileSdk"]), platform) if platform else "unknown"})
    return {"android": rows, "ios": ios_report(versions["ios"])}


def apply(versions, report):
    changed = {}
    android = versions["android"]
    for r in report["android"]:
        if r["status"] != "outdated":
            continue
        if r["name"] in android["versions"]:
            changed[r["name"]] = [android["versions"][r["name"]], r["latest"]]
            android["versions"][r["name"]] = r["latest"]
        elif r["name"] == "gradle":
            changed["gradle"] = [android["gradle"], r["latest"]]
            android["gradle"] = r["latest"]
    return changed
