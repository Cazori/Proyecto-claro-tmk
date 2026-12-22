import os
import shutil
import tempfile
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, Depends

from auth import require_admin
from config import STORAGE_DIR, QUOTA_MAPPING_FILE
from utils import load_nonempty_json_dict, atomic_write_json

router = APIRouter()


def _save_upload_atomically(upload: UploadFile, target_path: str) -> None:
    """Write uploaded file contents to target_path atomically via temp file."""
    parent_dir = os.path.dirname(os.path.abspath(target_path))
    os.makedirs(parent_dir, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=parent_dir,
            prefix=os.path.basename(target_path) + ".",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            shutil.copyfileobj(upload.file, tmp_file)
            tmp_file.flush()
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


@router.get("/quotas")
async def get_quotas_mapping():
    """Return Material ID -> Installment Plans mapping, syncing from Supabase if needed."""
    local_mapping = load_nonempty_json_dict(QUOTA_MAPPING_FILE)
    if local_mapping is not None:
        return local_mapping

    # Local missing, empty {}, or invalid JSON -> fetch from Supabase
    from supabase_db import get_quotas_from_db
    try:
        cloud_mapping = await get_quotas_from_db()
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"No se pudieron obtener las cuotas desde Supabase: {str(e)}",
        )

    if isinstance(cloud_mapping, dict) and len(cloud_mapping) > 0:
        atomic_write_json(QUOTA_MAPPING_FILE, cloud_mapping, indent=2)
        return cloud_mapping

    return {}


async def _run_and_persist_quotas() -> dict:
    """Execute process_quotas(), verify non-empty output, and await Supabase persistence."""
    from process_quotas import process_quotas
    from supabase_db import save_quotas_to_db, upload_cuotas_xlsx_to_supabase

    try:
        process_quotas()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error procesando cuotas: {str(e)}")

    result = load_nonempty_json_dict(QUOTA_MAPPING_FILE)
    if not result:
        raise HTTPException(
            status_code=400,
            detail="El archivo de cuotas no generó un mapeo válido (resultado vacío).",
        )

    try:
        await save_quotas_to_db(result)
        await upload_cuotas_xlsx_to_supabase(os.path.join(STORAGE_DIR, "cuotas.xlsx"))
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Cuotas procesadas localmente, pero falló el guardado en Supabase: {str(e)}",
        )

    try:
        from processor import refresh_inventory_prices_from_cuotas
        await refresh_inventory_prices_from_cuotas(os.path.join(STORAGE_DIR, "cuotas.xlsx"))
    except Exception as e:
        print(f"⚠ Cuotas actualizadas, pero no se pudieron refrescar precios del inventario: {e}")

    return result


@router.post("/upload-quotas", dependencies=[Depends(require_admin)])
async def upload_quotas(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    """Upload cuotas.xlsx, process it, verify non-empty mapping, and sync to Supabase."""
    safe_name = Path(file.filename or "").name
    if not safe_name.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Solo se permiten archivos .xlsx")

    quotas_path = os.path.join(STORAGE_DIR, "cuotas.xlsx")

    # Preserve existing cuotas.xlsx bytes in memory/temp in case new upload fails validation
    backup_bytes = None
    if os.path.exists(quotas_path):
        with open(quotas_path, "rb") as existing_f:
            backup_bytes = existing_f.read()

    _save_upload_atomically(file, quotas_path)

    try:
        result = await _run_and_persist_quotas()
    except HTTPException as exc:
        # Restore previous valid cuotas.xlsx if Excel validation itself failed (400)
        if exc.status_code == 400 and backup_bytes is not None:
            with open(quotas_path, "wb") as restore_f:
                restore_f.write(backup_bytes)
        raise

    from supabase_db import upload_spec_to_supabase
    background_tasks.add_task(upload_spec_to_supabase, quotas_path, "cuotas.xlsx")

    return {
        "message": f"Cuotas procesadas y sincronizadas exitosamente. {len(result)} equipos mapeados.",
        "count": len(result),
    }


@router.post("/process-quotas", dependencies=[Depends(require_admin)])
async def trigger_process_quotas():
    """Re-run quota processing with existing cuotas.xlsx and persist to Supabase."""
    quotas_path = os.path.join(STORAGE_DIR, "cuotas.xlsx")
    if not os.path.exists(quotas_path):
        raise HTTPException(status_code=404, detail="No hay archivo cuotas.xlsx en el servidor.")

    result = await _run_and_persist_quotas()
    return {
        "message": f"Cuotas reprocesadas y sincronizadas. {len(result)} equipos mapeados.",
        "count": len(result),
    }
