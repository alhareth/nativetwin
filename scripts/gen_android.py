import re
import gen_android_core
import gen_auth
import gen_l10n
import gen_langcheck
import gen_tests
import i18n
from gen_common import (ICONS, camel, dumps, endpoint_by_id, endpoint_model, has_id, mock_payload, page_data, page_type,
                        pages_by_n, path_params, repo_name, returns_info, rule_first, rule_lines, rule_relative,
                        snake_upper, split_type, kind, bind_steps, tap_args, detail_lists, page_label, image_steps, money_currency, enum_label)

SAME = {"String", "Int", "Double", "Bool", "URL", "UUID"}
DOMAIN = {"String": "String", "Int": "Int", "Double": "Double", "Decimal": "BigDecimal", "Bool": "Boolean", "Date": "Instant", "URL": "String", "UUID": "String"}
DTO = {"String": "String", "Int": "Int", "Double": "Double", "Decimal": "Double", "Bool": "Boolean", "Date": "String", "URL": "String", "UUID": "String"}
ROUTE = {"Int": "Int", "Double": "Double", "Bool": "Boolean"}
KEYWORDS = {"as", "break", "class", "continue", "do", "else", "false", "for", "fun", "if", "in", "interface", "is", "null",
            "object", "package", "return", "super", "this", "throw", "true", "try", "typealias", "typeof", "val", "var", "when", "while"}


def esc(n):
    return f"`{n}`" if n in KEYWORDS else n


def lit(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


def xml_text(s):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    if s[:1] in ("@", "?"):
        s = "\\" + s
    return s


def same(f):
    return f["kind"] == "prim" and f["base"] in SAME


def base_domain(base, k):
    return base if k in ("model", "enum") else DOMAIN[base]


def base_dto(base, k):
    if k == "model":
        return base + "Dto"
    if k == "enum":
        return "String"
    return DTO[base]


def type_of(t, spec, dto=False):
    is_list, base = split_type(t)
    k = kind(base, spec)
    b = base_dto(base, k) if dto else base_domain(base, k)
    return f"List<{b}>" if is_list else b


def route_type(t, spec):
    is_list, base = split_type(t)
    if is_list or kind(base, spec) != "prim":
        return "String"
    return ROUTE.get(base, "String")


def domain_type(f):
    b = base_domain(f["base"], f["kind"])
    t = f"List<{b}>" if f["list"] else b
    return t if f["required"] or f["has_default"] else t + "?"


def literal(f):
    v = f["default"]
    if f["list"]:
        return "emptyList()"
    if f["kind"] == "enum":
        return f"{f['base']}.{snake_upper(str(v))}"
    if isinstance(v, bool):
        return "true" if v else "false"
    if f["base"] == "Decimal" and isinstance(v, (int, float)):
        return f'BigDecimal("{v}")'
    if f["base"] == "Double" and isinstance(v, (int, float)):
        return repr(float(v))
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str) and f["base"] == "String":
        return lit(v)
    return None


def conv_req(f, x):
    b, k = f["base"], f["kind"]
    if same(f):
        return x
    if k == "model":
        return f"{x}.toDomain()"
    if k == "enum":
        return f"({b}.fromRaw({x}) ?: throw AppError.Decoding)"
    return {"Date": f"parseInstant({x})", "Decimal": f"{x}.toBigDecimal()"}[b]


def conv_opt(f, x):
    b, k = f["base"], f["kind"]
    if same(f):
        return x
    if k == "model":
        return f"runCatching {{ {x}.toDomain() }}.getOrNull()"
    if k == "enum":
        return f"{b}.fromRaw({x})"
    return {"Date": f"parseInstantOrNull({x})", "Decimal": f"{x}.toBigDecimal()"}[b]


def to_domain_expr(f):
    src = f"this.{esc(f['name'])}"
    lv = literal(f) if f["has_default"] else None
    if not f["list"]:
        if f["required"]:
            return conv_req(f, f"requireField({src})")
        inner = src if same(f) else f"{src}?.let {{ {conv_opt(f, 'it')} }}"
        return f"({inner}) ?: {lv}" if lv else inner
    mapped = "" if same(f) else f".mapNotNull {{ {conv_opt(f, 'it')} }}"
    if f["required"]:
        return f"requireField({src}){mapped}"
    inner = f"{src}?{mapped}" if mapped else src
    return f"({inner}) ?: {lv}" if lv else inner


def dto_elem(f, x):
    if same(f):
        return x
    if f["kind"] == "model":
        return f"{x}.toDto()"
    if f["kind"] == "enum":
        return f"{x}.raw"
    return {"Date": f"{x}.toString()", "Decimal": f"{x}.toDouble()"}[f["base"]]


def to_dto_expr(f):
    src = f"this.{esc(f['name'])}"
    optional = not f["required"] and not f["has_default"]
    if not f["list"]:
        if same(f):
            return src
        return f"{src}?.let {{ {dto_elem(f, 'it')} }}" if optional else dto_elem(f, src)
    if same(f):
        return src
    m = f".map {{ {dto_elem(f, 'it')} }}"
    return f"{src}?{m}" if optional else f"{src}{m}"


def blank_expr(f, spec):
    if not f["required"]:
        if f["has_default"] and literal(f):
            return literal(f)
        return "null"
    if f["list"]:
        return "emptyList()"
    b, k = f["base"], f["kind"]
    if k == "model":
        return f"{b}.blank()"
    if k == "enum":
        return f"{b}.entries.first()"
    if b in ("String", "URL"):
        return "UUID.randomUUID().toString()" if f["name"] == "id" else '""'
    return {"Int": "0", "Double": "0.0", "Decimal": "BigDecimal.ZERO", "Bool": "false", "Date": "Instant.now()", "UUID": "UUID.randomUUID().toString()"}[b]


RESERVED = set()


class Out:
    def __init__(self, spec):
        self.spec = spec
        self.pkg = spec["app"]["id"]
        self.gp = self.pkg + ".generated"
        self.base = "app/src/main/java/" + self.pkg.replace(".", "/") + "/generated"
        self.files = {}
        self.strings = {}
        self.has_features = False

    def kt(self, rel, text):
        self.files[f"{self.base}/{rel}"] = text

    def string(self, key, text):
        base, n = key, 2
        while self.strings.get(key, text) != text or key in RESERVED:
            key, n = f"{base}_{n}", n + 1
        self.strings[key] = text
        return f"R.string.{key}"








def response_type(ep, spec):
    return type_of(ep["returns"], spec, dto=True) if ep.get("returns") else "Unit"




def gen_network(o):
    spec = o.spec
    base = (spec["data"]["baseUrl"] or "https://example.invalid").rstrip("/") + "/"
    token = spec["data"]["auth"] == "token"
    out = [f"package {o.gp}.data", "",
           "import android.content.Context",
           "import android.security.keystore.KeyGenParameterSpec",
           "import android.security.keystore.KeyProperties",
           "import android.util.Base64",
           "import androidx.datastore.core.DataStore",
           "import androidx.datastore.preferences.core.Preferences",
           "import androidx.datastore.preferences.core.booleanPreferencesKey",
           "import androidx.datastore.preferences.core.edit",
           "import androidx.datastore.preferences.core.stringPreferencesKey",
           "import androidx.datastore.preferences.preferencesDataStore",
           "import dagger.Module",
           "import dagger.Provides",
           "import dagger.hilt.InstallIn",
           "import dagger.hilt.android.qualifiers.ApplicationContext",
           "import dagger.hilt.components.SingletonComponent",
           "import java.io.IOException",
           "import java.security.KeyStore",
           "import javax.crypto.Cipher",
           "import javax.crypto.KeyGenerator",
           "import javax.crypto.SecretKey",
           "import javax.crypto.spec.GCMParameterSpec",
           "import javax.inject.Inject",
           "import javax.inject.Singleton",
           "import kotlinx.coroutines.CancellationException",
           "import kotlinx.coroutines.flow.Flow",
           "import kotlinx.coroutines.flow.MutableSharedFlow",
           "import kotlinx.coroutines.flow.first",
           "import kotlinx.coroutines.flow.map",
           "import kotlinx.coroutines.runBlocking",
           "import kotlinx.serialization.SerializationException",
           "import kotlinx.serialization.Serializable",
           "import kotlinx.serialization.json.Json",
           "import kotlinx.serialization.json.JsonPrimitive",
           "import okhttp3.Authenticator",
           "import okhttp3.RequestBody.Companion.toRequestBody",
           "import okhttp3.Interceptor",
           "import okhttp3.MediaType.Companion.toMediaType",
           "import okhttp3.OkHttpClient",
           "import okhttp3.Request",
           "import okhttp3.Response",
           "import okhttp3.Route",
           "import retrofit2.HttpException",
           "import retrofit2.Retrofit",
           "import retrofit2.converter.kotlinx.serialization.asConverterFactory",
           f"import {o.pkg}.core.error.AppError", "",
           f'const val BASE_URL = {lit(base)}', "",
           "class NetworkVariant(val interceptors: List<Interceptor>)", "",
           'private val Context.settingsStore: DataStore<Preferences> by preferencesDataStore(name = "settings")', "",
           "@Singleton",
           "class SettingsStore @Inject constructor(@ApplicationContext private val context: Context) {",
           "    fun flag(key: String): Flow<Boolean> = context.settingsStore.data.map { it[booleanPreferencesKey(key)] ?: false }", "",
           "    suspend fun setFlag(key: String, value: Boolean) {",
           "        context.settingsStore.edit { it[booleanPreferencesKey(key)] = value }",
           "    }",
           "}", "",
           "class AuthInterceptor @Inject constructor(private val tokens: TokenStore) : Interceptor {",
           "    override fun intercept(chain: Interceptor.Chain): Response {",
           "        val builder = chain.request().newBuilder()",
           '            .header("Accept", "application/json")']
    if token:
        out += ["        runBlocking { tokens.accessToken() }?.let {", '            builder.header("Authorization", "Bearer $it")', "        }"]
    out += ["        return chain.proceed(builder.build())",
            "    }",
            "}", "",
] + gen_auth.android_authenticator() + ["",
            "@Module",
            "@InstallIn(SingletonComponent::class)",
            "object NetworkModule {",
            "    @Provides",
            "    @Singleton",
            "    fun json(): Json = Json {",
            "        ignoreUnknownKeys = true",
            "        explicitNulls = false",
            "        coerceInputValues = true",
            "    }", "",
            "    @Provides",
            "    @Singleton",
            "    fun okHttp(variant: NetworkVariant, auth: AuthInterceptor, authenticator: TokenAuthenticator): OkHttpClient =",
            "        OkHttpClient.Builder()",
            "            .addInterceptor(auth)",
            "            .authenticator(authenticator)",
            "            .apply { variant.interceptors.forEach { addInterceptor(it) } }",
            "            .build()", "",
            "    @Provides",
            "    @Singleton",
            "    fun retrofit(client: OkHttpClient, json: Json): Retrofit =",
            "        Retrofit.Builder()",
            "            .baseUrl(BASE_URL)",
            "            .client(client)",
            '            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))',
            "            .build()",
            "}"]
    return "\n".join(out) + "\n"


