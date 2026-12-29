package com.cleo.wear.ui.theme

import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.wear.compose.material.Colors
import androidx.wear.compose.material.MaterialTheme

object CleoColors {
    val Black = Color(0xFF000000)
    val Surface = Color(0xFF14181F)
    val SurfaceActive = Color(0xFF181214)
    val Border = Color(0xFF262C36)
    val Accent = Color(0xFFEF4444)
    val AccentSoft = Color(0xFFFCA5A5)
    val TextPrimary = Color(0xFFFFFFFF)
    val TextSecondary = Color(0xFFD1D5DB)
    val TextMuted = Color(0xFF9CA3AF)
    val StockOkBg = Color(0xFF14532D)
    val StockOkFg = Color(0xFF86EFAC)
    val StockZeroBg = Color(0xFF7F1D1D)
    val StockZeroFg = Color(0xFFFCA5A5)
}

private val CleoWearColorPalette = Colors(
    primary = CleoColors.Accent,
    primaryVariant = Color(0xFFDC2626),
    secondary = CleoColors.AccentSoft,
    secondaryVariant = CleoColors.Accent,
    background = CleoColors.Black,
    surface = CleoColors.Surface,
    error = CleoColors.Accent,
    onPrimary = Color.White,
    onSecondary = Color.Black,
    onBackground = CleoColors.TextPrimary,
    onSurface = CleoColors.TextPrimary,
    onSurfaceVariant = CleoColors.TextMuted,
    onError = Color.White,
)

@Composable
fun CleoWearTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colors = CleoWearColorPalette,
        content = content,
    )
}
