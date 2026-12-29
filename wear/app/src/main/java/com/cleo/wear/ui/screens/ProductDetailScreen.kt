package com.cleo.wear.ui.screens

import androidx.compose.foundation.border
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.foundation.rotary.RotaryScrollableDefaults
import androidx.wear.compose.material.Card
import androidx.wear.compose.material.CardDefaults
import androidx.wear.compose.material.Chip
import androidx.wear.compose.material.ChipDefaults
import androidx.wear.compose.material.CircularProgressIndicator
import androidx.wear.compose.material.Text
import com.cleo.wear.data.model.ProductDetail
import com.cleo.wear.ui.components.WatchScaffold
import com.cleo.wear.ui.theme.CleoColors

@Composable
fun ProductDetailScreen(
    detail: ProductDetail?,
    isLoading: Boolean,
    error: String?,
    onRetry: () -> Unit,
    onOpenQuotas: (String) -> Unit,
) {
    val listState = rememberScalingLazyListState()

    WatchScaffold(listState = listState) {
        ScalingLazyColumn(
            modifier = Modifier.fillMaxSize(),
            state = listState,
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            rotaryScrollableBehavior = RotaryScrollableDefaults.behavior(listState),
        ) {
            if (isLoading && detail == null) {
                item { CircularProgressIndicator(indicatorColor = CleoColors.Accent) }
            } else if (error != null && detail == null) {
                item {
                    Text(
                        text = error,
                        color = CleoColors.AccentSoft,
                        fontSize = 12.sp,
                        textAlign = TextAlign.Center,
                    )
                }
                item {
                    Chip(
                        onClick = onRetry,
                        label = { Text("Reintentar") },
                        colors = ChipDefaults.primaryChipColors(backgroundColor = CleoColors.Accent),
                    )
                }
            } else if (detail != null) {
                item {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            text = detail.marca.uppercase(),
                            color = CleoColors.TextMuted,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 1.sp,
                        )
                        Text(
                            text = detail.modeloLimpio,
                            color = CleoColors.TextPrimary,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.ExtraBold,
                            textAlign = TextAlign.Center,
                        )
                    }
                }

                if (!detail.price.isNullOrBlank()) {
                    item {
                        Text(
                            text = detail.price,
                            color = CleoColors.TextPrimary,
                            fontSize = 22.sp,
                            fontWeight = FontWeight.Black,
                            textAlign = TextAlign.Center,
                        )
                    }
                }

                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally)) {
                        val stock = detail.stock
                        val hasStock = (stock ?: 0) > 0
                        val stockLabel = when {
                            stock == null -> "Stock: ?"
                            stock <= 0 -> "Agotado (0)"
                            else -> "Stock: $stock"
                        }
                        Box(
                            modifier = Modifier
                                .background(
                                    color = if (hasStock) CleoColors.StockOkBg else CleoColors.StockZeroBg,
                                    shape = RoundedCornerShape(99.dp),
                                )
                                .padding(horizontal = 10.dp, vertical = 4.dp),
                        ) {
                            Text(
                                text = stockLabel,
                                color = if (hasStock) CleoColors.StockOkFg else CleoColors.StockZeroFg,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold,
                            )
                        }
                        Box(
                            modifier = Modifier
                                .background(CleoColors.Surface, RoundedCornerShape(99.dp))
                                .padding(horizontal = 10.dp, vertical = 4.dp),
                        ) {
                            Text(
                                text = "ID ${detail.material}",
                                color = CleoColors.TextSecondary,
                                fontSize = 10.sp,
                            )
                        }
                    }
                }

                if (!detail.especificaciones.isNullOrBlank()) {
                    item {
                        Card(
                            onClick = {},
                            enabled = false,
                            modifier = Modifier
                                .fillMaxWidth()
                                .border(1.dp, CleoColors.Border, RoundedCornerShape(16.dp)),
                            shape = RoundedCornerShape(16.dp),
                            backgroundPainter = CardDefaults.cardBackgroundPainter(
                                startBackgroundColor = CleoColors.Surface,
                                endBackgroundColor = CleoColors.Surface,
                            ),
                        ) {
                            Column {
                                Text(
                                    text = "SPECS",
                                    color = CleoColors.AccentSoft,
                                    fontSize = 10.sp,
                                    fontWeight = FontWeight.ExtraBold,
                                    letterSpacing = 0.8.sp,
                                )
                                Text(
                                    text = detail.especificaciones,
                                    color = CleoColors.TextSecondary,
                                    fontSize = 12.sp,
                                )
                            }
                        }
                    }
                }

                item {
                    Chip(
                        onClick = { onOpenQuotas(detail.material) },
                        label = {
                            Text(
                                text = "Ver Cuotas ›",
                                fontWeight = FontWeight.ExtraBold,
                                modifier = Modifier.fillMaxWidth(),
                                textAlign = TextAlign.Center,
                            )
                        },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ChipDefaults.primaryChipColors(
                            backgroundColor = CleoColors.Accent,
                            contentColor = CleoColors.TextPrimary,
                        ),
                    )
                }
            }
        }
    }
}