def gen_mock(o):
    spec = o.spec
    routes = []
    for ep in spec["endpoints"]:
        data, empty = mock_payload(spec, ep)
        name = ""
        has_empty = "false"
        if data is not None:
            name = f"mock_{ep['id']}"
            o.files[f"app/src/debug/assets/mock/{name}.json"] = dumps(data)
            if empty is not None:
                o.files[f"app/src/debug/assets/mock/{name}_empty.json"] = dumps(empty)
                has_empty = "true"
        routes.append(f'        MockRoute("{ep["method"]}", "{ep["path"]}", "{name}", {has_empty}),')
    routes += gen_auth.android_mock_routes()
    o.files["app/src/debug/assets/mock/mock_auth_tokens.json"] = gen_auth.mock_token_json()
    debug = "app/src/debug/java/" + o.pkg.replace(".", "/") + "/generated/data/"
    release = "app/src/release/java/" + o.pkg.replace(".", "/") + "/generated/data/"
    module = ["@Module", "@InstallIn(SingletonComponent::class)", "object NetworkVariantModule {", "    @Provides", "    @Singleton"]
    o.files[debug + "MockInterceptor.kt"] = "\n".join([
        f"package {o.gp}.data", "",
        "import android.content.Context",
        "import dagger.Module",
        "import dagger.Provides",
        "import dagger.hilt.InstallIn",
        "import dagger.hilt.android.qualifiers.ApplicationContext",
        "import dagger.hilt.components.SingletonComponent",
        "import javax.inject.Singleton",
        "import okhttp3.Interceptor",
        "import okhttp3.MediaType.Companion.toMediaType",
        "import okhttp3.Protocol",
        "import okhttp3.Request",
        "import okhttp3.Response",
        "import okhttp3.ResponseBody.Companion.toResponseBody", "",
        "object MockScenario {",
        "    @Volatile",
        '    var current: String = "data"',
        "}", "",
        "private class MockRoute(val method: String, val pattern: String, val file: String, val hasEmpty: Boolean) {",
        "    fun matches(method: String, path: String): Boolean {",
        "        if (method != this.method) return false",
        "        val want = pattern.split('/').filter { it.isNotEmpty() }",
        "        val have = path.split('/').filter { it.isNotEmpty() }",
        "        if (have.size < want.size) return false",
        "        return want.zip(have.takeLast(want.size)).all { (w, h) -> w.startsWith(\"{\") || w == h }",
        "    }",
        "}", "",
        "class MockInterceptor(private val load: (String) -> String?) : Interceptor {",
        "    private val routes = listOf("] + routes + [
        "    )", "",
        "    override fun intercept(chain: Interceptor.Chain): Response {",
        "        val request = chain.request()",
        "        val scenario = MockScenario.current",
        '        if (scenario == "error") return respond(request, 500, """{"error":"server"}""")',
        "        val route = routes.firstOrNull { it.matches(request.method, request.url.encodedPath) }",
        '            ?: return respond(request, 404, "")',
        '        if (route.file.isEmpty()) return respond(request, 204, "")',
        '        val name = if (scenario == "empty" && route.hasEmpty) "${route.file}_empty" else route.file',
        '        val body = load(name)',
        '            ?: return respond(request, 404, "")',
        "        return respond(request, 200, body)",
        "    }", "",
        "    private fun respond(request: Request, code: Int, body: String): Response =",
        "        Response.Builder()",
        "            .request(request)",
        "            .protocol(Protocol.HTTP_1_1)",
        "            .code(code)",
        '            .message(if (code < 300) "OK" else "Error")',
        '            .body(body.toResponseBody("application/json".toMediaType()))',
        "            .build()",
        "}", ""] + module + [
        "    fun variant(@ApplicationContext context: Context): NetworkVariant = NetworkVariant(listOf(MockInterceptor { name ->",
        '        runCatching { context.assets.open("mock/$name.json").bufferedReader().use { it.readText() } }.getOrNull()',
        "    }))",
        "}"]) + "\n"
    o.files[release + "NetworkVariantModule.kt"] = "\n".join([
        f"package {o.gp}.data", "",
        "import dagger.Module",
        "import dagger.Provides",
        "import dagger.hilt.InstallIn",
        "import dagger.hilt.components.SingletonComponent",
        "import javax.inject.Singleton", ""] + module + [
        "    fun variant(): NetworkVariant = NetworkVariant(emptyList())",
        "}"]) + "\n"






def kt_list_name(ep, page_args=None):
    parts = [ep["id"]]
    for p in path_params(ep["path"]):
        if page_args is None:
            parts.append(f"${p}")
        elif p in page_args:
            parts.append(f"${{route.{p}}}")
        else:
            parts.append("")
    return ".".join(parts)




