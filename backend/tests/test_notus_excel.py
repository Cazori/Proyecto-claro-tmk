import asyncio
import json
import sys
from pathlib import Path
import pandas as pd
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import processor  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402


def _create_notus_excel(path: Path) -> None:
    rows = [
        ["Inventario", None, None, None, None, None, None, None, None],
        [None] * 9,
        ["Bodega", "Centro", "Almacen", "Material", "Subproducto", "CantidadEnInventario", "CantidadReservada", "CantidadDisponible", "CantidadSolicitada"],
        ["CEM Bogotá - ZF", "C230", "H001", "70064662", "HOR 400LIT256/12G VR +HON X5B 128GB HL", 1, 1, 0, 0],
        ["CEM Bogotá - ZF", "C230", "H001", "70073367", "XIA RDN175G256/6G NG HL", 355, 1, 354, 0],
        ["CEM Bogotá - ZF", "C230", "H001", "7024786", 'TV 50G315A 50" 4K LED GOOGLE_TV NGR KLLY', 86, 5, 81, 0],
        ["CEM Bogotá - ZF", "C230", "H001", "7024992", 'PRT V14 G5 IRL IC_I5 14" GRS+MORRAL LENO', 23, 1, 22, 0],
        ["CEM Bogotá - ZF", "C230", "H001", "7023451", 'PATINET E3 PRO 800W 32K 10" IPX5 NG SGWY', 13, 2, 11, 0],
        ["CEM Bogotá - ZF", "C230", "H001", "7024504", 'PRT 200 G2A RZYN3 16" GRS+MOUSE 100 HEWP', 2, 2, 0, 0],
        ["CEM Cali", "C431", "H001", "7021958", 'TV 55Q6N 55" QLED 4K GOOGLE_TV NGRO HSSN', 5, 0, 5, 0],
    ]
    pd.DataFrame(rows).to_excel(path, index=False, header=False)


def _create_cuotas_excel(path: Path) -> None:
    rows = [
        [None, None, None, None, None, None],
        [None, "Material", "Equipos de Tecnologia", "Precio \nsin IVA", "Precio \ncon IVA", "Pago\nContado"],
        [None, "7024786", 'TV KALLEY 50" 50G315A 4KUHD', 1541933, 1834900, 1834900],
        [None, "7024992", "PC Len CI 5 8GBram 512GB 14", 3269664, 3890900, 3890900],
        [None, "7023451", "Patineta Electrica Segway E3 Pro", 2298900, 2298900, 2298900],
    ]
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame(rows).to_excel(writer, sheet_name="Lista", index=False, header=False)


def test_process_inventory_excel_filters_phones_and_crosses_prices(tmp_path, monkeypatch):
    notus_xlsx = tmp_path / "notus_inv.xlsx"
    cuotas_xlsx = tmp_path / "cuotas.xlsx"
    processed_json = tmp_path / "processed_inventory.json"
    _create_notus_excel(notus_xlsx)
    _create_cuotas_excel(cuotas_xlsx)

    saved_dfs = []

    async def fake_save_inventory_to_db(df):
        saved_dfs.append(df.copy())

    import supabase_db

    async def fake_download_cuotas(_dest):
        return False

    monkeypatch.setattr(processor, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(processor, "PROCESSED_DATA_FILE", str(processed_json))
    monkeypatch.setattr(processor, "save_inventory_to_db", fake_save_inventory_to_db)
    monkeypatch.setattr(supabase_db, "download_cuotas_xlsx_from_supabase", fake_download_cuotas)

    df = asyncio.run(processor.process_inventory_excel(str(notus_xlsx)))

    assert df is not None
    materials = set(df["Material"].astype(str))
    # Phones (700xxxxx ... HL) and non-Bogota (CEM Cali) must be excluded
    assert "70064662" not in materials
    assert "70073367" not in materials
    assert "7021958" not in materials
    assert materials == {"7024786", "7024992", "7023451", "7024504"}

    by_mat = df.set_index("Material")
    assert by_mat.loc["7024786", "CantDisponible"] == 81.0
    assert by_mat.loc["7024786", "Precio Cuotas"] == 1834900.0
    assert by_mat.loc["7024786", "categoria"] == "TELEVISOR"
    assert by_mat.loc["7024786", "marca"] == "Kalley"

    assert by_mat.loc["7024992", "Precio Cuotas"] == 3890900.0
    assert by_mat.loc["7024992", "categoria"] == "PORTATIL"
    assert by_mat.loc["7024992", "marca"] == "Lenovo"

    assert by_mat.loc["7023451", "categoria"] == "PATINETA"
    assert by_mat.loc["7023451", "marca"] == "Segway"

    # Available stock uses CantidadDisponible (0, not CantidadEnInventario 2)
    assert by_mat.loc["7024504", "CantDisponible"] == 0.0
    assert processed_json.exists()
    assert len(saved_dfs) == 1


def test_upload_inventory_accepts_xlsx_and_rejects_txt(tmp_path, monkeypatch):
    import routers.inventory as inv_router

    scheduled = []
    monkeypatch.setattr(inv_router, "STORAGE_DIR", str(tmp_path))

    async def fake_bg(file_path: str, filename: str):
        scheduled.append((file_path, filename))

    monkeypatch.setattr(inv_router, "background_inventory_processing", fake_bg)

    client = TestClient(app)
    r_ok = client.post(
        "/upload-inventory",
        files={"file": ("notus.xlsx", b"PK\x03\x04dummy", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["filename"] == "notus.xlsx"

    r_bad = client.post(
        "/upload-inventory",
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert r_bad.status_code == 400
