import re
import gen_auth
import gen_l10n
import gen_ios_core
import gen_langcheck
import gen_tests
import i18n
from gen_common import (ICONS, camel, dumps, endpoint_by_id, has_id, mock_payload, page_data, page_type, pages_by_n,
                        path_params, repo_prop, returns_info, rule_first, rule_lines, rule_relative,
                        split_type, kind, bind_steps, tap_args, detail_lists, image_steps, money_currency, enum_label)

SAME = {"String", "Int", "Double", "Decimal", "Bool"}
PUBLIC = re.compile(r"\bpublic (?=(?:private\(set\) |static |final |nonisolated |protocol |struct |enum |class |actor |extension |func |init|var |let |typealias |subscript|convenience |required |override |@))")
IMPORT_CORE = re.compile(r"^(?:@testable )?import Core\n", re.M)
DOMAIN = {"String": "String", "Int": "Int", "Double": "Double", "Decimal": "Decimal", "Bool": "Bool", "Date": "Date", "URL": "URL", "UUID": "UUID"}
DTO = {"String": "String", "Int": "Int", "Double": "Double", "Decimal": "Decimal", "Bool": "Bool", "Date": "String", "URL": "String", "UUID": "String"}
KEYWORDS = {"default", "class", "struct", "enum", "func", "var", "let", "in", "is", "as", "case", "switch", "return", "self",
            "protocol", "extension", "import", "init", "operator", "repeat", "where", "while", "for", "if", "else", "do",
            "catch", "throw", "throws", "try", "nil", "true", "false", "internal", "private", "public", "static", "subscript",
            "super", "guard", "defer", "break", "continue", "fallthrough", "associatedtype", "inout", "deinit", "Type"}


def esc(n):
    return f"`{n}`" if n in KEYWORDS else n


def lit(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def same(f):
    return f["kind"] == "prim" and f["base"] in SAME


def base_domain(base, k):
    return base if k in ("model", "enum") else DOMAIN[base]


def base_dto(base, k):
    if k == "model":
        return base + "DTO"
    if k == "enum":
        return "String"
    return DTO[base]


def type_of(t, spec, dto=False):
    is_list, base = split_type(t)
    k = kind(base, spec)
    b = base_dto(base, k) if dto else base_domain(base, k)
    return f"[{b}]" if is_list else b


def domain_type(f):
    b = base_domain(f["base"], f["kind"])
    t = f"[{b}]" if f["list"] else b
    return t if f["required"] or f["has_default"] else t + "?"


def dto_type(f):
    b = base_dto(f["base"], f["kind"])
    return (f"[{b}]" if f["list"] else b) + "?"


def literal(f):
    v = f["default"]
    if f["list"]:
        return "[]"
    if f["kind"] == "enum":
        return "." + str(v)
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str) and f["base"] == "String":
        return lit(v)
    return None


def conv_req(f, x):
    b, k = f["base"], f["kind"]
    if same(f):
        return x
    if k == "model":
        return f"try {x}.toDomain()"
    if k == "enum":
        return f"try Decode.enumValue({b}.self, {x})"
    return {"Date": f"try Decode.date({x})", "URL": f"try Decode.url({x})", "UUID": f"try Decode.uuid({x})"}[b]


def conv_opt(f, x):
    b, k = f["base"], f["kind"]
    if same(f):
        return x
    if k == "model":
        return f"try? {x}.toDomain()"
    if k == "enum":
        return f"{b}(rawValue: {x})"
    return {"Date": f"Decode.dateOrNil({x})", "URL": f"URL(string: {x})", "UUID": f"UUID(uuidString: {x})"}[b]


def to_domain_expr(f):
    src = f"self.{f['name']}"
    lv = literal(f) if f["has_default"] else None
    if not f["list"]:
        if f["required"]:
            return f"try Decode.require({src})" if same(f) else conv_req(f, f"Decode.require({src})").replace("try Decode.require", "try Decode.require", 1)
        inner = src if same(f) else f"{src}.flatMap {{ {conv_opt(f, '$0')} }}"
        return f"{inner} ?? {lv}" if lv else inner
    mapped = "" if same(f) else f".compactMap {{ {conv_opt(f, '$0')} }}"
    if f["required"]:
        return f"try Decode.require({src}){mapped}"
    inner = f"{src}?{mapped}" if mapped else src
    return f"({inner}) ?? {lv}" if lv else inner


def dto_elem(f, x):
    if same(f):
        return x
    if f["kind"] == "model":
        return f"{x}.toDTO()"
    if f["kind"] == "enum":
        return f"{x}.rawValue"
    return {"Date": f"Encode.date({x})", "URL": f"{x}.absoluteString", "UUID": f"{x}.uuidString"}[f["base"]]


def to_dto_expr(f):
    src = f"self.{f['name']}"
    optional = not f["required"] and not f["has_default"]
    if not f["list"]:
        if same(f):
            return src
        return f"{src}.map {{ {dto_elem(f, '$0')} }}" if optional else dto_elem(f, src)
    if same(f):
        return src
    m = f".map {{ {dto_elem(f, '$0')} }}"
    return f"{src}?{m}" if optional else f"{src}{m}"


def blank_expr(f, spec):
    if not f["required"]:
        if f["has_default"] and literal(f):
            return literal(f)
        return "nil"
    if f["list"]:
        return "[]"
    b, k = f["base"], f["kind"]
    if k == "model":
        return f"{b}.blank()"
    if k == "enum":
        return "." + spec["enums"][b][0]
    if b == "String":
        return "UUID().uuidString" if f["name"] == "id" else '""'
    return {"Int": "0", "Double": "0", "Decimal": "0", "Bool": "false", "Date": "Date()",
            "URL": 'URL(string: "https://example.com")!', "UUID": "UUID()"}[b]








def response_type(ep, spec):
    return type_of(ep["returns"], spec, dto=True) if ep.get("returns") else "EmptyResponse"


def swift_path(path):
    out = path
    for p in path_params(path):
        out = out.replace("{" + p + "}", f"\\(Path.encode({p}))")
    return out




def gen_api(spec):
    base = spec["data"]["baseUrl"] or "https://example.invalid"
    return "\n".join(["import Foundation", "", "enum ApiConfig {", f"    static let baseURL = {lit(base.rstrip('/'))}", "",
                      "    static var protocolClasses: [AnyClass] {", "        #if DEBUG", "        [MockURLProtocol.self]", "        #else", "        []",
                      "        #endif", "    }", "}"]) + "\n"


