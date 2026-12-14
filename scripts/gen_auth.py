import re
from gen_common import page_type

PATHS = {"login": "/auth/login", "register": "/auth/register", "forgot": "/auth/forgot", "otpRequest": "/auth/otp/request",
         "otpVerify": "/auth/otp/verify", "google": "/auth/google", "apple": "/auth/apple", "refresh": "/auth/refresh"}
TOKEN_ROUTES = ["login", "register", "otpVerify", "google", "apple", "refresh"]
EMPTY_ROUTES = ["forgot", "otpRequest"]


def types(spec):
    t = spec["auth"]["type"]
    t = t if isinstance(t, list) else [t]
    return [] if "none" in t else t


def enabled(spec):
    return bool(types(spec))


def page(spec, kind):
    return next((p for p in spec["pages"] if p["kind"] == kind), None)


def mock_token_json():
    return '{\n  "accessToken": "mock-access-token",\n  "refreshToken": "mock-refresh-token"\n}\n'


def ios_mock_routes():
    out = [f'        MockRoute(method: "POST", pattern: "{PATHS[k]}", file: "mock_auth_tokens", hasEmpty: false),' for k in TOKEN_ROUTES]
    out += [f'        MockRoute(method: "POST", pattern: "{PATHS[k]}", file: "", hasEmpty: false),' for k in EMPTY_ROUTES]
    return out


def android_mock_routes():
    out = [f'        MockRoute("POST", "{PATHS[k]}", "mock_auth_tokens", false),' for k in TOKEN_ROUTES]
    out += [f'        MockRoute("POST", "{PATHS[k]}", "", false),' for k in EMPTY_ROUTES]
    return out


IOS_CORE = '''import Foundation
import Observation
import Core

@MainActor
@Observable
final class UserSession {
    private let repository: AuthRepositoryProtocol
    private let store: LocalStore
    private let loginUseCase: LoginUseCase
    private let registerUseCase: RegisterUseCase
    var signedIn: Bool
    var guest = false
    var expired = false

    init(repository: AuthRepositoryProtocol, store: LocalStore) {
        self.repository = repository
        self.store = store
        loginUseCase = LoginUseCase(repository: repository)
        registerUseCase = RegisterUseCase(repository: repository)
        signedIn = repository.isSignedIn
    }

    var needsLogin: Bool {
        !signedIn && !guest
    }

    func signIn(email: String, password: String) async throws {
        try await loginUseCase.execute(email: email, password: password)
        finish()
    }

    func register(name: String, email: String, password: String) async throws {
        try await registerUseCase.execute(name: name, email: email, password: password)
        finish()
    }

    func forgotPassword(email: String) async throws {
        try await repository.forgotPassword(email: email)
    }

    func requestCode(phone: String) async throws {
        try await repository.requestCode(phone: phone)
    }

    func verifyCode(phone: String, code: String) async throws {
        try await repository.verifyCode(phone: phone, code: code)
        finish()
    }

    func signIn(provider: String, idToken: String) async throws {
        try await repository.signIn(provider: provider, idToken: idToken)
        finish()
    }

    func continueAsGuest() {
        guest = true
    }

    func showLogin() {
        guest = false
    }

    func signOut() {
        repository.logout()
        store.clearAll()
        signedIn = false
        guest = false
        expired = false
    }

    func expire() {
        guard signedIn || guest else { return }
        store.clearAll()
        signedIn = false
        guest = false
        expired = true
    }

    private func finish() {
        signedIn = true
        guest = false
        expired = false
    }
}
'''


FORM_STATE = '''import Foundation
import Core

enum FormState: Equatable {
    case idle
    case loading
    case error(AppError)
}

@MainActor
protocol FormViewModel: AnyObject {
    var state: FormState { get set }
}

extension FormViewModel {
    var isLoading: Bool {
        state == .loading
    }

    var error: AppError? {
        if case .error(let error) = state { return error }
        return nil
    }

    func clearError() {
        if case .error = state { state = .idle }
    }

    func fail(_ error: AppError) {
        state = .error(error)
    }

    func run(_ work: @escaping @MainActor () async throws -> Void) {
        guard state != .loading else { return }
        state = .loading
        Task {
            do {
                try await work()
                state = .idle
            } catch {
                state = .error(error as? AppError ?? .unknown)
            }
        }
    }
}
'''


def ios_core():
    return IOS_CORE


IOS_ALERT = ['        .alert("Something went wrong", isPresented: Binding(get: { viewModel.error != nil }, set: { if !$0 { viewModel.clearError() } })) {',
             '            Button("OK", role: .cancel) {}',
             "        } message: {",
             '            Text(viewModel.error?.message ?? "")',
             "        }"]


