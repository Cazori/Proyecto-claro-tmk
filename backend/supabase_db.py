import os
import json
import time
import pandas as pd
from datetime import datetime
from supabase import create_client, Client
from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type, retry_if_exception

load_dotenv()

url = os.environ.get("SUPABASE_URL")
key = os.environ.get("SUPABASE_KEY")

supabase: Client = create_client(url, key) if url and key else None
_supabase_down_until: float = 0.0
_CIRCUIT_COOLDOWN_SECONDS: float = 300.0


class SupabaseUnavailableError(RuntimeError):
    """Raised when Supabase is unconfigured or the circuit-breaker is open."""


# Retry policy: exponential backoff 1s, 2s, 4s, max 3 attempts (never retry circuit-open errors)
SUPABASE_RETRY = retry(
    wait=wait_exponential(multiplier=1, min=1, max=4),
    stop=stop_after_attempt(3),
    retry=retry_if_exception(lambda exc: not isinstance(exc, SupabaseUnavailableError)),
    reraise=True
)


def _require_sb() -> Client:
    """Return active Supabase client or raise SupabaseUnavailableError without tripping circuit."""
    sb = _sb()
    if sb is None:
        if time.monotonic() < _supabase_down_until:
            raise SupabaseUnavailableError("Supabase circuit-breaker activo.")
        raise SupabaseUnavailableError("Supabase no está configurado (SUPABASE_URL/SUPABASE_KEY).")
    return sb

def _sb():
    """Lazy getter — re-crea cliente si env vars cambiaron y respeta circuit-breaker."""
    global supabase
    if time.monotonic() < _supabase_down_until:
        return None
    if supabase is None and url and key:
        supabase = create_client(url, key)
    return supabase

def _trip_circuit(err: Exception):
    """Trip circuit-breaker on connection/DNS failure to prevent 7s hangs per request."""
    global _supabase_down_until
    _supabase_down_until = time.monotonic() + _CIRCUIT_COOLDOWN_SECONDS
    print(f"⚠ Supabase circuit-breaker activado ({_CIRCUIT_COOLDOWN_SECONDS:.0f}s): {err}")

# --- DATABASE LOGIC ---

@SUPABASE_RETRY
async def save_inventory_to_db(df: pd.DataFrame):
    sb = _sb()
    if sb is None: return
    
    # 1. Prepare safe records (only send columns that exist in the remote schema)
    # Based on discovery, remote only has: Material, Subproducto, categoria, marca, modelo_limpio, especificaciones
    verified_cols = ['Material', 'Subproducto', 'CantDisponible', 'Precio Contado', 'categoria', 'marca', 'modelo_limpio', 'especificaciones', 'tip_venta']
    
    safe_df = df.copy()
    if "Precio Cuotas" in safe_df.columns:
        safe_df["Precio Contado"] = safe_df["Precio Cuotas"]
        
    available_cols = [c for c in verified_cols if c in safe_df.columns]
    safe_df = safe_df[available_cols]
    
    records = safe_df.to_dict('records')
    
    # 2. Clear previous inventory
    try:
        sb.table('inventory').delete().neq('Material', '0').execute()
        
        # 3. Batch insert
        chunk_size = 500
        for i in range(0, len(records), chunk_size):
            chunk = records[i:i + chunk_size]
            sb.table('inventory').insert(chunk).execute()
            
        # 4. Update metadata
        await update_metadata_db()
        print(f"✓ {len(records)} productos persistidos en Supabase DB.")
    except Exception as e:
        print(f"✗ Error guardando en Supabase: {e}")

@SUPABASE_RETRY
async def get_inventory_from_db(columns: str = "*"):
    sb = _sb()
    if sb is None: return None
    try:
        # Optimization: Fetching only what we need reduces memory usage on Render
        response = sb.table('inventory').select(columns).execute()
        if response.data:
            df = pd.DataFrame(response.data)
            if "Precio Contado" in df.columns:
                df["Precio Cuotas"] = df["Precio Contado"]
            return df
    except Exception as e:
        print(f"✗ Error leyendo de Supabase: {e}")
    return None

