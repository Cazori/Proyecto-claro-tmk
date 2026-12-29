package com.cleo.wear.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class InventoryMetadataDto(
    @SerialName("last_update") val lastUpdate: String? = null,
    val status: String = "no_data",
)

@Serializable
data class ProductSummaryDto(
    @SerialName("Material") val material: String,
    @SerialName("Subproducto") val subproducto: String,
    val categoria: String = "OTROS",
)

@Serializable
data class ProductSummary(
    val material: String,
    val subproducto: String,
    val categoria: String,
    val marca: String,
    val pulgadas: String?,
)

@Serializable
data class ProductDetail(
    val material: String,
    val subproducto: String,
    val categoria: String,
    val marca: String,
    val modeloLimpio: String,
    val price: String?,
    val stock: Int?,
    val especificaciones: String?,
)

@Serializable
data class QuotaPlan(
    val label: String,
    val value: String,
    val note: String? = null,
)

@Serializable
data class CachedCatalog(
    val lastUpdate: String?,
    val syncedAtMillis: Long,
    val products: List<ProductSummary>,
)

data class FacetCount(
    val value: String,
    val count: Int,
)