def ios_login(spec, route_of):
    t = types(spec)
    p = page(spec, "login")
    out = ["import SwiftUI", "import Core"]
    if "apple" in t:
        out.append("import AuthenticationServices")
    out += ["", f"struct {page_type(p)}View: View {{", "    @Environment(AppServices.self) private var services"]
    if "apple" in t:
        out.append("    @Environment(\\.colorScheme) private var colorScheme")
    if "email" in t:
        pass
    out += [f"    @State private var viewModel = {page_type(p)}ViewModel()", "", "    var body: some View {", "        Form {",
            "            if services.auth.expired {", "                Section {",
            '                    Text("Your session ended. Please sign in again.")', "                        .foregroundStyle(.secondary)",
            "                }", "            }"]
    if "email" in t:
        out += ["            Section {",
                '                TextField("Email", text: $email)', "                    .textContentType(.emailAddress)",
                "                    .keyboardType(.emailAddress)", "                    .textInputAutocapitalization(.never)",
                "                    .autocorrectionDisabled()", '                    .accessibilityIdentifier("auth.email")',
                '                SecureField("Password", text: $password)', "                    .textContentType(.password)",
                '                    .accessibilityIdentifier("auth.password")', "            }"]
        out += ios_primary('"Sign in"', ["viewModel.signIn(session: services.auth)"],
                           "busy || email.isEmpty || password.isEmpty", "auth.signIn")
        if spec["auth"]["forgot"] and page(spec, "forgot"):
            out += ["            Section {", f'                NavigationLink("Forgot password?", value: {route_of(page(spec, "forgot"))})',
                    '                    .accessibilityIdentifier("auth.toForgot")', "            }"]
    if "phone" in t:
        out += ["            Section {",
                '                TextField("Phone number", text: $phone)', "                    .textContentType(.telephoneNumber)",
                "                    .keyboardType(.phonePad)", '                    .accessibilityIdentifier("auth.phone")',
                "                if codeSent {",
                '                    TextField("Code", text: $code)', "                        .textContentType(.oneTimeCode)",
                "                        .keyboardType(.numberPad)",
                '                    Button("Verify") {',
                "                        viewModel.verifyCode(session: services.auth)",
                "                    }", "                    .disabled(busy || code.isEmpty)",
                "                } else {",
                '                    Button("Send code") {',
                "                        viewModel.sendCode(session: services.auth)",
                "                    }", "                    .disabled(busy || phone.isEmpty)",
                "                }", "            } header: {", '                Text("Phone")', "            }"]
    if "apple" in t or "google" in t:
        out.append("            Section {")
        if "apple" in t:
            out += ["                SignInWithAppleButton(.signIn) { request in",
                    "                    request.requestedScopes = [.email, .fullName]",
                    "                } onCompletion: { result in",
                    "                    switch result {",
                    "                    case .success(let authorization):",
                    "                        guard let credential = authorization.credential as? ASAuthorizationAppleIDCredential,",
                    "                              let data = credential.identityToken,",
                    "                              let token = String(data: data, encoding: .utf8) else {",
                    "                            viewModel.fail(.unknown)",
                    "                            return",
                    "                        }",
                    '                        viewModel.signIn(provider: "apple", idToken: token, session: services.auth)',
                    "                    case .failure:",
                    "                        break",
                    "                    }",
                    "                }",
                    "                .signInWithAppleButtonStyle(colorScheme == .dark ? .white : .black)",
                    "                .frame(height: 44)"]
        if "google" in t:
            out += ["                Button {",
                    "                    viewModel.signInWithGoogle(session: services.auth)",
                    "                } label: {",
                    '                    Label("Continue with Google", systemImage: "person.crop.circle")',
                    "                }"]
        out.append("            }")
    if spec["auth"]["register"] and page(spec, "register") or spec["auth"]["guest"]:
        out.append("            Section {")
        if spec["auth"]["register"] and page(spec, "register"):
            out += [f'                NavigationLink("Create account", value: {route_of(page(spec, "register"))})',
                    '                    .accessibilityIdentifier("auth.toRegister")']
        if spec["auth"]["guest"]:
            out += ['                Button("Continue as guest") { services.auth.continueAsGuest() }',
                    '                    .accessibilityIdentifier("auth.guest")']
        out.append("            }")
    out += ["        }", '        .navigationTitle(Text("Sign in"))', "        .disabled(busy)"] + IOS_ALERT + ["    }", "}"]
    return _bind("\n".join(out) + "\n", ["email", "password", "phone", "code", "codeSent"])


