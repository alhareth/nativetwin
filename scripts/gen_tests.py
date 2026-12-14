import gen_langcheck
import gen_uitests
from gen_common import kind, mock_payload, path_params, returns_info, split_type


def _body_arg(spec, ep):
    if not ep.get("body"):
        return ""
    is_list, base = split_type(ep["body"])
    if kind(base, spec) != "model":
        return None
    v = f"{base}.blank().toDto()"
    return f"listOf({v})" if is_list else v


def _call(spec, ep):
    args = ['"1"' for _ in path_params(ep["path"])]
    body = _body_arg(spec, ep)
    if body is None:
        return None
    if body:
        args.append(body)
    from gen_common import endpoint_model
    return f"retrofit.create({endpoint_model(ep, spec) or 'General'}Api::class.java).{ep['id']}({', '.join(args)})"


def _endpoint_tests(spec, ep):
    call = _call(spec, ep)
    if call is None:
        return []
    r = returns_info(ep, spec)
    data, empty = mock_payload(spec, ep)
    name = ep["id"]
    if not r:
        return ["    @Test", f"    fun {name}Succeeds() {{", f"        runBlocking {{ {call} }}", "    }", ""]
    out = ["    @Test", f"    fun {name}Decodes() {{", "        runBlocking {", f"            val value = {call}"]
    if r["list"]:
        out.append(f"            assertEquals({len(data or [])}, value.size)")
        if r["kind"] == "model":
            out.append("            assertTrue(value.mapNotNull { runCatching { it.toDomain() }.getOrNull() }.isNotEmpty())")
    elif r["kind"] == "model":
        out.append("            value.toDomain()")
    else:
        out.append("            assertTrue(value.toString().isNotEmpty())")
    out += ["        }", "    }", ""]
    if r["list"] and empty is not None:
        out += ["    @Test", f"    fun {name}Empty() {{", '        MockScenario.current = "empty"',
                f"        runBlocking {{ assertTrue({call}.isEmpty()) }}", "    }", ""]
    return out


def android_unit(spec):
    pkg = spec["app"]["id"]
    gp = pkg + ".generated"
    tests = []
    for ep in spec["endpoints"]:
        tests += _endpoint_tests(spec, ep)
    first = next((ep for ep in spec["endpoints"] if _call(spec, ep)), None)
    if not tests or not first:
        return None
    tests += ["    @Test", "    fun serverErrorBecomesAppError() {", '        MockScenario.current = "error"', "        runBlocking {",
              "            try {", f"                apiCall {{ {_call(spec, first)} }}", '                fail("expected AppError.Server")',
              "            } catch (e: AppError) {", "                assertEquals(AppError.Server(500), e)", "            }", "        }", "    }"]
    out = [f"package {gp}.data", "",
           "import java.io.File",
           "import kotlinx.coroutines.runBlocking",
           "import okhttp3.MediaType.Companion.toMediaType",
           "import okhttp3.OkHttpClient",
           "import org.junit.After",
           "import org.junit.Assert.assertEquals",
           "import org.junit.Assert.assertTrue",
           "import org.junit.Assert.fail",
           "import org.junit.Test",
           "import retrofit2.Retrofit",
           "import retrofit2.converter.kotlinx.serialization.asConverterFactory",
           f"import {pkg}.core.error.AppError",
           "",
           "class ApiContractTest {",
           "    private val retrofit: Retrofit = Retrofit.Builder()",
           "        .baseUrl(BASE_URL)",
           "        .client(OkHttpClient.Builder().addInterceptor(MockInterceptor(::mockFile)).build())",
           '        .addConverterFactory(NetworkModule.json().asConverterFactory("application/json".toMediaType()))',
           "        .build()", "",
           "    private fun mockFile(name: String): String? =",
           '        listOf("src/debug/assets/mock", "app/src/debug/assets/mock")',
           '            .map { File(it, "$name.json") }',
           "            .firstOrNull { it.exists() }",
           "            ?.readText()", "",
           "    @After",
           "    fun reset() {",
           '        MockScenario.current = "data"',
           "    }", ""] + tests + ["}"]
    return "\n".join(out) + "\n"




