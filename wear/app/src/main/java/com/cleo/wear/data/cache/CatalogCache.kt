package com.cleo.wear.data.cache

import android.content.Context
import com.cleo.wear.data.model.CachedCatalog
import kotlinx.serialization.json.Json
import java.io.File

class CatalogCache(
    context: Context,
    private val json: Json = Json { ignoreUnknownKeys = true },
) {
    private val cacheFile = File(context.filesDir, "cleo_catalog_cache.json")

    fun load(): CachedCatalog? {
        if (!cacheFile.exists()) return null
        return runCatching {
            json.decodeFromString(CachedCatalog.serializer(), cacheFile.readText(Charsets.UTF_8))
        }.getOrNull()
    }

    fun save(catalog: CachedCatalog) {
        val tmpFile = File(cacheFile.parentFile, "${cacheFile.name}.tmp")
        tmpFile.writeText(
            json.encodeToString(CachedCatalog.serializer(), catalog),
            Charsets.UTF_8,
        )
        if (!tmpFile.renameTo(cacheFile)) {
            cacheFile.writeText(tmpFile.readText(Charsets.UTF_8), Charsets.UTF_8)
            tmpFile.delete()
        }
    }
}