def gen_state(o):
    s = o.string
    keys = {
        "noInternet": s("nt_error_no_internet", "No internet connection"),
        "unauthorized": s("nt_error_unauthorized", "Please sign in again"),
        "notFound": s("nt_error_not_found", "Not found"),
        "server": s("nt_error_server", "Server error. Try again later"),
        "decoding": s("nt_error_decoding", "Unexpected data from server"),
        "invalidInput": s("nt_error_invalid_input", "Check the fields and try again"),
        "unknown": s("nt_error_unknown", "Something went wrong"),
    }
    for k, v in (("nt_retry", "Retry"), ("nt_cancel", "Cancel"), ("nt_confirm", "Confirm"), ("nt_ok", "OK"), ("nt_back", "Back"),
                 ("nt_close", "Close"), ("nt_add", "Add"), ("nt_none", "None"), ("nt_loading", "Loading"), ("nt_nothing", "Nothing here yet"),
                 ("nt_yes", "Yes"), ("nt_no", "No")):
        s(k, v)
    return "\n".join([
        f"package {o.gp}.ui", "",
        "import android.text.format.DateUtils",
        "import androidx.annotation.StringRes",
        "import androidx.compose.animation.core.RepeatMode",
        "import androidx.compose.animation.core.animateFloat",
        "import androidx.compose.animation.core.infiniteRepeatable",
        "import androidx.compose.animation.core.rememberInfiniteTransition",
        "import androidx.compose.animation.core.tween",
        "import androidx.compose.foundation.background",
        "import androidx.compose.foundation.layout.Arrangement",
        "import androidx.compose.foundation.layout.Box",
        "import androidx.compose.foundation.layout.Column",
        "import androidx.compose.foundation.layout.Row",
        "import androidx.compose.foundation.layout.Spacer",
        "import androidx.compose.foundation.layout.fillMaxSize",
        "import androidx.compose.foundation.layout.fillMaxWidth",
        "import androidx.compose.foundation.layout.height",
        "import androidx.compose.foundation.layout.padding",
        "import androidx.compose.foundation.shape.RoundedCornerShape",
        "import androidx.compose.material3.AlertDialog",
        "import androidx.compose.material3.Button",
        "import androidx.compose.material3.DatePicker",
        "import androidx.compose.material3.DatePickerDialog",
        "import androidx.compose.material3.DropdownMenu",
        "import androidx.compose.material3.DropdownMenuItem",
        "import androidx.compose.material3.ExperimentalMaterial3Api",
        "import androidx.compose.material3.MaterialTheme",
        "import androidx.compose.material3.OutlinedButton",
        "import androidx.compose.material3.Switch",
        "import androidx.compose.material3.Text",
        "import androidx.compose.material3.TextButton",
        "import androidx.compose.material3.rememberDatePickerState",
        "import androidx.compose.runtime.Composable",
        "import androidx.compose.runtime.getValue",
        "import androidx.compose.runtime.mutableStateOf",
        "import androidx.compose.runtime.remember",
        "import androidx.compose.runtime.setValue",
        "import androidx.compose.ui.Alignment",
        "import androidx.compose.ui.Modifier",
        "import androidx.compose.ui.draw.alpha",
        "import androidx.compose.ui.draw.clip",
        "import androidx.compose.ui.res.stringResource",
        "import androidx.compose.ui.semantics.contentDescription",
        "import androidx.compose.ui.semantics.semantics",
        "import androidx.compose.ui.unit.dp",
        "import java.time.Instant",
        "import java.time.ZoneId",
        "import java.time.format.DateTimeFormatter",
        "import java.time.format.FormatStyle",
        f"import {o.pkg}.R",
        f"import {o.pkg}.core.error.AppError", "",
        "sealed interface UiState<out T> {",
        "    data object Loading : UiState<Nothing>",
        "    data object Empty : UiState<Nothing>",
        "    data class Error(val error: AppError) : UiState<Nothing>",
        "    data class Data<T>(val value: T) : UiState<T>",
        "}", "",
        "sealed interface RefreshState {",
        "    data object Loading : RefreshState",
        "    data object Done : RefreshState",
        "    data class Failed(val error: AppError) : RefreshState",
        "}", "",
        "@StringRes",
        "fun AppError.messageRes(): Int = when (this) {",
        f"    AppError.NoInternet -> {keys['noInternet']}",
        f"    AppError.Unauthorized -> {keys['unauthorized']}",
        f"    AppError.NotFound -> {keys['notFound']}",
        f"    is AppError.Server -> {keys['server']}",
        f"    AppError.Decoding -> {keys['decoding']}",
        f"    AppError.InvalidInput -> {keys['invalidInput']}",
        f"    AppError.Unknown -> {keys['unknown']}",
        "}", "",
        "val <T> UiState<T>.valueOrNull: T?", "    get() = (this as? UiState.Data<T>)?.value", "",
        "fun Throwable.asAppError(): AppError = this as? AppError ?: AppError.Unknown", "",
        "object Display {",
        "    fun money(value: java.math.BigDecimal, code: String?): String {",
        "        val format = java.text.NumberFormat.getCurrencyInstance()",
        "        val currency = code?.let { runCatching { java.util.Currency.getInstance(it.uppercase()) }.getOrNull() }",
        "            ?: return java.text.NumberFormat.getNumberInstance().format(value)",
        "        format.currency = currency",
        "        return format.format(value)",
        "    }", "",
        "    fun money(value: Double, code: String?): String = money(java.math.BigDecimal.valueOf(value), code)", "",
        "    fun list(values: List<String>, first: Int): String =",
        '        if (values.size <= first) values.joinToString(", ") else values.take(first).joinToString(", ") + " +${values.size - first}"', "",
        "    fun relative(instant: Instant): String = DateUtils.getRelativeTimeSpanString(instant.toEpochMilli()).toString()", "",
        "    fun dateTime(instant: Instant): String =",
        "        DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT).withZone(ZoneId.systemDefault()).format(instant)",
        "}", "",
        "@Composable",
        "fun LoadingView(modifier: Modifier = Modifier) {",
        "    val transition = rememberInfiniteTransition(label = \"shimmer\")",
        "    val alpha by transition.animateFloat(",
        "        initialValue = 0.3f,",
        "        targetValue = 0.8f,",
        "        animationSpec = infiniteRepeatable(tween(800), RepeatMode.Reverse),",
        "        label = \"alpha\",",
        "    )",
        "    val description = stringResource(R.string.nt_loading)",
        "    Column(",
        "        modifier = modifier.fillMaxSize().padding(16.dp).semantics { contentDescription = description },",
        "        verticalArrangement = Arrangement.spacedBy(12.dp),",
        "    ) {",
        "        repeat(6) {",
        "            Box(",
        "                Modifier",
        "                    .fillMaxWidth()",
        "                    .height(56.dp)",
        "                    .clip(RoundedCornerShape(12.dp))",
        "                    .alpha(alpha)",
        "                    .background(MaterialTheme.colorScheme.surfaceVariant),",
        "            )",
        "        }",
        "    }",
        "}", "",
        "@Composable",
        "fun EmptyView(text: String, actionLabel: String? = null, onAction: (() -> Unit)? = null) {",
        "    Column(",
        "        modifier = Modifier.fillMaxSize().padding(24.dp),",
        "        verticalArrangement = Arrangement.Center,",
        "        horizontalAlignment = Alignment.CenterHorizontally,",
        "    ) {",
        "        Text(text, style = MaterialTheme.typography.titleMedium)",
        "        if (actionLabel != null && onAction != null) {",
        "            Spacer(Modifier.height(16.dp))",
        "            Button(onClick = onAction) { Text(actionLabel) }",
        "        }",
        "    }",
        "}", "",
        "@Composable",
        "fun ErrorView(error: AppError, onRetry: () -> Unit) {",
        "    Column(",
        "        modifier = Modifier.fillMaxSize().padding(24.dp),",
        "        verticalArrangement = Arrangement.Center,",
        "        horizontalAlignment = Alignment.CenterHorizontally,",
        "    ) {",
        "        Text(stringResource(error.messageRes()), style = MaterialTheme.typography.titleMedium)",
        "        Spacer(Modifier.height(16.dp))",
        "        Button(onClick = onRetry) { Text(stringResource(R.string.nt_retry)) }",
        "    }",
        "}", "",
        "@Composable",
        "fun ErrorDialog(error: AppError?, onDismiss: () -> Unit) {",
        "    if (error == null) return",
        "    AlertDialog(",
        "        onDismissRequest = onDismiss,",
        "        confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.nt_ok)) } },",
        "        text = { Text(stringResource(error.messageRes())) },",
        "    )",
        "}", "",
        "@Composable",
        "fun ConfirmDialog(visible: Boolean, title: String, onConfirm: () -> Unit, onDismiss: () -> Unit) {",
        "    if (!visible) return",
        "    AlertDialog(",
        "        onDismissRequest = onDismiss,",
        "        title = { Text(title) },",
        "        confirmButton = { TextButton(onClick = onConfirm) { Text(stringResource(R.string.nt_confirm)) } },",
        "        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.nt_cancel)) } },",
        "    )",
        "}", "",
        "@Composable",
        "fun SwitchRow(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {",
        "    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {",
        "        Text(label, modifier = Modifier.weight(1f))",
        "        Switch(checked = checked, onCheckedChange = onChange)",
        "    }",
        "}", "",
        "@Composable",
        "fun ValueRow(label: String, value: String) {",
        "    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {",
        "        Text(label, modifier = Modifier.weight(1f))",
        "        Text(value, color = MaterialTheme.colorScheme.onSurfaceVariant)",
        "    }",
        "}", "",
        "@Composable",
        "fun OptionsField(label: String, values: List<String>, selected: Int, allowNone: Boolean, onSelect: (Int) -> Unit) {",
        "    var open by remember { mutableStateOf(false) }",
        "    val none = stringResource(R.string.nt_none)",
        "    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {",
        "        Text(label, modifier = Modifier.weight(1f))",
        "        Box {",
        "            OutlinedButton(onClick = { open = true }) { Text(values.getOrNull(selected) ?: none) }",
        "            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {",
        "                if (allowNone) {",
        "                    DropdownMenuItem(text = { Text(none) }, onClick = { open = false; onSelect(-1) })",
        "                }",
        "                values.forEachIndexed { index, value ->",
        "                    DropdownMenuItem(text = { Text(value) }, onClick = { open = false; onSelect(index) })",
        "                }",
        "            }",
        "        }",
        "    }",
        "}", "",
        "@OptIn(ExperimentalMaterial3Api::class)",
        "@Composable",
        "fun DateField(label: String, value: Instant?, onChange: (Instant) -> Unit) {",
        "    var open by remember { mutableStateOf(false) }",
        "    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {",
        "        Text(label, modifier = Modifier.weight(1f))",
        '        OutlinedButton(onClick = { open = true }) { Text(value?.let { Display.dateTime(it) } ?: "-") }',
        "    }",
        "    if (open) {",
        "        val state = rememberDatePickerState(initialSelectedDateMillis = value?.toEpochMilli())",
        "        DatePickerDialog(",
        "            onDismissRequest = { open = false },",
        "            confirmButton = {",
        "                TextButton(onClick = {",
        "                    state.selectedDateMillis?.let { onChange(Instant.ofEpochMilli(it)) }",
        "                    open = false",
        "                }) { Text(stringResource(R.string.nt_ok)) }",
        "            },",
        "            dismissButton = { TextButton(onClick = { open = false }) { Text(stringResource(R.string.nt_cancel)) } },",
        "        ) {",
        "            DatePicker(state = state)",
        "        }",
        "    }",
        "}",
    ]) + "\n"


def fmt(step, x, rule=None):
    b, k = step["base"], step["kind"]
    if k == "enum":
        return f"{x}.label()"
    if k == "model":
        return '""'
    if b in ("String", "URL", "UUID"):
        return x
    if b in ("Int", "Double", "Bool"):
        return f"{x}.toString()"
    if b == "Decimal":
        return f"{x}.toPlainString()"
    return f"Display.relative({x})" if rule_relative(rule) else f"Display.dateTime({x})"


def display(spec, model, path, base, rule=None):
    steps = bind_steps(spec, model, path)
    expr = base
    opt = False
    for i, s in enumerate(steps):
        expr += ("?." if opt else ".") + esc(s["name"])
        if i < len(steps) - 1:
            opt = opt or s["optional"]
    last = steps[-1]
    final_opt = opt or last["optional"]
    cur = money_currency(spec, model, steps)
    if cur and not rule:
        parent = expr[: expr.rfind(".")].rstrip("?")
        sep = "?." if (len(steps) > 1 and opt) else "."
        code = f"{parent}{sep}{esc(cur['name'])}"
        if cur["kind"] == "enum":
            code += ("?.raw" if not cur["required"] or sep == "?." else ".raw")
        if final_opt:
            return f"({expr}?.let {{ Display.money(it, {code}) }}).orEmpty()"
        return f"Display.money({expr}, {code})"
    if last["list"]:
        inner = fmt(last, "it", rule)
        n = rule_first(rule)
        joined = (lambda v: f"Display.list({v}.map {{ {inner} }}, {n})") if n else (lambda v: f'{v}.joinToString(", ") {{ {inner} }}')
        if final_opt:
            return f"({expr}?.let {{ v -> {joined('v')} }}).orEmpty()"
        return joined(expr)
    if final_opt:
        f = fmt(last, "it", rule)
        return f"({expr}).orEmpty()" if f == "it" else f"({expr}?.let {{ {f} }}).orEmpty()"
    return fmt(last, expr, rule)


