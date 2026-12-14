from gen_auth import PATHS

CORE = "Core/Sources/Core"

REQUEST = '''import Foundation

public struct Request<Response: Decodable & Sendable>: Sendable {
    public let method: String
    public let path: String
    public let body: Data?

    public init(method: String, path: String, body: Data? = nil) {
        self.method = method
        self.path = path
        self.body = body
    }
}

public struct EmptyResponse: Decodable, Sendable {
    public init() {}
}

public enum Path {
    public static func encode(_ value: String) -> String {
        var allowed = CharacterSet.urlPathAllowed
        allowed.remove(charactersIn: "/")
        return value.addingPercentEncoding(withAllowedCharacters: allowed) ?? value
    }
}
'''

TOKEN_STORE = '''import Foundation
import Security

public struct TokenStore: Sendable {
    public let service: String

    public init(service: String) {
        self.service = service
    }

    public var accessToken: String? { read("accessToken") }
    public var refreshToken: String? { read("refreshToken") }

    public func save(access: String?, refresh: String?) {
        write("accessToken", access)
        write("refreshToken", refresh)
    }

    public func clear() {
        save(access: nil, refresh: nil)
    }

    private func query(_ account: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: account]
    }

    private func read(_ account: String) -> String? {
        var q = query(account)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &result) == errSecSuccess, let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private func write(_ account: String, _ value: String?) {
        SecItemDelete(query(account) as CFDictionary)
        guard let value else { return }
        var q = query(account)
        q[kSecValueData as String] = Data(value.utf8)
        q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        SecItemAdd(q as CFDictionary, nil)
    }
}
'''

API_CLIENT = '''import Foundation

extension Notification.Name {
    public static let sessionExpired = Notification.Name("sessionExpired")
}

public final class ApiClient: Sendable {
    public let tokens: TokenStore
    private let baseURL: String
    private let session: URLSession
    private let refresh: (@Sendable () async -> Bool)?

    public init(baseURL: String, tokens: TokenStore, protocolClasses: [AnyClass] = [], refresh: (@Sendable () async -> Bool)? = nil) {
        self.baseURL = baseURL
        self.tokens = tokens
        self.refresh = refresh
        let configuration = URLSessionConfiguration.default
        if !protocolClasses.isEmpty {
            configuration.protocolClasses = protocolClasses
        }
        session = URLSession(configuration: configuration)
    }

    public func send<R>(_ request: Request<R>) async throws -> R {
        do {
            return try await perform(request, allowRefresh: true)
        } catch let error as AppError {
            throw error
        } catch is DecodingError {
            throw AppError.decoding
        } catch let error as URLError {
            switch error.code {
            case .notConnectedToInternet, .networkConnectionLost, .dataNotAllowed, .timedOut, .cannotConnectToHost:
                throw AppError.noInternet
            default:
                throw AppError.unknown
            }
        } catch {
            throw AppError.unknown
        }
    }

    private func perform<R>(_ request: Request<R>, allowRefresh: Bool) async throws -> R {
        guard let url = URL(string: baseURL + request.path) else { throw AppError.unknown }
        var urlRequest = URLRequest(url: url)
        urlRequest.httpMethod = request.method
        urlRequest.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body = request.body {
            urlRequest.httpBody = body
            urlRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
AUTH_HEADER        let (data, response) = try await session.data(for: urlRequest)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        switch status {
        case 200..<300:
            if R.self == EmptyResponse.self, let empty = EmptyResponse() as? R {
                return empty
            }
            return try JSONDecoder().decode(R.self, from: data)
        case 401:
            if allowRefresh, tokens.refreshToken != nil, let refresh, await refresh() {
                return try await perform(request, allowRefresh: false)
            }
            tokens.clear()
            NotificationCenter.default.post(name: .sessionExpired, object: nil)
            throw AppError.unauthorized
        case 404:
            throw AppError.notFound
        default:
            throw AppError.server(status)
        }
    }
}
'''

AUTH_HEADER = '''        if let token = tokens.accessToken {
            urlRequest.setValue("Bearer \\(token)", forHTTPHeaderField: "Authorization")
        }
'''

AUTH_MODELS = '''import Foundation

public struct AuthTokens: Codable, Sendable {
    public let accessToken: String
    public let refreshToken: String?
}

public struct LoginRequest: Encodable, Sendable {
    public let email: String
    public let password: String

    public init(email: String, password: String) {
        self.email = email
        self.password = password
    }
}

public struct RegisterRequest: Encodable, Sendable {
    public let name: String
    public let email: String
    public let password: String

    public init(name: String, email: String, password: String) {
        self.name = name
        self.email = email
        self.password = password
    }
}

struct EmailRequest: Encodable, Sendable {
    let email: String
}

struct PhoneRequest: Encodable, Sendable {
    let phone: String
}

struct VerifyCodeRequest: Encodable, Sendable {
    let phone: String
    let code: String
}

struct ProviderRequest: Encodable, Sendable {
    let idToken: String
}

struct RefreshRequest: Encodable, Sendable {
    let refreshToken: String
}
'''