@SUPABASE_RETRY
async def update_metadata_db():
    sb = _sb()
    if sb is None: return
    now = datetime.now().isoformat()
    try:
        sb.table('metadata').upsert({"id": 1, "last_update": now, "status": "ready"}).execute()
    except Exception as e:
        print(f"✗ Error actualizando metadata: {e}")

@SUPABASE_RETRY
async def get_metadata_db():
    sb = _sb()
    if sb is None: return None
    try:
        response = sb.table('metadata').select("*").eq("id", 1).execute()
        if response.data:
            return response.data[0]
    except Exception as e:
        print(f"✗ Error obteniendo metadata: {e}")
        _trip_circuit(e)
    return None

@SUPABASE_RETRY
async def _save_quotas_attempt(sb: Client, payload: dict):
    sb.table('quotas').upsert(payload).execute()


async def save_quotas_to_db(mapping: dict):
    """Persist quota mapping to Supabase with retries; raises on failure."""
    sb = _require_sb()
    payload = {"id": 1, "data": mapping, "updated_at": datetime.now().isoformat()}
    try:
        await _save_quotas_attempt(sb, payload)
        print(f"✓ Mapeo de cuotas ({len(mapping)} equipos) guardado en Supabase.")
    except Exception as e:
        print(f"✗ Error guardando cuotas en Supabase: {e}")
        _trip_circuit(e)
        raise


@SUPABASE_RETRY
async def _get_quotas_attempt(sb: Client):
    return sb.table('quotas').select("data").eq("id", 1).execute()


async def get_quotas_from_db():
    """Fetch quota mapping from Supabase with retries; raises on failure."""
    sb = _require_sb()
    try:
        response = await _get_quotas_attempt(sb)
        if response.data:
            return response.data[0].get("data")
        return None
    except Exception as e:
        print(f"✗ Error leyendo cuotas de Supabase: {e}")
        _trip_circuit(e)
        raise

# --- CUSTOM MAPPINGS PERSISTENCE (JSON) ---

@SUPABASE_RETRY
async def save_specs_mapping_to_db(mapping: dict):
    sb = _sb()
    if sb is None: return
    try:
        payload = {"id": 1, "data": mapping, "updated_at": datetime.now().isoformat()}
        sb.table('specs_mapping').upsert(payload).execute()
        print(f"✓ Mapeo de imágenes sincronizado con Supabase.")
    except Exception as e:
        print(f"✗ Error sincronizando mapeo de imágenes: {e}")

@SUPABASE_RETRY
async def get_specs_mapping_from_db():
    sb = _sb()
    if sb is None: return None
    try:
        response = sb.table('specs_mapping').select("data").eq("id", 1).execute()
        if response.data:
            return response.data[0]["data"]
    except Exception as e:
        print(f"✗ Error leyendo mapeo de imágenes de Supabase: {e}")
    return None

@SUPABASE_RETRY
async def save_knowledge_to_db(knowledge: list):
    sb = _sb()
    if sb is None: return
    try:
        payload = {"id": 1, "data": knowledge, "updated_at": datetime.now().isoformat()}
        sb.table('expert_knowledge').upsert(payload).execute()
        print(f"✓ Conocimiento experto sincronizado con Supabase.")
    except Exception as e:
        print(f"✗ Error sincronizando conocimiento experto: {e}")

@SUPABASE_RETRY
async def get_knowledge_from_db():
    sb = _sb()
    if sb is None: return None
    try:
        response = sb.table('expert_knowledge').select("data").eq("id", 1).execute()
        if response.data:
            return response.data[0]["data"]
    except Exception as e:
        print(f"✗ Error leyendo conocimiento experto de Supabase: {e}")
    return None

# --- STORAGE LOGIC (SPECS) ---

@SUPABASE_RETRY
async def upload_spec_to_supabase(file_path: str, filename: str):
    sb = _sb()
    if sb is None: return
    try:
        with open(file_path, 'rb') as f:
            sb.storage.from_('specs').upload(
                path=filename,
                file=f,
                file_options={"cache-control": "3600", "upsert": "true"}
            )
        print(f"✓ Ficha {filename} subida a Supabase Storage.")
    except Exception as e:
        print(f"✗ Error subiendo ficha a Storage: {e}")

