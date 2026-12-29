package com.cleo.wear.util

object InchExtractor {
    private val inchPatterns = listOf(
        Regex("""(?i)\b([2-9]\d)\s*(?:["”'`]|(?:pulg(?:adas?)?|in(?:ch(?:es)?)?)\b)"""),
        Regex("""(?i)\bTV\s+([2-9]\d)\b"""),
    )

    private val brandAliases = mapOf(
        "SAMS" to "Samsung",
        "SAMSUNG" to "Samsung",
        "HUAW" to "Huawei",
        "HUAWEI" to "Huawei",
        "XIAO" to "Xiaomi",
        "XIAOMI" to "Xiaomi",
        "REDMI" to "Xiaomi",
        "LENO" to "Lenovo",
        "LENOVO" to "Lenovo",
        "HEWP" to "HP",
        "HP" to "HP",
        "KLLY" to "Kalley",
        "KALLEY" to "Kalley",
        "HSSN" to "Hisense",
        "HISENSE" to "Hisense",
        "PNSC" to "Panasonic",
        "PANASONIC" to "Panasonic",
        "HONR" to "Honor",
        "HONOR" to "Honor",
        "MOT" to "Motorola",
        "MOTO" to "Motorola",
        "MOTOROLA" to "Motorola",
        "APPL" to "Apple",
        "APPLE" to "Apple",
        "IPHONE" to "Apple",
        "IPAD" to "Apple",
        "MACBOOK" to "Apple",
        "TCL" to "TCL",
        "LG" to "LG",
        "SONY" to "Sony",
        "ASUS" to "Asus",
        "ACER" to "Acer",
        "DELL" to "Dell",
        "OPPO" to "Oppo",
        "AIWA" to "Aiwa",
        "SGWY" to "Segway",
        "SEGWAY" to "Segway",
        "ARGM" to "Argom",
        "ARGOM" to "Argom",
        "MINC" to "Minca",
        "MINCA" to "Minca",
        "CHLL" to "Challenger",
        "CHALLENGER" to "Challenger",
        "JBL" to "JBL",
        "BOSE" to "Bose",
        "EPSON" to "Epson",
        "CANON" to "Canon",
        "NINTENDO" to "Nintendo",
        "PLAYSTATION" to "PlayStation",
        "XBOX" to "Xbox",
        "REALME" to "Realme",
        "NIU" to "NIU",
    )

    private val tokenSplitRegex = Regex("""[^A-Z0-9]+""")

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
        val upper = subproducto.uppercase().trim()
        if (upper.isEmpty()) return fallback

        // 1. Prioritize main product segment before '+' (bundles often append mount/accessory brands).
        val mainPart = upper.substringBefore('+')
        val mainTokens = mainPart.split(tokenSplitRegex).filter { it.isNotEmpty() }
        for (token in mainTokens.asReversed()) {
            brandAliases[token]?.let { return it }
        }

        // 2. Fallback to right-to-left scan over the whole description so trailing brands win over
        //    bundle tokens like "+TCL+" (Teclado).
        val allTokens = upper.split(tokenSplitRegex).filter { it.isNotEmpty() }
        for (token in allTokens.asReversed()) {
            brandAliases[token]?.let { return it }
        }

        return fallback
    }

    fun isTvCategory(categoria: String): Boolean {
        val norm = categoria.trim().uppercase()
        return norm.contains("TELEVISOR") || norm == "TV" || norm.contains("TELEVISION")
    }
}
