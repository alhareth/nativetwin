import re

from gen_android import (base_dto, blank_expr, domain_type, esc, kt_list_name, lit, literal, response_type, to_domain_expr, to_dto_expr,
                         type_of)
from gen_common import field_info, has_id, kind, path_params, repo_name, repositories, returns_info, snake_upper, split_type


def feature(model):
    return (model or "General").lower()


def group_name(model):
    return model or "General"


def groups(spec):
    repos = repositories(spec)
    for m in spec["models"]:
        repos.setdefault(m, [])
    return repos


def _common(p, spec):
    out = [f"package {p}.core.common", "", "import java.time.Instant", "import java.time.OffsetDateTime", f"import {p}.core.error.AppError", "",
           "fun <T> requireField(value: T?): T = value ?: throw AppError.Decoding", "",
           "fun parseInstantOrNull(text: String): Instant? =",
           "    runCatching { Instant.parse(text) }.getOrNull() ?: runCatching { OffsetDateTime.parse(text).toInstant() }.getOrNull()", "",
           "fun parseInstant(text: String): Instant = parseInstantOrNull(text) ?: throw AppError.Decoding"]
    files = {"common/Decode.kt": "\n".join(out) + "\n"}
    if spec["enums"]:
        e = [f"package {p}.core.common", ""]
        for name, vals in spec["enums"].items():
            e.append(f"enum class {name}(val raw: String) {{")
            e.append(",\n".join(f"    {snake_upper(v)}({lit(v)})" for v in vals) + ";")
            e += ["", "    companion object {", f"        fun fromRaw(value: String): {name}? = entries.firstOrNull {{ it.raw == value }}", "    }", "}", ""]
        files["common/Enums.kt"] = "\n".join(e).rstrip() + "\n"
    return files


STORAGE = '''package {p}.core.storage

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.Upsert
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow

@Entity(tableName = "cached_records", primaryKeys = ["collection", "key"])
data class CachedRecord(
    val collection: String,
    val key: String,
    val position: Int,
    val payload: String,
)

@Dao
interface CachedRecordDao {
    @Query("SELECT * FROM cached_records WHERE collection = :collection ORDER BY position")
    fun observe(collection: String): Flow<List<CachedRecord>>

    @Query("SELECT * FROM cached_records WHERE collection = :collection AND `key` = :key LIMIT 1")
    fun observeOne(collection: String, key: String): Flow<CachedRecord?>

    @Query("SELECT COUNT(*) FROM cached_records WHERE collection = :collection")
    suspend fun count(collection: String): Int

    @Upsert
    suspend fun upsert(record: CachedRecord)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(records: List<CachedRecord>)

    @Query("DELETE FROM cached_records WHERE collection = :collection")
    suspend fun clear(collection: String)

    @Query("DELETE FROM cached_records WHERE `key` = :key AND (collection = :collection OR collection LIKE :collection || '.%')")
    suspend fun removeEverywhere(collection: String, key: String)

    @Transaction
    suspend fun replaceAll(collection: String, records: List<CachedRecord>) {{
        clear(collection)
        insertAll(records)
    }}
}}

@Database(entities = [CachedRecord::class], version = 1, exportSchema = false)
abstract class AppDatabase : RoomDatabase() {{
    abstract fun cachedRecords(): CachedRecordDao
}}

@Module
@InstallIn(SingletonComponent::class)
object DatabaseModule {{
    @Provides
    @Singleton
    fun database(@ApplicationContext context: Context): AppDatabase =
        Room.databaseBuilder(context, AppDatabase::class.java, "app.db")
            .fallbackToDestructiveMigration(true)
            .build()

    @Provides
    fun dao(database: AppDatabase): CachedRecordDao = database.cachedRecords()
}}
'''


