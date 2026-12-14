# Android patterns

Read before writing a `custom` page or any code in `extras`. Generated code already follows these rules; match it.

## Where code goes

| Code | Place | Overwritten by `generate` |
|---|---|---|
| Custom page | `app/src/main/java/<pkg>/features/<Name>Screen.kt`, package `<pkg>.features` (stub created once) | never |
| Model helpers | `app/src/main/java/<pkg>/extras/<Model>Extras.kt` | never |
| Everything in `generated/`, pages in `ui/screens/<name>/` (`<Name>Screen.kt` + `<Name>ViewModel.kt`, package `<pkg>.ui.screens.<name>`), `res/values/nt_strings.xml`, mock assets, `uitests/` module sources | generator | always, refused if hand-edited |
| `app/src/main/java/<pkg>/core/` by layer (one module, no separate `core` module): `data/<feature>/` (`XRemoteDataSource` + `Impl`, `XLocalDataSource` + `Impl`, `XRepository` + `Impl`, `XModule`), `data/source/{remote,local}` (Retrofit APIs, Room, token store), `domain/api/{entities/<feature>,responses,enums}`, `domain/usecases/auth`, `di/mappers` | generator | always |

Change models, routes, endpoints or standard pages through spec commands, then `generate`.

## What a page may use

- Repository interfaces injected with Hilt into a `@HiltViewModel` (`CartItemRepository` from `<pkg>.core.data.cartitem`, model `CartItem` from `<pkg>.core.domain.api.entities.cartitem`): `observeAll()` returns `Flow<List<T>>` of every stored row; `observeList("getFavorites")` only the rows the last call of that list endpoint stored (path values joined with dots: `"getSellerListings.${route.id}"`); `suspend` calls throw `AppError`.
- `LocalRouter.current`: `push(Route)`, `present(Route)`, `back(result)`.
- `UiState`, `RefreshState`, `LoadingView`, `EmptyView`, `ErrorView`, `ErrorDialog`, `ConfirmDialog`, components from `generated/ui`.
- `MaterialTheme.colorScheme.*`, `MaterialTheme.typography.*`, `stringResource`. Generated keys are `<page>_<meaning>` (e.g. `workouts_my_workouts`, the same key iOS uses) in `nt_strings.xml`; built-in texts use `nt_`. Custom pages use their own `strings_<page>.xml`; `generate` never reuses a name already in your files.

Never in a page: `<Model>Api`, data sources, `*Impl` classes, `Retrofit`, `OkHttpClient`, `AppDatabase`, DAOs, `androidx.room`, `GlobalScope`.

## Example: Cart page

Spec: `add-page --name Cart --kind custom --tab true --icon cart`, model `CartItem` (id, name, price, quantity), endpoints `getCartItems`, `deleteCartItem`. Strings go in `res/values/strings.xml` (and `values-ar/` etc.), never in `nt_strings.xml`.

