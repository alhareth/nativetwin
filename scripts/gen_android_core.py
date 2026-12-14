import re

from gen_auth import PATHS

NETWORK = ("TokenStore", "SessionEvents", "apiCall")


def _rel(k):
    return PATHS[k].lstrip("/")


def _token_store(p):
    return f'''package {p}.core.network

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import dagger.hilt.android.qualifiers.ApplicationContext
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.first

private val Context.authStore: DataStore<Preferences> by preferencesDataStore(name = "auth")

@Singleton
class TokenStore @Inject constructor(@ApplicationContext private val context: Context) {{
    private val accessKey = stringPreferencesKey("access")
    private val refreshKey = stringPreferencesKey("refresh")

    suspend fun accessToken(): String? = read(accessKey)

    suspend fun refreshToken(): String? = read(refreshKey)

    suspend fun save(access: String?, refresh: String?) {{
        context.authStore.edit {{ prefs ->
            if (access == null) prefs.remove(accessKey) else prefs[accessKey] = encrypt(access)
            if (refresh == null) prefs.remove(refreshKey) else prefs[refreshKey] = encrypt(refresh)
        }}
    }}

    suspend fun clear() = save(null, null)

    private suspend fun read(key: Preferences.Key<String>): String? =
        context.authStore.data.first()[key]?.let {{ runCatching {{ decrypt(it) }}.getOrNull() }}

    private fun secretKey(): SecretKey {{
        val store = KeyStore.getInstance("AndroidKeyStore").apply {{ load(null) }}
        (store.getKey(ALIAS, null) as? SecretKey)?.let {{ return it }}
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build(),
        )
        return generator.generateKey()
    }}

    private fun encrypt(value: String): String {{
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, secretKey())
        val data = cipher.iv + cipher.doFinal(value.toByteArray())
        return Base64.encodeToString(data, Base64.NO_WRAP)
    }}

    private fun decrypt(value: String): String {{
        val data = Base64.decode(value, Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, secretKey(), GCMParameterSpec(128, data.copyOfRange(0, 12)))
        return String(cipher.doFinal(data.copyOfRange(12, data.size)))
    }}

    private companion object {{
        const val ALIAS = "auth_tokens"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
    }}
}}
'''


def _session_events(p):
    return f'''package {p}.core.network

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.MutableSharedFlow

@Singleton
class SessionEvents @Inject constructor() {{
    val expired = MutableSharedFlow<Unit>(extraBufferCapacity = 1)
}}
'''


def _api_call(p):
    return f'''package {p}.core.network

import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.SerializationException
import retrofit2.HttpException
import {p}.core.error.AppError

suspend fun <T> apiCall(block: suspend () -> T): T = try {{
    block()
}} catch (e: AppError) {{
    throw e
}} catch (e: CancellationException) {{
    throw e
}} catch (e: HttpException) {{
    throw when (e.code()) {{
        401 -> AppError.Unauthorized
        404 -> AppError.NotFound
        else -> AppError.Server(e.code())
    }}
}} catch (e: SerializationException) {{
    throw AppError.Decoding
}} catch (e: IllegalArgumentException) {{
    throw AppError.Decoding
}} catch (e: IOException) {{
    throw AppError.NoInternet
}} catch (e: Exception) {{
    throw AppError.Unknown
}}
'''


def _models(p):
    return f'''package {p}.core.auth.model

import kotlinx.serialization.Serializable

@Serializable
data class AuthTokens(val accessToken: String, val refreshToken: String? = null)

@Serializable
data class LoginRequest(val email: String, val password: String)

@Serializable
data class RegisterRequest(val name: String, val email: String, val password: String)

@Serializable
data class EmailRequest(val email: String)

@Serializable
data class PhoneRequest(val phone: String)

@Serializable
data class VerifyCodeRequest(val phone: String, val code: String)

@Serializable
data class ProviderRequest(val idToken: String)
'''


def _api(p):
    return f'''package {p}.core.auth.remote

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.POST
import retrofit2.http.Path
import {p}.core.auth.model.AuthTokens
import {p}.core.auth.model.EmailRequest
import {p}.core.auth.model.LoginRequest
import {p}.core.auth.model.PhoneRequest
import {p}.core.auth.model.ProviderRequest
import {p}.core.auth.model.RegisterRequest
import {p}.core.auth.model.VerifyCodeRequest

interface AuthApi {{
    @POST("{_rel('login')}")
    suspend fun login(@Body body: LoginRequest): AuthTokens

    @POST("{_rel('register')}")
    suspend fun register(@Body body: RegisterRequest): AuthTokens

    @POST("{_rel('forgot')}")
    suspend fun forgotPassword(@Body body: EmailRequest): Response<Unit>

    @POST("{_rel('otpRequest')}")
    suspend fun requestCode(@Body body: PhoneRequest): Response<Unit>

    @POST("{_rel('otpVerify')}")
    suspend fun verifyCode(@Body body: VerifyCodeRequest): AuthTokens

    @POST("auth/{{provider}}")
    suspend fun signIn(@Path("provider") provider: String, @Body body: ProviderRequest): AuthTokens
}}
'''