def ios_register(spec):
    p = page(spec, "register")
    out = ["import SwiftUI", "import Core", "", f"struct {page_type(p)}View: View {{", "    @Environment(AppServices.self) private var services",
           f"    @State private var viewModel = {page_type(p)}ViewModel()", "", "    var body: some View {", "        Form {",
           "            Section {",
           '                TextField("Name", text: $name)', "                    .textContentType(.name)", '                    .accessibilityIdentifier("register.name")',
           '                TextField("Email", text: $email)', "                    .textContentType(.emailAddress)",
           "                    .keyboardType(.emailAddress)", "                    .textInputAutocapitalization(.never)",
           "                    .autocorrectionDisabled()", '                    .accessibilityIdentifier("register.email")',
           '                SecureField("Password", text: $password)', "                    .textContentType(.newPassword)", '                    .accessibilityIdentifier("register.password")',
           "            } footer: {", '                Text("At least 8 characters")', "            }"] + ios_primary(
               '"Create account"', ["viewModel.register(session: services.auth)"],
               "busy || name.isEmpty || email.isEmpty || password.count < RegisterUseCase.minimumPasswordLength", "register.submit") + [
           "        }", '        .navigationTitle(Text("Create account"))', "        .disabled(busy)"] + IOS_ALERT + ["    }", "}"]
    return _bind("\n".join(out) + "\n", ["name", "email", "password"])


def _bind_code(code, fields, busy):
    for f in fields:
        code = re.sub(r"\$" + f + r"\b", "$viewModel." + f, code)
        code = re.sub(r"(?<![\w.$])" + f + r"\b(?!:)", "viewModel." + f, code)
    return re.sub(r"(?<![\w.])busy\b", "viewModel.isLoading", code) if busy else code


def _bind(text, fields, busy=True):
    parts = re.split(r'("(?:[^"\\\n]|\\.)*")', text)
    return "".join(part if i % 2 else _bind_code(part, fields, busy) for i, part in enumerate(parts))


def _vm(name, fields, methods):
    out = ["import Foundation", "import Observation", "import Core", "", "@MainActor", "@Observable", f"final class {name}ViewModel: FormViewModel {{",
           "    var state: FormState = .idle"]
    out += [f"    var {f} = {v}" for f, v in fields]
    for m in methods:
        out += [""] + ["    " + x for x in m]
    out.append("}")
    return "\n".join(out) + "\n"


def ios_login_vm(spec):
    t = types(spec)
    fields, methods = [], []
    if "email" in t:
        fields += [("email", '""'), ("password", '""')]
        methods.append(["func signIn(session: UserSession) {", "    run { [self] in try await session.signIn(email: email, password: password) }", "}"])
    if "phone" in t:
        fields += [("phone", '""'), ("code", '""'), ("codeSent", "false")]
        methods.append(["func sendCode(session: UserSession) {", "    run { [self] in", "        try await session.requestCode(phone: phone)",
                        "        codeSent = true", "    }", "}"])
        methods.append(["func verifyCode(session: UserSession) {", "    run { [self] in try await session.verifyCode(phone: phone, code: code) }", "}"])
    if "apple" in t or "google" in t:
        methods.append(["func signIn(provider: String, idToken: String, session: UserSession) {",
                        "    run { try await session.signIn(provider: provider, idToken: idToken) }", "}"])
    if "google" in t:
        methods.append(["func signInWithGoogle(session: UserSession) {", "    run {", "        let token = try await SocialSignIn.googleIDToken()",
                        '        try await session.signIn(provider: "google", idToken: token)', "    }", "}"])
    return _vm(page_type(page(spec, "login")), fields, methods)


def ios_register_vm(spec):
    return _vm(page_type(page(spec, "register")), [("name", '""'), ("email", '""'), ("password", '""')],
               [["func register(session: UserSession) {", "    run { [self] in try await session.register(name: name, email: email, password: password) }", "}"]])


def ios_forgot_vm(spec):
    return _vm(page_type(page(spec, "forgot")), [("email", '""'), ("sent", "false")],
               [["func send(session: UserSession) {", "    run { [self] in", "        try await session.forgotPassword(email: email)", "        sent = true", "    }", "}"]])


def ios_primary(title, action, disabled, ident=None, pad="            "):
    out = ["Section {", "    Button {", *[f"        {a}" for a in action], "    } label: {", f"        Text({title})", "            .frame(maxWidth: .infinity)", "    }",
           "    .buttonStyle(.borderedProminent)", "    .controlSize(.large)", f"    .disabled({disabled})"]
    if ident:
        out.append(f'    .accessibilityIdentifier("{ident}")')
    out += ["}", ".listRowInsets(EdgeInsets())", ".listRowBackground(Color.clear)"]
    return [pad + x for x in out]


def ios_forgot(spec):
    p = page(spec, "forgot")
    out = ["import SwiftUI", "import Core", "", f"struct {page_type(p)}View: View {{", "    @Environment(AppServices.self) private var services",
           "    @Environment(\\.dismiss) private var dismiss", f"    @State private var viewModel = {page_type(p)}ViewModel()", "", "    var body: some View {", "        Form {",
           "            if sent {", "                Section {",
           '                    Text("Check your email for a link to reset your password.")', '                        .accessibilityIdentifier("forgot.sent")',
           '                    Button("Back to sign in") { dismiss() }', '                        .accessibilityIdentifier("forgot.back")', "                }",
           "            } else {", "                Section {",
           '                    TextField("Email", text: $email)', "                        .textContentType(.emailAddress)",
           "                        .keyboardType(.emailAddress)", "                        .textInputAutocapitalization(.never)",
           "                        .autocorrectionDisabled()", '                        .accessibilityIdentifier("forgot.email")', "                }"] + ios_primary(
               '"Send link"', ["viewModel.send(session: services.auth)"],
               "busy || email.isEmpty", "forgot.send", pad="                ") + [
           "            }", "        }", '        .navigationTitle(Text("Reset password"))', "        .disabled(busy)"] + IOS_ALERT + ["    }", "}"]
    return _bind("\n".join(out) + "\n", ["email", "sent"])


