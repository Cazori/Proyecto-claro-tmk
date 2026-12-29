package com.cleo.wear.ui.nav

import android.net.Uri
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.wear.compose.navigation.SwipeDismissableNavHost
import androidx.wear.compose.navigation.composable
import androidx.wear.compose.navigation.rememberSwipeDismissableNavController
import com.cleo.wear.data.CatalogRepository
import com.cleo.wear.data.model.CachedCatalog
import com.cleo.wear.data.model.ProductDetail
import com.cleo.wear.data.model.QuotaPlan
import com.cleo.wear.ui.screens.CategoriesScreen
import com.cleo.wear.ui.screens.FilterScreen
import com.cleo.wear.ui.screens.ModelsScreen
import com.cleo.wear.ui.screens.ProductDetailScreen
import com.cleo.wear.ui.screens.QuotasScreen
import com.cleo.wear.ui.screens.ValuePickerScreen
import com.cleo.wear.util.InchExtractor
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun CleoNavHost(repository: CatalogRepository) {
    val navController = rememberSwipeDismissableNavController()
    val scope = rememberCoroutineScope()

    var catalog by remember { mutableStateOf(repository.getCachedCatalog()) }
    var isSyncing by remember { mutableStateOf(false) }
    var syncError by remember { mutableStateOf<String?>(null) }

    fun sync(force: Boolean = false) {
        scope.launch {
            isSyncing = true
            syncError = null
            runCatching { repository.syncIfNeeded(force) }
                .onSuccess { catalog = it }
                .onFailure { syncError = it.message ?: "Error de red" }
            isSyncing = false
        }
    }

    LaunchedEffect(Unit) { sync(force = false) }

    val syncLabel = remember(catalog?.syncedAtMillis, isSyncing) {
        if (isSyncing) {
            "Sincronizando…"
        } else {
            val ts = catalog?.syncedAtMillis
            if (ts != null) {
                val fmt = SimpleDateFormat("HH:mm", Locale.getDefault())
                "Sync ${fmt.format(Date(ts))}"
            } else {
                "Sin caché"
            }
        }
    }

    SwipeDismissableNavHost(
        navController = navController,
        startDestination = "categories",
    ) {
        composable("categories") {
            val categories = catalog?.let { repository.getCategories(it) }.orEmpty()
            CategoriesScreen(
                categories = categories,
                syncLabel = syncLabel,
                isLoading = isSyncing,
                error = syncError,
                onRetry = { sync(force = true) },
                onCategorySelected = { category ->
                    navController.navigate("filter/${Uri.encode(category)}")
                },
            )
        }

        composable("filter/{category}") { entry ->
            val category = Uri.decode(entry.arguments?.getString("category").orEmpty())
            val current = catalog
            val total = current?.products?.count { it.categoria.equals(category, ignoreCase = true) } ?: 0
            val brands = current?.let { repository.getBrandsForCategory(it, category) }.orEmpty()
            val sizes = current?.let { repository.getSizesForCategory(it, category) }.orEmpty()

            FilterScreen(
                category = category,
                totalCount = total,
                brandCount = brands.size,
                sizeCount = sizes.size,
                showInchesFilter = InchExtractor.isTvCategory(category),
                onSelectAll = {
                    navController.navigate("models/${Uri.encode(category)}/all/_")
                },
                onSelectBrand = {
                    navController.navigate("pickBrand/${Uri.encode(category)}")
                },
                onSelectSize = {
                    navController.navigate("pickSize/${Uri.encode(category)}")
                },
            )
        }

        composable("pickBrand/{category}") { entry ->
            val category = Uri.decode(entry.arguments?.getString("category").orEmpty())
            val brands = catalog?.let { repository.getBrandsForCategory(it, category) }.orEmpty()

            ValuePickerScreen(
                title = "$category · MARCA",
                subtitle = "Gira el bisel y toca",
                options = brands,
                largeValue = false,
                onSelected = { brand ->
                    navController.navigate("models/${Uri.encode(category)}/brand/${Uri.encode(brand)}")
                },
            )
        }

        composable("pickSize/{category}") { entry ->
            val category = Uri.decode(entry.arguments?.getString("category").orEmpty())
            val sizes = catalog?.let { repository.getSizesForCategory(it, category) }.orEmpty()

            ValuePickerScreen(
                title = "$category · PULGADAS",
                subtitle = "Gira el bisel y toca",
                options = sizes,
                largeValue = true,
                onSelected = { size ->
                    navController.navigate("models/${Uri.encode(category)}/size/${Uri.encode(size)}")
                },
            )
        }

        composable("models/{category}/{filterType}/{filterValue}") { entry ->
            val category = Uri.decode(entry.arguments?.getString("category").orEmpty())
            val filterType = entry.arguments?.getString("filterType").orEmpty()
            val rawValue = Uri.decode(entry.arguments?.getString("filterValue").orEmpty())
            val filterValue = rawValue.takeIf { it != "_" && it.isNotBlank() }
            val products = catalog?.let {
                repository.filterProducts(it, category, filterType, filterValue)
            }.orEmpty()
            val header = if (filterValue != null) "$category · $filterValue" else category

            ModelsScreen(
                header = header,
                products = products,
                onProductSelected = { materialId ->
                    navController.navigate("detail/${Uri.encode(materialId)}")
                },
            )
        }

        composable("detail/{materialId}") { entry ->
            val materialId = Uri.decode(entry.arguments?.getString("materialId").orEmpty())
            var detail by remember(materialId) { mutableStateOf<ProductDetail?>(null) }
            var loading by remember(materialId) { mutableStateOf(true) }
            var error by remember(materialId) { mutableStateOf<String?>(null) }
            var retryTick by remember(materialId) { mutableIntStateOf(0) }

            LaunchedEffect(materialId, retryTick) {
                loading = true
                error = null
                runCatching { repository.getProductDetail(materialId) }
                    .onSuccess { detail = it }
                    .onFailure { error = it.message ?: "No se pudo cargar la ficha" }
                loading = false
            }

            ProductDetailScreen(
                detail = detail,
                isLoading = loading,
                error = error,
                onRetry = { retryTick++ },
                onOpenQuotas = { id ->
                    navController.navigate("quotas/${Uri.encode(id)}")
                },
            )
        }

        composable("quotas/{materialId}") { entry ->
            val materialId = Uri.decode(entry.arguments?.getString("materialId").orEmpty())
            var plans by remember(materialId) { mutableStateOf<List<QuotaPlan>>(emptyList()) }
            var loading by remember(materialId) { mutableStateOf(true) }
            var error by remember(materialId) { mutableStateOf<String?>(null) }
            var retryTick by remember(materialId) { mutableIntStateOf(0) }

            LaunchedEffect(materialId, retryTick) {
                loading = true
                error = null
                runCatching { repository.getQuotas(materialId) }
                    .onSuccess { plans = it }
                    .onFailure { error = it.message ?: "No se pudieron cargar las cuotas" }
                loading = false
            }

            QuotasScreen(
                materialId = materialId,
                plans = plans,
                isLoading = loading,
                error = error,
                onRetry = { retryTick++ },
            )
        }
    }
}