def android_files(spec):
    base = spec["app"]["id"].replace(".", "/")
    files = gen_uitests.android_files(spec)
    files[f"app/src/androidTest/java/{base}/LanguageTest.kt"] = gen_langcheck.android_test(spec)
    unit = android_unit(spec)
    if unit:
        files[f"app/src/test/java/{base}/generated/data/ApiContractTest.kt"] = unit
    return files


def _ios_call(spec, ep):
    args = [f'{p}: "1"' for p in path_params(ep["path"])]
    if ep.get("body"):
        is_list, base = split_type(ep["body"])
        if kind(base, spec) != "model":
            return None
        v = f"{base}.blank().toDTO()"
        args.append(f"body: [{v}]" if is_list else f"body: {v}")
    from gen_common import endpoint_model
    group = endpoint_model(ep, spec) or "General"
    return f"try await {group}RemoteDataSource(api: api).{ep['id']}({', '.join(args)})"


def _ios_endpoint_tests(spec, ep):
    call = _ios_call(spec, ep)
    if call is None:
        return []
    r = returns_info(ep, spec)
    data, empty = mock_payload(spec, ep)
    cap = ep["id"][:1].upper() + ep["id"][1:]
    if not r:
        return [f"    func test{cap}Succeeds() async throws {{", f"        _ = {call}", "    }", ""]
    out = [f"    func test{cap}Decodes() async throws {{", f"        let value = {call}"]
    if r["list"]:
        out.append(f"        XCTAssertEqual(value.count, {len(data or [])})")
        if r["kind"] == "model":
            out.append("        XCTAssertFalse(value.compactMap { try? $0.toDomain() }.isEmpty)")
    elif r["kind"] == "model":
        out.append("        _ = try value.toDomain()")
    else:
        out.append('        XCTAssertFalse("\\(value)".isEmpty)')
    out += ["    }", ""]
    if r["list"] and empty is not None:
        out += [f"    func test{cap}Empty() async throws {{", '        UserDefaults.standard.set("empty", forKey: "mockScenario")',
                f"        let value = {call}", "        XCTAssertTrue(value.isEmpty)", "    }", ""]
    return out


def ios_unit(spec, target):
    tests = []
    for ep in spec["endpoints"]:
        tests += _ios_endpoint_tests(spec, ep)
    first = next((ep for ep in spec["endpoints"] if _ios_call(spec, ep)), None)
    if not tests or not first:
        return "\n".join(["import XCTest", f"@testable import {target}", "",
                          "final class ApiContractTests: XCTestCase {",
                          "    func testHostAppLoads() {",
                          "        XCTAssertNotNil(Bundle.main.bundleIdentifier)",
                          "    }", "}"]) + "\n"
    tests += ["    func testServerErrorBecomesAppError() async {", '        UserDefaults.standard.set("error", forKey: "mockScenario")',
              "        do {", f"            _ = {_ios_call(spec, first)}", '            XCTFail("expected AppError.server")',
              "        } catch {", '            XCTAssertEqual(String(describing: error), "server(500)")', "        }", "    }"]
    out = ["import XCTest", "import Core", f"@testable import {target}", "",
           "final class ApiContractTests: XCTestCase {",
           '    private let api = ApiClient(baseURL: ApiConfig.baseURL, tokens: TokenStore(service: "tests"), protocolClasses: ApiConfig.protocolClasses)', "",
           "    override func tearDown() {",
           '        UserDefaults.standard.removeObject(forKey: "mockScenario")',
           "        super.tearDown()",
           "    }", ""] + tests + ["}"]
    return "\n".join(out) + "\n"




def ios_files(spec, target):
    files = gen_uitests.ios_files(spec, target)
    files[f"{target}Tests/ApiContractTests.swift"] = ios_unit(spec, target)
    files[f"{target}UITests/Flows/LanguageUITests.swift"] = gen_langcheck.ios_test(spec, target)
    return files