def ios_flow(spec):
    p = page(spec, "login")
    return "\n".join(["import SwiftUI", "", "struct AuthFlowView: View {", "    var body: some View {", "        NavigationStack {",
                      f"            {page_type(p)}View()", "                .navigationDestination(for: Route.self) { RouteView(route: $0) }",
                      "        }", "    }", "}"]) + "\n"


def ios_files(spec, target, route_of):
    files = {f"{target}/Generated/App/UserSession.swift": ios_core()}
    once = {}
    if enabled(spec):
        scenes = f"{target}/Generated/Scenes"
        files[f"{scenes}/FormState.swift"] = FORM_STATE
        files[f"{scenes}/AuthFlowView.swift"] = ios_flow(spec)
        for kind, view, vm in (("login", lambda: ios_login(spec, route_of), ios_login_vm), ("register", lambda: ios_register(spec), ios_register_vm),
                               ("forgot", lambda: ios_forgot(spec), ios_forgot_vm)):
            p = page(spec, kind)
            if p:
                name = page_type(p)
                files[f"{scenes}/{name}/{name}View.swift"] = view()
                files[f"{scenes}/{name}/{name}ViewModel.swift"] = vm(spec)
        if "google" in types(spec):
            once[f"{target}/Extras/SocialSignIn.swift"] = "\n".join([
                "import Foundation", "import Core", "", "enum SocialSignIn {", "    static func googleIDToken() async throws -> String {",
                "        throw AppError.unknown", "    }", "}"]) + "\n"
    return files, once


ANDROID_AUTHENTICATOR = [
    "class TokenAuthenticator @Inject constructor(",
    "    private val tokens: TokenStore,",
    "    private val events: SessionEvents,",
    "    private val variant: NetworkVariant,",
    "    private val json: Json,",
    ") : Authenticator {",
    "    private val client by lazy {",
    "        OkHttpClient.Builder().apply { variant.interceptors.forEach { addInterceptor(it) } }.build()",
    "    }", "",
    "    override fun authenticate(route: Route?, response: Response): Request? {",
    '        if (response.request.header("X-Auth-Retry") == null) {',
    "            val refresh = runBlocking { tokens.refreshToken() }",
    "            val fresh = refresh?.let { refresh(it) }",
    "            if (refresh != null && fresh != null) {",
    "                runBlocking { tokens.save(fresh.accessToken, fresh.refreshToken ?: refresh) }",
    "                return response.request.newBuilder()",
    '                    .header("Authorization", "Bearer ${fresh.accessToken}")',
    '                    .header("X-Auth-Retry", "1")',
    "                    .build()",
    "            }",
    "        }",
    "        runBlocking { tokens.clear() }",
    "        events.expired.tryEmit(Unit)",
    "        return null",
    "    }", "",
    "    private fun refresh(token: String): RefreshedTokens? = runCatching {",
    '        val body = "{\\"refreshToken\\":${JsonPrimitive(token)}}".toRequestBody("application/json".toMediaType())',
    '        val request = Request.Builder().url(BASE_URL + "PATH").post(body).build()',
    "        client.newCall(request).execute().use { r ->",
    "            if (r.isSuccessful) json.decodeFromString(RefreshedTokens.serializer(), r.body.string()) else null",
    "        }",
    "    }.getOrNull()",
    "}", "",
    "@Serializable",
    "class RefreshedTokens(val accessToken: String, val refreshToken: String? = null)",
]


def android_authenticator():
    return [l.replace("PATH", PATHS["refresh"].lstrip("/")) for l in ANDROID_AUTHENTICATOR]