AUTH_ENDPOINT = '''import Foundation

enum AuthEndPoint {
    case login(LoginRequest)
    case register(RegisterRequest)
    case forgotPassword(email: String)
    case requestCode(phone: String)
    case verifyCode(phone: String, code: String)
    case provider(String, idToken: String)
    case refresh(token: String)

    var path: String {
        switch self {
        case .login: "P_login"
        case .register: "P_register"
        case .forgotPassword: "P_forgot"
        case .requestCode: "P_otpRequest"
        case .verifyCode: "P_otpVerify"
        case .provider(let name, _): "/auth/" + name
        case .refresh: "P_refresh"
        }
    }

    var body: Data? {
        let encoder = JSONEncoder()
        switch self {
        case .login(let request): return try? encoder.encode(request)
        case .register(let request): return try? encoder.encode(request)
        case .forgotPassword(let email): return try? encoder.encode(EmailRequest(email: email))
        case .requestCode(let phone): return try? encoder.encode(PhoneRequest(phone: phone))
        case .verifyCode(let phone, let code): return try? encoder.encode(VerifyCodeRequest(phone: phone, code: code))
        case .provider(_, let idToken): return try? encoder.encode(ProviderRequest(idToken: idToken))
        case .refresh(let token): return try? encoder.encode(RefreshRequest(refreshToken: token))
        }
    }

    func request<R>(_: R.Type = R.self) -> Request<R> {
        Request(method: "POST", path: path, body: body)
    }
}
'''

REMOTE_PROTOCOL = '''import Foundation

public protocol AuthRemoteDataSourceProtocol: Sendable {
    func login(_ request: LoginRequest) async throws -> AuthTokens
    func register(_ request: RegisterRequest) async throws -> AuthTokens
    func forgotPassword(email: String) async throws
    func requestCode(phone: String) async throws
    func verifyCode(phone: String, code: String) async throws -> AuthTokens
    func signIn(provider: String, idToken: String) async throws -> AuthTokens
    func refresh(token: String) async throws -> AuthTokens
}
'''

REMOTE = '''import Foundation

public final class AuthRemoteDataSource: AuthRemoteDataSourceProtocol {
    private let api: ApiClient

    public init(api: ApiClient) {
        self.api = api
    }

    public func login(_ request: LoginRequest) async throws -> AuthTokens {
        try await api.send(AuthEndPoint.login(request).request())
    }

    public func register(_ request: RegisterRequest) async throws -> AuthTokens {
        try await api.send(AuthEndPoint.register(request).request())
    }

    public func forgotPassword(email: String) async throws {
        _ = try await api.send(AuthEndPoint.forgotPassword(email: email).request(EmptyResponse.self))
    }

    public func requestCode(phone: String) async throws {
        _ = try await api.send(AuthEndPoint.requestCode(phone: phone).request(EmptyResponse.self))
    }

    public func verifyCode(phone: String, code: String) async throws -> AuthTokens {
        try await api.send(AuthEndPoint.verifyCode(phone: phone, code: code).request())
    }

    public func signIn(provider: String, idToken: String) async throws -> AuthTokens {
        try await api.send(AuthEndPoint.provider(provider, idToken: idToken).request())
    }

    public func refresh(token: String) async throws -> AuthTokens {
        try await api.send(AuthEndPoint.refresh(token: token).request())
    }
}
'''

LOCAL_PROTOCOL = '''import Foundation

public protocol AuthLocalDataSourceProtocol: Sendable {
    var accessToken: String? { get }
    var refreshToken: String? { get }
    func save(_ tokens: AuthTokens)
    func clear()
}
'''

LOCAL = '''import Foundation

public final class AuthLocalDataSource: AuthLocalDataSourceProtocol {
    private let tokens: TokenStore

    public init(tokens: TokenStore) {
        self.tokens = tokens
    }

    public var accessToken: String? { tokens.accessToken }
    public var refreshToken: String? { tokens.refreshToken }

    public func save(_ tokens: AuthTokens) {
        self.tokens.save(access: tokens.accessToken, refresh: tokens.refreshToken)
    }

    public func clear() {
        tokens.clear()
    }
}
'''

