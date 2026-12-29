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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.items
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.foundation.rotary.RotaryScrollableDefaults
import androidx.wear.compose.material.Card
import androidx.wear.compose.material.CardDefaults
import androidx.wear.compose.material.Chip
import androidx.wear.compose.material.ChipDefaults
import androidx.wear.compose.material.CircularProgressIndicator
import androidx.wear.compose.material.Text
import com.cleo.wear.data.model.QuotaPlan
import com.cleo.wear.ui.components.WatchScaffold
import com.cleo.wear.ui.theme.CleoColors

@Composable
fun QuotasScreen(
    materialId: String,
    plans: List<QuotaPlan>,
    isLoading: Boolean,
    error: String?,
    onRetry: () -> Unit,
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
            item {
                Text(
                    text = "CUOTAS · ID $materialId",
                    color = CleoColors.Accent,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Bold,
                    letterSpacing = 1.sp,
                )
            }

            if (isLoading && plans.isEmpty()) {
                item { CircularProgressIndicator(indicatorColor = CleoColors.Accent) }
            } else if (error != null && plans.isEmpty()) {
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
            } else if (plans.isEmpty()) {
                item {
                    Text(
                        text = "Sin planes de cuotas registrados para este material.",
                        color = CleoColors.TextMuted,
                        fontSize = 12.sp,
                        textAlign = TextAlign.Center,
                    )
                }
            } else {
                items(plans) { plan ->
                    Card(
                        onClick = {},
                        enabled = false,
                        modifier = Modifier
                            .fillMaxWidth()
                            .border(1.dp, CleoColors.Border, RoundedCornerShape(18.dp)),
                        shape = RoundedCornerShape(18.dp),
                        backgroundPainter = CardDefaults.cardBackgroundPainter(
                            startBackgroundColor = CleoColors.Surface,
                            endBackgroundColor = CleoColors.Surface,
                        ),
                    ) {
                        Column(modifier = Modifier.fillMaxWidth()) {
                            Text(
                                text = plan.label,
                                color = CleoColors.AccentSoft,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold,
                            )
                            Text(
                                text = plan.value,
                                color = CleoColors.TextPrimary,
                                fontSize = 16.sp,
                                fontWeight = FontWeight.ExtraBold,
                            )
                            if (!plan.note.isNullOrBlank()) {
                                Text(
                                    text = plan.note,
                                    color = CleoColors.StockOkFg,
                                    fontSize = 10.sp,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
