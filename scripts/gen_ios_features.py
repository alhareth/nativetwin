from gen_common import field_info, has_id, kind, path_params, repo_name, repo_prop, repositories, returns_info, split_type
from gen_ios import (blank_expr, domain_type, dto_type, esc, ios_list_name, lit, response_type, swift_path, to_domain_expr, to_dto_expr,
                     type_of)

CORE = "Core/Sources/Core"

DECODE = '''import Foundation

public enum Decode {
    public static func require<T>(_ value: T?) throws -> T {
        guard let value else { throw AppError.decoding }
        return value
    }

    public static func dateOrNil(_ text: String) -> Date? {
        if let date = try? Date(text, strategy: .iso8601) { return date }
        return try? Date(text, strategy: Date.ISO8601FormatStyle(includingFractionalSeconds: true))
    }

    public static func date(_ text: String) throws -> Date {
        guard let date = dateOrNil(text) else { throw AppError.decoding }
        return date
    }

    public static func url(_ text: String) throws -> URL {
        guard let url = URL(string: text) else { throw AppError.decoding }
        return url
    }

    public static func uuid(_ text: String) throws -> UUID {
        guard let uuid = UUID(uuidString: text) else { throw AppError.decoding }
        return uuid
    }

    public static func enumValue<E: RawRepresentable>(_ type: E.Type, _ text: String) throws -> E where E.RawValue == String {
        guard let value = E(rawValue: text) else { throw AppError.decoding }
        return value
    }
}

public enum Encode {
    public static func date(_ date: Date) -> String {
        date.formatted(.iso8601)
    }
}
'''

STORE = '''import Foundation
import SwiftData

@Model
public final class CachedRecord {
    public var collection: String
    public var key: String
    public var position: Int
    public var payload: Data

    public init(collection: String, key: String, position: Int, payload: Data) {
        self.collection = collection
        self.key = key
        self.position = position
        self.payload = payload
    }
}

@MainActor
public final class LocalStore {
    private let context: ModelContext

    public init(container: ModelContainer) {
        context = container.mainContext
    }

    private func records(_ collection: String) -> [CachedRecord] {
        let descriptor = FetchDescriptor<CachedRecord>(
            predicate: #Predicate { $0.collection == collection },
            sortBy: [SortDescriptor(\\.position)]
        )
        return (try? context.fetch(descriptor)) ?? []
    }

    public func all(_ collection: String) -> [Data] {
        records(collection).map(\\.payload)
    }

    public func get(_ collection: String, key: String) -> Data? {
        records(collection).first { $0.key == key }?.payload
    }

    public func replaceAll(_ collection: String, items: [(String, Data)]) {
        records(collection).forEach { context.delete($0) }
        for (index, item) in items.enumerated() {
            context.insert(CachedRecord(collection: collection, key: item.0, position: index, payload: item.1))
        }
        try? context.save()
    }

    public func upsert(_ collection: String, key: String, data: Data) {
        let existing = records(collection)
        if let record = existing.first(where: { $0.key == key }) {
            record.payload = data
        } else {
            context.insert(CachedRecord(collection: collection, key: key, position: existing.count, payload: data))
        }
        try? context.save()
    }

    public func removeEverywhere(_ collection: String, key: String) {
        let descriptor = FetchDescriptor<CachedRecord>(predicate: #Predicate { $0.key == key })
        let prefix = collection + "."
        ((try? context.fetch(descriptor)) ?? [])
            .filter { $0.collection == collection || $0.collection.hasPrefix(prefix) }
            .forEach { context.delete($0) }
        try? context.save()
    }

    public func clearAll() {
        try? context.delete(model: CachedRecord.self)
        try? context.save()
    }
}
'''


def combined(model):
    return repo_name(model).removesuffix("Repository") + "CombinedRepository"


def folder(model):
    return model or "General"


def _init(fields, types):
    params = []
    for f, t in zip(fields, types):
        params.append(f"{esc(f['name'])}: {t}" + (" = nil" if t.endswith("?") else ""))
    out = [f"    public init({', '.join(params)}) {{"]
    out += [f"        self.{esc(f['name'])} = {esc(f['name'])}" for f in fields]
    return out + ["    }"]


def enums_file(spec):
    out = ["import Foundation", ""]
    for name, vals in spec["enums"].items():
        out.append(f"public enum {name}: String, CaseIterable, Hashable, Sendable {{")
        out += [f"    case {esc(v)}" for v in vals]
        out += ["}", ""]
    return "\n".join(out).rstrip() + "\n"


