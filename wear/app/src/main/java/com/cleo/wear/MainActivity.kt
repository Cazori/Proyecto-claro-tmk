package com.cleo.wear

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.cleo.wear.data.CatalogRepository
import com.cleo.wear.data.api.CleoApiClient
import com.cleo.wear.data.cache.CatalogCache
import com.cleo.wear.ui.nav.CleoNavHost
import com.cleo.wear.ui.theme.CleoWearTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val repository = CatalogRepository(
            api = CleoApiClient(),
            cache = CatalogCache(applicationContext),
        )

        setContent {
            CleoWearTheme {
                CleoNavHost(repository = repository)
            }
        }
    }
}