def _model(p, spec, m):
    fs = field_info(spec, m)
    out = [f"package {p}.core.{feature(m)}.model", "", "import java.math.BigDecimal", "import java.time.Instant", "import java.util.UUID", "",
           f"data class {m}("]
    rows = []
    for f in fs:
        d = ""
        if not f["required"]:
            d = f" = {literal(f)}" if f["has_default"] and literal(f) else " = null"
        rows.append(f"    val {esc(f['name'])}: {domain_type(f)}{d}")
    out.append(",\n".join(rows) + ",")
    out += [") {", "    companion object {", f"        fun blank(): {m} = {m}("]
    out.append(",\n".join(f"            {esc(f['name'])} = {blank_expr(f, spec)}" for f in fs) + ",")
    out += ["        )", "    }", "}"]
    return "\n".join(out) + "\n"


def _dto(p, spec, m):
    out = [f"package {p}.core.{feature(m)}.model", "", "import kotlinx.serialization.Serializable", "", "@Serializable", f"data class {m}Dto("]
    rows = []
    for f in field_info(spec, m):
        b = base_dto(f["base"], f["kind"])
        rows.append(f"    val {esc(f['name'])}: {'List<' + b + '>' if f['list'] else b}? = null")
    out.append(",\n".join(rows) + ",")
    out.append(")")
    return "\n".join(out) + "\n"


def _mapper(p, spec, m):
    fs = field_info(spec, m)
    out = [f"package {p}.core.{feature(m)}.model", "", "import java.math.BigDecimal", "import java.time.Instant", f"import {p}.core.error.AppError", "",
           f"fun {m}Dto.toDomain(): {m} = {m}("]
    out.append(",\n".join(f"    {esc(f['name'])} = {to_domain_expr(f)}" for f in fs) + ",")
    out += [")", "", f"fun {m}.toDto(): {m}Dto = {m}Dto("]
    out.append(",\n".join(f"    {esc(f['name'])} = {to_dto_expr(f)}" for f in fs) + ",")
    out.append(")")
    return "\n".join(out) + "\n"


def _api(p, spec, model, eps):
    out = [f"package {p}.core.{feature(model)}.remote", "", "import retrofit2.http.Body", "import retrofit2.http.DELETE", "import retrofit2.http.GET",
           "import retrofit2.http.PATCH", "import retrofit2.http.POST", "import retrofit2.http.PUT", "import retrofit2.http.Path", "",
           f"interface {group_name(model)}Api {{"]
    for ep in eps:
        params = [f'@Path("{x}") {x}: String' for x in path_params(ep["path"])]
        if ep.get("body"):
            params.append(f"@Body body: {type_of(ep['body'], spec, dto=True)}")
        out += [f'    @{ep["method"]}("{ep["path"].lstrip("/")}")', f"    suspend fun {ep['id']}({', '.join(params)}): {response_type(ep, spec)}", ""]
    if out[-1] == "":
        out.pop()
    out.append("}")
    return "\n".join(out) + "\n"


def _remote_sig(spec, ep):
    params = [f"{x}: String" for x in path_params(ep["path"])]
    if ep.get("body"):
        params.append(f"body: {type_of(ep['body'], spec, dto=True)}")
    return f"suspend fun {ep['id']}({', '.join(params)}): {response_type(ep, spec)}"


def _remote(p, spec, model, eps):
    g, pk = group_name(model), f"{p}.core.{feature(model)}.remote"
    proto = [f"package {pk}", "", f"interface {g}RemoteDataSource {{"] + [f"    {_remote_sig(spec, ep)}" for ep in eps] + ["}"]
    impl = [f"package {pk}", "", "import javax.inject.Inject", "", f"class Default{g}RemoteDataSource @Inject constructor(",
            f"    private val api: {g}Api,", f") : {g}RemoteDataSource {{"]
    for i, ep in enumerate(eps):
        args = list(path_params(ep["path"])) + (["body"] if ep.get("body") else [])
        impl += ([""] if i else []) + [f"    override {_remote_sig(spec, ep)} = api.{ep['id']}({', '.join(args)})"]
    impl.append("}")
    return "\n".join(proto) + "\n", "\n".join(impl) + "\n"