def gen_components(o):
    spec = o.spec
    out = [f"package {o.gp}.ui", "", "import androidx.compose.foundation.background", "import androidx.compose.foundation.clickable",
           "import androidx.compose.foundation.layout.Arrangement", "import androidx.compose.foundation.layout.Column", "import androidx.compose.foundation.layout.Row",
           "import androidx.compose.foundation.layout.size", "import androidx.compose.foundation.shape.RoundedCornerShape", "import androidx.compose.ui.draw.clip",
           "import androidx.compose.ui.layout.ContentScale", "import androidx.compose.ui.res.stringResource", "import coil3.compose.AsyncImage", f"import {o.pkg}.R",
           "import androidx.compose.foundation.layout.Box", "import androidx.compose.material3.Icon", "import androidx.compose.ui.Alignment",
           "import androidx.compose.ui.res.painterResource", "import androidx.compose.ui.semantics.clearAndSetSemantics",
           "import androidx.compose.foundation.layout.fillMaxWidth", "import androidx.compose.foundation.layout.padding",
           "import androidx.compose.material3.MaterialTheme", "import androidx.compose.material3.Text", "import androidx.compose.runtime.Composable",
           "import androidx.compose.ui.Modifier", "import androidx.compose.ui.semantics.semantics", "import androidx.compose.ui.text.style.TextOverflow",
           "import androidx.compose.ui.unit.dp", f"import {o.gp}.model.*", ""]
    for name, c in spec["components"].items():
        img = next((f for f in c["fields"] if image_steps(spec, c["model"], f["bind"])), None)
        texts = [f for f in c["fields"] if f is not img]
        out += ["@Composable", f"fun {name}(item: {c['model']}, onClick: (() -> Unit)? = null) {{", "    Row(",
                "        modifier = Modifier", "            .fillMaxWidth()", "            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)",
                "            .padding(horizontal = 16.dp, vertical = 12.dp)", "            .semantics(mergeDescendants = true) {},",
                "        horizontalArrangement = Arrangement.spacedBy(12.dp),", "    ) {"]
        if img:
            steps = image_steps(spec, c["model"], img["bind"]) or []
            url = "item" + "".join(("?." if i and steps[i - 1]["optional"] else ".") + esc(s["name"]) for i, s in enumerate(steps))
            out += ["        Box(",
                    "            Modifier.size(72.dp).clip(RoundedCornerShape(10.dp)).background(MaterialTheme.colorScheme.surfaceVariant),",
                    "            contentAlignment = Alignment.Center,", "        ) {",
                    f"            Icon(painterResource(R.drawable.nt_ic_image), contentDescription = stringResource({o.string('nt_image', 'Image')}), tint = MaterialTheme.colorScheme.onSurfaceVariant)",
                    "            AsyncImage(", f"                model = {url},", f"                contentDescription = stringResource({o.string('nt_image', 'Image')}),",
                    "                contentScale = ContentScale.Crop,", "                modifier = Modifier.matchParentSize().clearAndSetSemantics {},", "            )", "        }"]
        out.append("        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {")
        for i, f in enumerate(texts):
            expr = display(spec, c["model"], f["bind"], "item", f.get("rule"))
            n = rule_lines(f.get("rule"))
            if i == 0:
                out.append(f"            Text({expr}, style = MaterialTheme.typography.titleMedium)")
            else:
                extra = f", maxLines = {n}, overflow = TextOverflow.Ellipsis" if n else ""
                out.append(f"            Text({expr}, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant{extra})")
        out += ["        }", "    }", "}", ""]
    return "\n".join(out).rstrip() + "\n"


def route_name(page):
    return page_type(page) + "Route"


def route_expr(spec, target, args):
    page = pages_by_n(spec)[target]
    if not page["args"]:
        return route_name(page)
    parts = []
    for a, t in page["args"].items():
        v = args.get(a)
        if v is None:
            v = {"Int": "0", "Double": "0.0", "Boolean": "false"}.get(route_type(t, spec), '""')
        parts.append(f"{a} = {v}")
    return f"{route_name(page)}({', '.join(parts)})"


def gen_routes(o):
    spec = o.spec
    tabs = [p for p in spec["pages"] if p["tab"]]
    start = tabs[0] if tabs else spec["pages"][0]
    out = [f"package {o.gp}.navigation", "",
           "import androidx.compose.foundation.layout.WindowInsets",
           "import androidx.compose.foundation.layout.padding",
           "import androidx.compose.material.icons.Icons",
           "import androidx.compose.material.icons.automirrored.filled.List",
           "import androidx.compose.material.icons.filled.*",
           "import androidx.compose.material3.ExperimentalMaterial3Api",
           "import androidx.compose.material3.Icon",
           "import androidx.compose.material3.IconButton",
           "import androidx.compose.material3.ModalBottomSheet",
           "import androidx.compose.material3.NavigationBar",
           "import androidx.compose.material3.NavigationBarItem",
           "import androidx.compose.material3.Scaffold",
           "import androidx.compose.material3.Text",
           "import androidx.compose.material3.rememberModalBottomSheetState",
           "import androidx.compose.runtime.Composable",
           "import androidx.compose.runtime.CompositionLocalProvider",
           "import androidx.compose.runtime.Stable",
           "import androidx.compose.runtime.getValue",
           "import androidx.compose.runtime.mutableStateListOf",
           "import androidx.compose.runtime.mutableStateMapOf",
           "import androidx.compose.runtime.mutableStateOf",
           "import androidx.compose.runtime.remember",
           "import androidx.compose.runtime.setValue",
           "import androidx.compose.runtime.snapshots.SnapshotStateList",
           "import androidx.compose.runtime.staticCompositionLocalOf",
           "import androidx.compose.ui.Modifier",
           "import androidx.compose.ui.res.painterResource",
           "import androidx.compose.ui.res.stringResource",
           "import androidx.lifecycle.viewmodel.navigation3.rememberViewModelStoreNavEntryDecorator",
           "import androidx.navigation3.runtime.NavEntry",
           "import androidx.navigation3.runtime.NavKey",
           "import androidx.navigation3.runtime.rememberSaveableStateHolderNavEntryDecorator",
           "import androidx.navigation3.ui.NavDisplay",
           "import kotlinx.serialization.Serializable",
           f"import {o.pkg}.R",
           f"import {o.gp}.pages.*"] + ([f"import {o.pkg}.features.*"] if o.has_features else []) + [""]
    for p in spec["pages"]:
        if p["args"]:
            args = ", ".join(f"val {a}: {route_type(t, spec)}" for a, t in p["args"].items())
            out += ["@Serializable", f"data class {route_name(p)}({args}) : NavKey", ""]
        else:
            out += ["@Serializable", f"data object {route_name(p)} : NavKey", ""]
    out += ["@Stable",
            "class Router(start: NavKey, val tabs: List<NavKey>) {",
            "    var tab by mutableStateOf(start)",
            "        private set",
            "    var sheet by mutableStateOf<NavKey?>(null)",
            "    val sheetStack = mutableStateListOf<NavKey>()",
            "    var root by mutableStateOf<NavKey?>(null)",
            "        private set",
            "    var result by mutableStateOf<String?>(null)",
            "    private val stacks = mutableStateMapOf<NavKey, SnapshotStateList<NavKey>>()", "",
            "    init {",
            "        (tabs + start).forEach { stacks[it] = mutableStateListOf(it) }",
            "    }", "",
            "    val current: SnapshotStateList<NavKey>",
            "        get() = stacks.getValue(root ?: tab)", "",
            "    val canGoBack: Boolean",
            "        get() = current.size > 1", "",
            "    fun push(key: NavKey) {",
            "        if (sheet != null) sheetStack.add(key) else current.add(key)",
            "    }", "",
            "    fun present(key: NavKey) {",
            "        sheetStack.clear()",
            "        sheet = key",
            "    }", "",
            "    fun replace(key: NavKey) {",
            "        sheet = null",
            "        stacks.clear()",
            "        stacks[key] = mutableStateListOf(key)",
            "        root = key",
            "    }", "",
            "    fun select(key: NavKey) {",
            "        sheet = null",
            "        if (!stacks.containsKey(key)) stacks[key] = mutableStateListOf(key)",
            "        tab = key",
            "    }", "",
            "    fun back(result: String? = null) {",
            "        this.result = result",
            "        if (sheet != null) {",
            "            if (sheetStack.isEmpty()) sheet = null else sheetStack.removeAt(sheetStack.lastIndex)",
            "        } else if (current.size > 1) {",
            "            current.removeAt(current.lastIndex)",
            "        }",
            "    }"]
    for p in spec["pages"]:
        params = ", ".join(f"{a}: {route_type(t, spec)}" for a, t in p["args"].items())
        out += ["", f"    fun open{page_type(p)}({params}) = push({route_expr(spec, p['n'], {a: a for a in p['args']})})"]
    out += ["}", "",
            'val LocalRouter = staticCompositionLocalOf<Router> { error("Router missing") }',
            "val LocalInSheet = staticCompositionLocalOf { false }", "",
            "@Composable",
            "fun NavIcon() {",
            "    val router = LocalRouter.current",
            "    val inSheet = LocalInSheet.current",
            "    if (inSheet && router.sheetStack.isEmpty()) {",
            "        IconButton(onClick = { router.sheet = null }) {",
            "            Icon(painterResource(R.drawable.nt_ic_close), contentDescription = stringResource(R.string.nt_close))",
            "        }",
            "    } else if (inSheet || router.canGoBack) {",
            "        IconButton(onClick = { router.back() }) {",
            "            Icon(painterResource(R.drawable.nt_ic_back), contentDescription = stringResource(R.string.nt_back))",
            "        }",
            "    }",
            "}", "",
            "@Composable",
            "fun RouteContent(key: NavKey) {",
            "    when (key) {"]
    for p in spec["pages"]:
        if p["args"]:
            out.append(f"        is {route_name(p)} -> {page_type(p)}Screen(key)")
        else:
            out.append(f"        is {route_name(p)} -> {page_type(p)}Screen()")
    out += ["        else -> Unit", "    }", "}", ""]
    tab_list = ", ".join(route_name(p) for p in tabs)
    out += ["@OptIn(ExperimentalMaterial3Api::class)",
            "@Composable",
            "fun AppNavigation() {",
            f"    val router = remember {{ Router(start = {route_expr(spec, start['n'], {})}, tabs = listOf({tab_list})) }}",
            "    val launchContext = androidx.compose.ui.platform.LocalContext.current",
            "    androidx.compose.runtime.LaunchedEffect(Unit) {",
            "        DebugLaunch.route(DebugLaunch.name(launchContext))?.let { router.replace(it) }",
            "    }",
            "    CompositionLocalProvider(LocalRouter provides router) {",
            "        Scaffold(",
            "            contentWindowInsets = WindowInsets(0, 0, 0, 0),",
            "            bottomBar = {",
            "                if (router.root == null && router.tabs.isNotEmpty()) {",
            "                    NavigationBar {"]
    for p in tabs:
        label = o.string(gen_l10n.page_key(p, "tab"), page_label(p))
        letter = p["name"][:1].upper()
        out += ["                        NavigationBarItem(",
                f"                            selected = router.tab == {route_name(p)},",
                f"                            onClick = {{ router.select({route_name(p)}) }},",
                (f"                            icon = {{ Icon({ICONS[p['icon']][1]}, contentDescription = null) }},"
                 if p.get("icon") else f"                            icon = {{ Text({lit(letter)}) }},"),
                f"                            label = {{ Text(stringResource({label})) }},",
                "                        )"]
    out += ["                    }",
            "                }",
            "            },",
            "        ) { padding ->",
            "            NavDisplay(",
            "                backStack = router.current,",
            "                modifier = Modifier.padding(padding),",
            "                onBack = { router.back() },",
            "                entryDecorators = listOf(",
            "                    rememberSaveableStateHolderNavEntryDecorator(),",
            "                    rememberViewModelStoreNavEntryDecorator(),",
            "                ),",
            "                entryProvider = { key -> NavEntry(key) { RouteContent(it) } },",
            "            )",
            "        }",
            "        val sheet = router.sheet",
            "        if (sheet != null) {",
            "            ModalBottomSheet(",
            "                onDismissRequest = { router.sheet = null },",
            "                sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),",
            "            ) {",
            "                CompositionLocalProvider(LocalInSheet provides true) {",
            "                    NavDisplay(",
            "                        backStack = listOf(sheet) + router.sheetStack,",
            "                        onBack = { router.back() },",
            "                        entryDecorators = listOf(",
            "                            rememberSaveableStateHolderNavEntryDecorator(),",
            "                            rememberViewModelStoreNavEntryDecorator(),",
            "                        ),",
            "                        entryProvider = { key -> NavEntry(key) { RouteContent(it) } },",
            "                    )",
            "                }",
            "            }",
            "        }",
            "    }",
            "}"]
    return "\n".join(out) + "\n"