def gen_mock(spec):
    routes = []
    files = {}
    for ep in spec["endpoints"]:
        data, empty = mock_payload(spec, ep)
        name = ""
        has_empty = "false"
        if data is not None:
            name = f"mock_{ep['id']}"
            files[f"Mock/{name}.json"] = dumps(data)
            if empty is not None:
                files[f"Mock/{name}_empty.json"] = dumps(empty)
                has_empty = "true"
        routes.append(f'        MockRoute(method: "{ep["method"]}", pattern: "{ep["path"]}", file: "{name}", hasEmpty: {has_empty}),')
    routes += gen_auth.ios_mock_routes()
    files["Mock/mock_auth_tokens.json"] = gen_auth.mock_token_json()
    lines = ["#if DEBUG", "import Foundation", "",
             "struct MockRoute: Sendable {",
             "    let method: String",
             "    let pattern: String",
             "    let file: String",
             "    let hasEmpty: Bool", "",
             "    func matches(method: String, path: String) -> Bool {",
             "        guard method == self.method else { return false }",
             '        let want = pattern.split(separator: "/")',
             '        let have = path.split(separator: "/")',
             "        guard have.count >= want.count else { return false }",
             "        return zip(want, have.suffix(want.count)).allSatisfy { $0.hasPrefix(\"{\") || $0 == $1 }",
             "    }",
             "}", "",
             "enum MockServer {",
             "    static let routes: [MockRoute] = ["] + routes + [
             "    ]", "",
             "    static func response(method: String, path: String) -> (Int, Data) {",
             '        let scenario = UserDefaults.standard.string(forKey: "mockScenario") ?? "data"',
             '        if scenario == "error" {',
             '            return (500, Data("{\\"error\\":\\"server\\"}".utf8))',
             "        }",
             "        guard let route = routes.first(where: { $0.matches(method: method, path: path) }) else {",
             "            return (404, Data())",
             "        }",
             "        if route.file.isEmpty {",
             "            return (204, Data())",
             "        }",
             '        let name = scenario == "empty" && route.hasEmpty ? route.file + "_empty" : route.file',
             '        guard let url = Bundle.main.url(forResource: name, withExtension: "json"), let data = try? Data(contentsOf: url) else {',
             "            return (404, Data())",
             "        }",
             "        return (200, data)",
             "    }",
             "}", "",
             "final class MockURLProtocol: URLProtocol, @unchecked Sendable {",
             "    override class func canInit(with request: URLRequest) -> Bool { true }", "",
             "    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }", "",
             "    override func startLoading() {",
             "        guard let url = request.url else { return }",
             '        let (status, data) = MockServer.response(method: request.httpMethod ?? "GET", path: url.path())',
             '        let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "application/json"])',
             "        if let response {",
             "            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)",
             "        }",
             "        client?.urlProtocol(self, didLoad: data)",
             "        client?.urlProtocolDidFinishLoading(self)",
             "    }", "",
             "    override func stopLoading() {}",
             "}",
             "#endif"]
    files["MockServer.swift"] = "\n".join(lines) + "\n"
    return files






def ios_list_name(ep, page_args=None):
    parts = [ep["id"]]
    for p in path_params(ep["path"]):
        if page_args is None or p in page_args:
            parts.append(f"\\({p})")
        else:
            parts.append("")
    return ".".join(parts)




def route_case(page):
    c = camel(page_type(page))
    return f"`{c}`" if c in KEYWORDS else c


def route_expr(spec, target, args_exprs):
    page = pages_by_n(spec)[target]
    case = "." + camel(page_type(page))
    if not page["args"]:
        return case
    return case + "(" + ", ".join(f"{a}: {args_exprs.get(a, blank_for(t, spec))}" for a, t in page["args"].items()) + ")"


def blank_for(t, spec):
    is_list, base = split_type(t)
    if is_list:
        return "[]"
    k = kind(base, spec)
    if k == "model":
        return f"{base}.blank()"
    if k == "enum":
        return "." + spec["enums"][base][0]
    return {"String": '""', "Int": "0", "Double": "0", "Decimal": "0", "Bool": "false", "Date": "Date()",
            "URL": 'URL(string: "https://example.com")!', "UUID": "UUID()"}[base]


def gen_routes(spec):
    out = ["import SwiftUI", "", "enum Route: Hashable, Identifiable {"]
    for p in spec["pages"]:
        args = ", ".join(f"{a}: {type_of(t, spec)}" for a, t in p["args"].items())
        out.append(f"    case {route_case(p)}" + (f"({args})" if args else ""))
    tabs = [p for p in spec["pages"] if p["tab"]]
    start = tabs[0] if tabs else (spec["pages"][0] if spec["pages"] else None)
    out += ["", "    var id: Route { self }", "}", "",
            "@MainActor", "@Observable", "final class Router {",
            "    var tab: Route",
            "    var paths: [Route: [Route]] = [:]",
            "    var sheet: Route?",
            "    var sheetPath: [Route] = []",
            "    var root: Route?",
            "    var result: String?", "",
            f"    init(tab: Route = {route_expr(spec, start['n'], {}) if start else '.home'}) {{",
            "        self.tab = tab",
            "    }", "",
            "    var path: [Route] {",
            "        get { paths[tab] ?? [] }",
            "        set { paths[tab] = newValue }",
            "    }", "",
            "    func binding(for route: Route) -> Binding<[Route]> {",
            "        Binding(get: { self.paths[route] ?? [] }, set: { self.paths[route] = $0 })",
            "    }", "",
            "    func push(_ route: Route) {",
            "        if sheet != nil {",
            "            sheetPath.append(route)",
            "        } else {",
            "            path.append(route)",
            "        }",
            "    }", "",
            "    func present(_ route: Route) {",
            "        sheetPath = []",
            "        sheet = route",
            "    }", "",
            "    func replace(_ route: Route) {",
            "        sheet = nil",
            "        paths = [:]",
            "        root = route",
            "    }", "",
            "    func select(_ route: Route) {",
            "        sheet = nil",
            "        tab = route",
            "    }", "",
            "    func back(result: String? = nil) {",
            "        self.result = result",
            "        if sheet != nil {",
            "            if sheetPath.isEmpty {",
            "                sheet = nil",
            "            } else {",
            "                sheetPath.removeLast()",
            "            }",
            "        } else if !path.isEmpty {",
            "            path.removeLast()",
            "        }",
            "    }"]
    for p in spec["pages"]:
        params = ", ".join(f"{a}: {type_of(t, spec)}" for a, t in p["args"].items())
        call = route_expr(spec, p["n"], {a: a for a in p["args"]})
        out += ["", f"    func open{page_type(p)}({params}) {{", f"        push({call})", "    }"]
    out += ["}", "", "struct RouteView: View {", "    let route: Route", "", "    var body: some View {", "        switch route {"]
    for p in spec["pages"]:
        if p["args"]:
            binds = ", ".join(f"let {a}" for a in p["args"])
            out.append(f"        case .{camel(page_type(p))}({binds}):")
            out.append(f"            {page_type(p)}View(" + ", ".join(f"{a}: {a}" for a in p["args"]) + ")")
        else:
            out.append(f"        case .{camel(page_type(p))}:")
            out.append(f"            {page_type(p)}View()")
    out += ["        }", "    }", "}"]
    return "\n".join(out) + "\n"