REPO_PROTOCOL = '''import Foundation

public protocol AuthRepositoryProtocol: Sendable {
    var isSignedIn: Bool { get }
    func login(email: String, password: String) async throws
    func register(name: String, email: String, password: String) async throws
    func forgotPassword(email: String) async throws
    func requestCode(phone: String) async throws
    func verifyCode(phone: String, code: String) async throws
    func signIn(provider: String, idToken: String) async throws
    func refresh() async -> Bool
    func logout()
}
'''

REPO = '''import Foundation

public final class AuthCombinedRepository: AuthRepositoryProtocol {
    private let remote: AuthRemoteDataSourceProtocol
    private let local: AuthLocalDataSourceProtocol

    public init(remote: AuthRemoteDataSourceProtocol, local: AuthLocalDataSourceProtocol) {
        self.remote = remote
        self.local = local
    }

    public var isSignedIn: Bool { local.accessToken != nil }

    public func login(email: String, password: String) async throws {
        local.save(try await remote.login(LoginRequest(email: email, password: password)))
    }

    public func register(name: String, email: String, password: String) async throws {
        local.save(try await remote.register(RegisterRequest(name: name, email: email, password: password)))
    }

    public func forgotPassword(email: String) async throws {
        try await remote.forgotPassword(email: email)
    }

    public func requestCode(phone: String) async throws {
        try await remote.requestCode(phone: phone)
    }

    public func verifyCode(phone: String, code: String) async throws {
        local.save(try await remote.verifyCode(phone: phone, code: code))
    }

    public func signIn(provider: String, idToken: String) async throws {
        local.save(try await remote.signIn(provider: provider, idToken: idToken))
    }

    public func refresh() async -> Bool {
        guard let token = local.refreshToken else { return false }
        guard let fresh = try? await remote.refresh(token: token) else { return false }
        local.save(AuthTokens(accessToken: fresh.accessToken, refreshToken: fresh.refreshToken ?? token))
        return true
    }

    public func logout() {
        local.clear()
    }
}
'''

VALIDATION = '''import Foundation

enum Validation {
    static func isEmail(_ value: String) -> Bool {
        value.range(of: #"^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$"#, options: .regularExpression) != nil
    }
}
'''

LOGIN_USE_CASE = '''import Foundation

public struct LoginUseCase: Sendable {
    private let repository: AuthRepositoryProtocol

    public init(repository: AuthRepositoryProtocol) {
        self.repository = repository
    }

    public func execute(email: String, password: String) async throws {
        let email = email.trimmingCharacters(in: .whitespacesAndNewlines)
        guard Validation.isEmail(email), !password.isEmpty else { throw AppError.invalidInput }
        try await repository.login(email: email, password: password)
    }
}
'''

REGISTER_USE_CASE = '''import Foundation

public struct RegisterUseCase: Sendable {
    public static let minimumPasswordLength = 8

    private let repository: AuthRepositoryProtocol

    public init(repository: AuthRepositoryProtocol) {
        self.repository = repository
    }

    public func execute(name: String, email: String, password: String) async throws {
        let name = name.trimmingCharacters(in: .whitespacesAndNewlines)
        let email = email.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, Validation.isEmail(email), password.count >= Self.minimumPasswordLength else { throw AppError.invalidInput }
        try await repository.register(name: name, email: email, password: password)
    }
}
'''


def _paths(text):
    for k, v in PATHS.items():
        text = text.replace(f'"P_{k}"', f'"{v}"')
    return text


def files(spec):
    token = spec["data"]["auth"] == "token"
    api = API_CLIENT.replace("AUTH_HEADER", AUTH_HEADER if token else "")
    out = {
        "Network/Request.swift": REQUEST,
        "Network/TokenStore.swift": TOKEN_STORE,
        "Network/ApiClient.swift": api,
        "Auth/Models/AuthModels.swift": AUTH_MODELS,
        "Auth/Remote/AuthEndPoint.swift": _paths(AUTH_ENDPOINT),
        "Auth/Remote/AuthRemoteDataSourceProtocol.swift": REMOTE_PROTOCOL,
        "Auth/Remote/AuthRemoteDataSource.swift": REMOTE,
        "Auth/Local/AuthLocalDataSourceProtocol.swift": LOCAL_PROTOCOL,
        "Auth/Local/AuthLocalDataSource.swift": LOCAL,
        "Auth/Repository/AuthRepositoryProtocol.swift": REPO_PROTOCOL,
        "Auth/Repository/AuthCombinedRepository.swift": REPO,
        "Auth/UseCases/Validation.swift": VALIDATION,
        "Auth/UseCases/LoginUseCase.swift": LOGIN_USE_CASE,
        "Auth/UseCases/RegisterUseCase.swift": REGISTER_USE_CASE,
    }
    return {f"{CORE}/{k}": v for k, v in out.items()}
