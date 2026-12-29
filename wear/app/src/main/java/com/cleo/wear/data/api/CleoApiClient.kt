package com.cleo.wear.data.api

import com.cleo.wear.BuildConfig
import com.cleo.wear.data.model.InventoryMetadataDto
import com.cleo.wear.data.model.ProductDetail
import com.cleo.wear.data.model.ProductSummaryDto
import com.cleo.wear.data.model.QuotaPlan
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException
import java.util.concurrent.TimeUnit

class CleoApiClient(
    private val baseUrl: String = BuildConfig.API_BASE_URL,
    private val json: Json = Json { ignoreUnknownKeys = true; isLenient = true },
) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .build()

    private fun getString(path: String, query: Map<String, String> = emptyMap()): String {
        val urlBuilder = "${baseUrl.trimEnd('/')}/${path.trimStart('/')}".toHttpUrl().newBuilder()
        query.forEach { (k, v) -> urlBuilder.addQueryParameter(k, v) }
        val req = Request.Builder().url(urlBuilder.build()).get().build()
        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                throw IOException("HTTP ${resp.code} al consultar /$path")
            }
            return resp.body?.string() ?: throw IOException("Respuesta vacía en /$path")
        }
    }

    suspend fun fetchMetadata(): InventoryMetadataDto = withContext(Dispatchers.IO) {
        val body = getString("inventory-metadata")
        json.decodeFromString(InventoryMetadataDto.serializer(), body)
    }

    suspend fun fetchAllProducts(): List<ProductSummaryDto> = withContext(Dispatchers.IO) {
        val body = getString("all-products")
        json.decodeFromString<List<ProductSummaryDto>>(body)
    }

    suspend fun fetchProductDetail(materialId: String): ProductDetail = withContext(Dispatchers.IO) {
        val body = getString("find-product", mapOf("material" to materialId))
        val obj = json.parseToJsonElement(body).jsonObject
        val error = obj.stringValue("error")
        if (!error.isNullOrBlank()) throw IOException(error)

        val subproducto = obj.stringValue("Subproducto") ?: obj.stringValue("modelo_limpio") ?: materialId
        val marca = obj.stringValue("marca")?.takeIf { it.isNotBlank() } ?: "Sin marca"
        val modelo = obj.stringValue("modelo_limpio")?.takeIf { it.isNotBlank() } ?: subproducto

        ProductDetail(
            material = obj.stringValue("Material") ?: materialId,
            subproducto = subproducto,
            categoria = obj.stringValue("categoria") ?: "OTROS",
            marca = marca,
            modeloLimpio = modelo,
            price = obj.stringValue("price") ?: obj.stringValue("precio"),
            stock = obj.intValue("stock") ?: obj.intValue("Stock"),
            especificaciones = obj.stringValue("especificaciones"),
        )
    }

    suspend fun fetchQuotasForMaterial(materialId: String): List<QuotaPlan> = withContext(Dispatchers.IO) {
        val body = getString("quotas")
        val root = json.parseToJsonElement(body)
        if (root !is JsonObject) return@withContext emptyList()
        val entry = root[materialId] ?: root.entries.firstOrNull { it.key.trim() == materialId.trim() }?.value
            ?: return@withContext emptyList()
        parseQuotaPlans(entry)
    }

    private fun parseQuotaPlans(element: JsonElement): List<QuotaPlan> {
        return when (element) {
            is JsonObject -> element.entries.map { (key, value) ->
                when (value) {
                    is JsonPrimitive -> QuotaPlan(label = key.uppercase(), value = value.content)
                    is JsonObject -> {
                        val amount = value.stringValue("valor")
                            ?: value.stringValue("cuota")
                            ?: value.stringValue("amount")
                            ?: value.entries.joinToString(" · ") { "${it.key}: ${it.value.asPlainText()}" }
                        val note = value.stringValue("tasa") ?: value.stringValue("nota") ?: value.stringValue("interes")
                        QuotaPlan(label = key.uppercase(), value = amount, note = note)
                    }
                    else -> QuotaPlan(label = key.uppercase(), value = value.asPlainText())
                }
            }
            is JsonArray -> element.mapIndexed { idx, item ->
                if (item is JsonObject) {
                    val label = item.stringValue("plazo")
                        ?: item.stringValue("cuotas")?.let { "$it CUOTAS" }
                        ?: "PLAN ${idx + 1}"
                    val value = item.stringValue("valor")
                        ?: item.stringValue("cuota")
                        ?: item.stringValue("amount")
                        ?: item.toString()
                    val note = item.stringValue("tasa") ?: item.stringValue("interes") ?: item.stringValue("nota")
                    QuotaPlan(label = label, value = value, note = note)
                } else {
                    QuotaPlan(label = "PLAN ${idx + 1}", value = item.asPlainText())
                }
            }
            is JsonPrimitive -> listOf(QuotaPlan(label = "CUOTAS", value = element.content))
        }
    }

    private fun JsonObject.stringValue(key: String): String? {
        val el = this[key] ?: return null
        return if (el is JsonPrimitive) el.contentOrNull?.takeIf { it != "null" } else null
    }

    private fun JsonObject.intValue(key: String): Int? {
        val el = this[key] ?: return null
        return when (el) {
            is JsonPrimitive -> el.intOrNull ?: el.contentOrNull?.toDoubleOrNull()?.toInt()
            else -> null
        }
    }

    private fun JsonElement.asPlainText(): String =
        if (this is JsonPrimitive) content else toString()
}