def gen_app_root(o):
    root = gen_auth.android_root(o.spec)
    if root:
        return root
    return "\n".join([f"package {o.gp}", "", "import androidx.compose.runtime.Composable", f"import {o.gp}.navigation.AppNavigation", "",
                      "@Composable", "fun AppRoot() {", "    AppNavigation()", "}"]) + "\n"


PAGE_IMPORTS = [
    "import androidx.compose.ui.platform.testTag",
    "import androidx.compose.ui.semantics.semantics",
    "import androidx.compose.ui.semantics.testTagsAsResourceId",
    "import androidx.compose.foundation.background",
    "import androidx.compose.foundation.shape.RoundedCornerShape",
    "import androidx.compose.ui.Alignment",
    "import androidx.compose.ui.draw.clip",
    "import androidx.compose.ui.semantics.clearAndSetSemantics",
    "import androidx.compose.ui.layout.ContentScale",
    "import coil3.compose.AsyncImage",
    "import androidx.compose.foundation.layout.*",
    "import androidx.compose.foundation.lazy.LazyColumn",
    "import androidx.compose.foundation.lazy.items",
    "import androidx.compose.foundation.rememberScrollState",
    "import androidx.compose.foundation.verticalScroll",
    "import androidx.compose.material3.*",
    "import androidx.compose.runtime.*",
    "import androidx.compose.ui.Modifier",
    "import androidx.compose.ui.res.painterResource",
    "import androidx.compose.ui.res.stringResource",
    "import androidx.compose.ui.unit.dp",
    "import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel",
    "import androidx.lifecycle.ViewModel",
    "import androidx.lifecycle.compose.collectAsStateWithLifecycle",
    "import androidx.lifecycle.viewModelScope",
    "import dagger.assisted.Assisted",
    "import dagger.assisted.AssistedFactory",
    "import dagger.assisted.AssistedInject",
    "import dagger.hilt.android.lifecycle.HiltViewModel",
    "import javax.inject.Inject",
    "import kotlinx.coroutines.flow.MutableStateFlow",
    "import kotlinx.coroutines.flow.SharingStarted",
    "import kotlinx.coroutines.flow.StateFlow",
    "import kotlinx.coroutines.flow.asStateFlow",
    "import kotlinx.coroutines.flow.combine",
    "import kotlinx.coroutines.flow.flowOf",
    "import kotlinx.coroutines.flow.stateIn",
    "import kotlinx.coroutines.flow.update",
    "import kotlinx.coroutines.launch",
]


class PageCtx:
    def __init__(self, o, page):
        self.o = o
        self.spec = o.spec
        self.page = page
        self.data = page_data(page, o.spec)
        self.model = self.data["model"] if self.data else None
        self.eps = endpoint_by_id(o.spec)
        self.actions = [e for e in page["elements"] if e.get("load") and e["type"] != "list" and e.get("load") in self.eps]
        self.name = page_type(page)
        self.repos = []
        if self.model:
            self.use_repo(self.model)
        for e in self.actions:
            self.use_repo(endpoint_model(self.eps[e["load"]], o.spec))

    def use_repo(self, model):
        if model not in self.repos:
            self.repos.append(model)

    def rprop(self, model):
        return camel(repo_name(model))

    def s(self, e, fallback=""):
        t = e.get("text") or fallback
        key = gen_l10n.text_key(self.spec, self.page, t, gen_l10n.snake(e.get("bind") or "") or gen_l10n.snake(e["type"]))
        return f"stringResource({self.o.string(key, t)})"

    def title(self):
        return next((x for x in self.page["elements"] if x["type"] == "title"), None)

    def page_title(self):
        t = self.title()
        if t and not t.get("bind"):
            return self.s(t, self.page["name"])
        key = gen_l10n.page_key(self.page, "title")
        return f"stringResource({self.o.string(key, self.page['name'])})"

    def resolve(self, path, item):
        if path in self.page["args"]:
            return f"route.{path}"
        if item and self.model and path.split(".")[0] in self.spec["models"][self.model]:
            steps = bind_steps(self.spec, self.model, path)
            if not any(s["optional"] for s in steps):
                return f"{item}.{path}"
            chain = item + "".join(("?." if i and steps[i - 1]["optional"] else ".") + s["name"] for i, s in enumerate(steps))
            return f"{chain}.orEmpty()" if steps[-1]["base"] == "String" and not steps[-1]["list"] else chain
        return '""'


def header(ctx):
    o = ctx.o
    return [f"package {o.gp}.pages", ""] + PAGE_IMPORTS + [f"import {o.pkg}.R", f"import {o.pkg}.core.error.AppError",
                                                         f"import {o.gp}.data.*", f"import {o.gp}.model.*",
                                                         f"import {o.gp}.navigation.*", f"import {o.gp}.ui.*", ""]


def vm_header(ctx, extra_deps=()):
    deps = [f"private val {ctx.rprop(m)}: {repo_name(m)}" for m in ctx.repos] + list(extra_deps)
    name = ctx.name
    if ctx.page["args"]:
        out = [f"@HiltViewModel(assistedFactory = {name}ViewModel.Factory::class)",
               f"class {name}ViewModel @AssistedInject constructor(", f"    @Assisted val route: {route_name(ctx.page)},"]
    else:
        out = ["@HiltViewModel", f"class {name}ViewModel @Inject constructor("]
    out += [f"    {d}," for d in deps]
    out += [") : ViewModel() {"]
    if ctx.page["args"]:
        out += ["    @AssistedFactory", "    interface Factory {", f"        fun create(route: {route_name(ctx.page)}): {name}ViewModel", "    }", ""]
    out += ["    private val _actionError = MutableStateFlow<AppError?>(null)", "    val actionError: StateFlow<AppError?> = _actionError.asStateFlow()", "",
            "    fun dismissError() {", "        _actionError.value = null", "    }"]
    return out


def screen_vm(ctx):
    if ctx.page["args"]:
        return f"viewModel: {ctx.name}ViewModel = hiltViewModel<{ctx.name}ViewModel, {ctx.name}ViewModel.Factory>(creationCallback = {{ it.create(route) }})"
    return f"viewModel: {ctx.name}ViewModel = hiltViewModel()"


def screen_sig(ctx):
    params = []
    if ctx.page["args"]:
        params.append(f"route: {route_name(ctx.page)}")
    params.append(screen_vm(ctx))
    return ["@OptIn(ExperimentalMaterial3Api::class)", "@Composable", f"fun {ctx.name}Screen({', '.join(params)}) {{",
            "    val router = LocalRouter.current"]


def ep_args(ctx, ep, item):
    spec = ctx.spec
    args = []
    for p in path_params(ep["path"]):
        if p in ctx.page["args"]:
            v = f"route.{p}.toString()"
        elif item and ctx.model and p in spec["models"][ctx.model]:
            v = f"{item}.{esc(p)}.toString()"
        else:
            v = '""'
        args.append(v)
    if ep.get("body"):
        is_list, base = split_type(ep["body"])
        if item and base == ctx.model and not is_list:
            args.append(item)
        elif kind(base, spec) == "model":
            args.append("emptyList()" if is_list else f"{base}.blank()")
        else:
            args.append('""')
    return args


def action_fun(ctx, e):
    ep = ctx.eps[e["load"]]
    k = ctx.page["kind"]
    item = "draft.value" if k == "form" else ("item" if k == "detail" else None)
    m = endpoint_model(ep, ctx.spec)
    lines = [f"    fun perform{e['id']}(onDone: () -> Unit) {{", "        viewModelScope.launch {"]
    if k == "detail":
        lines.append("            val item = uiState.value.valueOrNull ?: return@launch")
    lines += ["            try {", f"                {ctx.rprop(m)}.{ep['id']}({', '.join(ep_args(ctx, ep, item))})", "                onDone()",
              "            } catch (e: AppError) {", "                _actionError.value = e", "            }", "        }", "    }"]
    return lines


def nav_stmt(ctx, link, item):
    spec = ctx.spec
    if link["kind"] == "back":
        r = link.get("result")
        return f"router.back({lit(r)})" if r else "router.back()"
    target = pages_by_n(spec)[link["to"]]
    args = {}
    for a, t in target["args"].items():
        src = link.get("args", {}).get(a)
        if src:
            v = ctx.resolve(src, item)
            if route_type(t, spec) == "String" and v != '""':
                v = f"{v}.toString()"
            args[a] = v
    r = route_expr(spec, link["to"], args)
    return {"push": f"router.push({r})", "sheet": f"router.present({r})", "replace": f"router.replace({r})", "tab": f"router.select({r})"}[link["kind"]]