def get_spec_url_supabase(filename: str):
    sb = _sb()
    if sb is None: return None
    return sb.storage.from_('specs').get_public_url(filename)

@SUPABASE_RETRY
async def list_specs_supabase():
    sb = _sb()
    if sb is None: return []
    try:
        response = sb.storage.from_('specs').list()
        return [f['name'] for f in response]
    except Exception as e:
        print(f"✗ Error listando fichas: {e}")
        return []

# --- STORAGE LOGIC (INVENTORY PDF) ---

@SUPABASE_RETRY
async def upload_inventory_pdf_to_supabase(file_path: str, filename: str):
    sb = _sb()
    if sb is None: return
    try:
        with open(file_path, 'rb') as f:
            sb.storage.from_('inventories').upload(
                path=filename,
                file=f,
                file_options={"cache-control": "3600", "upsert": "true"}
            )
        print(f"✓ PDF {filename} subido a Supabase Storage.")
    except Exception as e:
        print(f"✗ Error subiendo PDF a Storage: {e}")

@SUPABASE_RETRY
async def download_latest_inventory_pdf_from_supabase(local_dir: str):
    sb = _sb()
    if sb is None: return None
    try:
        files = sb.storage.from_('inventories').list()
        pdf_files = [f for f in (files or []) if str(f.get('name', '')).lower().endswith('.pdf')]
        if not pdf_files: return None
        
        pdf_files.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        latest_filename = pdf_files[0]['name']
        
        local_path = os.path.join(local_dir, latest_filename)
        with open(local_path, 'wb') as f:
            res = sb.storage.from_('inventories').download(latest_filename)
            f.write(res)
        
        print(f"✓ PDF {latest_filename} descargado de Supabase Storage.")
        return local_path
    except Exception as e:
        print(f"✗ Error descargando PDF de Supabase: {e}")
        return None


@SUPABASE_RETRY
async def upload_cuotas_xlsx_to_supabase(file_path: str):
    """Persist cuotas.xlsx to Supabase Storage so Render restarts keep latest prices."""
    sb = _sb()
    if sb is None or not os.path.exists(file_path):
        return
    try:
        try:
            sb.storage.from_('inventories').remove(['cuotas_latest.xlsx'])
        except Exception:
            pass
        with open(file_path, 'rb') as f:
            sb.storage.from_('inventories').upload(
                path='cuotas_latest.xlsx',
                file=f,
                file_options={"cache-control": "0", "upsert": "true"}
            )
        print("✓ cuotas_latest.xlsx subido a Supabase Storage.")
    except Exception as e:
        print(f"✗ Error subiendo cuotas_latest.xlsx a Storage: {e}")


@SUPABASE_RETRY
async def download_cuotas_xlsx_from_supabase(dest_path: str) -> bool:
    """Download latest cuotas_latest.xlsx from Supabase Storage (bypassing CDN cache via signed URL)."""
    sb = _sb()
    if sb is None:
        return False
    try:
        res = None
        try:
            import urllib.request
            signed = sb.storage.from_('inventories').create_signed_url('cuotas_latest.xlsx', 60)
            signed_url = (signed or {}).get('signedURL') or (signed or {}).get('signedUrl')
            if signed_url:
                with urllib.request.urlopen(signed_url, timeout=15) as resp:
                    res = resp.read()
        except Exception:
            res = None
        if not res:
            res = sb.storage.from_('inventories').download('cuotas_latest.xlsx')
        if not res:
            return False
        tmp_path = dest_path + ".tmp"
        with open(tmp_path, 'wb') as f:
            f.write(res)
        os.replace(tmp_path, dest_path)
        print(f"✓ cuotas_latest.xlsx descargado de Supabase Storage ({len(res)} bytes).")
        return True
    except Exception as e:
        print(f"ℹ No se pudo descargar cuotas_latest.xlsx de Storage: {e}")
        return False