def model_file(spec, m):
    fs = field_info(spec, m)
    types = [domain_type(f) for f in fs]
    conf = "Hashable, Sendable" + (", Identifiable" if has_id(spec, m) else "")
    out = ["import Foundation", "", f"public struct {m}: {conf} {{"]
    out += [f"    public var {esc(f['name'])}: {t}" for f, t in zip(fs, types)]
    out += [""] + _init(fs, types)
    out += ["", f"    public static func blank() -> {m} {{", f"        {m}("]
    out.append(",\n".join(f"            {f['name']}: {blank_expr(f, spec)}" for f in fs))
    out += ["        )", "    }", "}"]
    return "\n".join(out) + "\n"


def dto_file(spec, m):
    fs = field_info(spec, m)
    types = [dto_type(f) for f in fs]
    out = ["import Foundation", "", f"public struct {m}DTO: Codable, Sendable {{"]
    out += [f"    public var {esc(f['name'])}: {t}" for f, t in zip(fs, types)]
    out += [""] + _init(fs, types) + ["}"]
    return "\n".join(out) + "\n"


def mapper_file(spec, m):
    fs = field_info(spec, m)
    out = ["import Foundation", "", f"extension {m}DTO {{", f"    public func toDomain() throws -> {m} {{", f"        {m}("]
    out.append(",\n".join(f"            {f['name']}: {to_domain_expr(f)}" for f in fs))
    out += ["        )", "    }", "}", "", f"extension {m} {{", f"    public func toDTO() -> {m}DTO {{", f"        {m}DTO("]
    out.append(",\n".join(f"            {f['name']}: {to_dto_expr(f)}" for f in fs))
    out += ["        )", "    }", "}"]
    return "\n".join(out) + "\n"


def _remote_sig(spec, ep):
    params = [f"{p}: String" for p in path_params(ep["path"])]
    if ep.get("body"):
        params.append(f"body: {type_of(ep['body'], spec, dto=True)}")
    ret = "" if not ep.get("returns") else f" -> {response_type(ep, spec)}"
    return f"func {ep['id']}({', '.join(params)}) async throws{ret}"


def endpoint_file(spec, model, eps):
    name = f"{folder(model)}EndPoint"
    out = ["import Foundation", "", f"enum {name} {{"]
    for ep in eps:
        params = [f"{p}: String" for p in path_params(ep["path"])]
        if ep.get("body"):
            params.append(f"body: {type_of(ep['body'], spec, dto=True)}")
        body = "try? JSONEncoder().encode(body)" if ep.get("body") else "nil"
        out += [f"    static func {ep['id']}({', '.join(params)}) -> Request<{response_type(ep, spec)}> {{",
                f'        Request(method: "{ep["method"]}", path: "{swift_path(ep["path"])}", body: {body})', "    }", ""]
    if out[-1] == "":
        out.pop()
    out.append("}")
    return "\n".join(out) + "\n"


def remote_files(spec, model, eps):
    f = folder(model)
    proto = ["import Foundation", "", f"public protocol {f}RemoteDataSourceProtocol: Sendable {{"]
    proto += [f"    {_remote_sig(spec, ep)}" for ep in eps] + ["}"]
    impl = ["import Foundation", "", f"public final class {f}RemoteDataSource: {f}RemoteDataSourceProtocol {{", "    private let api: ApiClient", "",
            "    public init(api: ApiClient) {", "        self.api = api", "    }"]
    for ep in eps:
        args = [f"{p}: {p}" for p in path_params(ep["path"])] + (["body: body"] if ep.get("body") else [])
        call = f"try await api.send({f}EndPoint.{ep['id']}({', '.join(args)}))"
        impl += ["", f"    public {_remote_sig(spec, ep)} {{", f"        {call if ep.get('returns') else '_ = ' + call}", "    }"]
    impl.append("}")
    return "\n".join(proto) + "\n", "\n".join(impl) + "\n"