```kotlin
package com.example.shop.features

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.example.shop.R
import com.example.shop.core.error.AppError
import com.example.shop.core.domain.api.entities.cartitem.CartItem
import com.example.shop.core.data.cartitem.CartItemRepository
import com.example.shop.generated.navigation.LocalRouter
import com.example.shop.generated.navigation.ProductsRoute
import com.example.shop.generated.ui.EmptyView
import com.example.shop.generated.ui.ErrorDialog
import com.example.shop.generated.ui.ErrorView
import com.example.shop.generated.ui.LoadingView
import com.example.shop.generated.ui.RefreshState
import com.example.shop.generated.ui.UiState
import dagger.hilt.android.lifecycle.HiltViewModel
import java.text.NumberFormat
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

@HiltViewModel
class CartViewModel @Inject constructor(
    private val repository: CartItemRepository,
) : ViewModel() {
    private val refresh = MutableStateFlow<RefreshState>(RefreshState.Loading)
    private val _actionError = MutableStateFlow<AppError?>(null)
    val actionError: StateFlow<AppError?> = _actionError.asStateFlow()

    val uiState: StateFlow<UiState<List<CartItem>>> = combine(repository.observeAll(), refresh) { items, state ->
        when {
            items.isNotEmpty() -> UiState.Data(items)
            state is RefreshState.Failed -> UiState.Error(state.error)
            state is RefreshState.Loading -> UiState.Loading
            else -> UiState.Empty
        }
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UiState.Loading)

    init {
        load()
    }

    fun load() {
        viewModelScope.launch {
            refresh.value = RefreshState.Loading
            refresh.value = try {
                repository.getCartItems()
                RefreshState.Done
            } catch (e: AppError) {
                RefreshState.Failed(e)
            }
        }
    }

    fun remove(item: CartItem) {
        viewModelScope.launch {
            try {
                repository.deleteCartItem(item.id)
            } catch (e: AppError) {
                _actionError.value = e
            }
        }
    }

    fun dismissError() {
        _actionError.value = null
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CartScreen(viewModel: CartViewModel = hiltViewModel()) {
    val router = LocalRouter.current
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val actionError by viewModel.actionError.collectAsStateWithLifecycle()
    val money = NumberFormat.getCurrencyInstance()
    Scaffold(
        topBar = { TopAppBar(title = { Text(stringResource(R.string.cart_title)) }) },
    ) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            when (val s = state) {
                UiState.Loading -> LoadingView()
                UiState.Empty -> EmptyView(stringResource(R.string.cart_empty), stringResource(R.string.cart_browse)) {
                    router.push(ProductsRoute)
                }
                is UiState.Error -> ErrorView(s.error, viewModel::load)
                is UiState.Data -> {
                    LazyColumn(Modifier.weight(1f)) {
                        items(s.value, key = { it.id }) { item ->
                            Row(
                                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(12.dp),
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text(item.name, style = MaterialTheme.typography.titleMedium)
                                    Text(
                                        stringResource(R.string.cart_qty, item.quantity),
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                                Text(money.format(item.price), style = MaterialTheme.typography.bodyLarge)
                                IconButton(onClick = { viewModel.remove(item) }) {
                                    Icon(Icons.Filled.Delete, contentDescription = stringResource(R.string.cart_remove))
                                }
                            }
                            HorizontalDivider()
                        }
                    }
                    Row(
                        Modifier.fillMaxWidth().padding(16.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(stringResource(R.string.cart_total), style = MaterialTheme.typography.titleMedium)
                        Text(
                            money.format(s.value.sumOf { it.price * it.quantity }),
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            }
        }
        ErrorDialog(actionError, viewModel::dismissError)
    }
}
```

## Permissions

Declare with `add-permission`, then request at the moment of use:

```
val requestCamera = rememberPermissionRequest(AppPermission.CAMERA) { startScanner() }
Button(onClick = requestCamera) { Text(stringResource(R.string.scan)) }
```

After a denial the user sees a dialog with Open settings.

## Key rules

1. Pages get data only from repositories injected into a `@HiltViewModel`; never from the network or the database.
2. One ViewModel per page, `StateFlow<UiState<T>>`, collected with `collectAsStateWithLifecycle`.
3. Every data page shows loading, empty, error (with retry) and data.
4. Colors: `MaterialTheme.colorScheme.*`. Never `Color(0x...)`, `Color.Red`.
5. Fonts: `MaterialTheme.typography.*`. Never `fontSize = N.sp`.
6. Layout: `start`/`end`, `Arrangement.Start`; never `left`/`right`, `Alignment.Left`. RTL is then automatic.
7. Every `Icon`/`Image` has a `contentDescription` from `stringResource`; `null` only when a text label sits next to it.
8. All UI text from `stringResource`, translations in `values-<lang>/`.
9. `viewModelScope` for work; no `GlobalScope`, no `runBlocking`.
10. No code comments. Never edit `generated/`. Run `verify` after writing a page.