def _local(p, spec, m):
    keyed = has_id(spec, m)
    pk = f"{p}.core.{feature(m)}.local"
    sigs = [f"fun observeAll(): Flow<List<{m}>>", f"fun observeList(name: String): Flow<List<{m}>>",
            f"suspend fun replaceList(name: String, dtos: List<{m}Dto>)"]
    if keyed:
        sigs += [f"fun observe(key: String): Flow<{m}?>", f"suspend fun upsert(dto: {m}Dto)", "suspend fun remove(key: String)"]
    proto = [f"package {pk}", "", "import kotlinx.coroutines.flow.Flow", "", f"interface {m}LocalDataSource {{"] + [f"    {s}" for s in sigs] + ["}"]
    key = 'dto.id?.toString() ?: "$index"' if keyed else '"$index"'
    impl = [f"package {pk}", "", "import javax.inject.Inject", "import kotlinx.coroutines.flow.Flow", "import kotlinx.coroutines.flow.map",
            "import kotlinx.serialization.json.Json", "",
            f"class Default{m}LocalDataSource @Inject constructor(", "    private val dao: CachedRecordDao,", "    private val json: Json,",
            f") : {m}LocalDataSource {{", f'    private val collection = "{m}"', "",
            f"    private fun decode(payload: String): {m}? =",
            f"        runCatching {{ json.decodeFromString({m}Dto.serializer(), payload).toDomain() }}.getOrNull()", "",
            f"    private fun encode(dto: {m}Dto): String = json.encodeToString({m}Dto.serializer(), dto)", "",
            f"    override fun observeAll(): Flow<List<{m}>> =",
            "        dao.observe(collection).map { list -> list.mapNotNull { decode(it.payload) } }", "",
            f"    override fun observeList(name: String): Flow<List<{m}>> =",
            '        dao.observe("$collection.$name").map { list -> list.mapNotNull { decode(it.payload) } }', "",
            f"    override suspend fun replaceList(name: String, dtos: List<{m}Dto>) {{",
            f'        val records = dtos.mapIndexed {{ index, dto -> CachedRecord("$collection.$name", {key}, index, encode(dto)) }}',
            '        dao.replaceAll("$collection.$name", records)']
    if keyed:
        impl += ["        records.forEach { dao.upsert(it.copy(collection = collection, position = dao.count(collection))) }", "    }", "",
                 f"    override fun observe(key: String): Flow<{m}?> =",
                 "        dao.observeOne(collection, key).map { record -> record?.let { decode(it.payload) } }", "",
                 f"    override suspend fun upsert(dto: {m}Dto) {{",
                 "        val id = dto.id?.toString() ?: return",
                 "        dao.upsert(CachedRecord(collection, id, dao.count(collection), encode(dto)))", "    }", "",
                 "    override suspend fun remove(key: String) {", "        dao.removeEverywhere(collection, key)"]
    impl += ["    }", "}"]
    return "\n".join(proto) + "\n", "\n".join(impl) + "\n"


def _repo_params(spec, ep):
    params = [f"{x}: String" for x in path_params(ep["path"])]
    args = list(path_params(ep["path"]))
    if ep.get("body"):
        is_list, base = split_type(ep["body"])
        if kind(base, spec) == "model":
            params.append(f"body: {type_of(ep['body'], spec)}")
            args.append("body.map { it.toDto() }" if is_list else "body.toDto()")
        else:
            params.append(f"body: {type_of(ep['body'], spec, dto=True)}")
            args.append("body")
    return params, args


def _repo_sig(spec, ep):
    params, _ = _repo_params(spec, ep)
    r = returns_info(ep, spec)
    head = f"suspend fun {ep['id']}({', '.join(params)})"
    if not r:
        return head
    if r["kind"] == "model":
        return head + f": {'List<' + r['base'] + '>' if r['list'] else r['base']}"
    return head + f": {type_of(ep['returns'], spec, dto=True)}"


