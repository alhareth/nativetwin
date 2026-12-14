import re

import gen_auth
import i18n
from gen_common import camel, enum_label, field_info, kind, mock_object, page_type, split_type

ARABIC_SCRIPT = {"ar", "fa", "ur", "ps", "ku", "sd", "ug"}
LATIN_SCRIPT = {"en", "fr", "es", "de", "it", "pt", "tr", "id", "ms", "nl", "sv", "da", "nb", "fi", "pl", "cs", "ro", "hu", "vi", "sw", "tl"}
UUID_MOCK = "00000000-0000-4000-8000-000000000001"


def _arg(spec, t, platform):
    is_list, base = split_type(t)
    if is_list or kind(base, spec) != "prim":
        return None
    if platform == "ios":
        return {"String": '"1"', "Int": "1", "UUID": f'UUID(uuidString: "{UUID_MOCK}")!'}.get(base)
    return {"String": '"1"', "UUID": f'"{UUID_MOCK}"', "Int": "1"}.get(base)


def pages(spec, platform):
    out = []
    for p in spec["pages"]:
        if p["kind"] in ("login", "register", "forgot"):
            continue
        args = {a: _arg(spec, t, platform) for a, t in p["args"].items()}
        if any(v is None for v in args.values()):
            continue
        out.append((camel(page_type(p)), p, args))
    return out


def _shown(spec, lang):
    base = lang.split("-")[0]
    texts = list(spec.get("translations", {}).get(lang, {}).values())
    texts += list(i18n.AR.values()) if base == "ar" else list(i18n.AR.keys()) if base == "en" else []
    if lang == spec["app"]["defaultLanguage"]:
        texts += list(i18n._user_texts(spec))
    for name, vals in spec["enums"].items():
        for v in vals:
            label = i18n.translate(spec, enum_label(v, name), lang, "en")
            if label:
                texts.append(label)
    return texts