def trigger(ctx, e, item):
    nav = nav_stmt(ctx, e["link"], item) if e.get("link") else ""
    if e in ctx.actions:
        return f"viewModel.perform{e['id']} {{ {nav} }}"
    return nav


def fab(ctx, item):
    acts = [e for e in ctx.page["elements"] if e["type"] == "primary-action"]
    if not acts:
        return []
    e = acts[0]
    t = e.get("text") or "+"
    tag = f'modifier = Modifier.testTag("{test_tag(ctx.page, e["id"])}")'
    if t == "+":
        return [f"FloatingActionButton(onClick = {{ {trigger(ctx, e, item)} }}, {tag}) {{",
                "    Icon(painterResource(R.drawable.nt_ic_add), contentDescription = stringResource(R.string.nt_add))", "}"]
    return [f"ExtendedFloatingActionButton(onClick = {{ {trigger(ctx, e, item)} }}, {tag}) {{ Text({ctx.s(e)}) }}"]


def indent(lines, n):
    return [(" " * n + l) if l else l for l in lines]


def test_tag(page, what):
    return f"{gen_l10n.snake(page_type(page))}.{what}"


def element_ui(ctx, e, item, editable):
    lines = _element_ui(ctx, e, item, editable)
    if not lines:
        return lines
    return [f'Box(Modifier.testTag("{test_tag(ctx.page, e["id"])}")) {{'] + ["    " + x for x in lines] + ["}"]


def _element_ui(ctx, e, item, editable):
    spec, t = ctx.spec, e["type"]
    model = ctx.model
    bind = e.get("bind")
    label = ctx.s(e, bind or "")
    steps = bind_steps(spec, model, bind) if bind and model else None
    simple = steps and len(steps) == 1 and not steps[0]["list"]
    if t in ("title", "primary-action", "back", "list", "search"):
        return []
    if t == "text":
        if bind and item and model:
            return [f"Text({display(spec, model, bind, item)}, style = MaterialTheme.typography.bodyLarge)"]
        return [f"Text({label}, style = MaterialTheme.typography.bodyLarge)"]
    if t == "section":
        return [f"Text({label}, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)"]
    if t == "divider":
        return ["HorizontalDivider()"]
    if t == "image":
        if bind and item and steps and steps[-1]["base"] == "URL" and not steps[-1]["list"]:
            url = item + "".join(("?." if i and steps[i - 1]["optional"] else ".") + esc(s["name"]) for i, s in enumerate(steps))
            desc = f"stringResource({ctx.o.string('nt_image', 'Image')})"
            return ["Box(", "    Modifier.fillMaxWidth().height(220.dp).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceVariant),",
                    "    contentAlignment = Alignment.Center,", ") {",
                    f"    Icon(painterResource(R.drawable.nt_ic_image), contentDescription = {desc}, tint = MaterialTheme.colorScheme.onSurfaceVariant)",
                    "    AsyncImage(", f"        model = {url},", f"        contentDescription = {desc},", "        contentScale = ContentScale.Crop,",
                    "        modifier = Modifier.matchParentSize().clearAndSetSemantics {},", "    )", "}"]
        return ["Box(Modifier.fillMaxWidth().height(160.dp).background(MaterialTheme.colorScheme.surfaceVariant))"]
    if t == "button":
        return [f"Button(onClick = {{ {trigger(ctx, e, item)} }}, modifier = Modifier.fillMaxWidth()) {{ Text({label}) }}"]
    if t == "confirm":
        return [f"TextButton(onClick = {{ show{e['id']} = true }}) {{ Text({label}, color = MaterialTheme.colorScheme.error) }}",
                f"ConfirmDialog(visible = show{e['id']}, title = {label}, onConfirm = {{ show{e['id']} = false; {trigger(ctx, e, item)} }}, onDismiss = {{ show{e['id']} = false }})"]
    if t in ("custom", "tabs"):
        return [f"Text({label})"]
    if editable and simple and steps:
        s = steps[0]
        f = esc(s["name"])
        cur = f"{item}.{f}"
        opt = s["optional"]
        upd = lambda v: f"viewModel.update {{ it.copy({f} = {v}) }}"
        if t == "input" and s["kind"] == "prim":
            if s["base"] in ("String", "URL", "UUID"):
                val = f"{cur}.orEmpty()" if opt else cur
                newv = "v.ifEmpty { null }" if opt else "v"
                return [f"OutlinedTextField(value = {val}, onValueChange = {{ v -> {upd(newv)} }}, label = {{ Text({label}) }}, modifier = Modifier.fillMaxWidth())"]
            conv = {"Int": "toIntOrNull()", "Double": "toDoubleOrNull()", "Decimal": "toBigDecimalOrNull()"}.get(s["base"])
            if conv:
                val = f"{cur}?.toString().orEmpty()" if opt else f"{cur}.toString()"
                newv = f"v.{conv}" if opt else f"v.{conv} ?: it.{f}"
                return [f"OutlinedTextField(value = {val}, onValueChange = {{ v -> {upd(newv)} }}, label = {{ Text({label}) }}, modifier = Modifier.fillMaxWidth())"]
        if t == "toggle" and s["base"] == "Bool":
            val = f"{cur} == true" if opt else cur
            return [f"SwitchRow({label}, {val}) {{ v -> {upd('v')} }}"]
        if t == "date" and s["base"] == "Date":
            return [f"DateField({label}, {cur}) {{ v -> {upd('v')} }}"]
        if t == "options" and s["kind"] == "enum":
            en = s["base"]
            sel = f"{cur}?.ordinal ?: -1" if opt else f"{cur}.ordinal"
            newv = f"{en}.entries.getOrNull(i)" if opt else f"{en}.entries.getOrNull(i) ?: it.{f}"
            return [f"OptionsField({label}, {en}.entries.map {{ it.label() }}, {sel}, {'true' if opt else 'false'}) {{ i -> {upd(newv)} }}"]
    if t == "toggle" and not bind:
        return [f"SwitchRow({label}, setting{e['id']}) {{ v -> viewModel.setFlag(\"setting.{ctx.page['n']}.{e['id']}\", v) }}"]
    if bind and item and model:
        return [f"ValueRow({label}, {display(spec, model, bind, item)})"]
    return [f'ValueRow({label}, "-")']


def confirm_states(ctx):
    return [f"    var show{e['id']} by remember {{ mutableStateOf(false) }}" for e in ctx.page["elements"] if e["type"] == "confirm"]


def scaffold(ctx, fab_lines, body, item=None):
    title = ctx.page_title()
    t = ctx.title()
    if t and t.get("bind") and item and ctx.model:
        title = f"{item}?.let {{ {display(ctx.spec, ctx.model, t['bind'], 'it')} }}.orEmpty()"
    out = ["    Scaffold(", "        modifier = Modifier.semantics { testTagsAsResourceId = true },",
           f"        topBar = {{ TopAppBar(title = {{ Text({title}) }}, navigationIcon = {{ NavIcon() }}) }},"]
    if fab_lines:
        out += ["        floatingActionButton = {"] + indent(fab_lines, 12) + ["        },"]
    out += ["    ) { padding ->"] + indent(body, 8) + ["    }"]
    return out


def fetch_call(ctx, ep):
    args = [f"route.{p}.toString()" if p in ctx.page["args"] else '""' for p in path_params(ep["path"])]
    return f"{ctx.rprop(endpoint_model(ep, ctx.spec))}.{ep['id']}({', '.join(args)})"


def gen_list_page(ctx):
    spec, page = ctx.spec, ctx.page
    d = ctx.data
    model = d["model"]
    comp = spec["components"][d["component"]]
    ep = d["endpoint"]
    rp = ctx.rprop(model)
    search = next((e for e in page["elements"] if e["type"] == "search"), None)
    strings = [display(spec, model, f["bind"], "item") for f in comp["fields"]
               if bind_steps(spec, model, f["bind"])[-1]["base"] == "String" and not bind_steps(spec, model, f["bind"])[-1]["list"]]
    observe = f'observeList("{kt_list_name(ep, page["args"])}")' if ep and ep["method"] == "GET" else "observeAll()"
    out = header(ctx) + vm_header(ctx)
    out += ["", f"    private val refresh = MutableStateFlow<RefreshState>({'RefreshState.Loading' if ep else 'RefreshState.Done'})",
            '    val query = MutableStateFlow("")', "",
            f"    val uiState: StateFlow<UiState<List<{model}>>> = combine({rp}.{observe}, refresh, query) {{ items, state, text ->",
            "        when {", "            items.isNotEmpty() -> UiState.Data(visible(items, text))", "            state is RefreshState.Failed -> UiState.Error(state.error)",
            "            state is RefreshState.Loading -> UiState.Loading", "            else -> UiState.Empty", "        }",
            "    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UiState.Loading)", "",
            "    init {", "        load()", "    }", "", "    fun load() {"]
    if ep:
        out += ["        viewModelScope.launch {", "            refresh.value = RefreshState.Loading", "            refresh.value = try {",
                f"                {fetch_call(ctx, ep)}", "                RefreshState.Done", "            } catch (e: AppError) {",
                "                RefreshState.Failed(e)", "            }", "        }"]
    out += ["    }", "", "    fun onQuery(text: String) {", "        query.value = text", "    }", "",
            f"    private fun visible(items: List<{model}>, text: String): List<{model}> {{"]
    if search and strings:
        out += ["        val q = text.trim()", "        if (q.isEmpty()) return items",
                f"        return items.filter {{ item -> listOf({', '.join(strings)}).any {{ it.contains(q, ignoreCase = true) }} }}"]
    else:
        out.append("        return items")
    out.append("    }")
    for e in ctx.actions:
        out.append("")
        out += action_fun(ctx, e)
    out += ["}", ""]
    out += screen_sig(ctx)
    out += ["    val state by viewModel.uiState.collectAsStateWithLifecycle()", "    val query by viewModel.query.collectAsStateWithLifecycle()",
            "    val actionError by viewModel.actionError.collectAsStateWithLifecycle()"]
    out += confirm_states(ctx)
    tap = comp.get("tap")
    click = ""
    if tap is not None:
        args = {}
        for a, t in tap_args(spec, tap, model):
            args[a] = f"item.{esc(a)}" + (".toString()" if route_type(t, spec) == "String" else "")
        click = f", onClick = {{ router.push({route_expr(spec, tap, args)}) }}"
    key = ", key = { it.id }" if has_id(spec, model) else ""
    empty = page.get("empty")
    if empty:
        ek = gen_l10n.page_key(page, "empty")
        et = f"stringResource({ctx.o.string(ek, empty['text'])})"
        act = empty.get("action")
        if act:
            link = next((e["link"] for e in page["elements"] if e.get("link", {}).get("to") == act), {"to": act, "kind": "push"})
            src = next((e for e in page["elements"] if e.get("link", {}).get("to") == act), None)
            at = src.get("text") if src and src.get("text") and len(src.get("text")) > 1 else pages_by_n(spec)[act]["name"]
            ak = gen_l10n.page_key(page, "empty_action")
            al = f"stringResource({ctx.o.string(ak, at)})"
            empty_ui = f"UiState.Empty -> EmptyView({et}, {al}) {{ {nav_stmt(ctx, link, None)} }}"
        else:
            empty_ui = f"UiState.Empty -> EmptyView({et})"
    else:
        empty_ui = "UiState.Empty -> EmptyView(stringResource(R.string.nt_nothing))"
    body = ["Column(Modifier.padding(padding).fillMaxSize()) {"]
    if search:
        body += ["    OutlinedTextField(", "        value = query,", "        onValueChange = viewModel::onQuery,",
                 f"        placeholder = {{ Text({ctx.s(search, 'Search')}) }},", "        singleLine = true,",
                 f'        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp).testTag("{test_tag(page, search["id"])}"),', "    )"]
    body += ["    when (val s = state) {", "        UiState.Loading -> LoadingView()", f"        {empty_ui}",
             "        is UiState.Error -> ErrorView(s.error, viewModel::load)", "        is UiState.Data -> LazyColumn(Modifier.fillMaxSize()) {",
             f"            items(s.value{key}) {{ item ->", f'                Box(Modifier.testTag("{test_tag(page, "row")}")) {{ {d["component"]}(item{click}) }}', "                HorizontalDivider()",
             "            }", "        }", "    }", "}", "ErrorDialog(actionError, viewModel::dismissError)"]
    out += scaffold(ctx, fab(ctx, None), body)
    out.append("}")
    return "\n".join(out) + "\n"


