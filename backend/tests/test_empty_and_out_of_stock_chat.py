import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from routers.chat import chat, extract_search_keywords  # noqa: E402
from services.inventory_service import InventoryService  # noqa: E402


def _inventory_without_consoles() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Material": "7023609",
                "Subproducto": 'TV U8000 43" SAMS+SPRT HD602B+R C30 ARG',
                "categoria": "TELEVISOR",
                "marca": "Samsung",
                "modelo_limpio": 'TV U8000 43" SAMS+SPRT HD602B+R C30 ARG',
                "especificaciones": "43 pulgadas 4K",
                "CantDisponible": 5,
                "Precio Cuotas": 1400000,
            },
            {
                "Material": "7099999",
                "Subproducto": "CONSOLA PLAYSTATION PS5 SLIM 1TB SONY",
                "categoria": "CONSOLA",
                "marca": "Sony",
                "modelo_limpio": "CONSOLA PLAYSTATION PS5 SLIM 1TB SONY",
                "especificaciones": "1TB",
                "CantDisponible": 0,  # Agotado (0 unidades)
                "Precio Cuotas": 2800000,
            },
        ]
    )


def test_extract_search_keywords_preserves_ps5():
    assert extract_search_keywords("PS5") == ["ps5"]
    assert extract_search_keywords("ps4") == ["ps4"]
    assert extract_search_keywords("consola") == ["consola"]
    assert extract_search_keywords("consolas") == ["consola"]
    assert extract_search_keywords("tv55") == ["tv", '55"']


def test_filter_inventory_excludes_zero_stock_items():
    df = _inventory_without_consoles()
    assert InventoryService.filter_inventory(df, ["ps5"]).empty
    assert InventoryService.filter_inventory(df, ["consola"]).empty
    assert len(InventoryService.filter_inventory(df, ["tv"])) == 1


def test_apply_intent_filters_empty_intent_returns_empty_df():
    df = _inventory_without_consoles()
    res = InventoryService.apply_intent_filters(
        df, {"categoria": None, "marca": None, "modelo": None}
    )
    assert res.empty


@pytest.mark.parametrize("query", ["PS5", "ps5", "consola", "consolas", "xbox"])
def test_chat_returns_empty_immediately_without_calling_ai(query):
    df = _inventory_without_consoles()
    ai_mock = AsyncMock(side_effect=AssertionError("AI should not be called"))

    with patch("routers.chat.inventory_service.get_latest_inventory_df", new=AsyncMock(return_value=df)), \
         patch("routers.chat.ai_service.analyze_intent", new=ai_mock):
        result = asyncio.run(chat(query))

    assert result["response"] == InventoryService.EMPTY_RESPONSE
    ai_mock.assert_not_called()


def test_chat_returns_immediate_message_when_inventory_is_empty():
    empty_df = pd.DataFrame()
    ai_mock = AsyncMock(side_effect=AssertionError("AI should not be called"))

    with patch("routers.chat.inventory_service.get_latest_inventory_df", new=AsyncMock(return_value=empty_df)), \
         patch("routers.chat.ai_service.analyze_intent", new=ai_mock):
        result = asyncio.run(chat("PS5"))

    assert "no hay inventario" in result["response"].lower()
    ai_mock.assert_not_called()


def test_ps5_does_not_false_match_xbox_and_matches_playstation_5():
    df = pd.DataFrame(
        [
            {
                "Material": "7088881",
                "Subproducto": "CONSOLA XBOX SERIES S 512GB BLANCO",
                "categoria": "CONSOLA",
                "marca": "Microsoft",
                "modelo_limpio": "CONSOLA XBOX SERIES S 512GB BLANCO",
                "especificaciones": "512GB",
                "CantDisponible": 3,
                "Precio Cuotas": 1500000,
            },
            {
                "Material": "7088882",
                "Subproducto": "CONSOLA PLAYSTATION 5 SLIM 1TB SONY",
                "categoria": "CONSOLA",
                "marca": "Sony",
                "modelo_limpio": "CONSOLA PLAYSTATION 5 SLIM 1TB SONY",
                "especificaciones": "1TB",
                "CantDisponible": 2,
                "Precio Cuotas": 2800000,
            },
        ]
    )
    ps5_matches = InventoryService.filter_inventory(df, ["ps5"])
    assert set(ps5_matches["Material"].tolist()) == {"7088882"}

    consola_matches = InventoryService.filter_inventory(df, ["consola"])
    assert set(consola_matches["Material"].tolist()) == {"7088881", "7088882"}


def test_chat_returns_immediate_message_when_all_stock_is_zero():
    zero_stock_df = pd.DataFrame(
        [
            {
                "Material": "7099999",
                "Subproducto": "CONSOLA PLAYSTATION PS5 SLIM 1TB SONY",
                "categoria": "CONSOLA",
                "marca": "Sony",
                "modelo_limpio": "CONSOLA PLAYSTATION PS5 SLIM 1TB SONY",
                "especificaciones": "1TB",
                "CantDisponible": 0,
                "Precio Cuotas": 2800000,
            }
        ]
    )
    ai_mock = AsyncMock(side_effect=AssertionError("AI should not be called"))

    with patch("routers.chat.inventory_service.get_latest_inventory_df", new=AsyncMock(return_value=zero_stock_df)), \
         patch("routers.chat.ai_service.analyze_intent", new=ai_mock):
        result = asyncio.run(chat("PS5"))

    assert "no hay unidades disponibles" in result["response"].lower()
    ai_mock.assert_not_called()