def _remote(p):
    return f'''package {p}.core.auth.remote

import {p}.core.auth.model.AuthTokens

interface AuthRemoteDataSource {{
    suspend fun login(email: String, password: String): AuthTokens

    suspend fun register(name: String, email: String, password: String): AuthTokens

    suspend fun forgotPassword(email: String)

    suspend fun requestCode(phone: String)

    suspend fun verifyCode(phone: String, code: String): AuthTokens

    suspend fun signIn(provider: String, idToken: String): AuthTokens
}}
'''


def _remote_impl(p):
    return f'''package {p}.core.auth.remote

import javax.inject.Inject
import retrofit2.Response
import {p}.core.auth.model.AuthTokens
import {p}.core.auth.model.EmailRequest
import {p}.core.auth.model.LoginRequest
import {p}.core.auth.model.PhoneRequest
import {p}.core.auth.model.ProviderRequest
import {p}.core.auth.model.RegisterRequest
import {p}.core.auth.model.VerifyCodeRequest
import {p}.core.error.AppError
import {p}.core.network.apiCall

class DefaultAuthRemoteDataSource @Inject constructor(private val api: AuthApi) : AuthRemoteDataSource {{
    override suspend fun login(email: String, password: String): AuthTokens =
        apiCall {{ api.login(LoginRequest(email, password)) }}

    override suspend fun register(name: String, email: String, password: String): AuthTokens =
        apiCall {{ api.register(RegisterRequest(name, email, password)) }}

    override suspend fun forgotPassword(email: String) =
        check(apiCall {{ api.forgotPassword(EmailRequest(email)) }})

    override suspend fun requestCode(phone: String) =
        check(apiCall {{ api.requestCode(PhoneRequest(phone)) }})

    override suspend fun verifyCode(phone: String, code: String): AuthTokens =
        apiCall {{ api.verifyCode(VerifyCodeRequest(phone, code)) }}

    override suspend fun signIn(provider: String, idToken: String): AuthTokens =
        apiCall {{ api.signIn(provider, ProviderRequest(idToken)) }}

    private fun check(response: Response<Unit>) {{
        if (!response.isSuccessful) throw AppError.Server(response.code())
    }}
}}
'''


def _local(p):
    return f'''package {p}.core.auth.local

import {p}.core.auth.model.AuthTokens

interface AuthLocalDataSource {{
    suspend fun isSignedIn(): Boolean

    suspend fun save(tokens: AuthTokens)

    suspend fun clear()
}}
'''


def _local_impl(p):
    return f'''package {p}.core.auth.local

import javax.inject.Inject
import {p}.core.auth.model.AuthTokens
import {p}.core.network.TokenStore

class DefaultAuthLocalDataSource @Inject constructor(private val tokens: TokenStore) : AuthLocalDataSource {{
    override suspend fun isSignedIn(): Boolean = tokens.accessToken() != null

    override suspend fun save(tokens: AuthTokens) {{
        this.tokens.save(tokens.accessToken, tokens.refreshToken)
    }}

    override suspend fun clear() {{
        tokens.clear()
    }}
}}
'''


def _repo(p):
    return f'''package {p}.core.auth.repository

interface AuthRepository {{
    suspend fun isSignedIn(): Boolean

    suspend fun login(email: String, password: String)

    suspend fun register(name: String, email: String, password: String)

    suspend fun forgotPassword(email: String)

    suspend fun requestCode(phone: String)

    suspend fun verifyCode(phone: String, code: String)

    suspend fun signIn(provider: String, idToken: String)

    suspend fun logout()
}}
'''


def _repo_impl(p):
    return f'''package {p}.core.auth.repository

import javax.inject.Inject
import javax.inject.Singleton
import {p}.core.auth.local.AuthLocalDataSource
import {p}.core.auth.remote.AuthRemoteDataSource

@Singleton
class DefaultAuthRepository @Inject constructor(
    private val remote: AuthRemoteDataSource,
    private val local: AuthLocalDataSource,
) : AuthRepository {{
    override suspend fun isSignedIn(): Boolean = local.isSignedIn()

    override suspend fun login(email: String, password: String) = local.save(remote.login(email, password))

    override suspend fun register(name: String, email: String, password: String) = local.save(remote.register(name, email, password))

    override suspend fun forgotPassword(email: String) = remote.forgotPassword(email)

    override suspend fun requestCode(phone: String) = remote.requestCode(phone)

    override suspend fun verifyCode(phone: String, code: String) = local.save(remote.verifyCode(phone, code))

    override suspend fun signIn(provider: String, idToken: String) = local.save(remote.signIn(provider, idToken))

    override suspend fun logout() = local.clear()
}}
'''