def android_core(spec):
    pkg = spec["app"]["id"]
    gp = pkg + ".generated"
    return f'''package {gp}.auth

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.navigation3.rememberViewModelStoreNavEntryDecorator
import androidx.navigation3.runtime.NavEntry
import androidx.navigation3.runtime.rememberSaveableStateHolderNavEntryDecorator
import androidx.navigation3.ui.NavDisplay
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import {pkg}.core.error.AppError
import {gp}.data.AppDatabase
import {pkg}.core.auth.repository.AuthRepository
import {pkg}.core.auth.usecase.LoginUseCase
import {pkg}.core.auth.usecase.RegisterUseCase
import {pkg}.core.network.SessionEvents
import {gp}.navigation.LocalRouter
import {gp}.navigation.RouteContent
import {gp}.navigation.Router

sealed interface SessionState {{
    data object Loading : SessionState
    data object SignedOut : SessionState
    data object SignedIn : SessionState
    data object Guest : SessionState
}}

@Singleton
class Session @Inject constructor(
    private val repository: AuthRepository,
    private val login: LoginUseCase,
    private val registration: RegisterUseCase,
    private val database: AppDatabase,
    events: SessionEvents,
) {{
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val _state = MutableStateFlow<SessionState>(SessionState.Loading)
    val state: StateFlow<SessionState> = _state.asStateFlow()
    private val _expired = MutableStateFlow(false)
    val expired: StateFlow<Boolean> = _expired.asStateFlow()

    init {{
        scope.launch {{
            _state.value = if (repository.isSignedIn()) SessionState.SignedIn else SessionState.SignedOut
        }}
        scope.launch {{
            events.expired.collect {{
                if (_state.value == SessionState.SignedIn || _state.value == SessionState.Guest) {{
                    clearData()
                    _expired.value = true
                    _state.value = SessionState.SignedOut
                }}
            }}
        }}
    }}

    suspend fun signIn(email: String, password: String) {{
        login(email, password)
        finish()
    }}

    suspend fun register(name: String, email: String, password: String) {{
        registration(name, email, password)
        finish()
    }}

    suspend fun forgotPassword(email: String) = repository.forgotPassword(email)

    suspend fun requestCode(phone: String) = repository.requestCode(phone)

    suspend fun verifyCode(phone: String, code: String) {{
        repository.verifyCode(phone, code)
        finish()
    }}

    suspend fun signInWith(provider: String, idToken: String) {{
        repository.signIn(provider, idToken)
        finish()
    }}

    fun continueAsGuest() {{
        _state.value = SessionState.Guest
    }}

    fun showLogin() {{
        _state.value = SessionState.SignedOut
    }}

    suspend fun signOut() {{
        repository.logout()
        clearData()
        _expired.value = false
        _state.value = SessionState.SignedOut
    }}

    private suspend fun clearData() = withContext(Dispatchers.IO) {{
        database.clearAllTables()
    }}

    private fun finish() {{
        _expired.value = false
        _state.value = SessionState.SignedIn
    }}
}}

@HiltViewModel
class AuthViewModel @Inject constructor(val session: Session) : ViewModel()

sealed interface FormState {{
    data object Idle : FormState
    data object Loading : FormState
    data class Failed(val error: AppError) : FormState
}}

abstract class FormViewModel : ViewModel() {{
    private val _state = MutableStateFlow<FormState>(FormState.Idle)
    val state: StateFlow<FormState> = _state.asStateFlow()

    fun dismissError() {{
        if (_state.value is FormState.Failed) _state.value = FormState.Idle
    }}

    protected fun run(work: suspend () -> Unit) {{
        if (_state.value == FormState.Loading) return
        viewModelScope.launch {{
            _state.value = FormState.Loading
            _state.value = try {{
                work()
                FormState.Idle
            }} catch (e: AppError) {{
                FormState.Failed(e)
            }}
        }}
    }}
}}

@Composable
fun AuthNavigation() {{
    val router = remember {{ Router(start = {route_name(page(spec, "login"))}, tabs = emptyList()) }}
    CompositionLocalProvider(LocalRouter provides router) {{
        NavDisplay(
            backStack = router.current,
            modifier = Modifier.fillMaxSize(),
            onBack = {{ router.back() }},
            entryDecorators = listOf(
                rememberSaveableStateHolderNavEntryDecorator(),
                rememberViewModelStoreNavEntryDecorator(),
            ),
            entryProvider = {{ key -> NavEntry(key) {{ RouteContent(it) }} }},
        )
    }}
}}

@Composable
fun SessionLoading() {{
    Box(Modifier.fillMaxSize())
}}
'''.replace("import " + gp + ".navigation.Router\n", "import " + gp + ".navigation.Router\nimport " + gp + ".navigation." + route_name(page(spec, "login")) + "\n")


def route_name(p):
    return page_type(p) + "Route"


AUTH_STRINGS = {
    "nt_auth_sign_in": "Sign in", "nt_auth_email": "Email", "nt_auth_password": "Password", "nt_auth_forgot": "Forgot password?",
    "nt_auth_phone": "Phone number", "nt_auth_code": "Code", "nt_auth_send_code": "Send code", "nt_auth_verify": "Verify",
    "nt_auth_google": "Continue with Google", "nt_auth_apple": "Continue with Apple", "nt_auth_create": "Create account",
    "nt_auth_guest": "Continue as guest", "nt_auth_expired": "Your session ended. Please sign in again.", "nt_auth_name": "Name",
    "nt_auth_password_hint": "At least 8 characters", "nt_auth_reset": "Reset password", "nt_auth_send_link": "Send link",
    "nt_auth_sent": "Check your email for a link to reset your password.", "nt_auth_back": "Back to sign in",
    "nt_auth_sign_out": "Sign out",
}

