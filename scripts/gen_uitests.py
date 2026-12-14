import gen_auth
import gen_l10n
from gen_common import bind_steps, page_type

TEST_EMAIL = "test@example.com"
TEST_PASSWORD = "password123"


SILENT = ("title", "primary-action", "back", "list", "search")


def tid(page, what):
    return f"{gen_l10n.snake(page_type(page))}.{what}"


def _sample(spec, model, bind):
    steps = bind_steps(spec, model, bind) if model and bind else None
    if not steps or len(steps) != 1 or steps[0]["list"] or steps[0]["kind"] != "prim":
        return None
    base = steps[0]["base"]
    if base in ("Int", "Double", "Decimal"):
        return "2"
    return "Test" if base in ("String", "URL") else None


def _journey(spec):
    t, _guest, tabs, signs_in = _shape(spec)
    auth = spec.get("auth") or {}
    j = {"register": "email" in t and bool(auth.get("register")) and gen_auth.page(spec, "register") is not None,
         "forgot": "email" in t and bool(auth.get("forgot")) and gen_auth.page(spec, "forgot") is not None,
         "tabs": bool(tabs), "browse": None}
    if not tabs or (t and not signs_in):
        return j
    pages = {p["n"]: p for p in spec["pages"]}
    for i, p in enumerate(tabs):
        lst = next((e for e in p["elements"] if e["type"] == "list" and e.get("of")), None)
        tap = (spec.get("components") or {}).get(lst["of"], {}).get("tap") if lst else None
        if tap not in pages:
            continue
        d = pages[tap]
        search = next((e for e in p["elements"] if e["type"] == "search"), None)
        marker = next((e for e in d["elements"] if e["type"] not in SILENT), None)
        b = {"tab": i, "row": tid(p, "row"), "search": tid(p, search["id"]) if search else None,
             "detail": tid(d, marker["id"]) if marker else None, "action": None, "inputs": [], "submit": None}
        act = next((e for e in d["elements"] if e["type"] == "primary-action" and (e.get("link") or {}).get("to") in pages), None)
        if act:
            f = pages[act["link"]["to"]]
            sub = next((e for e in f["elements"] if e["type"] == "primary-action" and e.get("load")
                        and (e.get("link") or {}).get("kind") == "back"), None)
            if sub:
                b["action"] = tid(d, act["id"])
                b["submit"] = tid(f, sub["id"])
                for e in f["elements"]:
                    v = _sample(spec, f.get("model"), e.get("bind")) if e["type"] == "input" else None
                    if v:
                        b["inputs"].append((tid(f, e["id"]), v))
        j["browse"] = b
        return j
    return j


def _shape(spec):
    t = gen_auth.types(spec)
    guest = bool(spec["auth"]["guest"] and t)
    tabs = [p for p in spec["pages"] if p["tab"]]
    return t, guest, tabs, bool(t) and ("email" in t or guest)


