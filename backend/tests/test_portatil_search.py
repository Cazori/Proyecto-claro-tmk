import math
import sys
from pathlib import Path

import pandas as pd
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from routers.chat import _singularize_keyword, extract_search_keywords  # noqa: E402
from services.inventory_service import InventoryService  # noqa: E402
from utils import normalize_str  # noqa: E402


def _sample_inventory_df() -> pd.DataFrame:
    rows = [
        # 15 PORTATIL items + 1 COMPUTADORES laptop (7024306) = 16 real laptops
        {
            "Material": "7023258",
            "Subproducto": 'PRT TMP214 55G231T6 ICI3 8G 14" GR ACER',
            "categoria": "PORTATIL",
            "marca": "N/A",
            "modelo_limpio": 'PRT TMP214 55G231T6 ICI3 8G 14" GR ACER',
            "especificaciones": "14 pulgadas Core i3",
            "CantDisponible": 5,
            "Precio Cuotas": 1500000,
        },
        {
            "Material": "7023212",
            "Subproducto": 'PRT TMP214-55-586G ICI5 16G 14" GR ACER',
            "categoria": "PORTATIL",
            "marca": "N/A",
            "modelo_limpio": 'PRT TMP214-55-586G ICI5 16G 14" GR ACER',
            "especificaciones": "14 pulgadas Core i5",
            "CantDisponible": 3,
            "Precio Cuotas": 2100000,
        },
        {
            "Material": "7024504",
            "Subproducto": 'PRT 200 G2A RZYN3 16" GRS+MOUSE 100 HEWP',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT 200 G2A RZYN3 16" GRS+MOUSE 100 HEWP',
            "especificaciones": "Ryzen 3",
            "CantDisponible": 4,
            "Precio Cuotas": 1700000,
        },
        {
            "Material": "7023958",
            "Subproducto": 'PRT 200G2A NTBK RYZ3 15.6" W11HOME HEWP',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT 200G2A NTBK RYZ3 15.6" W11HOME HEWP',
            "especificaciones": "Ryzen 3",
            "CantDisponible": 2,
            "Precio Cuotas": 1650000,
        },
        {
            "Material": "7024093",
            "Subproducto": 'PRT 255G10 NB R3 15.6" HPMALET+DIAD POLY',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT 255G10 NB R3 15.6" HPMALET+DIAD POLY',
            "especificaciones": "Ryzen 3",
            "CantDisponible": 6,
            "Precio Cuotas": 1800000,
        },
        {
            "Material": "7023940",
            "Subproducto": 'PRT 255G10 NTBK RYZ3 15.6" W11HOME HEWP',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT 255G10 NTBK RYZ3 15.6" W11HOME HEWP',
            "especificaciones": "Ryzen 3",
            "CantDisponible": 1,
            "Precio Cuotas": 1600000,
        },
        {
            "Material": "7024608",
            "Subproducto": 'PRT 255RG10 RZN3 15.6"+MLT+DDM 3220 HEWP',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT 255RG10 RZN3 15.6"+MLT+DDM 3220 HEWP',
            "especificaciones": "Ryzen 3",
            "CantDisponible": 2,
            "Precio Cuotas": 1750000,
        },
        {
            "Material": "7022580",
            "Subproducto": 'PRT B8PH9LA RZN5 512G W11 15.6" SLV HEWP',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT B8PH9LA RZN5 512G W11 15.6" SLV HEWP',
            "especificaciones": "Ryzen 5",
            "CantDisponible": 3,
            "Precio Cuotas": 2200000,
        },
        {
            "Material": "7023549",
            "Subproducto": 'PRT HP225G10 NOTBKPC RZN5 15.6" SLV HEWP',
            "categoria": "PORTATIL",
            "marca": "HP",
            "modelo_limpio": 'PRT HP225G10 NOTBKPC RZN5 15.6" SLV HEWP',
            "especificaciones": "Ryzen 5",
            "CantDisponible": 2,
            "Precio Cuotas": 2250000,
        },
        {
            "Material": "7023933",
            "Subproducto": 'PRT P1503CVA IC_I3 15.6"+MRRL+MOUSE ASUS',
            "categoria": "PORTATIL",
            "marca": "Asus",
            "modelo_limpio": 'PRT P1503CVA IC_I3 15.6"+MRRL+MOUSE ASUS',
            "especificaciones": "Core i3",
            "CantDisponible": 4,
            "Precio Cuotas": 1900000,
        },
        {
            "Material": "7024306",
            "Subproducto": 'PRT P1503CVA ICI3 15.6" GRS+MSE+MRL ASUS',
            "categoria": "COMPUTADORES",
            "marca": "Asus",
            "modelo_limpio": 'PRT P1503CVA ICI3 15.6" GRS+MSE+MRL ASUS',
            "especificaciones": "Core i3",
            "CantDisponible": 5,
            "Precio Cuotas": 1950000,
        },
        {
            "Material": "7024644",
            "Subproducto": 'PRT PM1503CDA AMDR5 15.6" GRS+MOUSE ASUS',
            "categoria": "PORTATIL",
            "marca": "Asus",
            "modelo_limpio": 'PRT PM1503CDA AMDR5 15.6" GRS+MOUSE ASUS',
            "especificaciones": "Ryzen 5",
            "CantDisponible": 3,
            "Precio Cuotas": 2300000,
        },
        {
            "Material": "7024645",
            "Subproducto": 'PRT PM1503CVA IC3 15.6" GRS+MRRL+MS ASUS',
            "categoria": "PORTATIL",
            "marca": "Asus",
            "modelo_limpio": 'PRT PM1503CVA IC3 15.6" GRS+MRRL+MS ASUS',
            "especificaciones": "Core i3",
            "CantDisponible": 4,
            "Precio Cuotas": 1920000,
        },
        {
            "Material": "7024311",
            "Subproducto": 'PRT TMP21455G2307 IC_3 16GB 14" GRS ACER',
            "categoria": "PORTATIL",
            "marca": "N/A",
            "modelo_limpio": 'PRT TMP21455G2307 IC_3 16GB 14" GRS ACER',
            "especificaciones": "Core i3",
            "CantDisponible": 2,
            "Precio Cuotas": 1850000,
        },
        {
            "Material": "7021601",
            "Subproducto": 'PRT V14G5IRL IC_3 256G 14" W11 GRIS LENO',
            "categoria": "PORTATIL",
            "marca": "Lenovo",
            "modelo_limpio": 'PRT V14G5IRL IC_3 256G 14" W11 GRIS LENO',
            "especificaciones": "Core i3",
            "CantDisponible": 7,
            "Precio Cuotas": 1700000,
        },
        {
            "Material": "7021953",
            "Subproducto": 'PRT V14G5IRL IC_I3 256GB GRS+MALETA LENO',
            "categoria": "PORTATIL",
            "marca": "Lenovo",
            "modelo_limpio": 'PRT V14G5IRL IC_I3 256GB GRS+MALETA LENO',
            "especificaciones": "Core i3",
            "CantDisponible": 5,
            "Precio Cuotas": 1750000,
        },
        # False-positive traps: TVs containing SPRT / SOPORT
        {
            "Material": "7023609",
            "Subproducto": 'TV U8000 43" SAMS+SPRT HD602B+R C30 ARG',
            "categoria": "TELEVISOR",
            "marca": "Samsung",
            "modelo_limpio": 'TV U8000 43" SAMS+SPRT HD602B+R C30 ARG',
            "especificaciones": "43 pulgadas 4K + soporte",
            "CantDisponible": 10,
            "Precio Cuotas": 1400000,
        },
        {
            "Material": "7023107",
            "Subproducto": 'TV 43C69B 43" QLED TCL+SOPORT PARED KLLY',
            "categoria": "TELEVISOR",
            "marca": "TCL",
            "modelo_limpio": 'TV 43C69B 43" QLED TCL+SOPORT PARED KLLY',
            "especificaciones": "43 pulgadas QLED",
            "CantDisponible": 8,
            "Precio Cuotas": 1350000,
        },
        # Unrelated items
        {
            "Material": "7023740",
            "Subproducto": "AUD BUDS 4 PRO BT6.1 530MAH IP57 NG SAMS",
            "categoria": "AUDIFONOS",
            "marca": "Samsung",
            "modelo_limpio": "AUD BUDS 4 PRO BT6.1 530MAH IP57 NG SAMS",
            "especificaciones": "Bluetooth",
            "CantDisponible": 12,
            "Precio Cuotas": 450000,
        },
    ]
    return pd.DataFrame(rows)