PAGE_IMPORTS = [
    "import androidx.compose.ui.platform.testTag",
    "import androidx.compose.ui.semantics.semantics",
    "import androidx.compose.ui.semantics.testTagsAsResourceId",
    "import androidx.compose.foundation.layout.Arrangement", "import androidx.compose.foundation.layout.Column",
    "import androidx.compose.foundation.layout.fillMaxSize", "import androidx.compose.foundation.layout.fillMaxWidth",
    "import androidx.compose.foundation.layout.padding", "import androidx.compose.foundation.rememberScrollState",
    "import androidx.compose.foundation.text.KeyboardOptions", "import androidx.compose.foundation.verticalScroll",
    "import androidx.compose.material3.Button", "import androidx.compose.material3.ExperimentalMaterial3Api",
    "import androidx.compose.material3.HorizontalDivider", "import androidx.compose.material3.MaterialTheme",
    "import androidx.compose.material3.OutlinedButton", "import androidx.compose.material3.OutlinedTextField",
    "import androidx.compose.material3.Scaffold", "import androidx.compose.material3.Text", "import androidx.compose.material3.TextButton",
    "import androidx.compose.material3.TopAppBar", "import androidx.compose.runtime.Composable", "import androidx.compose.runtime.getValue",
    "import androidx.compose.runtime.mutableStateOf", "import androidx.compose.runtime.saveable.rememberSaveable",
    "import androidx.compose.runtime.setValue", "import androidx.compose.ui.Modifier", "import androidx.compose.ui.platform.LocalContext",
    "import androidx.compose.ui.res.stringResource", "import androidx.compose.ui.text.input.KeyboardType",
    "import androidx.compose.ui.text.input.PasswordVisualTransformation", "import androidx.compose.ui.unit.dp",
    "import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel", "import androidx.lifecycle.compose.collectAsStateWithLifecycle",
]


def _kt_head(spec, extra=()):
    pkg = spec["app"]["id"]
    gp = pkg + ".generated"
    return [f"package {gp}.pages", ""] + PAGE_IMPORTS + list(extra) + [
        f"import {pkg}.R", f"import {gp}.auth.FormState", f"import {gp}.navigation.*", f"import {gp}.ui.ErrorDialog", ""]


def _field(var, label, kind, password=False, indent="            ", tag="auth"):
    vt = ", visualTransformation = PasswordVisualTransformation()" if password else ""
    return [f"{indent}OutlinedTextField(",
            f"{indent}    value = {var},", f"{indent}    onValueChange = {{ {var} = it }},",
            f"{indent}    label = {{ Text(stringResource(R.string.{label})) }},", f"{indent}    singleLine = true{vt},",
            f"{indent}    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.{kind}),",
            f'{indent}    modifier = Modifier.fillMaxWidth().testTag("{tag}.{var}"),', f"{indent})"]


def _screen(name, title, states, body, spec, extra_imports=(), context=False, fields=()):
    states = [x for x in states if "rememberSaveable" not in x]
    out = _kt_head(spec, extra_imports) + ["@OptIn(ExperimentalMaterial3Api::class)", "@Composable",
                                            f"fun {name}Screen(viewModel: {name}ViewModel = hiltViewModel()) {{",
                                            "    val router = LocalRouter.current",
                                            "    val state by viewModel.state.collectAsStateWithLifecycle()",
                                            "    val busy = state == FormState.Loading",
                                            "    val error = (state as? FormState.Failed)?.error"]
    if context:
        out.append("    val context = LocalContext.current")
    out += states
    out += ["    Scaffold(", "        modifier = Modifier.semantics { testTagsAsResourceId = true },",
            f"        topBar = {{ TopAppBar(title = {{ Text(stringResource(R.string.{title})) }}, navigationIcon = {{ NavIcon() }}) }},",
            "    ) { padding ->",
            "        Column(",
            "            Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),",
            "            verticalArrangement = Arrangement.spacedBy(12.dp),",
            "        ) {"] + body + ["        }", "        ErrorDialog(error, viewModel::dismissError)", "    }", "}"]
    return _bind("\n".join(out) + "\n", fields, busy=False)


