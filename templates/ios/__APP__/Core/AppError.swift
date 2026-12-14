import Foundation

enum AppError: Error, Equatable, Sendable {
    case noInternet
    case unauthorized
    case notFound
    case server(Int)
    case decoding
    case invalidInput
    case unknown
}
