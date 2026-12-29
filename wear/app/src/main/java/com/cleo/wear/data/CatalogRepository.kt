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

    fun getCachedCatalog(): CachedCatalog? = memoryCatalog ?: cache.load()?.also { memoryCatalog = it }

    suspend fun syncIfNeeded(force: Boolean = false): CachedCatalog {
        val local = getCachedCatalog()
        val meta = api.fetchMetadata()
        val remoteStamp = meta.lastUpdate

        if (!force && local != null && !remoteStamp.isNullOrBlank() && local.lastUpdate == remoteStamp) {
            return local
        }

        val raw = api.fetchAllProducts()
        val mapped = raw.map { dto ->
            val cat = dto.categoria.trim().uppercase().ifBlank { "OTROS" }
            ProductSummary(
                material = dto.material.trim(),
                subproducto = dto.subproducto.trim(),
                categoria = cat,
                marca = InchExtractor.inferBrand(dto.subproducto),
                pulgadas = if (InchExtractor.isTvCategory(cat)) {
                    InchExtractor.extractInches(dto.subproducto)
                } else {
                    null
                },
            )
        }

        val updated = CachedCatalog(
            lastUpdate = remoteStamp,
            syncedAtMillis = System.currentTimeMillis(),
            products = mapped,
        )
        cache.save(updated)
        memoryCatalog = updated
        detailCache.clear()
        return updated
    }

    fun getCategories(catalog: CachedCatalog): List<FacetCount> =
        catalog.products
            .groupingBy { it.categoria }
            .eachCount()
            .entries
            .sortedByDescending { it.value }
            .map { FacetCount(it.key, it.value) }

    fun getBrandsForCategory(catalog: CachedCatalog, category: String): List<FacetCount> =
        catalog.products
            .filter { it.categoria.equals(category, ignoreCase = true) }
            .groupingBy { it.marca }
            .eachCount()
            .entries
            .sortedByDescending { it.value }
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

    suspend fun getQuotas(materialId: String): List<QuotaPlan> =
        api.fetchQuotasForMaterial(materialId)
}
