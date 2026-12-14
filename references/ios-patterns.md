# iOS patterns

Read before writing a `custom` page or any code in `Extras`. Generated code already follows these rules; match it.

## Where code goes

| Code | Place | Overwritten by `generate` |
|---|---|---|
| Custom page | `<App>/Features/<Name>View.swift` (stub created once) | never |
| Model helpers | `<App>/Extras/<Model>+Extras.swift` | never |
| Everything in `<App>/Generated/` (pages in `Scenes/<Name>/` with View + ViewModel) | generator | always, refused if hand-edited |
| Data layer in the app target, folder `<App>/Core/`: `<Model>/{Models,Mappers,Remote,Local,Repository}` (`<Model>CombinedRepository`), `Auth/` with `UseCases`, `Network/`, `Storage/`, `Theme.swift`, `AppError.swift`. One module, no `public`, no `import Core` | generator | always |

Change models, routes, endpoints or standard pages through spec commands, then `generate`.

## What a page may use

- `@Environment(AppServices.self)`: repositories, one per model (`services.product`, typed `any ProductRepositoryProtocol`). Calls are `async throws` and throw `AppError`. `cachedAll()` returns every stored row of the model; `cachedList("getFavorites")` returns the rows the last call of that list endpoint stored (path values joined with dots: `"getSellerListings.\(id)"`).
- `@Environment(Router.self)`: `push(.route)`, `present(.route)`, `replace(.route)`, `select(.tab)`, `back(result:)`.
- `ScreenState<Value>`, `LoadingView`, `EmptyStateView`, `ErrorStateView`, components from `Components.swift`.
- `Brand.primary`, `AppError` (from `<App>/Core/`).
- `L10n.<Scene>.<name>` (generated `Generated/L10n.swift`) for generated text; each is a named key `<scene>_<meaning>` (e.g. `workouts_my_workouts`), the same key Android uses, with the text in `Localizable.xcstrings`. Custom pages keep `Text("...")` literals, which the String Catalog picks up.

Never in a page: `ApiClient`, `URLSession`, `LocalStore`, data sources, `EndPoint` enums, `ModelContext`, `FetchDescriptor`, `@Query`, `import SwiftData`, singletons.

## Example: Cart page

Spec: `add-page --name Cart --kind custom --tab true --icon cart`, model `CartItem` (id, name, price, quantity), endpoints `getCartItems`, `deleteCartItem`.

```swift
import SwiftUI

@MainActor
@Observable
final class CartViewModel {
    private let services: AppServices
    var state: ScreenState<[CartItem]> = .loading
    var actionError: AppError?

    init(services: AppServices) {
        self.services = services
    }

    var total: Double {
        (state.value ?? []).reduce(0) { $0 + $1.price * Double($1.quantity) }
    }

    func load() async {
        let cached = services.cartItem.cachedAll()
        if !cached.isEmpty {
            state = .data(cached)
        }
        do {
            let items = try await services.cartItem.getCartItems()
            state = items.isEmpty ? .empty : .data(items)
        } catch {
            if state.value == nil {
                state = .error(error as? AppError ?? .unknown)
            }
        }
    }

    func remove(_ item: CartItem) async {
        do {
            try await services.cartItem.deleteCartItem(id: item.id)
            await load()
        } catch {
            actionError = error as? AppError ?? .unknown
        }
    }
}

struct CartView: View {
    @Environment(AppServices.self) private var services
    @Environment(Router.self) private var router
    @State private var viewModel: CartViewModel?

    var body: some View {
        Group {
            if let viewModel {
                switch viewModel.state {
                case .loading:
                    LoadingView()
                case .empty:
                    EmptyStateView(text: "Your cart is empty", actionTitle: "Browse products") {
                        router.push(.products)
                    }
                case .error(let error):
                    ErrorStateView(error: error) { Task { await viewModel.load() } }
                case .data(let items):
                    List {
                        ForEach(items) { item in
                            HStack(alignment: .firstTextBaseline) {
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(item.name)
                                        .font(.headline)
                                    Text("Qty \(item.quantity)")
                                        .font(.subheadline)
                                        .foregroundStyle(.secondary)
                                }
                                Spacer()
                                Text(item.price, format: .currency(code: "USD"))
                                    .font(.body.monospacedDigit())
                            }
                            .accessibilityElement(children: .combine)
                            .swipeActions {
                                Button(role: .destructive) {
                                    Task { await viewModel.remove(item) }
                                } label: {
                                    Label("Remove", systemImage: "trash")
                                }
                            }
                        }
                        Section {
                            HStack {
                                Text("Total")
                                    .font(.headline)
                                Spacer()
                                Text(viewModel.total, format: .currency(code: "USD"))
                                    .font(.headline)
                                    .foregroundStyle(Brand.primary ?? .accentColor)
                            }
                        }
                    }
                    .refreshable { await viewModel.load() }
                }
            } else {
                LoadingView()
            }
        }
        .navigationTitle(Text("Cart"))
        .alert(
            "Something went wrong",
            isPresented: Binding(get: { viewModel?.actionError != nil }, set: { if !$0 { viewModel?.actionError = nil } })
        ) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(viewModel?.actionError?.message ?? "")
        }
        .task {
            if viewModel == nil {
                viewModel = CartViewModel(services: services)
            }
            await viewModel?.load()
        }
    }
}
```

## Permissions

Declare with `add-permission`, then request at the moment of use:

```
@State private var scan = false

Button("Scan") { scan = true }
    .requestPermission(.camera, trigger: $scan) { startScanner() }
```

After a denial the user sees a dialog with Open Settings.

## Key rules

1. Pages talk to repositories through `AppServices`, never to the network or storage.
2. One `@Observable` view model per page (`<Name>ViewModel`), `@MainActor`, created in `.task`, state as `ScreenState`. Generated pages live in `<App>/Generated/Scenes/<Name>/` as `<Name>View.swift` + `<Name>ViewModel.swift`.
3. Every data page shows loading, empty, error (with retry) and data.
4. Colors: `Brand.*`, `.accentColor`, semantic styles (`.secondary`, `.tint`). Never `Color(red:)`, `Color(hex:)`, `.red`.
5. Fonts: text styles (`.headline`, `.body`). Never `.system(size:)` or `.custom(_, size:)`.
6. Layout: `.leading`/`.trailing`, never `.left`/`.right`; RTL is then automatic.
7. Every `Image` has `accessibilityLabel`, or `accessibilityHidden(true)` if decorative; prefer `Label`.
8. Text as `LocalizedStringKey` literals so translations apply.
9. `async throws`, `Task { }` only in views; no Combine, no `DispatchQueue`.
10. No code comments. Never edit `Generated/`. Run `verify` after writing a page.
