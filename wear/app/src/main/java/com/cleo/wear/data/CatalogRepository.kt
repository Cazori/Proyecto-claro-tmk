package com.cleo.wear.data

import com.cleo.wear.data.api.CleoApiClient
import com.cleo.wear.data.cache.CatalogCache
import com.cleo.wear.data.model.CachedCatalog
import com.cleo.wear.data.model.FacetCount
import com.cleo.wear.data.model.ProductDetail
import com.cleo.wear.data.model.ProductSummary
import com.cleo.wear.data.model.QuotaPlan
import com.cleo.wear.util.InchExtractor

class CatalogRepository(
    private val api: CleoApiClient,
    private val cache: CatalogCache,
) {
    private var memoryCatalog: CachedCatalog? = null
    private val detailCache = mutableMapOf<String, ProductDetail>()
    private var quotasCache: Map<String, List<QuotaPlan>>? = null

    fun getCachedCatalog(): CachedCatalog? = memoryCatalog ?: cache.load()?.also { memoryCatalog = it }

    suspend fun syncIfNeeded(force: Boolean = false): CachedCatalog {
        val local = getCachedCatalog()
        val meta = api.fetchMetadata()
        val remoteStamp = meta.lastUpdate

        if (
            !force &&
            local != null &&
            local.schemaVersion == CachedCatalog.CURRENT_SCHEMA_VERSION &&
            !remoteStamp.isNullOrBlank() &&
            local.lastUpdate == remoteStamp
        ) {
            return local
        }

        val raw = api.fetchAllProducts()
        val mapped = raw.map { dto ->
            val cat = dto.categoria.trim().uppercase().ifBlank { "OTROS" }
            val resolvedBrand = dto.marca
                ?.trim()
                ?.takeIf { it.isNotEmpty() && it != "-" && !it.equals("N/A", ignoreCase = true) }
                ?: InchExtractor.inferBrand(dto.subproducto)
            ProductSummary(
                material = dto.material.trim(),
                subproducto = dto.subproducto.trim(),
                categoria = cat,
                marca = resolvedBrand,
                pulgadas = if (InchExtractor.isTvCategory(cat)) {
                    InchExtractor.extractInches(dto.subproducto)
                } else {
                    null
                },
                stock = dto.stock,
            )
        }

        val updated = CachedCatalog(
            lastUpdate = remoteStamp,
            syncedAtMillis = System.currentTimeMillis(),
            products = mapped,
            schemaVersion = CachedCatalog.CURRENT_SCHEMA_VERSION,
        )
        cache.save(updated)
        memoryCatalog = updated
        detailCache.clear()
        quotasCache = null
        return updated
    }

    fun getCategories(catalog: CachedCatalog): List<FacetCount> =
        catalog.products
            .groupingBy { it.categoria }
            .eachCount()
            .entries
            .sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .map { FacetCount(it.key, it.value) }

    fun getBrandsForCategory(catalog: CachedCatalog, category: String): List<FacetCount> =
        catalog.products
            .filter { it.categoria.equals(category, ignoreCase = true) }
            .groupingBy { it.marca }
            .eachCount()
            .entries
            .sortedWith(
                compareBy<Map.Entry<String, Int>> { it.key.equals("Otras", ignoreCase = true) }
                    .thenByDescending { it.value }
                    .thenBy { it.key },
            )
            .map { FacetCount(it.key, it.value) }

    fun getSizesForCategory(catalog: CachedCatalog, category: String): List<FacetCount> =
        catalog.products
            .filter { it.categoria.equals(category, ignoreCase = true) }
            .mapNotNull { it.pulgadas }
            .groupingBy { it }
            .eachCount()
            .entries
            .sortedBy { it.key.removeSuffix("\"").toIntOrNull() ?: 999 }
            .map { FacetCount(it.key, it.value) }

    fun filterProducts(
        catalog: CachedCatalog,
        category: String,
        filterType: String,
        filterValue: String?,
    ): List<ProductSummary> {
        val base = catalog.products.filter { it.categoria.equals(category, ignoreCase = true) }
        return when (filterType) {
            "brand" -> base.filter { it.marca.equals(filterValue, ignoreCase = true) }
            "size" -> base.filter { it.pulgadas.equals(filterValue, ignoreCase = true) }
            else -> base
        }.sortedBy { it.subproducto }
    }

    suspend fun getProductDetail(materialId: String): ProductDetail {
        detailCache[materialId]?.let { return it }
        val detail = api.fetchProductDetail(materialId)
        detailCache[materialId] = detail
        return detail
    }

    suspend fun getQuotas(materialId: String): List<QuotaPlan> {
        val map = quotasCache ?: api.fetchAllQuotas().also { quotasCache = it }
        return api.lookupQuotaPlans(map, materialId)
    }
}
