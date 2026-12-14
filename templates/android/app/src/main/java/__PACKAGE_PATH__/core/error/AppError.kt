package {{PACKAGE}}.core.error

sealed class AppError : Exception() {
    data object NoInternet : AppError()
    data object Unauthorized : AppError()
    data object NotFound : AppError()
    data class Server(val code: Int) : AppError()
    data object Decoding : AppError()
    data object InvalidInput : AppError()
    data object Unknown : AppError()
}
