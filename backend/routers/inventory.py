import json
import os
import shutil
import pandas as pd
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from config import STORAGE_DIR
from processor import process_inventory_pdf, process_inventory_excel, rotate_inventories, get_latest_inventory
from supabase_db import upload_inventory_pdf_to_supabase, get_metadata_db

router = APIRouter()

async def background_inventory_processing(file_path: str, filename: str):
    """Heavy lifting done in the background to avoid HTTP timeouts"""
    try:
        if filename.lower().endswith(".xlsx"):
            await process_inventory_excel(file_path)
            print(f"✓ Inventario Excel Notus {filename} procesado y sincronizado en segundo plano.")
        else:
            rotate_inventories()
            await process_inventory_pdf(file_path)
            # Cloud Storage Upload (Raw PDF)
            await upload_inventory_pdf_to_supabase(file_path, filename)
            print(f"✓ Inventario {filename} procesado y sincronizado en segundo plano.")
    except Exception as e:
        print(f"✗ ERROR en procesamiento de fondo: {e}")

@router.post("/upload-inventory")
async def upload_inventory(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    raw_name = (file.filename or "").strip()
    if "\x00" in raw_name or "/" in raw_name or "\\" in raw_name or ".." in raw_name:
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")
    safe_name = Path(raw_name).name
    if not safe_name or not safe_name.lower().endswith((".pdf", ".xlsx")):
        raise HTTPException(status_code=400, detail="Solo se permiten archivos PDF o Excel (.xlsx).")

    file_path = os.path.join(STORAGE_DIR, safe_name)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Add to background tasks
    background_tasks.add_task(background_inventory_processing, file_path, safe_name)

    return {
        "message": "Archivo recibido. Cleo está actualizando el inventario en segundo plano. Podrás ver los cambios en unos segundos.",
        "filename": safe_name
    }

@router.get("/inventory-metadata")
async def get_inventory_metadata():
    inv_file = os.path.join(STORAGE_DIR, "processed_inventory.json")
    if os.path.exists(inv_file):
        try:
            with open(inv_file, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            if isinstance(payload, dict) and payload.get("last_update"):
                return {"last_update": payload["last_update"], "status": "active"}
        except Exception:
            pass

    try:
        meta = await get_metadata_db()
        if isinstance(meta, dict) and meta.get("last_update"):
            return {"last_update": meta["last_update"], "status": "active"}
    except Exception:
        pass

    if os.path.exists(inv_file):
        last_mod = os.path.getmtime(inv_file)
        dt = datetime.fromtimestamp(last_mod)
        return {"last_update": dt.isoformat(), "status": "active"}
    return {"last_update": None, "status": "no_data"}

@router.get("/find-product")
async def find_product(material: str):
    try:
        df = await get_latest_inventory()
        # Filter by material
        product = df[df['Material'].astype(str) == str(material)]
        if not product.empty:
            item = product.iloc[0].to_dict()
            # Clean for JSON
            cleaned_item = {k: (None if pd.isna(v) else v) for k, v in item.items()}
            return cleaned_item
        return {"error": "Producto no encontrado"}
    except Exception as e:
        return {"error": str(e)}

@router.get("/all-products")
async def all_products():
    """Returns a lean list of all products for the UI (Image Manager)"""
    try:
        df = await get_latest_inventory()
        if df is None or df.empty:
            return []
            
        # Keep base fields backwards-compatible and include optional metadata for Wear OS / UI
        base_cols = [c for c in ['Material', 'Subproducto', 'categoria', 'marca', 'CantDisponible'] if c in df.columns]
        lean_df = df[base_cols].copy()
        lean_df = lean_df.drop_duplicates(subset=["Material"], keep="first")

        records = []
        for _, row in lean_df.iterrows():
            rec = {
                "Material": str(row['Material']),
                "Subproducto": str(row['Subproducto']),
                "categoria": str(row['categoria']),
            }
            if 'marca' in lean_df.columns and not pd.isna(row['marca']):
                rec["marca"] = str(row['marca'])
            if 'CantDisponible' in lean_df.columns and not pd.isna(row['CantDisponible']):
                rec["CantDisponible"] = int(float(row['CantDisponible']))
            records.append(rec)
        return records
    except Exception as e:
        print(f"Error fetching all products: {e}")
        return []