def local_files(spec, m):
    keyed = has_id(spec, m)
    sigs = [f"func all() -> [{m}]", f"func list(_ name: String) -> [{m}]", f"func replaceList(_ name: String, with dtos: [{m}DTO])"]
    if keyed:
        sigs += [f"func get(key: String) -> {m}?", f"func upsert(_ dto: {m}DTO)", "func remove(key: String)"]
    proto = ["import Foundation", "", "@MainActor", f"public protocol {m}LocalDataSourceProtocol: AnyObject {{"] + [f"    {s}" for s in sigs] + ["}"]
    key = '"\\(dto.id ?? "")"' if keyed else '"\\(index)"'
    impl = ["import Foundation", "", "@MainActor", f"public final class {m}LocalDataSource: {m}LocalDataSourceProtocol {{",
            "    private let store: LocalStore", f'    private let collection = "{m}"', "",
            "    public init(store: LocalStore) {", "        self.store = store", "    }", "",
            f"    private func decode(_ data: Data) -> {m}? {{",
            f"        (try? JSONDecoder().decode({m}DTO.self, from: data)).flatMap {{ try? $0.toDomain() }}", "    }", "",
            f"    private func encode(_ dto: {m}DTO) -> Data? {{", "        try? JSONEncoder().encode(dto)", "    }", "",
            f"    public func all() -> [{m}] {{", "        store.all(collection).compactMap(decode)", "    }", "",
            f"    public func list(_ name: String) -> [{m}] {{", '        store.all("\\(collection).\\(name)").compactMap(decode)', "    }", "",
            f"    public func replaceList(_ name: String, with dtos: [{m}DTO]) {{",
            "        let rows = dtos.enumerated().compactMap { index, dto in", f"            encode(dto).map {{ ({key}, $0) }}", "        }",
            '        store.replaceAll("\\(collection).\\(name)", items: rows)']
    if keyed:
        impl += ["        rows.forEach { store.upsert(collection, key: $0.0, data: $0.1) }", "    }", "",
                 f"    public func get(key: String) -> {m}? {{", "        store.get(collection, key: key).flatMap(decode)", "    }", "",
                 f"    public func upsert(_ dto: {m}DTO) {{",
                 "        guard let id = dto.id, let data = encode(dto) else { return }",
                 '        store.upsert(collection, key: "\\(id)", data: data)', "    }", "",
                 "    public func remove(key: String) {", "        store.removeEverywhere(collection, key: key)"]
    impl += ["    }", "}"]
    return "\n".join(proto) + "\n", "\n".join(impl) + "\n"


def _repo_params(spec, ep):
    params = [f"{p}: String" for p in path_params(ep["path"])]
    args = [f"{p}: {p}" for p in path_params(ep["path"])]
    if ep.get("body"):
        is_list, base = split_type(ep["body"])
        if kind(base, spec) == "model":
            params.append(f"body: {type_of(ep['body'], spec)}")
            args.append("body: body.map { $0.toDTO() }" if is_list else "body: body.toDTO()")
        else:
            params.append(f"body: {type_of(ep['body'], spec, dto=True)}")
            args.append("body: body")
    return params, args


def _repo_sig(spec, ep, model):
    params, _ = _repo_params(spec, ep)
    r = returns_info(ep, spec)
    head = f"func {ep['id']}({', '.join(params)}) async throws"
    if not r:
        return head
    if r["kind"] == "model":
        return head + f" -> {'[' + r['base'] + ']' if r['list'] else r['base']}"
    return head + f" -> {type_of(ep['returns'], spec, dto=True)}"


def _repo_body(spec, ep, model):
    _, args = _repo_params(spec, ep)
    call = f"try await remote.{ep['id']}({', '.join(args)})"
    r = returns_info(ep, spec)
    keyed = model and has_id(spec, model)
    if not r:
        body = [call]
        if keyed and ep["method"] == "DELETE" and "id" in path_params(ep["path"]):
            body.append("local.remove(key: id)")
        return body
    if r["kind"] == "model" and r["base"] == model:
        if r["list"]:
            lines = [f"let dtos = {call}"]
            if ep["method"] == "GET":
                lines.append(f'local.replaceList("{ios_list_name(ep)}", with: dtos)')
            elif keyed:
                lines.append("dtos.forEach { local.upsert($0) }")
            return lines + ["return dtos.compactMap { try? $0.toDomain() }"]
        lines = [f"let dto = {call}", "let value = try dto.toDomain()"]
        if keyed:
            lines.append("local.upsert(dto)")
        return lines + ["return value"]
    if r["kind"] == "model":
        conv = "dtos.compactMap { try? $0.toDomain() }" if r["list"] else "try dtos.toDomain()"
        return [f"let dtos = {call}", f"return {conv}"]
    return [f"return {call}"]