def test_normalize_str_strips_accents_and_handles_empty():
    assert normalize_str("portátil") == "portatil"
    assert normalize_str("  Portátiles ASUS ") == "portatiles asus"
    assert normalize_str("AUDÍFONOS") == "audifonos"
    assert normalize_str("") == ""
    assert normalize_str(None) == ""
    assert normalize_str(math.nan) == ""


def test_singularize_keyword_handles_es_and_s_cleanly():
    assert _singularize_keyword("portatiles") == "portatiles"  # in SYNONYMS
    assert _singularize_keyword("computadores") == "computador"
    assert _singularize_keyword("parlantes") == "parlante"
    assert _singularize_keyword("consolas") == "consola"
    assert _singularize_keyword("asus") == "asus"
    assert _singularize_keyword("gris") == "gris"
    assert _singularize_keyword("grs") == "grs"


@pytest.mark.parametrize(
    "query",
    ["portatil", "portátil", "portatiles", "portátiles", "port", "prt"],
)
def test_laptop_queries_return_all_16_laptops_and_exclude_sprt(query):
    df = _sample_inventory_df()
    keywords = extract_search_keywords(query)
    assert keywords == ["prt"]

    results = InventoryService.filter_inventory(df, keywords)
    matched_ids = set(results["Material"].tolist())

    assert len(results) == 16
    assert "7024306" in matched_ids
    assert "7023609" not in matched_ids