def ios_files(spec, target):
    t, guest, tabs, signs_in = _shape(spec)
    base = f"{target}UITests"
    files = {f"{base}/Support/Wait.swift": "\n".join([
        "import XCTest", "",
        "@MainActor",
        "func waitForAny(_ elements: [XCUIElement], timeout: TimeInterval = 15) -> Bool {",
        "    let deadline = Date().addingTimeInterval(timeout)",
        "    while Date() < deadline {",
        "        if elements.contains(where: { $0.exists }) { return true }",
        "        RunLoop.current.run(until: Date().addingTimeInterval(0.2))",
        "    }",
        "    return false",
        "}", "",
        "@MainActor",
        "func element(_ app: XCUIApplication, _ id: String) -> XCUIElement {",
        "    app.descendants(matching: .any)[id].firstMatch",
        "}", "",
        "@MainActor",
        "func fill(_ field: XCUIElement, _ text: String) {",
        "    field.tap()",
        "    field.typeText(text)",
        "}"]) + "\n"}
    if t:
        props, markers = [], []
        if "email" in t:
            props += ['    var email: XCUIElement { app.textFields["auth.email"] }',
                      '    var password: XCUIElement { app.secureTextFields["auth.password"] }',
                      '    var signInButton: XCUIElement { app.buttons["auth.signIn"] }']
            markers.append("email")
        if "phone" in t:
            props.append('    var phone: XCUIElement { app.textFields["auth.phone"] }')
            markers.append("phone")
        if guest:
            props.append('    var guestButton: XCUIElement { app.buttons["auth.guest"] }')
            markers.append("guestButton")
        out = ["import XCTest", "", "@MainActor", "struct LoginPage {", "    let app: XCUIApplication", ""] + props
        out += ["", f"    var markers: [XCUIElement] {{ [{', '.join(markers)}] }}", "",
                "    var isShown: Bool { markers.contains { $0.exists } }"]
        if "email" in t:
            out += ["", "    func signIn(email: String, password: String) {", "        self.email.tap()", "        self.email.typeText(email)",
                    "        self.password.tap()", "        self.password.typeText(password)", "        signInButton.tap()", "    }"]
        if guest:
            out += ["", "    func continueAsGuest() {", "        guestButton.tap()", "    }"]
        out.append("}")
        files[f"{base}/Pages/LoginPage.swift"] = "\n".join(out) + "\n"
    if tabs:
        files[f"{base}/Pages/TabBarPage.swift"] = "\n".join([
            "import XCTest", "", "@MainActor", "struct TabBarPage {", "    let app: XCUIApplication", "",
            f"    let count = {len(tabs)}", "",
            "    var bar: XCUIElement { app.tabBars.firstMatch }", "",
            "    func tab(_ index: Int) -> XCUIElement {", "        app.tabBars.buttons.element(boundBy: index)", "    }", "",
            "    @discardableResult",
            "    func open(_ index: Int) -> XCUIElement {", "        let item = tab(index)", "        item.tap()", "        return item", "    }",
            "}"]) + "\n"
    enter = ["    func enter() {", "        app.launch()"]
    if tabs:
        enter.append("        let tabBar = TabBarPage(app: app)")
    if not t:
        if tabs:
            enter.append("        XCTAssertTrue(tabBar.bar.waitForExistence(timeout: 15))")
    else:
        enter.append("        let login = LoginPage(app: app)")
        enter.append("        XCTAssertTrue(waitForAny(login.markers" + (" + [tabBar.bar]" if tabs else "") + "))")
        if signs_in:
            enter.append("        if tabBar.bar.exists { return }" if tabs else "        if !login.isShown { return }")
            enter.append(f'        login.signIn(email: "{TEST_EMAIL}", password: "{TEST_PASSWORD}")' if "email" in t else "        login.continueAsGuest()")
            enter.append("        XCTAssertTrue(tabBar.bar.waitForExistence(timeout: 15))" if tabs
                         else "        XCTAssertTrue(login.markers[0].waitForNonExistence(timeout: 15))")
    enter.append("    }")
    if t:
        enter += ["", "    func launchSignedOut() {", '        app.launchArguments += ["-ntSignedOut", "YES"]', "        app.launch()", "    }"]
    files[f"{base}/Flows/AppFlow.swift"] = "\n".join(["import XCTest", "", "@MainActor", "struct AppFlow {", "    let app: XCUIApplication", ""] + enter + ["}"]) + "\n"
    ios_journey(spec, base, files)
    smoke = ["import XCTest", "", "@MainActor", "final class SmokeUITests: XCTestCase {", "    private let app = XCUIApplication()", "",
             "    func testLaunches() {", "        continueAfterFailure = false", "        AppFlow(app: app).enter()", "    }"]
    if tabs and (not t or signs_in):
        smoke += ["", "    func testOpensEveryTab() {", "        continueAfterFailure = false", "        AppFlow(app: app).enter()",
                  "        let tabBar = TabBarPage(app: app)", "        for index in 0..<tabBar.count {",
                  "            XCTAssertTrue(tabBar.open(index).isSelected)", "        }", "    }"]
    smoke.append("}")
    files[f"{base}/Flows/SmokeUITests.swift"] = "\n".join(smoke) + "\n"
    return files