def _validation(p):
    return f'''package {p}.core.auth.usecase

internal object Validation {{
    private val email = Regex("^[^@\\\\s]+@[^@\\\\s]+\\\\.[^@\\\\s]+$")

    fun isEmail(value: String): Boolean = email.matches(value)
}}
'''


def _login(p):
    return f'''package {p}.core.auth.usecase

import javax.inject.Inject
import {p}.core.auth.repository.AuthRepository
import {p}.core.error.AppError

class LoginUseCase @Inject constructor(private val repository: AuthRepository) {{
    suspend operator fun invoke(email: String, password: String) {{
        val trimmed = email.trim()
        if (!Validation.isEmail(trimmed) || password.isEmpty()) throw AppError.InvalidInput
        repository.login(trimmed, password)
    }}
}}
'''


def _register(p):
    return f'''package {p}.core.auth.usecase

import javax.inject.Inject
import {p}.core.auth.repository.AuthRepository
import {p}.core.error.AppError

class RegisterUseCase @Inject constructor(private val repository: AuthRepository) {{
    suspend operator fun invoke(name: String, email: String, password: String) {{
        val trimmedName = name.trim()
        val trimmedEmail = email.trim()
        if (trimmedName.isEmpty() || !Validation.isEmail(trimmedEmail) || password.length < MIN_PASSWORD_LENGTH) throw AppError.InvalidInput
        repository.register(trimmedName, trimmedEmail, password)
    }}

    companion object {{
        const val MIN_PASSWORD_LENGTH = 8
    }}
}}
'''


def _module(p):
    return f'''package {p}.core.auth.di

import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import retrofit2.Retrofit
import {p}.core.auth.local.AuthLocalDataSource
import {p}.core.auth.local.DefaultAuthLocalDataSource
import {p}.core.auth.remote.AuthApi
import {p}.core.auth.remote.AuthRemoteDataSource
import {p}.core.auth.remote.DefaultAuthRemoteDataSource
import {p}.core.auth.repository.AuthRepository
import {p}.core.auth.repository.DefaultAuthRepository

@Module
@InstallIn(SingletonComponent::class)
abstract class AuthModule {{
    @Binds
    abstract fun remote(source: DefaultAuthRemoteDataSource): AuthRemoteDataSource

    @Binds
    abstract fun local(source: DefaultAuthLocalDataSource): AuthLocalDataSource

    @Binds
    abstract fun repository(repository: DefaultAuthRepository): AuthRepository

    companion object {{
        @Provides
        @Singleton
        fun api(retrofit: Retrofit): AuthApi = retrofit.create(AuthApi::class.java)
    }}
}}
'''


def files(spec):
    p = spec["app"]["id"]
    base = "core/src/main/java/" + p.replace(".", "/") + "/core"
    out = {
        "network/TokenStore.kt": _token_store(p),
        "network/SessionEvents.kt": _session_events(p),
        "network/ApiCall.kt": _api_call(p),
        "auth/model/AuthModels.kt": _models(p),
        "auth/remote/AuthApi.kt": _api(p),
        "auth/remote/AuthRemoteDataSource.kt": _remote(p),
        "auth/remote/DefaultAuthRemoteDataSource.kt": _remote_impl(p),
        "auth/local/AuthLocalDataSource.kt": _local(p),
        "auth/local/DefaultAuthLocalDataSource.kt": _local_impl(p),
        "auth/repository/AuthRepository.kt": _repo(p),
        "auth/repository/DefaultAuthRepository.kt": _repo_impl(p),
        "auth/usecase/Validation.kt": _validation(p),
        "auth/usecase/LoginUseCase.kt": _login(p),
        "auth/usecase/RegisterUseCase.kt": _register(p),
        "auth/di/AuthModule.kt": _module(p),
    }
    return {f"{base}/{k}": v for k, v in out.items()}


def add_network_imports(spec, files):
    p = spec["app"]["id"]
    for path, text in list(files.items()):
        if not path.endswith(".kt") or path.startswith("core/"):
            continue
        need = [n for n in NETWORK if re.search(r"\b" + n + r"\b", text) and f"import {p}.core.network.{n}\n" not in text]
        if not need:
            continue
        head, _, rest = text.partition("\n")
        files[path] = head + "\n\n" + "\n".join(f"import {p}.core.network.{n}" for n in need) + "\n" + rest