def gen_root(spec):
    tabs = [p for p in spec["pages"] if p["tab"]]
    auth_on = gen_auth.enabled(spec)
    out = ["import SwiftUI", "import SwiftData", "import Combine", "import Core", "",
           "struct AppRoot: View {",
           "    @State private var router = Router()",
           "    @State private var services = AppServices(container: AppContainer.shared)", "",
           "    var body: some View {",
           "        @Bindable var router = router",
           "        Group {",
           "            if let root = router.root {",
           "                NavigationStack(path: $router.path) {",
           "                    RouteView(route: root)",
           "                        .navigationDestination(for: Route.self) { RouteView(route: $0) }",
           "                }",
           "            } else {"]
    if tabs:
        out.append("                TabView(selection: $router.tab) {")
        for p in tabs:
            r = "Route" + route_expr(spec, p["n"], {})
            letter = page_type(p)[0].lower()
            icon = ICONS[p["icon"]][0] if p.get("icon") else (f"{letter}.circle" if letter.isalpha() else "circle")
            out += [f"                    NavigationStack(path: router.binding(for: {r})) {{",
                    f"                        RouteView(route: {r})",
                    "                            .navigationDestination(for: Route.self) { RouteView(route: $0) }",
                    "                    }",
                    f'                    .tabItem {{ Label(L10n.Tabs.{camel(page_type(p))}, systemImage: "{icon}") }}',
                    f"                    .tag({r})"]
        out.append("                }")
    else:
        out += ["                NavigationStack(path: $router.path) {",
                "                    RouteView(route: router.tab)",
                "                        .navigationDestination(for: Route.self) { RouteView(route: $0) }",
                "                }"]
    out += ["            }",
            "        }",
            "        .sheet(item: $router.sheet) { route in",
            "            NavigationStack(path: $router.sheetPath) {",
            "                RouteView(route: route)",
            "                    .navigationDestination(for: Route.self) { RouteView(route: $0) }",
            "                    .toolbar {",
            "                        ToolbarItem(placement: .cancellationAction) {",
            '                            Button("Cancel") { router.sheet = nil }',
            "                        }",
            "                    }",
            "            }",
            "            .environment(router)",
            "            .environment(services)",
            "        }",
            "        .environment(router)",
            "        .environment(services)",
            "        .modelContainer(AppContainer.shared)",
            "        .preferredColorScheme(Appearance.colorScheme)",
            "        .task { DebugLaunch.apply(router: router, services: services) }",
            "        .onReceive(NotificationCenter.default.publisher(for: .sessionExpired)) { _ in",
            "            services.auth.expire()",
            "        }",
            "    }",
            "}"]
    if auth_on:
        k = out.index("            if let root = router.root {")
        out[k:k + 1] = ["            if services.auth.needsLogin {", "                AuthFlowView()", "            } else if let root = router.root {"]
    return "\n".join(out) + "\n"


def gen_state_views():
    return "\n".join([
        "import SwiftUI", "import Core", "",
        "enum ScreenState<Value> {",
        "    case loading",
        "    case empty",
        "    case error(AppError)",
        "    case data(Value)", "",
        "    var value: Value? {",
        "        if case .data(let value) = self { return value }",
        "        return nil",
        "    }",
        "}", "",
        "extension AppError {",
        "    var message: String {",
        "        switch self {",
        '        case .noInternet: "No internet connection"',
        '        case .unauthorized: "Please sign in again"',
        '        case .notFound: "Not found"',
        '        case .server: "Server error. Try again later"',
        '        case .decoding: "Unexpected data from server"',
        '        case .invalidInput: "Check the fields and try again"',
        '        case .unknown: "Something went wrong"',
        "        }",
        "    }",
        "}", "",
        "struct LoadingView: View {",
        "    var body: some View {",
        "        List(0..<6, id: \\.self) { _ in",
        "            VStack(alignment: .leading, spacing: 6) {",
        '                Text(verbatim: "Placeholder title")',
        '                Text(verbatim: "Placeholder subtitle text")',
        "                    .font(.subheadline)",
        "            }",
        "        }",
        "        .listStyle(.plain)",
        "        .redacted(reason: .placeholder)",
        '        .accessibilityLabel(Text("Loading"))',
        "    }",
        "}", "",
        "struct EmptyStateView: View {",
        "    let text: String",
        "    var actionTitle: String?",
        "    var action: (() -> Void)?", "",
        "    var body: some View {",
        "        ContentUnavailableView {",
        "            Text(text)",
        "        } actions: {",
        "            if let actionTitle, let action {",
        "                Button(actionTitle, action: action)",
        "                    .buttonStyle(.borderedProminent)",
        "            }",
        "        }",
        "    }",
        "}", "",
        "struct ErrorStateView: View {",
        "    let error: AppError",
        "    let retry: () -> Void", "",
        "    var body: some View {",
        "        ContentUnavailableView {",
        '            Label { Text(error.message) } icon: { Image(systemName: "exclamationmark.triangle") }',
        "        } actions: {",
        '            Button("Retry", action: retry)',
        "                .buttonStyle(.borderedProminent)",
        "        }",
        "    }",
        "}", "",
        "enum Display {",
        "    static func money(_ value: Decimal, _ code: String?) -> String {",
        "        guard let code, code.count == 3 else { return value.formatted() }",
        "        return value.formatted(.currency(code: code.uppercased()))",
        "    }", "",
        "    static func money(_ value: Double, _ code: String?) -> String {",
        "        money(Decimal(value), code)",
        "    }", "",
        "    static func list(_ values: [String], first: Int) -> String {",
        "        guard values.count > first else { return values.joined(separator: \", \") }",
        "        return values.prefix(first).joined(separator: \", \") + \" +\\(values.count - first)\"",
        "    }",
        "}", "",
        "extension Binding where Value == String? {",
        "    var orEmpty: Binding<String> {",
        "        Binding<String>(get: { wrappedValue ?? \"\" }, set: { wrappedValue = $0.isEmpty ? nil : $0 })",
        "    }",
        "}", "",
        "extension Binding where Value == Bool? {",
        "    var orFalse: Binding<Bool> {",
        "        Binding<Bool>(get: { wrappedValue ?? false }, set: { wrappedValue = $0 })",
        "    }",
        "}", "",
        "extension Binding where Value == Date? {",
        "    var orNow: Binding<Date> {",
        "        Binding<Date>(get: { wrappedValue ?? Date() }, set: { wrappedValue = $0 })",
        "    }",
        "}", "",
        "extension Binding where Value == Int? {",
        "    var orZero: Binding<Int> {",
        "        Binding<Int>(get: { wrappedValue ?? 0 }, set: { wrappedValue = $0 })",
        "    }",
        "}", "",
        "extension Binding where Value == Double? {",
        "    var orZero: Binding<Double> {",
        "        Binding<Double>(get: { wrappedValue ?? 0 }, set: { wrappedValue = $0 })",
        "    }",
        "}",
    ]) + "\n"