def gen_detail_page(ctx):
    spec, page = ctx.spec, ctx.page
    model = ctx.model
    ep = ctx.data.get("endpoint")
    rp = ctx.rprop(model)
    key_arg = next((a for a in page["args"] if a == "id"), None) or next(iter(page["args"]), None)
    use_cache = has_id(spec, model) and key_arg
    ri = returns_info(ep, spec) if ep else None
    fetches = bool(ri and ri["base"] == model and not ri["list"])
    lists = detail_lists(page, spec)
    for _, ep2, _ in lists:
        ctx.use_repo(endpoint_model(ep2, spec))
    out = header(ctx) + vm_header(ctx)
    out += ["", f"    private val refresh = MutableStateFlow<RefreshState>({'RefreshState.Loading' if fetches else 'RefreshState.Done'})",
            f"    private val fetched = MutableStateFlow<{model}?>(null)", ""]
    for e, _, comp in lists:
        out += [f"    private val _rows{e['id']} = MutableStateFlow<List<{comp['model']}>>(emptyList())",
                f"    val rows{e['id']}: StateFlow<List<{comp['model']}>> = _rows{e['id']}.asStateFlow()", ""]
    source = f"{rp}.observe(route.{key_arg}.toString())" if use_cache else "fetched"
    out += [f"    val uiState: StateFlow<UiState<{model}>> = combine({source}, fetched, refresh) {{ item, latest, state ->",
            "        val value = item ?: latest", "        when {", "            value != null -> UiState.Data(value)",
            "            state is RefreshState.Failed -> UiState.Error(state.error)", "            state is RefreshState.Loading -> UiState.Loading",
            "            else -> UiState.Empty", "        }", "    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UiState.Loading)", "",
            "    init {", "        load()", "    }", "", "    fun load() {"]
    if fetches:
        out += ["        viewModelScope.launch {", "            refresh.value = RefreshState.Loading", "            refresh.value = try {",
                f"                fetched.value = {fetch_call(ctx, ep)}", "                RefreshState.Done", "            } catch (e: AppError) {",
                "                RefreshState.Failed(e)", "            }", "        }"]
    for e, ep2, _ in lists:
        out += ["        viewModelScope.launch {", f"            _rows{e['id']}.value = try {{", f"                {fetch_call(ctx, ep2)}",
                "            } catch (e: AppError) {", "                emptyList()", "            }", "        }"]
    out.append("    }")
    for e in ctx.actions:
        out.append("")
        out += action_fun(ctx, e)
    out += ["}", ""]
    out += screen_sig(ctx)
    out += ["    val state by viewModel.uiState.collectAsStateWithLifecycle()", "    val actionError by viewModel.actionError.collectAsStateWithLifecycle()",
            "    val item = state.valueOrNull"]
    out += [f"    val rows{e['id']} by viewModel.rows{e['id']}.collectAsStateWithLifecycle()" for e, _, _ in lists]
    out += confirm_states(ctx)
    content = []
    rows = {e["id"]: comp for e, _, comp in lists}
    for e in page["elements"]:
        comp = rows.get(e["id"])
        if comp is None:
            content += element_ui(ctx, e, "current", False)
            continue
        click = ""
        if comp.get("tap") is not None:
            args = {a: f"row.{esc(a)}" + (".toString()" if route_type(t, spec) == "String" else "")
                    for a, t in tap_args(spec, comp["tap"], comp["model"])}
            click = f", onClick = {{ router.push({route_expr(spec, comp['tap'], args)}) }}"
        content += [f"rows{e['id']}.forEach {{ row ->", f"    {e['of']}(row{click})", "}"]
    body = ["Box(Modifier.padding(padding).fillMaxSize()) {", "    when (val s = state) {", "        UiState.Loading -> LoadingView()",
            "        UiState.Empty -> EmptyView(stringResource(R.string.nt_error_not_found))", "        is UiState.Error -> ErrorView(s.error, viewModel::load)",
            "        is UiState.Data -> {", "            val current = s.value",
            "            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {"]
    body += indent(content, 16)
    body += ["            }", "        }", "    }", "}", "ErrorDialog(actionError, viewModel::dismissError)"]
    fl = fab(ctx, "current")
    if fl:
        fl = ["if (item != null) {", "    val current = item"] + indent(fl, 4) + ["}"]
    out += scaffold(ctx, fl, body, "item")
    out.append("}")
    return "\n".join(out) + "\n"


def gen_form_page(ctx):
    spec, page = ctx.spec, ctx.page
    model = ctx.model
    ep = ctx.data.get("endpoint")
    ri = returns_info(ep, spec) if ep else None
    fetches = bool(ri and ri["base"] == model and not ri["list"])
    out = header(ctx) + vm_header(ctx)
    fields = spec["models"][model]
    seed = [f"{a} = route.{a}" for a, t in page["args"].items() if not fetches and a in fields and fields[a]["type"] == t]
    start = f"{model}.blank().copy({', '.join(seed)})" if seed else f"{model}.blank()"
    out += ["", f"    private val _draft = MutableStateFlow({start})", f"    val draft: StateFlow<{model}> = _draft.asStateFlow()",
            f"    private val _uiState = MutableStateFlow<UiState<Unit>>({'UiState.Loading' if fetches else 'UiState.Data(Unit)'})",
            "    val uiState: StateFlow<UiState<Unit>> = _uiState.asStateFlow()", "", "    init {", "        load()", "    }", "",
            f"    fun update(transform: ({model}) -> {model}) {{", "        _draft.update(transform)", "    }", "", "    fun load() {"]
    if fetches:
        out += ["        viewModelScope.launch {", "            _uiState.value = UiState.Loading", "            try {",
                f"                _draft.value = {fetch_call(ctx, ep)}", "                _uiState.value = UiState.Data(Unit)",
                "            } catch (e: AppError) {", "                _uiState.value = UiState.Error(e)", "            }", "        }"]
    out.append("    }")
    for e in ctx.actions:
        out.append("")
        out += action_fun(ctx, e)
    out += ["}", ""]
    out += screen_sig(ctx)
    out += ["    val state by viewModel.uiState.collectAsStateWithLifecycle()", "    val draft by viewModel.draft.collectAsStateWithLifecycle()",
            "    val actionError by viewModel.actionError.collectAsStateWithLifecycle()"]
    out += confirm_states(ctx)
    content = []
    for e in page["elements"]:
        content += element_ui(ctx, e, "draft", True)
    body = ["Box(Modifier.padding(padding).fillMaxSize()) {", "    when (val s = state) {", "        UiState.Loading -> LoadingView()",
            "        UiState.Empty -> EmptyView(stringResource(R.string.nt_error_not_found))", "        is UiState.Error -> ErrorView(s.error, viewModel::load)",
            "        is UiState.Data -> Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {"]
    body += indent(content, 12)
    body += ["        }", "    }", "}", "ErrorDialog(actionError, viewModel::dismissError)"]
    out += scaffold(ctx, fab(ctx, "draft"), body)
    out.append("}")
    return "\n".join(out) + "\n"