def _repo_body(spec, ep, model):
    _, args = _repo_params(spec, ep)
    call = f"remote.{ep['id']}({', '.join(args)})"
    r = returns_info(ep, spec)
    keyed = model and has_id(spec, model)
    if not r:
        body = [call]
        if keyed and ep["method"] == "DELETE" and "id" in path_params(ep["path"]):
            body.append("local.remove(id)")
        return body
    if r["kind"] == "model" and r["base"] == model:
        if r["list"]:
            lines = [f"val dtos = {call}"]
            if ep["method"] == "GET":
                lines.append(f'local.replaceList("{kt_list_name(ep)}", dtos)')
            elif keyed:
                lines.append("dtos.forEach { local.upsert(it) }")
            return lines + ["dtos.mapNotNull { runCatching { it.toDomain() }.getOrNull() }"]
        lines = [f"val dto = {call}", "val value = dto.toDomain()"]
        if keyed:
            lines.append("local.upsert(dto)")
        return lines + ["value"]
    if r["kind"] == "model":
        conv = ".mapNotNull { runCatching { it.toDomain() }.getOrNull() }" if r["list"] else ".toDomain()"
        return [f"{call}{conv}"]
    return [call]


def _repo(p, spec, model, eps):
    name = repo_name(model)
    pk = f"{p}.core.{feature(model)}.repository"
    sigs = []
    if model:
        sigs += [f"fun observeAll(): Flow<List<{model}>>", f"fun observeList(name: String): Flow<List<{model}>>"]
        if has_id(spec, model):
            sigs.append(f"fun observe(key: String): Flow<{model}?>")
    sigs += [_repo_sig(spec, ep) for ep in eps]
    proto = [f"package {pk}", ""] + (["import kotlinx.coroutines.flow.Flow", ""] if model else []) + [f"interface {name} {{"]
    proto += [f"    {s}" for s in sigs] + ["}"]
    deps = [f"    private val remote: {group_name(model)}RemoteDataSource,"] + ([f"    private val local: {model}LocalDataSource,"] if model else [])
    impl = [f"package {pk}", "", "import javax.inject.Inject", "import javax.inject.Singleton"] + (["import kotlinx.coroutines.flow.Flow"] if model else [])
    impl += ["", "@Singleton", f"class Default{name} @Inject constructor("] + deps + [f") : {name} {{"]
    first = True
    if model:
        impl += [f"    override fun observeAll(): Flow<List<{model}>> = local.observeAll()", "",
                 f"    override fun observeList(name: String): Flow<List<{model}>> = local.observeList(name)"]
        if has_id(spec, model):
            impl += ["", f"    override fun observe(key: String): Flow<{model}?> = local.observe(key)"]
        first = False
    for ep in eps:
        body = _repo_body(spec, ep, model)
        impl += ([] if first else [""]) + [f"    override {_repo_sig(spec, ep)}" + (" = apiCall {" if returns_info(ep, spec) else " {")]
        impl += (["        apiCall {"] + [f"            {x}" for x in body] + ["        }"]) if not returns_info(ep, spec) else [f"        {x}" for x in body]
        impl.append("    }")
        first = False
    impl.append("}")
    return "\n".join(proto) + "\n", "\n".join(impl) + "\n"


def _module(p, spec, model, eps):
    g, f = group_name(model), feature(model)
    out = [f"package {p}.core.{f}.di", "", "import dagger.Binds", "import dagger.Module", "import dagger.Provides", "import dagger.hilt.InstallIn",
           "import dagger.hilt.components.SingletonComponent", "import javax.inject.Singleton", "import retrofit2.Retrofit", "",
           "@Module", "@InstallIn(SingletonComponent::class)", f"abstract class {g}Module {{",
           "    @Binds", f"    abstract fun remote(source: Default{g}RemoteDataSource): {g}RemoteDataSource", ""]
    if model:
        out += ["    @Binds", f"    abstract fun local(source: Default{model}LocalDataSource): {model}LocalDataSource", ""]
    out += ["    @Binds", f"    abstract fun repository(repository: Default{repo_name(model)}): {repo_name(model)}", "",
            "    companion object {", "        @Provides", "        @Singleton",
            f"        fun api(retrofit: Retrofit): {g}Api = retrofit.create({g}Api::class.java)", "    }", "}"]
    return "\n".join(out) + "\n"