@pytest.mark.parametrize(
    "query,expected_material",
    [
        ("kalley", "7024786"),
        ("tv kalley", "7024786"),
        ("tv 50 kalley", "7024786"),
        ("minca", "7024294"),
        ("argom", "7024429"),
        ("aiwa", "7023987"),
    ],
)
def test_abbreviated_brand_synonyms_match_subproducto(query, expected_material):
    df = pd.DataFrame(
        [
            {
                "Material": "7024786",
                "Subproducto": 'TV 50G315A 50" 4K LED GOOGLE_TV NGR KLLY',
                "categoria": "TELEVISOR",
                "marca": "N/A",
                "modelo_limpio": 'TV 50G315A 50" 4K LED GOOGLE_TV NGR KLLY',
                "especificaciones": "50 pulgadas 4K",
                "CantDisponible": 10,
                "Precio Cuotas": 1834900,
            },
            {
                "Material": "7024294",
                "Subproducto": "PTNT ATS 400W BT5.0 30KMT NG+CADENA MINC",
                "categoria": "PATINETA",
                "marca": "N/A",
                "modelo_limpio": "PTNT ATS 400W BT5.0 30KMT NG+CADENA MINC",
                "especificaciones": "400W",
                "CantDisponible": 9,
                "Precio Cuotas": 2299900,
            },
            {
                "Material": "7024429",
                "Subproducto": 'CMR EPIC88 2.0" 4K NG+RLJ DPRTV C80 ARGM',
                "categoria": "CAMARA",
                "marca": "N/A",
                "modelo_limpio": 'CMR EPIC88 2.0" 4K NG+RLJ DPRTV C80 ARGM',
                "especificaciones": "4K",
                "CantDisponible": 3,
                "Precio Cuotas": 1059900,
            },
            {
                "Material": "7023987",
                "Subproducto": "TORRE SONID AWSP14TW 100W BT5.0 NGR AIWA",
                "categoria": "TORRE SONIDO",
                "marca": "N/A",
                "modelo_limpio": "TORRE SONID AWSP14TW 100W BT5.0 NGR AIWA",
                "especificaciones": "100W",
                "CantDisponible": 3,
                "Precio Cuotas": 1100900,
            },
        ]
    )
    keywords = extract_search_keywords(query)
    results = InventoryService.filter_inventory(df, keywords)
    assert expected_material in set(results["Material"].tolist())  # TV with +SPRT
    assert "7023107" not in matched_ids  # TV with +SOPORT
    assert "7023740" not in matched_ids  # AUDIFONOS


