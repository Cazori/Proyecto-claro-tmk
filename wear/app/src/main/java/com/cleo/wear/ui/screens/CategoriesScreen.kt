package com.cleo.wear.ui.screens

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.itemsIndexed
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.foundation.rotary.RotaryScrollableDefaults
import androidx.wear.compose.material.Card
import androidx.wear.compose.material.CardDefaults
import androidx.wear.compose.material.Chip
import androidx.wear.compose.material.ChipDefaults
import androidx.wear.compose.material.CircularProgressIndicator
import androidx.wear.compose.material.Text
import com.cleo.wear.data.model.FacetCount
import com.cleo.wear.ui.components.WatchScaffold
import com.cleo.wear.ui.theme.CleoColors

@Composable
fun CategoriesScreen(
    categories: List<FacetCount>,
    syncLabel: String,
    isLoading: Boolean,
    error: String?,
    onRetry: () -> Unit,
    onCategorySelected: (String) -> Unit,
) {
    val listState = rememberScalingLazyListState()
    val haptics = LocalHapticFeedback.current
    var lastCenterIndex by remember { mutableIntStateOf(listState.centerItemIndex) }

    LaunchedEffect(listState.centerItemIndex) {
        if (categories.isNotEmpty() && listState.centerItemIndex != lastCenterIndex) {
            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        }
        lastCenterIndex = listState.centerItemIndex
    }

    WatchScaffold(listState = listState) {
        ScalingLazyColumn(
            modifier = Modifier.fillMaxSize(),
            state = listState,
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            rotaryScrollableBehavior = RotaryScrollableDefaults.snapBehavior(listState),
        ) {
            item {
                Column(
                    modifier = Modifier.clickable(enabled = !isLoading, onClick = onRetry),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        text = "CLEO WEAR",
                        color = CleoColors.TextMuted,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        letterSpacing = 1.sp,
                    )
                    Text(
                        text = if (error != null && categories.isNotEmpty()) "$syncLabel · Offline" else syncLabel,
                        color = if (error != null && categories.isNotEmpty()) CleoColors.AccentSoft else CleoColors.StockOkFg,
                        fontSize = 10.sp,
                    )
                }
            }

            if (isLoading && categories.isEmpty()) {
                item {
                    CircularProgressIndicator(
                        indicatorColor = CleoColors.Accent,
                        modifier = Modifier.padding(top = 12.dp),
                    )
                }
            } else if (error != null && categories.isEmpty()) {
                item {
                    Text(
                        text = error,
                        color = CleoColors.AccentSoft,
                        fontSize = 12.sp,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.padding(vertical = 8.dp),
                    )
                }
                item {
                    Chip(
                        onClick = onRetry,
                        label = { Text("Reintentar") },
                        colors = ChipDefaults.primaryChipColors(backgroundColor = CleoColors.Accent),
                    )
                }
            } else {
                itemsIndexed(categories) { idx, item ->
                    val isCentered = idx + 1 == listState.centerItemIndex
                    Card(
                        onClick = { onCategorySelected(item.value) },
                        modifier = Modifier
                            .fillMaxWidth()
                            .border(
                                width = if (isCentered) 2.dp else 1.dp,
                                color = if (isCentered) CleoColors.Accent else CleoColors.Border,
                                shape = RoundedCornerShape(26.dp),
                            ),
                        shape = RoundedCornerShape(26.dp),
                        backgroundPainter = CardDefaults.cardBackgroundPainter(
                            startBackgroundColor = if (isCentered) CleoColors.SurfaceActive else CleoColors.Surface,
                            endBackgroundColor = if (isCentered) CleoColors.SurfaceActive else CleoColors.Surface,
                        ),
                    ) {
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            Text(
                                text = item.value,
                                color = if (isCentered) CleoColors.TextPrimary else CleoColors.TextSecondary,
                                fontSize = if (isCentered) 16.sp else 14.sp,
                                fontWeight = if (isCentered) FontWeight.ExtraBold else FontWeight.SemiBold,
                                textAlign = TextAlign.Center,
                            )
                            Text(
                                text = if (item.count == 1) "1 equipo" else "${item.count} equipos",
                                color = if (isCentered) CleoColors.AccentSoft else CleoColors.TextMuted,
                                fontSize = 11.sp,
                            )
                        }
                    }
                }
            }
        }
    }
}
