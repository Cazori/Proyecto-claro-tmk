package com.cleo.wear.ui.screens

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.items
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.foundation.rotary.RotaryScrollableDefaults
import androidx.wear.compose.material.Card
import androidx.wear.compose.material.CardDefaults
import androidx.wear.compose.material.Text
import com.cleo.wear.data.model.ProductSummary
import com.cleo.wear.ui.components.WatchScaffold
import com.cleo.wear.ui.theme.CleoColors

@Composable
fun ModelsScreen(
    header: String,
    products: List<ProductSummary>,
    onProductSelected: (String) -> Unit,
) {
    val listState = rememberScalingLazyListState()

    WatchScaffold(listState = listState) {
        ScalingLazyColumn(
            modifier = Modifier.fillMaxSize(),
            state = listState,
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            rotaryScrollableBehavior = RotaryScrollableDefaults.behavior(listState),
        ) {
            item {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        text = header,
                        color = CleoColors.Accent,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.sp,
                        textAlign = TextAlign.Center,
                    )
                    Text(
                        text = if (products.size == 1) "1 resultado" else "${products.size} resultados",
                        color = CleoColors.TextMuted,
                        fontSize = 10.sp,
                    )
                }
            }

            if (products.isEmpty()) {
                item {
                    Text(
                        text = "Sin productos para este filtro",
                        color = CleoColors.TextMuted,
                        fontSize = 12.sp,
                        textAlign = TextAlign.Center,
                    )
                }
            } else {
                items(products, key = { it.material }) { product ->
                    val isOutOfStock = product.stock != null && product.stock <= 0
                    Card(
                        onClick = { onProductSelected(product.material) },
                        modifier = Modifier
                            .fillMaxWidth()
                            .border(
                                1.dp,
                                if (isOutOfStock) CleoColors.StockZeroBg else CleoColors.Border,
                                RoundedCornerShape(18.dp),
                            ),
                        shape = RoundedCornerShape(18.dp),
                        backgroundPainter = CardDefaults.cardBackgroundPainter(
                            startBackgroundColor = CleoColors.Surface,
                            endBackgroundColor = CleoColors.Surface,
                        ),
                    ) {
                        Column(modifier = Modifier.fillMaxWidth()) {
                            Text(
                                text = product.subproducto,
                                color = if (isOutOfStock) CleoColors.TextSecondary else CleoColors.TextPrimary,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.Bold,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text = listOfNotNull(
                                    product.marca,
                                    product.pulgadas,
                                    product.stock?.let { if (it <= 0) "Agotado" else "$it uds" },
                                    "ID ${product.material}",
                                ).joinToString(" · "),
                                color = if (isOutOfStock) CleoColors.StockZeroFg else CleoColors.TextMuted,
                                fontSize = 10.sp,
                            )
                        }
                    }
                }
            }
        }
    }
}
