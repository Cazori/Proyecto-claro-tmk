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
import androidx.wear.compose.foundation.lazy.itemsIndexed
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.foundation.rotary.RotaryScrollableDefaults
import androidx.wear.compose.material.Card
import androidx.wear.compose.material.CardDefaults
import androidx.wear.compose.material.Text
import com.cleo.wear.data.model.FacetCount
import com.cleo.wear.ui.components.WatchScaffold
import com.cleo.wear.ui.theme.CleoColors

@Composable
fun ValuePickerScreen(
    title: String,
    subtitle: String,
    options: List<FacetCount>,
    largeValue: Boolean,
    onSelected: (String) -> Unit,
) {
    val listState = rememberScalingLazyListState()
    val haptics = LocalHapticFeedback.current
    var lastCenterIndex by remember { mutableIntStateOf(listState.centerItemIndex) }

    LaunchedEffect(listState.centerItemIndex) {
        if (options.isNotEmpty() && listState.centerItemIndex != lastCenterIndex) {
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
                        text = title,
                        color = CleoColors.Accent,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.sp,
                    )
                    Text(
                        text = subtitle,
                        color = CleoColors.TextMuted,
                        fontSize = 11.sp,
                    )
                }
            }

            itemsIndexed(options) { idx, option ->
                val isCentered = idx + 1 == listState.centerItemIndex
                Card(
                    onClick = { onSelected(option.value) },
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
                            text = option.value,
                            color = CleoColors.TextPrimary,
                            fontSize = if (largeValue && isCentered) 24.sp else if (isCentered) 17.sp else 15.sp,
                            fontWeight = FontWeight.ExtraBold,
                            textAlign = TextAlign.Center,
                        )
                        Text(
                            text = if (option.count == 1) "1 modelo" else "${option.count} modelos",
                            color = if (isCentered) CleoColors.AccentSoft else CleoColors.TextMuted,
                            fontSize = 11.sp,
                        )
                    }
                }
            }
        }
    }
}