def fmt(step, x, rule=None):
    b, k = step["base"], step["kind"]
    if k == "enum":
        return f"{x}.label"
    if k == "model":
        return '""'
    if b == "String":
        return x
    if b in ("Int", "Double", "Decimal"):
        return f'"\\({x})"'
    if b == "Bool":
        return f'({x} ? "Yes" : "No")'
    if b == "Date":
        return f"{x}.formatted(.relative(presentation: .named))" if rule_relative(rule) else f"{x}.formatted(date: .abbreviated, time: .shortened)"
    if b == "URL":
        return f"{x}.absoluteString"
    return f"{x}.uuidString"


def display(spec, model, path, base, rule=None):
    steps = bind_steps(spec, model, path)
    expr = base
    opt = False
    for i, s in enumerate(steps):
        expr += ("?." if opt else ".") + s["name"]
        if i < len(steps) - 1:
            opt = opt or s["optional"]
    last = steps[-1]
    final_opt = opt or last["optional"]
    cur = money_currency(spec, model, steps)
    if cur and not rule:
        parent = expr[: expr.rfind(".")].rstrip("?")
        sep = "?." if (len(steps) > 1 and opt) else "."
        code = f"{parent}{sep}{cur['name']}"
        if cur["kind"] == "enum":
            code += ("?.rawValue" if not cur["required"] or sep == "?." else ".rawValue")
        if final_opt:
            return f'(({expr}).map {{ Display.money($0, {code}) }} ?? "")'
        return f"Display.money({expr}, {code})"
    if last["list"]:
        inner = fmt(last, "$0", rule)
        n = rule_first(rule)
        joined = (lambda v: f"Display.list({v}.map {{ {inner} }}, first: {n})") if n else (lambda v: f'{v}.map {{ {inner} }}.joined(separator: ", ")')
        if final_opt:
            return f"(({expr}).map {{ {joined('$0')} }} ?? \"\")"
        return joined(expr)
    if final_opt:
        f = fmt(last, "$0", rule)
        return f'({expr} ?? "")' if f == "$0" else f'(({expr}).map {{ {f} }} ?? "")'
    return fmt(last, expr, rule)


def gen_components(spec):
    out = ["import SwiftUI", ""]
    for name, c in spec["components"].items():
        img = next((f for f in c["fields"] if image_steps(spec, c["model"], f["bind"])), None)
        texts = [f for f in c["fields"] if f is not img]
        out += [f"struct {name}: View {{", f"    let item: {c['model']}", "", "    var body: some View {",
                "        HStack(alignment: .top, spacing: 12) {"]
        if img:
            steps = image_steps(spec, c["model"], img["bind"]) or []
            url = "item" + "".join(f".{s['name']}" + ("?" if s["optional"] and i < len(steps) - 1 else "") for i, s in enumerate(steps))
            out += [f"            AsyncImage(url: {url}) {{ image in", "                image.resizable().scaledToFill()", "            } placeholder: {",
                    "                Image(systemName: \"photo\")", "                    .accessibilityHidden(true)", "                    .font(.title2)", "                    .foregroundStyle(.tertiary)",
                    "                    .frame(maxWidth: .infinity, maxHeight: .infinity)", "                    .background(.quaternary)", "            }",
                    "            .frame(width: 72, height: 72)", "            .clipShape(RoundedRectangle(cornerRadius: 10))",
                    "            .accessibilityLabel(Text(\"Image\"))"]
        out.append("            VStack(alignment: .leading, spacing: 4) {")
        for i, f in enumerate(texts):
            out.append(f"                Text(verbatim: {display(spec, c['model'], f['bind'], 'item', f.get('rule'))})")
            if i == 0:
                out.append("                    .font(.headline)")
            else:
                out += ["                    .font(.subheadline)", "                    .foregroundStyle(.secondary)"]
            n = rule_lines(f.get("rule"))
            if n:
                out.append(f"                    .lineLimit({n})")
        out += ["            }", "            .frame(maxWidth: .infinity, alignment: .leading)", "        }",
                "        .accessibilityElement(children: .combine)", "    }", "}", ""]
    return "\n".join(out).rstrip() + "\n"


def nav_stmt(spec, link, resolve):
    if link["kind"] == "back":
        r = link.get("result")
        return f"router.back(result: {lit(r)})" if r else "router.back()"
    target = pages_by_n(spec)[link["to"]]
    args = {}
    for a in target["args"]:
        src = link.get("args", {}).get(a)
        if src:
            args[a] = resolve(src)
    r = route_expr(spec, link["to"], args)
    return {"push": f"router.push({r})", "sheet": f"router.present({r})", "replace": f"router.replace({r})", "tab": f"router.select({r})"}[link["kind"]]


def text_key(e, fallback=""):
    t = e.get("text") or fallback
    return lit(t)


class PageCtx:
    def __init__(self, spec, page):
        self.spec = spec
        self.page = page
        self.data = page_data(page, spec)
        self.model = self.data["model"] if self.data else None
        self.eps = endpoint_by_id(spec)
        self.actions = [e for e in page["elements"] if e.get("load") and e["type"] != "list" and e.get("load") in self.eps]

    def resolve(self, path, item):
        if path in self.page["args"]:
            return path
        if item and self.model and path.split(".")[0] in self.spec["models"][self.model]:
            steps = bind_steps(self.spec, self.model, path)
            if not any(s["optional"] for s in steps):
                return f"{item}.{path}"
            chain = item + "".join(f".{s['name']}" + ("?" if s["optional"] and i < len(steps) - 1 else "") for i, s in enumerate(steps))
            return f"({chain} ?? \"\")" if steps[-1]["base"] == "String" and not steps[-1]["list"] else chain
        return '""'