def android_login(spec):
    t = types(spec)
    au = spec["auth"]
    states = ["    val expired by viewModel.session.expired.collectAsStateWithLifecycle()"]
    body = ["            if (expired) {",
            "                Text(stringResource(R.string.nt_auth_expired), color = MaterialTheme.colorScheme.onSurfaceVariant)",
            "            }"]
    if "email" in t:
        states += ['    var email by rememberSaveable { mutableStateOf("") }', '    var password by rememberSaveable { mutableStateOf("") }']
        body += _field("email", "nt_auth_email", "Email") + _field("password", "nt_auth_password", "Password", True)
        body += ["            Button(", "                onClick = { viewModel.signIn() },",
                 "                enabled = !busy && email.isNotBlank() && password.isNotBlank(),",
                 '                modifier = Modifier.fillMaxWidth().testTag("auth.signIn"),',
                 "            ) { Text(stringResource(R.string.nt_auth_sign_in)) }"]
        if au["forgot"] and page(spec, "forgot"):
            body += [f"            TextButton(onClick = {{ router.push({route_name(page(spec, 'forgot'))}) }}, modifier = Modifier.testTag(\"auth.toForgot\")) {{ Text(stringResource(R.string.nt_auth_forgot)) }}"]
    if "phone" in t:
        states += ['    var phone by rememberSaveable { mutableStateOf("") }', '    var code by rememberSaveable { mutableStateOf("") }',
                   "    var codeSent by rememberSaveable { mutableStateOf(false) }"]
        body += ["            HorizontalDivider()"] + _field("phone", "nt_auth_phone", "Phone")
        body += ["            if (codeSent) {"] + _field("code", "nt_auth_code", "NumberPassword", indent="                ") + [
            "                Button(", "                    onClick = { viewModel.verifyCode() },",
            "                    enabled = !busy && code.isNotBlank(),", "                    modifier = Modifier.fillMaxWidth(),",
            "                ) { Text(stringResource(R.string.nt_auth_verify)) }",
            "            } else {",
            "                OutlinedButton(",
            "                    onClick = { viewModel.sendCode() },",
            "                    enabled = !busy && phone.isNotBlank(),", "                    modifier = Modifier.fillMaxWidth(),",
            "                ) { Text(stringResource(R.string.nt_auth_send_code)) }",
            "            }"]
    social = [x for x in ("google", "apple") if x in t]
    if social:
        body.append("            HorizontalDivider()")
        for x in social:
            fn = "googleIdToken" if x == "google" else "appleIdToken"
            body += ["            OutlinedButton(",
                     f'                onClick = {{ viewModel.signInWith("{x}") {{ SocialSignIn.{fn}(context) }} }},',
                     "                enabled = !busy,", "                modifier = Modifier.fillMaxWidth(),",
                     f"            ) {{ Text(stringResource(R.string.nt_auth_{x})) }}"]
    if au["register"] and page(spec, "register"):
        body += [f"            TextButton(onClick = {{ router.push({route_name(page(spec, 'register'))}) }}, modifier = Modifier.testTag(\"auth.toRegister\")) {{ Text(stringResource(R.string.nt_auth_create)) }}"]
    if au["guest"]:
        body += ['            TextButton(onClick = { viewModel.session.continueAsGuest() }, modifier = Modifier.testTag("auth.guest")) { Text(stringResource(R.string.nt_auth_guest)) }']
    extra = [f"import {spec['app']['id']}.extras.SocialSignIn"] if social else []
    return _screen(page_type(page(spec, "login")), "nt_auth_sign_in", states, body, spec, extra, bool(social), ["email", "password", "phone", "code", "codeSent"])


def android_register(spec):
    states = ['    var name by rememberSaveable { mutableStateOf("") }', '    var email by rememberSaveable { mutableStateOf("") }',
              '    var password by rememberSaveable { mutableStateOf("") }']
    body = _field("name", "nt_auth_name", "Text", tag="register") + _field("email", "nt_auth_email", "Email", tag="register") + _field("password", "nt_auth_password", "Password", True, tag="register")
    body += ["            Text(stringResource(R.string.nt_auth_password_hint), color = MaterialTheme.colorScheme.onSurfaceVariant)",
             "            Button(", "                onClick = { viewModel.register() },",
             "                enabled = !busy && name.isNotBlank() && email.isNotBlank() && password.length >= RegisterUseCase.MIN_PASSWORD_LENGTH,",
             '                modifier = Modifier.fillMaxWidth().testTag("register.submit"),', "            ) { Text(stringResource(R.string.nt_auth_create)) }"]
    return _screen(page_type(page(spec, "register")), "nt_auth_create", states, body, spec,
                   [f"import {spec['app']['id']}.core.auth.usecase.RegisterUseCase"], fields=["name", "email", "password"])


def android_forgot(spec):
    states = ['    var email by rememberSaveable { mutableStateOf("") }', "    var sent by rememberSaveable { mutableStateOf(false) }"]
    body = ["            if (sent) {", '                Text(stringResource(R.string.nt_auth_sent), modifier = Modifier.testTag("forgot.sent"))',
            '                TextButton(onClick = { router.back() }, modifier = Modifier.testTag("forgot.back")) { Text(stringResource(R.string.nt_auth_back)) }',
            "            } else {"] + _field("email", "nt_auth_email", "Email", indent="                ", tag="forgot") + [
            "                Button(", "                    onClick = { viewModel.send() },", "                    enabled = !busy && email.isNotBlank(),", '                    modifier = Modifier.fillMaxWidth().testTag("forgot.send"),',
            "                ) { Text(stringResource(R.string.nt_auth_send_link)) }", "            }"]
    return _screen(page_type(page(spec, "forgot")), "nt_auth_reset", states, body, spec, fields=["email", "sent"])