def symbols(spec):
    p = spec["app"]["id"]
    table = {n: f"{p}.core.common.{n}" for n in spec["enums"]}
    table.update({n: f"{p}.core.common.{n}" for n in ("requireField", "parseInstant", "parseInstantOrNull")})
    table.update({n: f"{p}.core.storage.{n}" for n in ("CachedRecord", "CachedRecordDao", "AppDatabase")})
    table["apiCall"] = f"{p}.core.network.apiCall"
    for m in spec["models"]:
        f = feature(m)
        table[m] = f"{p}.core.{f}.model.{m}"
        table[f"{m}Dto"] = f"{p}.core.{f}.model.{m}Dto"
        table[f"{m}LocalDataSource"] = f"{p}.core.{f}.local.{m}LocalDataSource"
        table[f"Default{m}LocalDataSource"] = f"{p}.core.{f}.local.Default{m}LocalDataSource"
    for model in groups(spec):
        g, f = group_name(model), feature(model)
        for n in (f"{g}Api", f"{g}RemoteDataSource", f"Default{g}RemoteDataSource"):
            table[n] = f"{p}.core.{f}.remote.{n}"
        for n in (repo_name(model), f"Default{repo_name(model)}"):
            table[n] = f"{p}.core.{f}.repository.{n}"
    return table


def _nested(spec, names):
    seen, todo = set(), [n for n in names if n in spec["models"]]
    while todo:
        m = todo.pop()
        if m in seen:
            continue
        seen.add(m)
        todo += [f["base"] for f in field_info(spec, m) if f["kind"] == "model"]
    return seen


def add_imports(spec, files):
    p = spec["app"]["id"]
    table = symbols(spec)
    for path, text in list(files.items()):
        if not path.endswith(".kt"):
            continue
        pkg = re.match(r"package ([\w.]+)", text)
        own = pkg.group(1) if pkg else ""
        code = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', text)
        need = {fq for n, fq in table.items() if fq.rsplit(".", 1)[0] != own and re.search(r"\b" + n + r"\b", code)}
        if re.search(r"\.(toDomain|toDto)\(", code):
            used = [m for m in spec["models"] if "/src/test/" in path or re.search(r"\b" + m + r"(Dto|Api|Repository)?\b", code)]
            if own.endswith(".model"):
                used.append(next((m for m in spec["models"] if own == f"{p}.core.{feature(m)}.model"), ""))
            for m in _nested(spec, used):
                mp = f"{p}.core.{feature(m)}.model"
                if mp != own:
                    need |= {f"{mp}.toDomain", f"{mp}.toDto"}
        need = sorted(fq for fq in need if f"import {fq}\n" not in text)
        if not need:
            continue
        head, _, rest = text.partition("\n")
        files[path] = head + "\n\n" + "\n".join(f"import {fq}" for fq in need) + "\n" + rest


def files(spec):
    p = spec["app"]["id"]
    out = dict(_common(p, spec))
    out["storage/LocalStore.kt"] = STORAGE.replace("{{", "{").replace("}}", "}").replace("{p}", p)
    for m in spec["models"]:
        f = feature(m)
        out[f"{f}/model/{m}.kt"] = _model(p, spec, m)
        out[f"{f}/model/{m}Dto.kt"] = _dto(p, spec, m)
        out[f"{f}/model/{m}Mapper.kt"] = _mapper(p, spec, m)
        a, b = _local(p, spec, m)
        out[f"{f}/local/{m}LocalDataSource.kt"] = a
        out[f"{f}/local/Default{m}LocalDataSource.kt"] = b
    for model, eps in groups(spec).items():
        f, g = feature(model), group_name(model)
        out[f"{f}/remote/{g}Api.kt"] = _api(p, spec, model, eps)
        a, b = _remote(p, spec, model, eps)
        out[f"{f}/remote/{g}RemoteDataSource.kt"] = a
        out[f"{f}/remote/Default{g}RemoteDataSource.kt"] = b
        a, b = _repo(p, spec, model, eps)
        out[f"{f}/repository/{repo_name(model)}.kt"] = a
        out[f"{f}/repository/Default{repo_name(model)}.kt"] = b
        out[f"{f}/di/{g}Module.kt"] = _module(p, spec, model, eps)
    base = "core/src/main/java/" + p.replace(".", "/") + "/core"
    return {f"{base}/{k}": v for k, v in out.items()}