def android_files(spec):
    t, guest, tabs, signs_in = _shape(spec)
    pkg = spec["app"]["id"]
    ui = f"{pkg}.uitests"
    root = f"uitests/src/main/java/{pkg.replace('.', '/')}/uitests"
    files = {f"{root}/support/App.kt": "\n".join([
        f"package {ui}.support", "",
        "import android.content.Intent",
        "import androidx.test.platform.app.InstrumentationRegistry",
        "import androidx.test.uiautomator.By",
        "import androidx.test.uiautomator.BySelector",
        "import androidx.test.uiautomator.UiDevice",
        "import androidx.test.uiautomator.UiObject2",
        "import androidx.test.uiautomator.Until", "",
        "object App {",
        f'    const val PACKAGE = "{pkg}"',
        "    const val TIMEOUT = 15_000L", "",
        "    val device: UiDevice get() = UiDevice.getInstance(InstrumentationRegistry.getInstrumentation())", "",
        "    fun text(name: String): String {",
        "        val resources = InstrumentationRegistry.getInstrumentation().context.packageManager.getResourcesForApplication(PACKAGE)",
        '        return resources.getString(resources.getIdentifier(name, "string", PACKAGE))',
        "    }", "",
        "    fun launch() {",
        "        val context = InstrumentationRegistry.getInstrumentation().context",
        "        val intent = requireNotNull(context.packageManager.getLaunchIntentForPackage(PACKAGE))",
        "        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))",
        "        device.wait(Until.hasObject(By.pkg(PACKAGE).depth(0)), TIMEOUT)",
        "    }", "",
        "    fun waitUntil(condition: () -> Boolean): Boolean {",
        "        val deadline = System.currentTimeMillis() + TIMEOUT",
        "        while (System.currentTimeMillis() < deadline) {",
        "            if (condition()) return true",
        "            Thread.sleep(200)",
        "        }",
        "        return false",
        "    }", "",
        "    fun clickable(label: String): UiObject2? =",
        "        device.findObject(By.text(label).clickable(true)) ?: device.findObject(By.clickable(true).hasDescendant(By.text(label)))", "",
        "    fun has(selector: BySelector): Boolean = device.hasObject(selector)", "",
        "    fun tag(id: String): UiObject2? {",
        "        device.wait(Until.hasObject(By.res(id)), TIMEOUT)",
        "        return device.findObject(By.res(id))",
        "    }", "",
        "    fun hasTag(id: String): Boolean = device.hasObject(By.res(id))", "",
        "    fun click(id: String) {",
        "        requireNotNull(tag(id)) { id }.click()",
        "    }", "",
        "    fun type(id: String, text: String) {",
        "        val node = requireNotNull(tag(id)) { id }",
        '        val field = if (node.className == "android.widget.EditText") node else node.findObject(By.clazz("android.widget.EditText"))',
        "        requireNotNull(field) { id }.text = text",
        "    }", "",
        "    fun signedOut() {",
        '        device.executeShellCommand("pm clear $PACKAGE")',
        "        launch()",
        "    }",
        "}"]) + "\n"}
    if t:
        out = [f"package {ui}.pages", "", "import androidx.test.uiautomator.By", f"import {ui}.support.App", "", "class LoginPage {",
               '    private val signInLabel get() = App.text("nt_auth_sign_in")', "",
               "    val isShown: Boolean get() = App.has(By.text(signInLabel))"]
        if "email" in t:
            out += ["", "    fun signIn(email: String, password: String) {",
                    '        val fields = App.device.findObjects(By.clazz("android.widget.EditText"))',
                    "        fields[0].text = email", "        fields[1].text = password",
                    "        requireNotNull(App.clickable(signInLabel)).click()", "    }"]
        if guest:
            out += ["", "    fun continueAsGuest() {", '        requireNotNull(App.clickable(App.text("nt_auth_guest"))).click()', "    }"]
        out.append("}")
        files[f"{root}/pages/LoginPage.kt"] = "\n".join(out) + "\n"
    if tabs:
        names = ", ".join(f'"{gen_l10n.page_key(p, "tab")}"' for p in tabs)
        files[f"{root}/pages/TabBarPage.kt"] = "\n".join([
            f"package {ui}.pages", "", "import androidx.test.uiautomator.By", "import androidx.test.uiautomator.StaleObjectException", "import androidx.test.uiautomator.UiObject2",
            f"import {ui}.support.App", "", "class TabBarPage {", f"    val tabs: List<String> = listOf({names}).map(App::text)", "",
            "    val isShown: Boolean get() = item(tabs.first()) != null", "",
            "    private fun item(label: String): UiObject2? = try {",
            "        var node = App.device.findObjects(By.text(label)).maxByOrNull { it.visibleBounds.bottom }",
            "        while (node != null && !node.isClickable && !node.isSelected) node = node.parent",
            "        node",
            "    } catch (e: StaleObjectException) {",
            "        null",
            "    }", "",
            "    fun open(label: String): Boolean {",
            "        App.waitUntil { item(label) != null }",
            "        App.waitUntil { runCatching { requireNotNull(item(label)).click() }.isSuccess }",
            "        return App.waitUntil { runCatching { item(label)?.isSelected == true }.getOrDefault(false) }", "    }",
            "}"]) + "\n"
    enter = ["    fun enter() {", "        App.launch()"]
    if tabs:
        enter.append("        val tabBar = TabBarPage()")
    if not t:
        enter.append("        assertTrue(App.waitUntil { tabBar.isShown })" if tabs else "        App.device.waitForIdle()")
    else:
        enter.append("        val login = LoginPage()")
        ready = "tabBar.isShown" if tabs else "!login.isShown"
        enter.append(f"        assertTrue(App.waitUntil {{ {ready} || login.isShown }})")
        if signs_in:
            enter.append(f"        if ({ready}) return")
            enter.append(f'        login.signIn("{TEST_EMAIL}", "{TEST_PASSWORD}")' if "email" in t else "        login.continueAsGuest()")
            enter.append(f"        assertTrue(App.waitUntil {{ {ready} }})")
    enter.append("    }")
    flow = [f"package {ui}.flows", "", "import org.junit.Assert.assertTrue", f"import {ui}.support.App"]
    if t:
        flow.append(f"import {ui}.pages.LoginPage")
    if tabs:
        flow.append(f"import {ui}.pages.TabBarPage")
    flow += ["", "class AppFlow {"] + enter + ["}"]
    files[f"{root}/flows/AppFlow.kt"] = "\n".join(sorted_imports(flow)) + "\n"
    can_tab = tabs and (not t or signs_in)
    smoke = [f"package {ui}.flows", "", "import androidx.test.ext.junit.runners.AndroidJUnit4", "import org.junit.Test", "import org.junit.runner.RunWith"]
    if can_tab:
        smoke += ["import org.junit.Assert.assertTrue", f"import {ui}.pages.TabBarPage"]
    smoke += ["", "@RunWith(AndroidJUnit4::class)", "class SmokeTest {", "    @Test", "    fun launches() {", "        AppFlow().enter()", "    }"]
    if can_tab:
        smoke += ["", "    @Test", "    fun opensEveryTab() {", "        AppFlow().enter()", "        val tabBar = TabBarPage()",
                  "        tabBar.tabs.forEach { assertTrue(it, tabBar.open(it)) }", "    }"]
    smoke.append("}")
    files[f"{root}/flows/SmokeTest.kt"] = "\n".join(sorted_imports(smoke)) + "\n"
    android_journey(spec, root, ui, files)
    return files