def _kt_vm(spec, name, fields, methods):
    gp = spec["app"]["id"] + ".generated"
    out = [f"package {gp}.pages", "", "import androidx.compose.runtime.getValue", "import androidx.compose.runtime.mutableStateOf",
           "import androidx.compose.runtime.setValue", "import dagger.hilt.android.lifecycle.HiltViewModel", "import javax.inject.Inject",
           f"import {gp}.auth.FormViewModel", f"import {gp}.auth.Session", "", "@HiltViewModel",
           f"class {name}ViewModel @Inject constructor(val session: Session) : FormViewModel() {{"]
    out += [f"    var {f} by mutableStateOf({v})" for f, v in fields]
    for m in methods:
        out += [""] + ["    " + x for x in m]
    out.append("}")
    return "\n".join(out) + "\n"


def android_login_vm(spec):
    t = types(spec)
    fields, methods = [], []
    if "email" in t:
        fields += [("email", '""'), ("password", '""')]
        methods.append(["fun signIn() = run { session.signIn(email, password) }"])
    if "phone" in t:
        fields += [("phone", '""'), ("code", '""'), ("codeSent", "false")]
        methods.append(["fun sendCode() = run {", "    session.requestCode(phone)", "    codeSent = true", "}"])
        methods.append(["fun verifyCode() = run { session.verifyCode(phone, code) }"])
    if "google" in t or "apple" in t:
        methods.append(["fun signInWith(provider: String, idToken: suspend () -> String) = run { session.signInWith(provider, idToken()) }"])
    return _kt_vm(spec, page_type(page(spec, "login")), fields, methods)


def android_register_vm(spec):
    return _kt_vm(spec, page_type(page(spec, "register")), [("name", '""'), ("email", '""'), ("password", '""')],
                  [["fun register() = run { session.register(name, email, password) }"]])


def android_forgot_vm(spec):
    return _kt_vm(spec, page_type(page(spec, "forgot")), [("email", '""'), ("sent", "false")],
                  [["fun send() = run {", "    session.forgotPassword(email)", "    sent = true", "}"]])


def android_files(spec):
    pkg = spec["app"]["id"]
    base = "app/src/main/java/" + pkg.replace(".", "/")
    files, once = {}, {}
    if not enabled(spec):
        return files, once
    files[f"{base}/generated/auth/Auth.kt"] = android_core(spec)
    for kind, screen, vm in (("login", android_login, android_login_vm), ("register", android_register, android_register_vm),
                             ("forgot", android_forgot, android_forgot_vm)):
        p = page(spec, kind)
        if p:
            files[f"{base}/generated/pages/{page_type(p)}Screen.kt"] = screen(spec)
            files[f"{base}/generated/pages/{page_type(p)}ViewModel.kt"] = vm(spec)
    if "google" in types(spec) or "apple" in types(spec):
        once[f"{base}/extras/SocialSignIn.kt"] = "\n".join([
            f"package {pkg}.extras", "", "import android.content.Context", f"import {pkg}.core.error.AppError", "",
            "object SocialSignIn {", "    suspend fun googleIdToken(context: Context): String = throw AppError.Unknown", "",
            "    suspend fun appleIdToken(context: Context): String = throw AppError.Unknown", "}"]) + "\n"
    return files, once


def android_root(spec):
    gp = spec["app"]["id"] + ".generated"
    if not enabled(spec):
        return None
    return "\n".join([f"package {gp}", "", "import androidx.compose.runtime.Composable", "import androidx.compose.runtime.getValue",
                      "import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel", "import androidx.lifecycle.compose.collectAsStateWithLifecycle",
                      f"import {gp}.auth.AuthNavigation", f"import {gp}.auth.AuthViewModel", f"import {gp}.auth.SessionLoading",
                      f"import {gp}.auth.SessionState", f"import {gp}.navigation.AppNavigation", "",
                      "@Composable", "fun AppRoot(viewModel: AuthViewModel = hiltViewModel()) {",
                      "    val state by viewModel.session.state.collectAsStateWithLifecycle()",
                      "    val launchContext = androidx.compose.ui.platform.LocalContext.current",
                      "    androidx.compose.runtime.LaunchedEffect(state) {",
                      f"        if (state == SessionState.SignedOut && {gp}.navigation.DebugLaunch.name(launchContext) != null) viewModel.session.continueAsGuest()",
                      "    }",
                      "    when (state) {", "        SessionState.Loading -> SessionLoading()", "        SessionState.SignedOut -> AuthNavigation()",
                      "        else -> AppNavigation()", "    }", "}"]) + "\n"