def action_method(ctx, e):
    spec = ctx.spec
    ep = ctx.eps[e["load"]]
    kind_ = ctx.page["kind"]
    item = "draft" if kind_ == "form" else ("item" if kind_ == "detail" else None)
    args = []
    for p in path_params(ep["path"]):
        if p in ctx.page["args"]:
            v = p
        elif item and ctx.model and p in spec["models"][ctx.model]:
            v = f"{item}.{p}"
        else:
            v = '""'
        if v != '""':
            v = f'"\\({v})"'
        args.append(f"{p}: {v}")
    if ep.get("body"):
        is_list, base = split_type(ep["body"])
        if item and base == ctx.model and not is_list:
            args.append(f"body: {item}")
        elif kind(base, spec) == "model":
            args.append(f"body: {'[]' if is_list else base + '.blank()'}")
        else:
            args.append(f"body: {blank_for(ep['body'], spec).replace('Date()', 'Encode.date(Date())')}")
    from gen_common import endpoint_model
    prop = repo_prop(endpoint_model(ep, spec))
    lines = [f"    func perform{e['id']}() async -> Bool {{"]
    if kind_ == "detail":
        lines.append("        guard let item = state.value else { return false }")
    lines += ["        do {", f"            _ = try await services.{prop}.{ep['id']}({', '.join(args)})", "            return true",
              "        } catch {", "            actionError = error as? AppError ?? .unknown", "            return false", "        }", "    }"]
    return lines


def trigger(ctx, e, resolve):
    nav = nav_stmt(ctx.spec, e["link"], resolve) if e.get("link") else None
    if e in ctx.actions:
        body = f"if await model.perform{e['id']}() {{ {nav} }}" if nav else f"_ = await model.perform{e['id']}()"
        return f"Task {{ {body} }}"
    return nav or ""


def toolbar(ctx, resolve):
    acts = [e for e in ctx.page["elements"] if e["type"] == "primary-action"]
    if not acts:
        return []
    out = [".toolbar {"]
    for e in acts:
        t = e.get("text") or "Add"
        label = 'Label("Add", systemImage: "plus")' if t == "+" else f"Text({lit(t)})"
        out += ["    ToolbarItem(placement: .primaryAction) {", f"        Button {{ {trigger(ctx, e, resolve)} }} label: {{ {label} }}",
                f'            .accessibilityIdentifier("{test_id(ctx.page, e["id"])}")', "    }"]
    out.append("}")
    return out


def test_id(page, what):
    return f"{gen_l10n.snake(page_type(page))}.{what}"


def element_view(ctx, e, item_expr, bind_base, state_prefix):
    lines = _element_view(ctx, e, item_expr, bind_base, state_prefix)
    return lines + [f'    .accessibilityIdentifier("{test_id(ctx.page, e["id"])}")'] if lines else lines


def _element_view(ctx, e, item_expr, bind_base, state_prefix):
    spec, t = ctx.spec, e["type"]
    model = ctx.model
    resolve = lambda p: ctx.resolve(p, item_expr)
    bind = e.get("bind")
    label = text_key(e, bind or "")
    steps = bind_steps(spec, model, bind) if bind and model else None
    simple = steps and len(steps) == 1 and not steps[0]["list"]
    if t in ("title", "primary-action", "back", "list", "search"):
        return []
    if t == "text":
        if bind and item_expr and model:
            return [f"Text(verbatim: {display(spec, model, bind, item_expr)})"]
        return [f"Text({label})"]
    if t == "section":
        return [f"Text({label})", "    .font(.headline)"]
    if t == "divider":
        return ["Divider()"]
    if t == "image":
        if bind and item_expr and model and steps and steps[-1]["base"] == "URL" and not steps[-1]["list"]:
            url = f"{item_expr}.{bind}"
            return [f"AsyncImage(url: {url}) {{ image in", "    image.resizable().scaledToFit()", "} placeholder: {",
                    "    Rectangle().fill(.quaternary)", "}", "    .frame(maxHeight: 240)", f"    .accessibilityLabel(Text({lit(e.get('text') or 'Image')}))"]
        return ['Image(systemName: "photo")', f"    .accessibilityLabel(Text({lit(e.get('text') or 'Image')}))"]
    if t == "button":
        return [f"Button({label}) {{ {trigger(ctx, e, resolve)} }}", "    .buttonStyle(.borderedProminent)"]
    if t == "confirm":
        return [f"Button(role: .destructive) {{ show{e['id']} = true }} label: {{ Text({label}) }}"]
    if t == "custom":
        return [f"Text({label})"]
    if t == "tabs":
        return [f"Text({label})"]
    if bind_base and simple and steps:
        b = f"{bind_base}.{bind}"
        s = steps[0]
        opt = s["optional"]
        if t == "input" and s["kind"] == "prim":
            if s["base"] == "String":
                return [f"TextField({label}, text: {b}{'.orEmpty' if opt else ''})"]
            if s["base"] in ("Int", "Double"):
                return [f"TextField({label}, value: {b}{'.orZero' if opt else ''}, format: .number)"]
            if s["base"] == "Decimal" and not opt:
                return [f"TextField({label}, value: {b}, format: .number)"]
        if t == "toggle" and s["base"] == "Bool":
            return [f"Toggle({label}, isOn: {b}{'.orFalse' if opt else ''})"]
        if t == "date" and s["base"] == "Date":
            return [f"DatePicker({label}, selection: {b}{'.orNow' if opt else ''})"]
        if t == "options" and s["kind"] == "enum":
            en = s["base"]
            lines = [f"Picker({label}, selection: {b}) {{"]
            if opt:
                lines += [f'    Text("None").tag({en}?.none)', f"    ForEach({en}.allCases, id: \\.self) {{ value in",
                          "        Text(verbatim: value.label).tag(Optional(value))", "    }"]
            else:
                lines += [f"    ForEach({en}.allCases, id: \\.self) {{ value in", "        Text(verbatim: value.label).tag(value)", "    }"]
            return lines + ["}"]
    if t == "toggle" and state_prefix is not None and not bind:
        return [f"Toggle({label}, isOn: ${state_prefix}{e['id']})"]
    if bind and item_expr and model:
        return [f"LabeledContent({label}) {{ Text(verbatim: {display(spec, model, bind, item_expr)}) }}"]
    return [f'LabeledContent({label}) {{ Text(verbatim: "-") }}']


def confirms(ctx, resolve):
    out = []
    for e in ctx.page["elements"]:
        if e["type"] == "confirm":
            act = trigger(ctx, e, resolve) or ""
            out += [f".alert(Text({text_key(e, 'Are you sure?')}), isPresented: $show{e['id']}) {{",
                    f'    Button("Confirm", role: .destructive) {{ {act} }}',
                    '    Button("Cancel", role: .cancel) {}', "}"]
    return out