def sorted_imports(lines):
    imports = sorted({x for x in lines if x.startswith("import ")})
    rest = [x for x in lines if not x.startswith("import ")]
    head = rest[:2]
    body = rest[2:]
    while body and not body[0]:
        body = body[1:]
    return head + imports + [""] + body


def ios_journey(spec, base, files):
    j = _journey(spec)
    b = j["browse"]
    if not (j["register"] or j["forgot"] or b):
        return
    done = "TabBarPage(app: app).bar.waitForExistence(timeout: 15)" if j["tabs"] else "page.submit.waitForNonExistence(timeout: 15)"
    tests = []
    if j["register"]:
        files[f"{base}/Pages/RegisterPage.swift"] = "\n".join([
            "import XCTest", "", "@MainActor", "struct RegisterPage {", "    let app: XCUIApplication", "",
            '    var link: XCUIElement { app.buttons["auth.toRegister"] }', '    var name: XCUIElement { app.textFields["register.name"] }',
            '    var email: XCUIElement { app.textFields["register.email"] }', '    var password: XCUIElement { app.secureTextFields["register.password"] }',
            '    var submit: XCUIElement { app.buttons["register.submit"] }', "",
            "    func create(name: String, email: String, password: String) {", "        fill(self.name, name)", "        fill(self.email, email)",
            "        self.password.tap()", '        let close = app.buttons["xmark"]', "        var tries = 0",
            "        while tries < 3 && close.waitForExistence(timeout: 2) {", "            close.tap()", "            self.password.tap()", "            tries += 1", "        }",
            "        self.password.typeText(password)", "        submit.tap()", "    }", "}"]) + "\n"
        tests += ["", "    func testCreatesAccount() {", "        AppFlow(app: app).launchSignedOut()", "        let page = RegisterPage(app: app)",
                  "        XCTAssertTrue(page.link.waitForExistence(timeout: 15))", "        page.link.tap()",
                  "        XCTAssertTrue(page.name.waitForExistence(timeout: 15))",
                  f'        page.create(name: "Test User", email: "new@example.com", password: "{TEST_PASSWORD}")', f"        XCTAssertTrue({done})", "    }"]
    if j["forgot"]:
        files[f"{base}/Pages/ForgotPasswordPage.swift"] = "\n".join([
            "import XCTest", "", "@MainActor", "struct ForgotPasswordPage {", "    let app: XCUIApplication", "",
            '    var link: XCUIElement { app.buttons["auth.toForgot"] }', '    var email: XCUIElement { app.textFields["forgot.email"] }',
            '    var send: XCUIElement { app.buttons["forgot.send"] }', '    var sent: XCUIElement { element(app, "forgot.sent") }', "}"]) + "\n"
        tests += ["", "    func testSendsResetLink() {", "        AppFlow(app: app).launchSignedOut()", "        let page = ForgotPasswordPage(app: app)",
                  "        XCTAssertTrue(page.link.waitForExistence(timeout: 15))", "        page.link.tap()",
                  "        XCTAssertTrue(page.email.waitForExistence(timeout: 15))", f'        fill(page.email, "{TEST_EMAIL}")', "        page.send.tap()",
                  "        XCTAssertTrue(page.sent.waitForExistence(timeout: 15))", "    }"]
    if b:
        props = [f'    var row: XCUIElement {{ app.buttons["{b["row"]}"].firstMatch }}']
        if b["detail"]:
            props.append(f'    var detail: XCUIElement {{ element(app, "{b["detail"]}") }}')
        if b["submit"]:
            props += [f'    var action: XCUIElement {{ app.buttons["{b["action"]}"] }}', f'    var submit: XCUIElement {{ app.buttons["{b["submit"]}"] }}']
            props += [f'    var input{i}: XCUIElement {{ app.textFields["{x}"] }}' for i, (x, _v) in enumerate(b["inputs"])]
        if b["search"]:
            props.append("    var search: XCUIElement { app.searchFields.firstMatch }")
        open_tab = [f"        TabBarPage(app: app).open({b['tab']})"]
        files[f"{base}/Pages/BrowsePage.swift"] = "\n".join(["import XCTest", "", "@MainActor", "struct BrowsePage {", "    let app: XCUIApplication", ""] + props + ["}"]) + "\n"
        tests += ["", "    func testOpensDetail() {", "        AppFlow(app: app).enter()"] + open_tab + [
            "        let page = BrowsePage(app: app)", "        XCTAssertTrue(page.row.waitForExistence(timeout: 15))", "        page.row.tap()"]
        if b["detail"]:
            tests.append("        XCTAssertTrue(page.detail.waitForExistence(timeout: 15))")
        if b["submit"]:
            tests += ["        XCTAssertTrue(page.action.waitForExistence(timeout: 15))", "        page.action.tap()",
                      "        XCTAssertTrue(page.submit.waitForExistence(timeout: 15))"]
            tests += [f'        fill(page.input{i}, "{v}")' for i, (_x, v) in enumerate(b["inputs"])]
            tests += ["        page.submit.tap()", "        XCTAssertTrue(page.submit.waitForNonExistence(timeout: 15))"]
        tests.append("    }")
        if b["search"]:
            tests += ["", "    func testSearchFilters() {", "        AppFlow(app: app).enter()"] + open_tab + [
                "        let page = BrowsePage(app: app)", "        XCTAssertTrue(page.row.waitForExistence(timeout: 15))",
                "        if !page.search.exists {", "            app.swipeDown()", "        }",
                "        XCTAssertTrue(page.search.waitForExistence(timeout: 5))", '        fill(page.search, "zzzz")',
                "        XCTAssertTrue(page.row.waitForNonExistence(timeout: 5))",
                "        page.search.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: 4))",
                "        XCTAssertTrue(page.row.waitForExistence(timeout: 5))", "    }"]
    out = ["import XCTest", "", "@MainActor", "final class JourneyUITests: XCTestCase {", "    private let app = XCUIApplication()", "",
           "    override func setUp() {", "        continueAfterFailure = false", "    }"] + tests + ["}"]
    files[f"{base}/Flows/JourneyUITests.swift"] = "\n".join(out) + "\n"


