import os
import json
import asyncio
import shutil
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, Depends
from fastapi.responses import FileResponse, RedirectResponse
from auth import require_admin
from config import STORAGE_DIR, SPECS_DIR, SPECS_MAPPING_FILE
from processor import get_latest_inventory
from utils import resolve_spec_match, clear_spec_cache, atomic_write_json
from supabase_db import (
    get_spec_url_supabase,
    list_specs_supabase,
    upload_spec_to_supabase,
    save_specs_mapping_to_db,
    get_specs_mapping_from_db,
)

router = APIRouter()
_mapping_lock = asyncio.Lock()

ALLOWED_SPEC_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def sanitize_spec_filename(filename: str) -> str:
    """Validate and sanitize spec filename against path traversal and unsafe extensions."""
    if not filename or not isinstance(filename, str):
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")

    raw = filename.strip()
    if "\x00" in raw or "/" in raw or "\\" in raw or ".." in raw:
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido (ruta no permitida).")

    safe_name = Path(raw).name
    if not safe_name or safe_name in {".", ".."} or safe_name != raw:
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")

    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_SPEC_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Formato no soportado. Extensiones permitidas: {', '.join(sorted(ALLOWED_SPEC_EXTENSIONS))}",
        )

    resolved_dir = Path(SPECS_DIR).resolve()
    resolved_target = (resolved_dir / safe_name).resolve()
    if resolved_target.parent != resolved_dir:
        raise HTTPException(status_code=400, detail="Ruta fuera del directorio permitido.")

    return safe_name


@router.get("/specs/{filename}")
async def get_spec_image(filename: str):
    safe_filename = sanitize_spec_filename(filename)
    local_path = os.path.join(SPECS_DIR, safe_filename)
    if os.path.exists(local_path):
        return FileResponse(local_path)

    # Try cloud
    cloud_url = get_spec_url_supabase(safe_filename)
    if cloud_url:
        return RedirectResponse(cloud_url)

    raise HTTPException(status_code=404, detail="Imagen no encontrada local ni en la nube.")


@router.get("/specs-list")
async def list_specs():
    """List all available technical sheet images (Local + Cloud)"""
    local_files = []
    if os.path.exists(SPECS_DIR):
        local_files = [
            f
            for f in os.listdir(SPECS_DIR)
            if Path(f).suffix.lower() in ALLOWED_SPEC_EXTENSIONS
        ]

    try:
        cloud_files = await list_specs_supabase()
    except Exception:
        cloud_files = []

    return list(set(local_files + cloud_files))


@router.post("/upload-spec", dependencies=[Depends(require_admin)])
async def upload_spec(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    safe_filename = sanitize_spec_filename(file.filename or "")

    file_path = os.path.join(SPECS_DIR, safe_filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Cloud Storage Upload in background
    background_tasks.add_task(upload_spec_to_supabase, file_path, safe_filename)

    return {"message": "Ficha técnica recibida y sincronizada con la nube."}


@router.post("/link-spec", dependencies=[Depends(require_admin)])
async def link_spec(data: dict):
    """Manually link a Material ID or model name to an image filename."""
    material_id = str(data.get("material_id", "")).strip()
    raw_filename = data.get("filename", "")

    if not material_id or not raw_filename:
        raise HTTPException(status_code=400, detail="Faltan material_id o filename.")

    safe_filename = sanitize_spec_filename(str(raw_filename))

    async with _mapping_lock:
        try:
            mapping = {}
            if os.path.exists(SPECS_MAPPING_FILE):
                with open(SPECS_MAPPING_FILE, "r", encoding="utf-8") as f:
                    mapping = json.load(f)

            mapping[material_id] = safe_filename
            atomic_write_json(SPECS_MAPPING_FILE, mapping, indent=4)

            # Invalidate caches
            clear_spec_cache()

            # Persist to Supabase
            await save_specs_mapping_to_db(mapping)

            cache_file = os.path.join(STORAGE_DIR, "specs_resolved_cache.json")
            if os.path.exists(cache_file):
                os.remove(cache_file)

            return {"message": f"Material {material_id} vinculado correctamente a {safe_filename}"}
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error al guardar el vínculo: {str(e)}")


@router.get("/specs-mapping")
async def get_specs_mapping():
    """Endpoint for frontend to get the resolved MaterialID -> Filename map."""
    df = await get_latest_inventory()
    if df is None:
        return {}

    cache_file = os.path.join(STORAGE_DIR, "specs_resolved_cache.json")
    inv_file = os.path.join(STORAGE_DIR, "processed_inventory.json")

    # 1. Try persistent disk cache first (fastest) - OUTSIDE LOCK
    if os.path.exists(cache_file) and os.path.exists(inv_file):
        try:
            if os.path.getmtime(cache_file) >= os.path.getmtime(inv_file):
                with open(cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            print(f"Cache read error: {e}")

    # 2. Re-calculate if cache is stale or missing - INSIDE LOCK
    async with _mapping_lock:
        if os.path.exists(cache_file) and os.path.exists(inv_file):
            if os.path.getmtime(cache_file) >= os.path.getmtime(inv_file):
                with open(cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)

        print("Recalculando mapeo de imágenes (Caché vencido)...")
    try:
        available_specs = os.listdir(SPECS_DIR) if os.path.exists(SPECS_DIR) else []

        # Pull from Supabase if local is missing
        if not os.path.exists(SPECS_MAPPING_FILE):
            cloud_manual = await get_specs_mapping_from_db()
            if cloud_manual:
                atomic_write_json(SPECS_MAPPING_FILE, cloud_manual, indent=4)

        manual_map = {}
        if os.path.exists(SPECS_MAPPING_FILE):
            with open(SPECS_MAPPING_FILE, "r", encoding="utf-8") as f:
                manual_map = json.load(f)
    except Exception as e:
        print(f"Error loading mapping files: {e}")
        available_specs, manual_map = [], {}

    resolved = {}
    for _, item in df.iterrows():
        material_str = str(item['Material'])
        match = resolve_spec_match(material_str, item['Subproducto'], available_specs, manual_map)
        if match:
            resolved[material_str] = match

    try:
        atomic_write_json(cache_file, resolved, indent=4)
    except Exception as e:
        print(f"Cache write error: {e}")

    return resolved