def error_alert(ctx):
    if not ctx.actions:
        return []
    return [".alert(Text(\"Something went wrong\"), isPresented: Binding(get: { model.actionError != nil }, set: { if !$0 { model.actionError = nil } })) {",
            '    Button("OK", role: .cancel) {}', "} message: {", "    Text(model.actionError?.message ?? \"\")", "}"]


def indent(lines, n):
    return [(" " * n + l) if l else l for l in lines]


def title_of(ctx):
    e = next((x for x in ctx.page["elements"] if x["type"] == "title"), None)
    return e


def view_header(ctx, needs_model):
    page = ctx.page
    name = page_type(page)
    out = [f"struct {name}View: View {{", "    @Environment(AppServices.self) private var services",
           "    @Environment(Router.self) private var router"]
    if needs_model:
        out.append(f"    @State private var model: {name}ViewModel?")
    for e in page["elements"]:
        if e["type"] == "confirm":
            out.append(f"    @State private var show{e['id']} = false")
    for a, t in page["args"].items():
        out.append(f"    let {a}: {type_of(t, ctx.spec)}")
    if page["args"]:
        params = ", ".join(f"{a}: {type_of(t, ctx.spec)}" for a, t in page["args"].items())
        out += ["", f"    init({params}) {{"] + [f"        self.{a} = {a}" for a in page["args"]] + ["    }"]
    return out


def model_init(ctx):
    args = "".join(f", {a}: {a}" for a in ctx.page["args"])
    return f"{page_type(ctx.page)}ViewModel(services: services{args})"


def model_header(ctx, state_type):
    name = page_type(ctx.page)
    out = ["@MainActor", "@Observable", f"final class {name}ViewModel {{", "    private let services: AppServices"]
    for a, t in ctx.page["args"].items():
        out.append(f"    let {a}: {type_of(t, ctx.spec)}")
    out += [f"    var state: ScreenState<{state_type}> = .loading", "    var actionError: AppError?"]
    params = "".join(f", {a}: {type_of(t, ctx.spec)}" for a, t in ctx.page["args"].items())
    out += ["", f"    init(services: AppServices{params}) {{", "        self.services = services"]
    out += [f"        self.{a} = {a}" for a in ctx.page["args"]]
    out.append("    }")
    return out


def fetch_call(ctx, ep):
    args = []
    for p in path_params(ep["path"]):
        v = p if p in ctx.page["args"] else '""'
        args.append(f'{p}: "\\({v})"' if v != '""' else f"{p}: {v}")
    from gen_common import endpoint_model
    return f"try await services.{repo_prop(endpoint_model(ep, ctx.spec))}.{ep['id']}({', '.join(args)})"


def gen_list_page(ctx):
    spec, page = ctx.spec, ctx.page
    d = ctx.data
    model = d["model"]
    comp = spec["components"][d["component"]]
    prop = repo_prop(model)
    out = ["import SwiftUI", "import Core", ""]
    out += model_header(ctx, f"[{model}]")
    ep = d["endpoint"]
    cache = f'cachedList("{ios_list_name(ep, ctx.page["args"])}")' if ep and ep["method"] == "GET" else "cachedAll()"
    out += ["    var query = \"\"", "", "    func load() async {", f"        let cached = services.{prop}.{cache}",
            "        if !cached.isEmpty {", "            state = .data(cached)", "        }"]
    ep = d["endpoint"]
    if ep:
        out += ["        do {", f"            let items = {fetch_call(ctx, ep)}", "            state = items.isEmpty ? .empty : .data(items)",
                "        } catch {", "            if state.value == nil {", "                state = .error(error as? AppError ?? .unknown)", "            }", "        }"]
    else:
        out += ["        state = cached.isEmpty ? .empty : .data(cached)"]
    out.append("    }")
    search = next((e for e in page["elements"] if e["type"] == "search"), None)
    strings = [display(spec, model, f["bind"], "item") for f in comp["fields"]
               if bind_steps(spec, model, f["bind"])[-1]["base"] == "String" and not bind_steps(spec, model, f["bind"])[-1]["list"]]
    out += ["", f"    func visible(_ items: [{model}]) -> [{model}] {{"]
    if search and strings:
        out += ["        let text = query.trimmingCharacters(in: .whitespaces)", "        guard !text.isEmpty else { return items }",
                "        return items.filter { item in", f"            [{', '.join(strings)}].contains {{ $0.localizedCaseInsensitiveContains(text) }}",
                "        }"]
    else:
        out.append("        items")
    out.append("    }")
    for e in ctx.actions:
        out.append("")
        out += action_method(ctx, e)
    out += ["}", ""]
    out += view_header(ctx, True)
    resolve = lambda p: ctx.resolve(p, None)
    title = title_of(ctx)
    tap = comp.get("tap")
    row = [f"{d['component']}(item: item)"]
    if tap is not None:
        args = {a: f"item.{a}" for a, _ in tap_args(spec, tap, model)}
        nav = f"router.push({route_expr(spec, tap, args)})"
        row = [f"Button {{ {nav} }} label: {{", f"    {d['component']}(item: item)", "}", "    .buttonStyle(.plain)"]
    row.append(f'    .accessibilityIdentifier("{test_id(page, "row")}")')
    ident = "" if has_id(spec, model) else ", id: \\.self"
    empty = page.get("empty")
    if empty:
        act = empty.get("action")
        if act:
            link = next((e["link"] for e in page["elements"] if e.get("link", {}).get("to") == act), {"to": act, "kind": "push"})
            src = next((e for e in page["elements"] if e.get("link", {}).get("to") == act), None)
            at = src.get("text") if src and src.get("text") and len(src.get("text")) > 1 else pages_by_n(spec)[act]["name"]
            empty_view = f"EmptyStateView(text: {lit(empty['text'])}, actionTitle: {lit(at)}, action: {{ {nav_stmt(spec, link, resolve)} }})"
        else:
            empty_view = f"EmptyStateView(text: {lit(empty['text'])})"
    else:
        empty_view = 'EmptyStateView(text: "Nothing here yet")'
    body = ["    var body: some View {", "        Group {", "            if let model {", "                Group { switch model.state {",
            "                case .loading:", "                    LoadingView()", "                case .empty:", f"                    {empty_view}",
            "                case .error(let error):", "                    ErrorStateView(error: error) { Task { await model.load() } }",
            "                case .data(let items):", f"                    List(model.visible(items){ident}) {{ item in"]
    body += indent(row, 24)
    body += ["                    }", "                    .listStyle(.plain)", "                } }"]
    if search:
        body.append(f"                .searchable(text: Bindable(model).query, prompt: Text({text_key(search, 'Search')}))")
    body += indent(error_alert(ctx), 16)
    body += ["            } else {", "                LoadingView()", "            }", "        }"]
    if title:
        body.append(f"        .navigationTitle(Text({text_key(title, page['name'])}))")
    else:
        body.append(f"        .navigationTitle(Text({lit(page['name'])}))")
    body += indent(toolbar(ctx, resolve), 8)
    body += indent(confirms(ctx, resolve), 8)
    body += ["        .task {", "            if model == nil {", f"                model = {model_init(ctx)}", "            }",
             "            await model?.load()", "        }", "    }", "}"]
    return "\n".join(out + body) + "\n"