DECL = re.compile(r"^(private |internal )?(?:public )?(?:abstract |sealed |data |enum |open |inline |suspend |const )*"
                  r"(?:class|interface|object|fun|val|var)\s+(?:<[^>]*>\s*)?(?:[\w<>?, ]+\.)?(\w+)", re.M)
RENAMED = re.compile(r"\bDefault(\w+?(?:RemoteDataSource|LocalDataSource|Repository))\b")
LAST_MOVES: dict = {}


def _layer(rel):
    parts = rel.split("/")
    top, name = parts[0], parts[-1]
    if top == "network":
        return "data/source/local" if name == "TokenStore.kt" else "data/source/remote"
    if top == "common":
        return "domain/api/enums" if name == "Enums.kt" else "data/source/remote"
    if top == "storage":
        return "data/source/local"
    sub = parts[1] if len(parts) > 2 else ""
    if sub == "model":
        if name.endswith("Mapper.kt"):
            return "di/mappers"
        if name.endswith("Dto.kt"):
            return "domain/api/responses"
        return f"domain/api/entities/{top}"
    if sub == "remote" and name.endswith("Api.kt"):
        return "data/source/remote"
    if sub == "usecase":
        return f"domain/usecases/{top}"
    return f"data/{top}"


def rewrite_imports(text, moves, packages, own):
    out = []
    for line in text.split("\n"):
        m = re.match(r"import ([\w.]+)\.(\w+|\*)$", line)
        if not m:
            out.append(line)
            continue
        pkg, name = m.groups()
        if name == "*" and pkg in packages:
            out += [f"import {p}.*" for p in sorted(packages[pkg]) if p != own]
        elif f"{pkg}.{name}" in moves:
            fq = moves[f"{pkg}.{name}"]
            if fq.rsplit(".", 1)[0] != own:
                out.append(f"import {fq}")
        else:
            out.append(line)
    return RENAMED.sub(r"\1Impl", "\n".join(out))


def relocate(spec, files, once):
    import gen_android
    p = spec["app"]["id"]
    base = "core/src/main/java/" + p.replace(".", "/") + "/core/"
    moves, packages, plan = {}, {}, {}
    for path in [k for k in files if k.startswith(base) and k.endswith(".kt")]:
        rel = path[len(base):]
        if rel.split("/")[0] in ("error", "theme"):
            continue
        text = files[path]
        head = re.match(r"package ([\w.]+)", text)
        if not head:
            continue
        old = head.group(1)
        layer = _layer(rel)
        new = f"{p}.core." + layer.replace("/", ".")
        packages.setdefault(old, set()).add(new)
        for private, name in DECL.findall(text):
            if not private:
                moves[f"{old}.{name}"] = new + "." + RENAMED.sub(r"\1Impl", name)
        plan[path] = (base + layer + "/" + RENAMED.sub(r"\1Impl", rel.split("/")[-1]), old, new)
    table = {fq.rsplit(".", 1)[1]: fq for fq in moves.values()}
    for path, (target, old, new) in plan.items():
        text = files.pop(path).replace(f"package {old}\n", f"package {new}\n", 1)
        text = rewrite_imports(text, moves, packages, new)
        code = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', text)
        need = sorted({fq for n, fq in table.items() if fq.rsplit(".", 1)[0] != new and re.search(r"\b" + n + r"\b", code)
                       and f"import {fq}\n" not in text})
        if need:
            head, _, rest = text.partition("\n")
            text = head + "\n\n" + "\n".join(f"import {fq}" for fq in need) + "\n" + rest
        files[target] = gen_android.tidy_imports(text)
    for group in (files, once):
        for k, v in list(group.items()):
            if k.endswith(".kt") and not k.startswith(base):
                own = re.match(r"package ([\w.]+)", v)
                group[k] = gen_android.tidy_imports(rewrite_imports(v, moves, packages, own.group(1) if own else ""))
    LAST_MOVES.clear()
    LAST_MOVES.update({"moves": moves, "packages": packages})