def android_journey(spec, root, ui, files):
    j = _journey(spec)
    b = j["browse"]
    if not (j["register"] or j["forgot"] or b):
        return
    done = "App.waitUntil { TabBarPage().isShown }" if j["tabs"] else 'App.waitUntil { !App.hasTag("register.submit") }'
    tests = []
    if j["register"]:
        files[f"{root}/pages/RegisterPage.kt"] = "\n".join([
            f"package {ui}.pages", "", f"import {ui}.support.App", "", "class RegisterPage {",
            "    fun open() {", '        App.click("auth.toRegister")', "    }", "",
            "    fun create(name: String, email: String, password: String) {", '        App.type("register.name", name)',
            '        App.type("register.email", email)', '        App.type("register.password", password)', '        App.click("register.submit")', "    }", "}"]) + "\n"
        tests += ["", "    @Test", "    fun createsAccount() {", "        App.signedOut()", "        val page = RegisterPage()", "        page.open()",
                  f'        page.create("Test User", "new@example.com", "{TEST_PASSWORD}")', f"        assertTrue({done})", "    }"]
    if j["forgot"]:
        files[f"{root}/pages/ForgotPasswordPage.kt"] = "\n".join([
            f"package {ui}.pages", "", f"import {ui}.support.App", "", "class ForgotPasswordPage {",
            "    fun open() {", '        App.click("auth.toForgot")', "    }", "",
            "    fun send(email: String) {", '        App.type("forgot.email", email)', '        App.click("forgot.send")', "    }", "",
            '    val isSent: Boolean get() = App.tag("forgot.sent") != null', "}"]) + "\n"
        tests += ["", "    @Test", "    fun sendsResetLink() {", "        App.signedOut()", "        val page = ForgotPasswordPage()", "        page.open()",
                  f'        page.send("{TEST_EMAIL}")', "        assertTrue(page.isSent)", "    }"]
    if b:
        body = [f"package {ui}.pages", "", f"import {ui}.support.App", "", "class BrowsePage {",
                "    fun openFirst() {", f'        App.click("{b["row"]}")', "    }"]
        if b["detail"]:
            body += ["", f'    val showsDetail: Boolean get() = App.tag("{b["detail"]}") != null']
        if b["submit"]:
            body += ["", "    fun submitForm() {", f'        App.click("{b["action"]}")']
            body += [f'        App.type("{x}", "{v}")' for x, v in b["inputs"]]
            body += [f'        App.click("{b["submit"]}")', "    }", "",
                     f'    val formClosed: Boolean get() = App.waitUntil {{ !App.hasTag("{b["submit"]}") }}']
        if b["search"]:
            body += ["", "    fun search(text: String) {", f'        App.type("{b["search"]}", text)', "    }", "",
                     f'    val hasRows: Boolean get() = App.hasTag("{b["row"]}")']
        body.append("}")
        files[f"{root}/pages/BrowsePage.kt"] = "\n".join(body) + "\n"
        open_tab = ["        val tabBar = TabBarPage()", f"        assertTrue(tabBar.open(tabBar.tabs[{b['tab']}]))"]
        tests += ["", "    @Test", "    fun opensDetail() {", "        AppFlow().enter()"] + open_tab + ["        val page = BrowsePage()", "        page.openFirst()"]
        if b["detail"]:
            tests.append("        assertTrue(page.showsDetail)")
        if b["submit"]:
            tests += ["        page.submitForm()", "        assertTrue(page.formClosed)"]
        tests.append("    }")
        if b["search"]:
            tests += ["", "    @Test", "    fun searchFilters() {", "        AppFlow().enter()"] + open_tab + [
                "        val page = BrowsePage()", f'        assertTrue(App.tag("{b["row"]}") != null)', '        page.search("zzzz")',
                "        assertTrue(App.waitUntil { !page.hasRows })", '        page.search("")', "        assertTrue(App.waitUntil { page.hasRows })", "    }"]
    imports = ["import androidx.test.ext.junit.runners.AndroidJUnit4", "import org.junit.Assert.assertTrue", "import org.junit.Test",
               "import org.junit.runner.RunWith", f"import {ui}.support.App"]
    if j["tabs"]:
        imports.append(f"import {ui}.pages.TabBarPage")
    for name, on in (("RegisterPage", j["register"]), ("ForgotPasswordPage", j["forgot"]), ("BrowsePage", b)):
        if on:
            imports.append(f"import {ui}.pages.{name}")
    out = [f"package {ui}.flows", ""] + imports + ["", "@RunWith(AndroidJUnit4::class)", "class JourneyTest {"] + tests[1:] + ["}"]
    files[f"{root}/flows/JourneyTest.kt"] = "\n".join(sorted_imports(out)) + "\n"