def gen_detail_page(ctx):
    spec, page = ctx.spec, ctx.page
    model = ctx.model
    ep = ctx.data.get("endpoint")
    lists = detail_lists(page, spec)
    out = ["import SwiftUI", "import Core", ""]
    out += model_header(ctx, model)
    for e, _, comp in lists:
        out.insert(out.index("    var actionError: AppError?"), f"    var rows{e['id']}: [{comp['model']}] = []")
    out += ["", "    func load() async {"]
    key_arg = next((a for a in page["args"] if a == "id"), None) or (next(iter(page["args"]), None))
    if has_id(spec, model) and key_arg:
        out += [f'        if state.value == nil, let cached = services.{repo_prop(model)}.cached(key: "\\({key_arg})") {{',
                "            state = .data(cached)", "        }"]
    ri = returns_info(ep, spec) if ep else None
    if ri and ri["base"] == model and not ri["list"]:
        out += ["        do {", f"            state = .data({fetch_call(ctx, ep)})", "        } catch {", "            if state.value == nil {",
                "                state = .error(error as? AppError ?? .unknown)", "            }", "        }"]
    else:
        out += ["        if state.value == nil {", "            state = .empty", "        }"]
    out += [f"        rows{e['id']} = (try? {fetch_call(ctx, ep2).replace('try await', 'await', 1)}) ?? []" for e, ep2, _ in lists]
    out.append("    }")
    for e in ctx.actions:
        out.append("")
        out += action_method(ctx, e)
    out += ["}", ""]
    out += view_header(ctx, True)
    resolve = lambda p: ctx.resolve(p, "item")
    title = title_of(ctx)
    content = []
    rows = {e["id"]: comp for e, _, comp in lists}
    for e in page["elements"]:
        comp = rows.get(e["id"])
        if comp is None:
            content += element_view(ctx, e, "item", None, None)
            continue
        ident = "" if has_id(spec, comp["model"]) else ", id: \\.self"
        card = [f"{e['of']}(item: row)"]
        if comp.get("tap") is not None:
            args = {a: f"row.{a}" for a, _ in tap_args(spec, comp["tap"], comp["model"])}
            card = [f"Button {{ router.push({route_expr(spec, comp['tap'], args)}) }} label: {{", f"    {e['of']}(item: row)", "}", "    .buttonStyle(.plain)"]
        content += [f"ForEach(model.rows{e['id']}{ident}) {{ row in"] + indent(card, 4) + ["}"]
    data_view = ["ScrollView {", "    VStack(alignment: .leading, spacing: 12) {"] + indent(content, 8) + [
        "    }", "    .frame(maxWidth: .infinity, alignment: .leading)", "    .padding()", "}"]
    if title and title.get("bind"):
        data_view.append(f".navigationTitle(Text(verbatim: {display(spec, model, title['bind'], 'item')}))")
    data_view += toolbar(ctx, resolve)
    data_view += confirms(ctx, resolve)
    body = ["    var body: some View {", "        Group {", "            if let model {", "                Group { switch model.state {",
            "                case .loading:", "                    LoadingView()", "                case .empty:",
            '                    EmptyStateView(text: "Not found")', "                case .error(let error):",
            "                    ErrorStateView(error: error) { Task { await model.load() } }", "                case .data(let item):"]
    body += indent(data_view, 20)
    body += ["                } }"]
    body += indent(error_alert(ctx), 16)
    body += ["            } else {", "                LoadingView()", "            }", "        }"]
    if title and not title.get("bind"):
        body.append(f"        .navigationTitle(Text({text_key(title, page['name'])}))")
    body += ["        .navigationBarTitleDisplayMode(.inline)", "        .task {", "            if model == nil {", f"                model = {model_init(ctx)}",
             "            }", "            await model?.load()", "        }", "    }", "}"]
    return "\n".join(out + body) + "\n"


def gen_form_page(ctx):
    spec, page = ctx.spec, ctx.page
    model = ctx.model
    ep = ctx.data.get("endpoint")
    out = ["import SwiftUI", "import Core", ""]
    out += model_header(ctx, model)
    out.insert(out.index("    var actionError: AppError?"), f"    var draft = {model}.blank()")
    out += ["", "    func load() async {", "        guard state.value == nil else { return }"]
    ri = returns_info(ep, spec) if ep else None
    if ri and ri["base"] == model and not ri["list"]:
        out += ["        do {", f"            let value = {fetch_call(ctx, ep)}", "            draft = value", "            state = .data(value)",
                "        } catch {", "            state = .error(error as? AppError ?? .unknown)", "        }"]
    else:
        fields = spec["models"][model]
        out += [f"        draft.{a} = {a}" for a, t in page["args"].items() if a in fields and fields[a]["type"] == t]
        out += ["        state = .data(draft)"]
    out.append("    }")
    for e in ctx.actions:
        out.append("")
        out += action_method(ctx, e)
    out += ["}", ""]
    out += view_header(ctx, True)
    resolve = lambda p: ctx.resolve(p, "model.draft")
    title = title_of(ctx)
    content = []
    for e in page["elements"]:
        v = element_view(ctx, e, "model.draft", "Bindable(model).draft", None)
        if e["type"] in ("button", "confirm"):
            v = ["Section {"] + indent(v, 4) + ["}"]
        content += v
    body = ["    var body: some View {", "        Group {", "            if let model {", "                Group { switch model.state {",
            "                case .loading:", "                    LoadingView()", "                case .empty:",
            '                    EmptyStateView(text: "Not found")', "                case .error(let error):",
            "                    ErrorStateView(error: error) { Task { await model.load() } }", "                case .data:",
            "                    Form {"]
    body += indent(content, 24)
    body += ["                    }"]
    body += indent(toolbar(ctx, resolve), 20)
    body += indent(confirms(ctx, resolve), 20)
    body += ["                } }"]
    body += indent(error_alert(ctx), 16)
    body += ["            } else {", "                LoadingView()", "            }", "        }",
             f"        .navigationTitle(Text({text_key(title, page['name']) if title and not title.get('bind') else lit(page['name'])}))",
             "        .navigationBarTitleDisplayMode(.inline)", "        .task {", "            if model == nil {", f"                model = {model_init(ctx)}",
             "            }", "            await model?.load()", "        }", "    }", "}"]
    return "\n".join(out + body) + "\n"


