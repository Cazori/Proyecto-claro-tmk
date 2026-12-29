package com.cleo.wear.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class InchExtractorTest {
    @Test
    fun extractsCommonTvInches() {
        assertEquals("55\"", InchExtractor.extractInches("TV SAMSUNG 55\" CU7000 4K"))
        assertEquals("65\"", InchExtractor.extractInches("LG UHD 65 PULG UR8750"))
        assertEquals("43\"", InchExtractor.extractInches("TCL 43in FHD"))
        assertNull(InchExtractor.extractInches("PORTATIL LENOVO 15.6"))
    }

    @Test
    fun infersBrandFromProductName() {
        assertEquals("Samsung", InchExtractor.inferBrand("TV SAMSUNG 55 CU7000"))
        assertEquals("Lg", InchExtractor.inferBrand("LG UR8750 55"))
    }
}
