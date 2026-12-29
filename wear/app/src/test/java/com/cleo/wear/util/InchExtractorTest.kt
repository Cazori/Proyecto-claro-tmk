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
        assertEquals("LG", InchExtractor.inferBrand("LG UR8750 55"))
        assertEquals("Kalley", InchExtractor.inferBrand("TV 60G300 60\" 4K LED GOGLE_TV NEGRO KLLY"))
        assertEquals("Lenovo", InchExtractor.inferBrand("PRT V14G5IRL IC_I3 256GB GRS+MALETA LENO"))
        assertEquals("HP", InchExtractor.inferBrand("PRT 255RG10 RZ3 15.6\" 512G W11H SLV HEWP"))
        assertEquals("Hisense", InchExtractor.inferBrand("TV 43QD6N 43\" 4K QLED GOOGLE_TV NGR HSSN"))
        assertEquals("Panasonic", InchExtractor.inferBrand("MINICMPNTE SC-AKX520 650W FM DJ PNSC"))
        assertEquals("Huawei", InchExtractor.inferBrand("TBL MTPD11.5\" 128G GR+TCL+FRBDS SE2 HUAW"))
        assertEquals("TCL", InchExtractor.inferBrand("TV 43C69B 43\" QLED TCL+SOPORT PARED KLLY"))
        assertEquals("Samsung", InchExtractor.inferBrand("TV U8000 43\"  SAMS+SPRT HD602B+R C30 ARG"))
        assertEquals("Otras", InchExtractor.inferBrand("TV GENERICO 50\" 4K"))
    }
}