def gen_settings_page(ctx):
    page = ctx.page
    ctx.actions = []
    ctx.repos = []
    auth = gen_auth.enabled(ctx.spec)
    out = header(ctx) + vm_header(ctx, ["private val settings: SettingsStore"] + (["val session: Session"] if auth else []))
    out += ["", "    fun flag(key: String) = settings.flag(key)", "", "    fun setFlag(key: String, value: Boolean) {",
            "        viewModelScope.launch { settings.setFlag(key, value) }", "    }"]
    if auth:
        out += ["", "    fun signOut() {", "        viewModelScope.launch { session.signOut() }", "    }"]
        out[out.index(f"import {ctx.o.gp}.ui.*")] = f"import {ctx.o.gp}.ui.*\nimport {ctx.o.gp}.auth.Session\nimport {ctx.o.gp}.auth.SessionState"
    out += ["}", ""]
    out += screen_sig(ctx)
    for e in page["elements"]:
        if e["type"] == "toggle" and not e.get("bind"):
            out.append(f'    val setting{e["id"]} by remember {{ viewModel.flag("setting.{page["n"]}.{e["id"]}") }}.collectAsStateWithLifecycle(false)')
    out += confirm_states(ctx)
    content = []
    for e in page["elements"]:
        content += element_ui(ctx, e, None, False)
    if auth:
        out.append("    val sessionState by viewModel.session.state.collectAsStateWithLifecycle()")
        content += ["if (sessionState == SessionState.Guest) {",
                    "    TextButton(onClick = { viewModel.session.showLogin() }) { Text(stringResource(R.string.nt_auth_sign_in)) }",
                    "} else {",
                    "    TextButton(onClick = viewModel::signOut) { Text(stringResource(R.string.nt_auth_sign_out), color = MaterialTheme.colorScheme.error) }",
                    "}"]
    body = ["Column(Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {"]
    body += indent(content, 4) + ["}"]
    out += scaffold(ctx, fab(ctx, None), body)
    out.append("}")
    return "\n".join(out) + "\n"


def custom_stub(o, page):
    name = page_type(page)
    params = f"route: {route_name(page)}" if page["args"] else ""
    title = next((e for e in page["elements"] if e["type"] == "title" and e.get("text")), None)
    key = o.string(gen_l10n.page_key(page, "title"), title["text"] if title else page["name"])
    return "\n".join([f"package {o.pkg}.features", "", "import androidx.compose.material3.Text", "import androidx.compose.runtime.Composable",
                      "import androidx.compose.ui.res.stringResource", f"import {o.pkg}.R", f"import {o.gp}.navigation.*", "",
                      "@Composable", f"fun {name}Screen({params}) {{", f"    Text(stringResource({key}))", "}"]) + "\n"


def res_qualifier(lang):
    parts = lang.split("-")
    return parts[0] if len(parts) == 1 else "b+" + "+".join(parts)


def gen_strings(strings):
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
    for k, v in strings.items():
        out.append(f'    <string name="{k}" formatted="false">{xml_text(v)}</string>')
    out.append("</resources>")
    return "\n".join(out) + "\n"


DRAWABLES = {
    "nt_ic_back": ("true", "M20,11H7.83l5.59,-5.59L12,4l-8,8 8,8 1.41,-1.41L7.83,13H20v-2z"),
    "nt_ic_add": ("false", "M19,13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"),
    "nt_ic_image": ("false", "M21,19V5c0,-1.1 -0.9,-2 -2,-2H5c-1.1,0 -2,0.9 -2,2v14c0,1.1 0.9,2 2,2h14c1.1,0 2,-0.9 2,-2zM8.5,13.5l2.5,3.01L14.5,12l4.5,6H5l3.5,-4.5z"),
    "nt_ic_close": ("false", "M19,6.41L17.59,5 12,10.59 6.41,5 5,6.41 10.59,12 5,17.59 6.41,19 12,13.41 17.59,19 19,17.59 13.41,12z"),
}


def gen_icons(o):
    for name, (mirror, path) in DRAWABLES.items():
        o.files[f"app/src/main/res/drawable/{name}.xml"] = "\n".join([
            '<?xml version="1.0" encoding="utf-8"?>',
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
            '    android:width="24dp"', '    android:height="24dp"', '    android:viewportWidth="24"', '    android:viewportHeight="24"',
            f'    android:autoMirrored="{mirror}">', f'    <path android:fillColor="@android:color/black" android:pathData="{path}" />', "</vector>"]) + "\n"


def used_imports(head, body):
    code = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', body)
    keep = []
    for line in head.split("\n"):
        name = line.rsplit(".", 1)[-1].split(" as ")[-1] if line.startswith("import ") else ""
        if line.startswith("import androidx.compose.") and "@Composable" not in code:
            continue
        if not name or name == "*" or (name in ("getValue", "setValue") and " by " in code) or re.search(r"\b" + re.escape(name) + r"\b", code):
            keep.append(line)
    return "\n".join(keep) + body


def to_scenes(o):
    pages = f"{o.base}/pages/"
    names = []
    for path in [k for k in o.files if k.startswith(pages)]:
        text = o.files.pop(path)
        file = path[len(pages):]
        name = file.removesuffix(".kt").removesuffix("Screen").removesuffix("ViewModel")
        names.append(name)
        pkg = f"{o.pkg}.ui.screens.{name.lower()}"
        text = text.replace(f"package {o.gp}.pages\n", f"package {pkg}\n", 1)
        folder = o.base.rsplit("/generated", 1)[0] + f"/ui/screens/{name.lower()}/"
        m = re.search(r"^@HiltViewModel.*?^}\n", text, re.S | re.M)
        if file.endswith("Screen.kt") and m:
            head = text[:text.index("\n\n", text.index("import ")) + 2] if "import " in text else ""
            body = text[len(head):]
            vm = text[m.start():m.end()]
            o.files[folder + f"{name}ViewModel.kt"] = used_imports(head, vm)
            rest = body.replace(vm, "", 1).lstrip("\n")
            o.files[folder + file] = used_imports(head, rest)
        else:
            o.files[folder + file] = text
    scene_imports = "".join(f"import {o.pkg}.ui.screens.{n.lower()}.{n}Screen\n" for n in sorted(set(names)))
    for k, v in o.files.items():
        if k.endswith(".kt") and f"import {o.gp}.pages.*\n" in v:
            o.files[k] = v.replace(f"import {o.gp}.pages.*\n", scene_imports)


def generate(spec):
    o = Out(spec)
    import gen_android_features
    o.kt("data/Network.kt", gen_network(o))
    gen_mock(o)
    o.kt("ui/State.kt", gen_state(o))
    o.kt("ui/Components.kt", gen_components(o))
    once = {}
    pages_dir = "app/src/main/java/" + o.pkg.replace(".", "/")
    for page in spec["pages"]:
        ctx = PageCtx(o, page)
        k = page["kind"]
        if k == "list" and ctx.data:
            o.kt(f"pages/{ctx.name}Screen.kt", gen_list_page(ctx))
        elif k == "detail" and ctx.model:
            o.kt(f"pages/{ctx.name}Screen.kt", gen_detail_page(ctx))
        elif k == "form" and ctx.model:
            o.kt(f"pages/{ctx.name}Screen.kt", gen_form_page(ctx))
        elif k == "settings":
            o.kt(f"pages/{ctx.name}Screen.kt", gen_settings_page(ctx))
        elif k in ("login", "register", "forgot"):
            continue
        else:
            once[f"{pages_dir}/features/{ctx.name}Screen.kt"] = custom_stub(o, page)
            o.has_features = True
    af, ao = gen_auth.android_files(spec)
    o.files.update(af)
    o.files.update(gen_android_core.files(spec))
    o.files.update(gen_android_features.files(spec))
    once.update(ao)
    if gen_auth.enabled(spec):
        for k, v in gen_auth.AUTH_STRINGS.items():
            o.string(k, v)
    o.files.update(gen_tests.android_files(spec))
    if spec["enums"]:
        lines = [f"package {o.gp}.ui", "", "import androidx.compose.runtime.Composable", "import androidx.compose.ui.res.stringResource",
                 f"import {o.pkg}.R", f"import {o.gp}.model.*", ""]
        for name, vals in spec["enums"].items():
            lines += ["@Composable", f"fun {name}.label(): String = stringResource(", "    when (this) {"]
            lines += [f"        {name}.{snake_upper(v)} -> {o.string('nt_enum_' + re.sub(r'[^a-z0-9]+', '_', (name + '_' + v).lower()), enum_label(v, name))}" for v in vals]
            lines += ["    },", ")", ""]
        o.kt("ui/EnumLabels.kt", "\n".join(lines).rstrip() + "\n")
    if o.has_features:
        o.kt("navigation/FeaturesPackage.kt", f"package {o.pkg}.features\n\ninternal object FeaturesPackage\n")
    o.kt("navigation/DebugLaunch.kt", gen_langcheck.android_debug(spec))
    o.kt("navigation/Routes.kt", gen_routes(o))
    o.kt("AppRoot.kt", gen_app_root(o))
    gen_icons(o)
    code = "\n".join(list(o.files.values()) + list(once.values()))
    used = {k: v for k, v in o.strings.items() if k.startswith("nt_") or f"R.string.{k}" in code}
    values, missing = i18n.android_values(spec, used)
    i18n.record("android", missing)
    for lang, vals in values.items():
        folder = "values" if lang == spec["app"]["defaultLanguage"] else "values-" + res_qualifier(lang)
        o.files[f"app/src/main/res/{folder}/nt_strings.xml"] = gen_strings(vals)
    for m in spec["models"]:
        once[f"{pages_dir}/extras/{m}Extras.kt"] = f"package {o.pkg}.extras\n"
    to_scenes(o)
    gen_android_core.add_network_imports(spec, o.files)
    stale = (f"import {o.gp}.model.*\n", f"import {o.gp}.data.AppDatabase\n")
    for group in (o.files, once):
        for k, v in group.items():
            if k.endswith(".kt"):
                for line in stale:
                    v = v.replace(line, "")
                group[k] = v
    gen_android_features.add_imports(spec, o.files)
    gen_android_features.add_imports(spec, once)
    gen_android_features.relocate(spec, o.files, once)
    for group in (o.files, once):
        for k, v in group.items():
            if k.endswith(".kt"):
                group[k] = tidy_imports(v)
    files = {("app/src/" + k[len("core/src/"):] if k.startswith("core/src/") else k): v for k, v in o.files.items()}
    once = {("app/src/" + k[len("core/src/"):] if k.startswith("core/src/") else k): v for k, v in once.items()}
    return files, once


def tidy_imports(text):
    lines = text.split("\n")
    if not lines[0].startswith("package "):
        return text
    imports, i = [], 1
    while i < len(lines) and (not lines[i].strip() or lines[i].startswith("import ")):
        if lines[i].startswith("import "):
            imports.append(lines[i])
        i += 1
    if not imports:
        return text
    return "\n".join([lines[0], ""] + sorted(set(imports)) + [""] + lines[i:])