def test_direct_port_keyword_excludes_soport_and_matches_all_laptops():
    df = _sample_inventory_df()
    results = InventoryService.filter_inventory(df, ["port"])
    matched_ids = set(results["Material"].tolist())

    assert len(results) == 16
    assert "7024306" in matched_ids
    assert "7023107" not in matched_ids
    assert "7023609" not in matched_ids


@pytest.mark.parametrize("intent_cat", ["PORTATIL", "PORTÁTIL", "COMPUTADOR", "COMPUTADORES"])
def test_apply_intent_filters_unifies_portatil_and_computadores(intent_cat):
    df = _sample_inventory_df()
    results = InventoryService.apply_intent_filters(
        df, {"categoria": intent_cat, "marca": None, "modelo": None}
    )
    matched_ids = set(results["Material"].tolist())

    assert len(results) == 16
    assert "7024306" in matched_ids
    assert "7023609" not in matched_ids


@pytest.mark.parametrize(
    "query,expected_material",
    [
        ("kalley", "7024786"),
        ("tv kalley", "7024786"),
        ("tv 50 kalley", "7024786"),
        ("minca", "7024294"),
        ("argom", "7024429"),
        ("aiwa", "7023987"),
    ],
)
def test_abbreviated_brand_synonyms_match_subproducto(query, expected_material):
    df = pd.DataFrame(
        [
            {
                "Material": "7024786",
                "Subproducto": 'TV 50G315A 50" 4K LED GOOGLE_TV NGR KLLY',
                "categoria": "TELEVISOR",
                "marca": "N/A",
                "modelo_limpio": 'TV 50G315A 50" 4K LED GOOGLE_TV NGR KLLY',
                "especificaciones": "50 pulgadas 4K",
                "CantDisponible": 10,
                "Precio Cuotas": 1834900,
            },
            {
                "Material": "7024294",
                "Subproducto": "PTNT ATS 400W BT5.0 30KMT NG+CADENA MINC",
                "categoria": "PATINETA",
                "marca": "N/A",
                "modelo_limpio": "PTNT ATS 400W BT5.0 30KMT NG+CADENA MINC",
                "especificaciones": "400W",
                "CantDisponible": 9,
                "Precio Cuotas": 2299900,
            },
            {
                "Material": "7024429",
                "Subproducto": 'CMR EPIC88 2.0" 4K NG+RLJ DPRTV C80 ARGM',
                "categoria": "CAMARA",
                "marca": "N/A",
                "modelo_limpio": 'CMR EPIC88 2.0" 4K NG+RLJ DPRTV C80 ARGM',
                "especificaciones": "4K",
                "CantDisponible": 3,
                "Precio Cuotas": 1059900,
            },
            {
                "Material": "7023987",
                "Subproducto": "TORRE SONID AWSP14TW 100W BT5.0 NGR AIWA",
                "categoria": "TORRE SONIDO",
                "marca": "N/A",
                "modelo_limpio": "TORRE SONID AWSP14TW 100W BT5.0 NGR AIWA",
                "especificaciones": "100W",
                "CantDisponible": 3,
                "Precio Cuotas": 1100900,
            },
        ]
    )
    keywords = extract_search_keywords(query)
    results = InventoryService.filter_inventory(df, keywords)
    assert expected_material in set(results["Material"].tolist())