def repo_files(spec, model, eps):
    f = folder(model)
    name = repo_name(model)
    sigs = []
    if model:
        sigs += [f"func cachedAll() -> [{model}]", f"func cachedList(_ name: String) -> [{model}]"]
        if has_id(spec, model):
            sigs.append(f"func cached(key: String) -> {model}?")
    sigs += [_repo_sig(spec, ep, model) for ep in eps]
    proto = ["import Foundation", "", "@MainActor", f"public protocol {name}Protocol: AnyObject {{"] + [f"    {s}" for s in sigs] + ["}"]
    impl = ["import Foundation", "", "@MainActor", f"public final class {combined(model)}: {name}Protocol {{", f"    private let remote: {f}RemoteDataSourceProtocol"]
    if model:
        impl.append(f"    private let local: {model}LocalDataSourceProtocol")
    init = [f"remote: {f}RemoteDataSourceProtocol"] + ([f"local: {model}LocalDataSourceProtocol"] if model else [])
    impl += ["", f"    public init({', '.join(init)}) {{", "        self.remote = remote"] + (["        self.local = local"] if model else []) + ["    }"]
    if model:
        impl += ["", f"    public func cachedAll() -> [{model}] {{", "        local.all()", "    }", "",
                 f"    public func cachedList(_ name: String) -> [{model}] {{", "        local.list(name)", "    }"]
        if has_id(spec, model):
            impl += ["", f"    public func cached(key: String) -> {model}? {{", "        local.get(key: key)", "    }"]
    for ep in eps:
        impl += ["", f"    public {_repo_sig(spec, ep, model)} {{"] + [f"        {x}" for x in _repo_body(spec, ep, model)] + ["    }"]
    impl.append("}")
    return "\n".join(proto) + "\n", "\n".join(impl) + "\n"


def groups(spec):
    repos = repositories(spec)
    for m in spec["models"]:
        repos.setdefault(m, [])
    return repos


def files(spec):
    out = {"Common/Decode.swift": DECODE, "Storage/LocalStore.swift": STORE}
    if spec["enums"]:
        out["Common/Enums.swift"] = enums_file(spec)
    for m in spec["models"]:
        out[f"{m}/Models/{m}.swift"] = model_file(spec, m)
        out[f"{m}/Models/{m}DTO.swift"] = dto_file(spec, m)
        out[f"{m}/Mappers/{m}Mapper.swift"] = mapper_file(spec, m)
        p, i = local_files(spec, m)
        out[f"{m}/Local/{m}LocalDataSourceProtocol.swift"] = p
        out[f"{m}/Local/{m}LocalDataSource.swift"] = i
    for model, eps in groups(spec).items():
        f = folder(model)
        if eps:
            out[f"{f}/Remote/{f}EndPoint.swift"] = endpoint_file(spec, model, eps)
        p, i = remote_files(spec, model, eps)
        out[f"{f}/Remote/{f}RemoteDataSourceProtocol.swift"] = p
        out[f"{f}/Remote/{f}RemoteDataSource.swift"] = i
        p, i = repo_files(spec, model, eps)
        out[f"{f}/Repository/{repo_name(model)}Protocol.swift"] = p
        out[f"{f}/Repository/{combined(model)}.swift"] = i
    return {f"{CORE}/{k}": v for k, v in out.items()}


def services(spec):
    props = [(repo_prop(m), repo_name(m), m) for m in groups(spec)]
    out = ["import Foundation", "import Observation", "import SwiftData", "import Core", "", "@MainActor", "@Observable", "final class AppServices {"]
    out += [f"    let {p}: any {n}Protocol" for p, n, _ in props]
    out += ["    let auth: UserSession", "", "    init(container: ModelContainer) {",
            "        let store = LocalStore(container: container)",
            f"        let tokens = TokenStore(service: {lit(spec['app']['id'])})",
            "        let authApi = ApiClient(baseURL: ApiConfig.baseURL, tokens: tokens, protocolClasses: ApiConfig.protocolClasses)",
            "        let authRepository = AuthCombinedRepository(remote: AuthRemoteDataSource(api: authApi), local: AuthLocalDataSource(tokens: tokens))",
            "        let api = ApiClient(baseURL: ApiConfig.baseURL, tokens: tokens, protocolClasses: ApiConfig.protocolClasses, refresh: { await authRepository.refresh() })",
            "        auth = UserSession(repository: authRepository, store: store)"]
    for p, _, m in props:
        local = f", local: {m}LocalDataSource(store: store)" if m else ""
        out.append(f"        {p} = {combined(m)}(remote: {folder(m)}RemoteDataSource(api: api){local})")
    out += ["    }", "}"]
    return "\n".join(out) + "\n"


def container():
    return "\n".join(["import Foundation", "import SwiftData", "import Core", "", "@MainActor", "enum AppContainer {",
                      "    static let shared: ModelContainer = {", "        if let container = try? ModelContainer(for: CachedRecord.self) {",
                      "            return container", "        }", "        let memory = ModelConfiguration(isStoredInMemoryOnly: true)",
                      "        return try! ModelContainer(for: CachedRecord.self, configurations: memory)", "    }()", "}"]) + "\n"
