package com.cleo.wear.util

object InchExtractor {
    private val inchPatterns = listOf(
        Regex("""(?i)\b([2-9]\d)\s*(?:["”'`]|(?:pulg(?:adas?)?|in(?:ch(?:es)?)?)\b)"""),
        Regex("""(?i)\bTV\s+([2-9]\d)\b"""),
    )

    private val commonBrands = listOf(
        "SAMSUNG", "LG", "TCL", "SONY", "HISENSE", "KALLEY", "CHALLENGER",
        "LENOVO", "HP", "ASUS", "ACER", "DELL", "APPLE", "MACBOOK", "IPAD",
        "XIAOMI", "REDMI", "MOTOROLA", "HUAWEI", "JBL", "BOSE", "EPSON",
        "CANON", "NINTENDO", "PLAYSTATION", "XBOX", "OPPO", "HONOR", "REALME",
    )

    fun extractInches(text: String): String? {
        for (pattern in inchPatterns) {
            val match = pattern.find(text) ?: continue
            val digits = match.groupValues.getOrNull(1)?.takeIf { it.isNotBlank() } ?: continue
            val value = digits.toIntOrNull() ?: continue
            if (value in 24..98) return "${value}\""
        }
        return null
    }

    fun inferBrand(subproducto: String, fallback: String = "Otras"): String {
        val upper = subproducto.uppercase()
        for (brand in commonBrands) {
            if (Regex("""\b${Regex.escape(brand)}\b""").containsMatchIn(upper)) {
                return brand.lowercase().replaceFirstChar { it.uppercase() }
            }
        }
        val firstToken = subproducto.trim().split(Regex("""\s+""")).firstOrNull().orEmpty()
        return if (firstToken.length >= 2 && firstToken.all { it.isLetter() }) {
            firstToken.lowercase().replaceFirstChar { it.uppercase() }
        } else {
            fallback
        }
    }

    fun isTvCategory(categoria: String): Boolean {
        val norm = categoria.trim().uppercase()
        return norm.contains("TELEVISOR") || norm == "TV" || norm.contains("TELEVISION")
    }
}