def gen_settings_page(ctx):
    spec, page = ctx.spec, ctx.page
    name = page_type(page)
    ctx.actions = []
    out = ["import SwiftUI", "", f"struct {name}View: View {{", "    @Environment(Router.self) private var router"]
    for e in page["elements"]:
        if e["type"] == "toggle":
            out.append(f'    @AppStorage("setting.{page["n"]}.{e["id"]}") private var setting{e["id"]} = false')
        if e["type"] == "confirm":
            out.append(f"    @State private var show{e['id']} = false")
    for a, t in page["args"].items():
        out.append(f"    let {a}: {type_of(t, spec)}")
    if page["args"]:
        params = ", ".join(f"{a}: {type_of(t, spec)}" for a, t in page["args"].items())
        out += ["", f"    init({params}) {{"] + [f"        self.{a} = {a}" for a in page["args"]] + ["    }"]
    resolve = lambda p: ctx.resolve(p, None)
    sections = [[None, []]]
    for e in page["elements"]:
        if e["type"] == "section":
            sections.append([e, []])
        else:
            sections[-1][1].append(e)
    content = []
    for head, els in sections:
        rows = []
        for e in els:
            rows += element_view(ctx, e, None, None, "setting")
        if not rows:
            continue
        if head:
            content += ["Section {"] + indent(rows, 4) + ["} header: {", f"    Text({text_key(head)})", "}"]
        else:
            content += ["Section {"] + indent(rows, 4) + ["}"]
    title = title_of(ctx)
    if gen_auth.enabled(spec):
        out.insert(4, "    @Environment(AppServices.self) private var services")
        content += ["Section {", "    if services.auth.guest {", '        Button("Sign in") { services.auth.showLogin() }', "    } else {",
                    '        Button("Sign out", role: .destructive) { services.auth.signOut() }', "    }", "}"]
    out += ["", "    var body: some View {", "        Form {"] + indent(content, 12) + ["        }",
            f"        .navigationTitle(Text({text_key(title, page['name']) if title else lit(page['name'])}))"]
    out += indent(toolbar(ctx, resolve), 8)
    out += indent(confirms(ctx, resolve), 8)
    out += ["    }", "}"]
    return "\n".join(out) + "\n"


def custom_stub(spec, page):
    name = page_type(page)
    out = ["import SwiftUI", "", f"struct {name}View: View {{"]
    for a, t in page["args"].items():
        out.append(f"    let {a}: {type_of(t, spec)}")
    title = next((e for e in page["elements"] if e["type"] == "title" and e.get("text")), None)
    text = lit(title["text"] if title else page["name"])
    out += ["", "    var body: some View {", f"        Text({text})", f"            .navigationTitle(Text({text}))", "    }", "}"]
    return "\n".join(out) + "\n"


def scene(name, text):
    folder = f"Scenes/{name}/"
    m = re.search(r"^@MainActor\n@Observable\nfinal class \w+ViewModel \{.*?^\}\n", text, re.S | re.M)
    if not m:
        return {folder + f"{name}View.swift": text}
    vm = "import Foundation\nimport Observation\n\n" + m.group(0)
    view = (text[:m.start()] + text[m.end():]).replace("\n\n\n", "\n\n")
    parts = re.split(r'("(?:[^"\\\n]|\\.)*")', view)
    view = "".join(x if i % 2 else re.sub(r"\bmodel\b", "viewModel", x) for i, x in enumerate(parts))
    return {folder + f"{name}ViewModel.swift": vm, folder + f"{name}View.swift": view}


def generate(spec, target):
    gen = {}
    import gen_ios_features
    if spec["enums"]:
        gen["EnumLabels.swift"] = "import Foundation\nimport Core\n" + "".join(
            f"\nextension {name} {{\n    var label: String {{\n        switch self {{\n"
            + "".join(f"        case .{esc(v)}: String(localized: {lit(enum_label(v, name))})\n" for v in vals)
            + "        }\n    }\n}\n" for name, vals in spec["enums"].items())
    gen["ApiConfig.swift"] = gen_api(spec)
    gen.update(gen_mock(spec))
    gen["App/AppContainer.swift"] = gen_ios_features.container()
    gen["App/AppServices.swift"] = gen_ios_features.services(spec)
    gen["Routes.swift"] = gen_routes(spec)
    gen["AppRoot.swift"] = gen_root(spec)
    gen["StateViews.swift"] = gen_state_views()
    gen["DebugLaunch.swift"] = gen_langcheck.ios_debug(spec)
    gen["Components.swift"] = gen_components(spec)
    once = {}
    for page in spec["pages"]:
        ctx = PageCtx(spec, page)
        name = page_type(page)
        k = page["kind"]
        if k == "list" and ctx.data:
            gen.update(scene(name, gen_list_page(ctx)))
        elif k == "detail" and ctx.model:
            gen.update(scene(name, gen_detail_page(ctx)))
        elif k == "form" and ctx.model:
            gen.update(scene(name, gen_form_page(ctx)))
        elif k == "settings":
            gen.update(scene(name, gen_settings_page(ctx)))
        elif k in ("login", "register", "forgot"):
            continue
        else:
            once[f"{target}/Features/{name}View.swift"] = custom_stub(spec, page)
    for m in spec["models"]:
        once[f"{target}/Extras/{m}+Extras.swift"] = f"import Foundation\n\nextension {m} {{\n}}\n"
    files = {f"{target}/Generated/{k}": v for k, v in gen.items()}
    af, ao = gen_auth.ios_files(spec, target, lambda p: "Route" + route_expr(spec, p["n"], {}))
    files.update(af)
    for k, v in list(gen_ios_core.files(spec).items()) + list(gen_ios_features.files(spec).items()):
        files[f"{target}/Core/" + k.split("Core/Sources/Core/", 1)[-1]] = PUBLIC.sub("", v)
    once.update(ao)
    gen_l10n.ios(spec, files, target)
    keys = i18n.swift_keys([v for k, v in list(files.items()) + list(once.items()) if k.endswith(".swift") and not k.startswith(f"{target}/Core/")])
    files[f"{target}/Generated/Localizable.xcstrings"], missing = i18n.ios_xcstrings(spec, keys, gen_l10n.LAST_KEYS)
    i18n.record("ios", missing)
    files.update(gen_tests.ios_files(spec, target))
    for group in (files, once):
        for k, v in group.items():
            if k.endswith(".swift"):
                group[k] = IMPORT_CORE.sub("", v)
    return files, once