def _strings(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def mock_texts(spec):
    found = set()
    for m in spec["models"]:
        for i in range(6):
            found.update(t for t in _strings(mock_object(spec, m, i)) if not t.startswith("http"))
    return found


def rules(spec, lang):
    base = lang.split("-")[0]
    shown = _shown(spec, lang)
    if base in ARABIC_SCRIPT:
        foreign = "[A-Za-z]"
        allowed = {w for t in shown for w in re.findall(r"[A-Za-z][A-Za-z0-9]*", t)}
    elif base in LATIN_SCRIPT:
        foreign = "[\\u0600-\\u06FF]"
        allowed = {w for t in shown for w in re.findall(r"[؀-ۿ]+", t)}
    else:
        foreign = None
        allowed = set()
    allowed.add(spec["app"]["name"])
    allowed.update(mock_texts(spec))
    names = set()
    for m in spec["models"]:
        names.update(f["name"] for f in field_info(spec, m) if len(f["name"]) > 2)
    for vals in spec["enums"].values():
        names.update(vals)
    forbidden = sorted(n for n in names if n not in set(shown))
    return foreign, sorted(allowed, key=lambda w: (-len(w), w)), forbidden


def _sw(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _kt(s):
    return _sw(s).replace("$", "\\$")


def ios_debug(spec):
    lines = ["import Foundation", "", "@MainActor", "enum DebugLaunch {", "    static func apply(router: Router, services: AppServices) {", "        #if DEBUG",
             '        guard let name = UserDefaults.standard.string(forKey: "ntRoute"), let route = route(name) else { return }']
    if gen_auth.enabled(spec):
        lines[-1:-1] = ['        if UserDefaults.standard.bool(forKey: "ntSignedOut") {', "            services.auth.signOut()", "            return", "        }"]
        lines.append("        services.auth.continueAsGuest()")
    lines += ["        router.replace(route)", "        #endif", "    }", "", "    static func route(_ name: String) -> Route? {", "        switch name {"]
    for name, _p, args in pages(spec, "ios"):
        case = "." + name + ("(" + ", ".join(f"{a}: {v}" for a, v in args.items()) + ")" if args else "")
        lines.append(f'        case "{name}": {case}')
    lines += ["        default: nil", "        }", "    }", "}"]
    return "\n".join(lines) + "\n"


def android_debug(spec):
    gp = spec["app"]["id"] + ".generated"
    lines = [f"package {gp}.navigation", "", "import android.app.Activity", "import android.content.Context", "import android.content.ContextWrapper",
             "import android.content.pm.ApplicationInfo", "import androidx.navigation3.runtime.NavKey", "",
             "object DebugLaunch {", "    fun name(context: Context): String? {",
             "        if (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0) return null",
             "        var current: Context? = context",
             "        while (current is ContextWrapper && current !is Activity) current = current.baseContext",
             '        return (current as? Activity)?.intent?.getStringExtra("ntRoute")', "    }", "",
             "    fun route(name: String?): NavKey? = when (name) {"]
    for name, p, args in pages(spec, "android"):
        r = page_type(p) + "Route" + ("(" + ", ".join(args.values()) + ")" if args else "")
        lines.append(f'        "{name}" -> {r}')
    lines += ["        else -> null", "    }", "}"]
    return "\n".join(lines) + "\n"


def ios_test(spec, target):
    names = [n for n, _, _ in pages(spec, "ios")]
    out = ["import XCTest", "", "final class LanguageUITests: XCTestCase {",
           f"    private let pages = [{', '.join(_sw(n) for n in names)}]", "",
           "    override func setUpWithError() throws {", "        continueAfterFailure = true", "    }"]
    for lang in spec["app"]["languages"]:
        foreign, allowed, forbidden = rules(spec, lang)
        fn = "test" + re.sub(r"[^A-Za-z0-9]", "", lang.title())
        out += ["", "    @MainActor", f"    func {fn}() {{",
                f"        check(lang: {_sw(lang)}, foreign: {_sw(foreign) if foreign else 'nil'},",
                f"              allowed: [{', '.join(_sw(a) for a in allowed)}],",
                f"              forbidden: [{', '.join(_sw(f) for f in forbidden)}])", "    }"]
    out += ["", "    @MainActor",
            "    private func check(lang: String, foreign: String?, allowed: [String], forbidden: Set<String>) {",
            "        var problems: [String] = []",
            '        for page in [""] + pages {',
            "            let app = XCUIApplication()",
            '            app.launchArguments = ["-AppleLanguages", "(\\(lang))", "-AppleLocale", lang] + (page.isEmpty ? [] : ["-ntRoute", page])',
            "            app.launch()",
            "            _ = app.staticTexts.firstMatch.waitForExistence(timeout: 10)",
            "            Thread.sleep(forTimeInterval: 2)",
            "            for text in texts(app) {",
            "                if let reason = problem(text, foreign: foreign, allowed: allowed, forbidden: forbidden) {",
            '                    problems.append("\\(page.isEmpty ? "start" : page) [\\(lang)]: \\"\\(text)\\" \\(reason)")',
            "                }", "            }",
            "            app.terminate()", "        }",
            '        XCTAssertTrue(problems.isEmpty, "\\n" + problems.joined(separator: "\\n"))', "    }", "",
            "    @MainActor",
            "    private func texts(_ app: XCUIApplication) -> [String] {",
            "        guard let root = try? app.snapshot() else { return [] }",
            "        var found = Set<String>()",
            "        var stack: [any XCUIElementSnapshot] = [root]",
            "        while let node = stack.popLast() {",
            '            for text in [node.label, node.placeholderValue ?? "", (node.value as? String) ?? ""] where !text.isEmpty { found.insert(text) }',
            "            stack += node.children",
            "        }",
            "        return Array(found)", "    }", "",
            "    private func problem(_ text: String, foreign: String?, allowed: [String], forbidden: Set<String>) -> String? {",
            "        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)",
            "        if value.isEmpty { return nil }",
            '        if value.contains("http://") || value.contains("https://") { return "is a link" }',
            '        if forbidden.contains(value) { return "is an internal name" }',
            "        guard let foreign else { return nil }",
            "        var rest = value",
            '        for word in allowed { rest = rest.replacingOccurrences(of: word, with: " ") }',
            '        rest = rest.replacingOccurrences(of: "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\\\.[A-Za-z]{2,}", with: " ", options: .regularExpression)',
            '        rest = rest.replacingOccurrences(of: "\\\\b[A-Z]{2,3}\\\\b", with: " ", options: .regularExpression)',
            '        return rest.range(of: foreign, options: .regularExpression) == nil ? nil : "is in another language"',
            "    }", "}"]
    return "\n".join(out) + "\n"


def android_test(spec):
    pkg = spec["app"]["id"]
    names = [n for n, _, _ in pages(spec, "android")]
    out = [f"package {pkg}", "", "import android.app.LocaleManager", "import android.content.Intent", "import android.os.Build", "import android.os.LocaleList",
           "import androidx.compose.ui.semantics.SemanticsProperties", "import androidx.compose.ui.semantics.getOrNull",
           "import androidx.compose.ui.test.SemanticsMatcher", "import androidx.compose.ui.test.junit4.createEmptyComposeRule",
           "import androidx.test.core.app.ActivityScenario", "import androidx.test.ext.junit.runners.AndroidJUnit4",
           "import androidx.test.platform.app.InstrumentationRegistry", "import org.junit.Assert.assertTrue", "import org.junit.Assume.assumeTrue",
           "import org.junit.Rule", "import org.junit.Test", "import org.junit.runner.RunWith", "",
           "@RunWith(AndroidJUnit4::class)", "class LanguageTest {", "    @get:Rule", "    val rule = createEmptyComposeRule()", "",
           f"    private val pages = listOf({', '.join(_sw(n) for n in names)})"]
    for lang in spec["app"]["languages"]:
        foreign, allowed, forbidden = rules(spec, lang)
        fn = re.sub(r"[^A-Za-z0-9]", "", lang.lower())
        out += ["", "    @Test", f"    fun language_{fn}() = check(",
                f"        {_kt(lang)}, {('Regex(' + _kt(foreign) + ')') if foreign else 'null'},",
                f"        listOf({', '.join(_kt(a) for a in allowed)}),",
                f"        setOf({', '.join(_kt(f) for f in forbidden)}),", "    )"]
    out += ["", "    private fun check(lang: String, foreign: Regex?, allowed: List<String>, forbidden: Set<String>) {",
            "        assumeTrue(Build.VERSION.SDK_INT >= 33)",
            "        val instrumentation = InstrumentationRegistry.getInstrumentation()",
            "        val context = instrumentation.targetContext",
            "        val locales = context.getSystemService(LocaleManager::class.java)",
            "        val problems = mutableListOf<String>()",
            "        try {",
            "            instrumentation.runOnMainSync { locales.applicationLocales = LocaleList.forLanguageTags(lang) }",
            '            for (page in listOf("") + pages) {',
            "                val intent = Intent(context, MainActivity::class.java)",
            '                if (page.isNotEmpty()) intent.putExtra("ntRoute", page)',
            "                ActivityScenario.launch<MainActivity>(intent).use {",
            "                    rule.waitForIdle()", "                    Thread.sleep(2000)", "                    rule.waitForIdle()",
            "                    texts().forEach { text ->",
            '                        problem(text, foreign, allowed, forbidden)?.let { problems += "${page.ifEmpty { "start" }} [$lang]: \\"$text\\" $it" }',
            "                    }", "                }", "            }",
            "        } finally {",
            "            instrumentation.runOnMainSync { locales.applicationLocales = LocaleList.getEmptyLocaleList() }", "        }",
            '        assertTrue("\\n" + problems.joinToString("\\n"), problems.isEmpty())', "    }", "",
            "    private fun texts(): Set<String> =",
            '        rule.onAllNodes(SemanticsMatcher("any") { true }, useUnmergedTree = true).fetchSemanticsNodes().flatMap { node ->',
            "            val config = node.config",
            "            (config.getOrNull(SemanticsProperties.Text)?.map { it.text } ?: emptyList()) +",
            "                listOfNotNull(config.getOrNull(SemanticsProperties.EditableText)?.text) +",
            "                (config.getOrNull(SemanticsProperties.ContentDescription) ?: emptyList())",
            "        }.toSet()", "",
            "    private fun problem(text: String, foreign: Regex?, allowed: List<String>, forbidden: Set<String>): String? {",
            "        val value = text.trim()",
            "        if (value.isEmpty()) return null",
            '        if (value.contains("http://") || value.contains("https://")) return "is a link"',
            '        if (value in forbidden) return "is an internal name"',
            "        if (foreign == null) return null",
            '        var rest = allowed.fold(value) { acc, word -> acc.replace(word, " ") }',
            '        rest = rest.replace(Regex("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\\\.[A-Za-z]{2,}"), " ")',
            '        rest = rest.replace(Regex("\\\\b[A-Z]{2,3}\\\\b"), " ")',
            '        return if (foreign.containsMatchIn(rest)) "is in another language" else null', "    }", "}"]
    return "\n".join(out) + "\n"
