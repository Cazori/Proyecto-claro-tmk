package com.cleo.wear.ui.screens

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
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
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.foundation.rotary.RotaryScrollableDefaults
import androidx.wear.compose.material.Card
import androidx.wear.compose.material.CardDefaults
import androidx.wear.compose.material.Text
import com.cleo.wear.ui.components.WatchScaffold
import com.cleo.wear.ui.theme.CleoColors

@Composable
fun FilterScreen(
    category: String,
    totalCount: Int,
    brandCount: Int,
    sizeCount: Int,
    showInchesFilter: Boolean,
    onSelectAll: () -> Unit,
    onSelectBrand: () -> Unit,
    onSelectSize: () -> Unit,
) {
    val listState = rememberScalingLazyListState()
    val haptics = LocalHapticFeedback.current
    var lastCenterIndex by remember { mutableIntStateOf(listState.centerItemIndex) }

    LaunchedEffect(listState.centerItemIndex) {
        if (listState.centerItemIndex != lastCenterIndex) {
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
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        text = category,
                        color = CleoColors.Accent,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.sp,
                    )
                    Text(
                        text = "¿Cómo filtrar?",
                        color = CleoColors.TextMuted,
                        fontSize = 11.sp,
                    )
                }
            }

            item {
                FilterOptionCard(
                    title = "Todos",
                    subtitle = if (totalCount == 1) "1 equipo" else "$totalCount equipos",
                    highlighted = true,
                    onClick = onSelectAll,
                )
            }

            item {
                FilterOptionCard(
                    title = "Por marca",
                    subtitle = if (brandCount == 1) "1 marca" else "$brandCount marcas",
                    highlighted = false,
                    onClick = onSelectBrand,
                )
            }

            if (showInchesFilter && sizeCount > 0) {
                item {
                    FilterOptionCard(
                        title = "Por pulgadas",
                        subtitle = if (sizeCount == 1) "1 tamaño" else "$sizeCount tamaños",
                        highlighted = false,
                        onClick = onSelectSize,
                    )
                }
            }
        }
    }
}

@Composable
private fun FilterOptionCard(
    title: String,
    subtitle: String,
    highlighted: Boolean,
    onClick: () -> Unit,
) {
    Card(
        onClick = onClick,
        modifier = Modifier
            .fillMaxWidth()
            .border(
                width = if (highlighted) 2.dp else 1.dp,
                color = if (highlighted) CleoColors.Accent else CleoColors.Border,
                shape = RoundedCornerShape(24.dp),
            ),
        shape = RoundedCornerShape(24.dp),
        backgroundPainter = CardDefaults.cardBackgroundPainter(
            startBackgroundColor = if (highlighted) CleoColors.SurfaceActive else CleoColors.Surface,
            endBackgroundColor = if (highlighted) CleoColors.SurfaceActive else CleoColors.Surface,
        ),
    ) {
        Column(
            modifier = Modifier.fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(
                text = title,
                color = CleoColors.TextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold,
                textAlign = TextAlign.Center,
            )
            Text(
                text = subtitle,
                color = if (highlighted) CleoColors.AccentSoft else CleoColors.TextMuted,
                fontSize = 11.sp,
            )
        }
    }
}
