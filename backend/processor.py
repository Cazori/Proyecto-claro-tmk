import pdfplumber
import pandas as pd
import os
import glob
import asyncio
import re
import time
from datetime import datetime
from dotenv import load_dotenv
import json
import gc
import sys
from typing import List, Set

# Load environment variables
load_dotenv()

# AI Pool will be injected from main.py
_ai_pool = None

# Global In-Memory Cache for performance
_inventory_cache = None
_inventory_cache_mtime = 0
_last_cloud_check = 0.0
_CLOUD_CHECK_TTL_SECONDS = 300  # Re-check Supabase metadata at most every 5 minutes
_inventory_lock = asyncio.Lock()

# Import Supabase logic
from supabase_db import save_inventory_to_db, get_inventory_from_db


def _normalize_material_id(material) -> str | None:
    """
    Normalize a material ID to a clean string for comparison.
    - Converts to string
    - Strips whitespace
    - Removes '.0' suffix from float representations (e.g., '7024611.0' -> '7024611')
    - Returns None for empty, nan, None values
    """
    if material is None:
        return None
    s = str(material).strip()
    if not s or s.lower() == "nan":
        return None
    # Remove trailing '.0' from float string representations
    if s.endswith(".0"):
        s = s[:-2]
    return s


def compute_new_materials(old_records: List[dict], new_records: List[dict]) -> List[str]:
    """
    Compare materials between old and new inventory records.
    Returns list of material IDs that are in new_records but NOT in old_records.
    """
    if not old_records:
        return []
    
    old_materials: Set[str] = set()
    for record in old_records:
        material = record.get("Material")
        norm = _normalize_material_id(material)
        if norm:
            old_materials.add(norm)
    
    new_materials: List[str] = []
    for record in new_records:
        material = record.get("Material")
        norm = _normalize_material_id(material)
        if norm and norm not in old_materials:
            new_materials.append(norm)
    
    return new_materials


def _load_old_records() -> List[dict]:
    """
    Load and validate old inventory records from processed_inventory.json.
    Returns empty list if file doesn't exist, is invalid, or records is not a list.
    """
    if not os.path.exists(PROCESSED_DATA_FILE):
        return []
    try:
        with open(PROCESSED_DATA_FILE, "r", encoding="utf-8") as f:
            old_data = json.load(f)
        if isinstance(old_data, dict) and "records" in old_data and isinstance(old_data["records"], list):
            return old_data["records"]
    except Exception:
        pass  # Treat as no previous inventory
    return []

def set_ai_pool(pool):
    """Set the AI pool instance for normalization"""
    global _ai_pool
    _ai_pool = pool

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
PROCESSED_DATA_FILE = os.path.join(STORAGE_DIR, "processed_inventory.json")
NORMALIZATION_CACHE_FILE = os.path.join(STORAGE_DIR, "normalization_cache.json")
MAX_FILES = 5

async def normalize_products_batch(descriptions):
    """
    Desactivado a petición del usuario para evitar gastos de API y lentitud.
    """
    return {}

def rule_based_normalization(desc):
    """Fallback logic for common brands and categories using keywords"""
    desc_upper = desc.upper()
    res = {"categoria": "N/A", "marca": "N/A", "modelo_limpio": desc, "especificaciones": ""}
    
    # Category detection
    if any(k in desc_upper for k in ["TV", "TELEVIS"]): res["categoria"] = "TV"
    elif any(k in desc_upper for k in ["PRT", "PORT", "LAPTOP"]): res["categoria"] = "Laptop"
    elif any(k in desc_upper for k in ["TAB", "IPAD"]): res["categoria"] = "Tablet"
    elif any(k in desc_upper for k in ["CEL", "SMARTPHONE", "MOTO", "IPHONE"]): res["categoria"] = "Celular"
    elif any(k in desc_upper for k in ["PATINETA"]): res["categoria"] = "Patineta"
    elif any(k in desc_upper for k in ["AUD", "BUDS", "AURIC", "AUDF", "AUDIF"]): res["categoria"] = "Audífonos"
    elif any(k in desc_upper for k in ["WATCH", "SMRT", "CLOCK"]): res["categoria"] = "Reloj"
    elif any(k in desc_upper for k in ["TRRE", "TORRE"]): res["categoria"] = "Torre Sonido"
    
    # Brand detection
    brands = {
        "SAMS": "Samsung", "SAMSUNG": "Samsung",
        "HUAW": "Huawei", "HUAWEI": "Huawei",
        "MOT": "Motorola", "MOTOROLA": "Motorola",
        "XIAO": "Xiaomi", "XIAOMI": "Xiaomi",
        "HEWP": "HP", "HP": "HP",
        "LENO": "Lenovo", "LENOVO": "Lenovo",
        "ASUS": "Asus",
        "APPL": "Apple", "IPHONE": "Apple", "IPAD": "Apple", "APPLE": "Apple",
        "TCL": "TCL",
        "NIU": "NIU",
        "HONOR": "Honor", "HONR": "Honor",
        "KLLY": "Kalley", "KALLEY": "Kalley",
        "MINC": "Minca", "MINCA": "Minca",
        "ARGM": "Argom", "ARGOM": "Argom",
        "HSSN": "Hisense", "HISENSE": "Hisense",
        "PNSC": "Panasonic", "PANASONIC": "Panasonic",
        "SGWY": "Segway", "SEGWAY": "Segway",
        "AIWA": "Aiwa",
        "OPPO": "Oppo",
        "ACER": "Acer",
    }
    for k, v in brands.items():
        if f" {k}" in f" {desc_upper}" or f"{k} " in f"{desc_upper} " or desc_upper.endswith(k):
            res["marca"] = v
            break
            
    return res

async def process_inventory_pdf(file_path):
    """
    Extracts data from PDF and normalizes it using AI for categorization/specs.
    Returns a DataFrame.
    """
    try:
        data = []
        if not os.path.exists(file_path):
            return None

        with pdfplumber.open(file_path) as pdf:
            page_bodega = "CEM Bogotá - ZF" # Default
            
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()
                if not text: continue
                
                # Robust Bodega detection (deprecated: bodegas now detected per-line).
                # Kept for backwards-compat with older page-level detection.
                text_upper = text.upper()
                if any(k in text_upper for k in ["ZF", "BOGOTÁ", "BOGOTA", "CEM BOG"]):
                    page_bodega = "CEM Bogotá - ZF"
                elif any(k in text_upper for k in ["CAVA", "MEDELLÍN", "MEDELLIN"]):
                    page_bodega = "CAVA Medellín"
                
                # Process line by line
                lines = text.split('\n')
                page_count = 0
                for line in lines:
                    # ─── NEW FORMAT (per-line bodega) ─────────────────────────────
                    # "CEM Bogotá - ZF C230 H001 7023740 AUD BUDS ... 32 AUDIFONOS $ 1.016.900 $ 1.016.900 $ -"
                    # Bodega + centro + H001 + Material + Descripcion + Stock + Categoria + $ Precio(s)
                    bodega_line = None
                    m_line = re.match(
                        r"^CEM\s+(?P<bodega>Bogotá\s*-\s*ZF|Bogota|Bogotá|Cali|Barranquilla|Medellín|Medellin|CAVA\s+[A-Za-zÁÉÍÓÚÑáéíóúñ]+)"
                        r"\s+C\d+\s+H\d+\s+(?P<material>\d{7,8})\s+(?P<desc>.+)$",
                        line.strip(), re.IGNORECASE)
                    match_new = None
                    material = subproducto = stock = categoria_nativa = price_raw = None
                    if m_line:
                        bodega_line = m_line.group("bodega").strip()
                        material = m_line.group("material")
                        desc_rest = m_line.group("desc").strip()
                        # La descripción real termina antes del pattern " <stock> <CATEGORIA> $ <precio>..."
                        # Capturar stock (ultimo número antes de la categoria) y categoria (antes de $)
                        # Ej: "AUD BUDS 4 PRO BT6.1 530MAH IP57 NG SAMS 32 AUDIFONOS $ 1.016.900 ..."
                        precio_match = re.search(r"(\d+)\s+([A-ZÁÉÍÓÚÑa-záéíóúñ ]+?)\s*\$", desc_rest)
                        if precio_match:
                            stock = precio_match.group(1)
                            categoria_nativa = precio_match.group(2).strip()
                            # Subproducto = todo lo anterior a la secuencia " stock categoria"
                            # Usar el indice donde empieza el stock dentro del match, no rfind
                            stock_idx = precio_match.start(1)
                            subproducto = desc_rest[:stock_idx].strip()
                        else:
                            stock = "0"
                            categoria_nativa = "N/A"
                            subproducto = desc_rest
                        price_raw = None  # Precio se extrae aparte (los $ del final)
                    # ───────────────────────────────────────────────────────────────

                    if material is None:
                        # No es el nuevo formato por línea: probar los formatos legados
                        # 1. New PDF structure: [Material] [Subproducto] [Stock] [Categoría] $ [Precio con IVA] ...
                        pattern_new = r"(\d{7,8})\s+(.+?)\s+(\d+)\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑa-záéíóúñ]+)*)\s*\$\s*([\d\.\s,]+)"
                        # 2. Older structures
                        pattern_v3 = r"(\d{7,8})\s*(.+?)\s+(\d+)\s+(\d+)\s*(.*?)\s*Aplica\s+\$(.*)"
                        pattern_flex = r"(\d{7,8})\s*(.+?)\s+(\d+)\s+(\d+)\s*(.*?)\s*\$?\s?(\d{1,3}(?:\.\d{3})*(?:,\d+)?|[-])"

                        match_new = re.search(pattern_new, line)
                        if match_new:
                            material = match_new.group(1)
                            subproducto = match_new.group(2).strip()
                            stock = match_new.group(3)
                            categoria_nativa = match_new.group(4).strip()
                            price_raw = match_new.group(5).strip()
                        else:
                            match_v3 = re.search(pattern_v3, line)
                            if match_v3:
                                material = match_v3.group(1)
                                subproducto = match_v3.group(2).strip()
                                stock = match_v3.group(3)
                                categoria_nativa = match_v3.group(5).strip()
                                tail = match_v3.group(6)

                                # Extract price, prioritizing 'Precio con IVA'
                                price_raw = None
                                iva_match = re.search(r"Precio\s+con\s+IVA\s*[:\-]?\s*([\d\.,\s]+)", tail, re.IGNORECASE)
                                if iva_match:
                                    price_raw = iva_match.group(1).strip()
                                else:
                                    prices = re.findall(r"(\d[\d\.\s,]*\d|\d)", tail)
                                    if len(prices) >= 2:
                                        price_raw = prices[-2]
                                    elif prices:
                                        price_raw = prices[0]
                                    else:
                                        price_raw = "-" if "-" in tail else "0"
                            else:
                                match_flex = re.search(pattern_flex, line)
                                if match_flex:
                                    material = match_flex.group(1)
                                    subproducto = match_flex.group(2).strip()
                                    stock = match_flex.group(3)
                                    categoria_nativa = match_flex.group(5).strip()
                                    price_raw = match_flex.group(6).strip()
                                else:
                                    continue

                    # Si la línea nueva fue capturada (bodega per-line), extraer el precio
                    # del final de la línea: "…$ <precio con IVA> $ <pago contado> $ -"
                    if bodega_line and price_raw is None:
                        # Tomar el segundo bloque con $ … (Precio con IVA) para el campo "Precio Cuotas"
                        precios = re.findall(r"\$\s*([\d\.\s,]+)", line)
                        if precios:
                            price_raw = precios[0].strip()  # Precio con IVA (primero)
                        else:
                            price_raw = "0"
                    
                    # Handle hyphenated prices
                    if price_raw == "-":
                        precio_clean = "0"
                    else:
                        # Clean spaces and handle decimals (commas)
                        # Example: "3 .299.900,0" -> "3.299.900"
                        p_no_spaces = price_raw.replace(" ", "")
                        if "," in p_no_spaces:
                            p_no_spaces = p_no_spaces.split(",")[0]
                        
                        precio_clean = re.sub(r'[^\d]', '', p_no_spaces)
                        
                        # Safety check for concatenated values (standard price is ~7 digits)
                        if len(precio_clean) > 8:
                            precio_clean = precio_clean[:7]
                    
                    data.append({
                        "Bodega": bodega_line or page_bodega,
                        "Material": material,
                        "Subproducto": subproducto,
                        "categoria_nativa": categoria_nativa,
                        "CantDisponible": float(stock) if stock else 0,
                        "Precio Cuotas": float(precio_clean) if precio_clean else 0
                    })
                    page_count += 1
                
                if page_count > 0:
                    print(f"Pagina {i+1}: Encontrados {page_count} productos ({page_bodega})")
        
        print(f"DEBUG: Total items extraidos del PDF: {len(data)}")
        if not data:
            return None

        df = pd.DataFrame(data)
        
        # CENSUS - Global before filter
        bodega_census = df["Bodega"].value_counts().to_dict()
        print(f"Resumen por Bodega (Pre-filtro): {bodega_census}")

        if not df.empty and "Bodega" in df.columns:
            # Allow "BOGOT", "ZF", or "CEM BOG"
            df = df[df["Bodega"].astype(str).str.upper().str.contains("BOGOT|ZF|BOG")]
            print(f"Filtrado estricto: BOGOTÁ/ZF. Items finales: {len(df)}")
        
        df = df.drop_duplicates(subset=["Material", "Subproducto", "CantDisponible"])
        
        # Normalize and persist via shared finalizer
        df["categoria"] = df["categoria_nativa"]
        return await _finalize_inventory_df(df)

    except Exception as e:
        print(f"Error en procesamiento híbrido: {e}")
        return None


def _infer_tech_category(subproducto: str) -> str:
    """Infer standard Cleo uppercase category from a technology Subproducto string."""
    s = str(subproducto or "").upper().strip()
    if re.search(r"\bTV\b|TELEVIS", s):
        return "TELEVISOR"
    if re.search(r"\b(PRT|PORT|PORTATIL|LAPTOP|NOTEBOOK)\b", s):
        return "PORTATIL"
    if re.search(r"\b(TB|TBL|TBLT|TAB|TABLT|TMPD|T MPD|IPAD|MATEPAD)\b", s) or s.startswith("T MPD "):
        return "TABLET"
    if re.search(r"\b(SMRTWTCH\d*|SMRTWT|SMRTW|SMRWT|SMRT|WATCH|SMTWTCH\d*|BAND)\b", s):
        return "SMARTWATCH"
    if re.search(r"\b(PTNT|PTNTA|PTNETA|PATINET|PATINETA|SCOOTER)\b", s):
        return "PATINETA"
    if re.search(r"\b(AUD|AUDF|AUDIF|AUDIFNS|AUDIFONS|AUDIFN|BUDS|FREECLIP|FREEARC|AIRPODS|DIADEMA)\b", s):
        return "AUDIFONOS"
    if re.search(r"\b(TRRE|TORRE)\b", s):
        return "TORRE SONIDO"
    if re.search(r"\b(MINICMPNTE|PARLANT|PARLNT|PARLANTE|SPEAKER)\b", s):
        return "PARLANTE"
    if re.search(r"\b(CMR|CAMARA)\b", s):
        return "CAMARA"
    if re.search(r"\b(CS|PS5|XBOX|CONSOLA)\b", s):
        return "CONSOLA"
    if re.search(r"\bMONITOR\b", s):
        return "MONITOR"
    return "TECNOLOGIA"


def _clean_excel_price(val) -> float:
    """Parse numeric price from Excel cell value."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if not text or text == "-":
        return 0.0
    digits = re.sub(r"[^\d]", "", text.split(",")[0])
    return float(digits) if digits else 0.0


def _load_prices_from_cuotas_xlsx(cuotas_path: str | None = None) -> dict[str, float]:
    """Load Material -> Precio con IVA (fallback Pago Contado) from STORAGE_DIR/cuotas.xlsx."""
    target_path = cuotas_path or os.path.join(STORAGE_DIR, "cuotas.xlsx")
    if not os.path.exists(target_path):
        return {}
    try:
        xl = pd.ExcelFile(target_path)
        sheet_name = "Lista" if "Lista" in xl.sheet_names else xl.sheet_names[0]
        raw_df = pd.read_excel(target_path, sheet_name=sheet_name, header=None)

        header_idx = None
        for idx, row in raw_df.iterrows():
            row_vals = [str(v).strip().lower() for v in row.values if pd.notna(v)]
            if any("material" == v for v in row_vals):
                header_idx = idx
                break
        if header_idx is None:
            return {}

        df_prices = pd.read_excel(target_path, sheet_name=sheet_name, header=header_idx)
        df_prices.columns = [str(c).replace("\n", " ").strip() for c in df_prices.columns]
        mat_col = next((c for c in df_prices.columns if c.lower() == "material"), None)
        iva_col = next(
            (
                c
                for c in df_prices.columns
                if "precio" in c.lower() and "con" in c.lower() and "iva" in c.lower() and "inicial" not in c.lower()
            ),
            None,
        )
        contado_col = next((c for c in df_prices.columns if "pago" in c.lower() and "contado" in c.lower()), None)
        if not mat_col:
            return {}

        prices: dict[str, float] = {}
        for _, row in df_prices.iterrows():
            raw_mat = row.get(mat_col)
            if pd.isna(raw_mat):
                continue
            mat = re.sub(r"\.0$", "", str(raw_mat).strip())
            if not mat:
                continue
            price = _clean_excel_price(row.get(iva_col)) if iva_col else 0.0
            if price <= 0 and contado_col:
                price = _clean_excel_price(row.get(contado_col))
            if price > 0:
                prices[mat] = price
        return prices
    except Exception as e:
        print(f"⚠ Error cargando precios desde cuotas.xlsx: {e}")
        return {}


async def _finalize_inventory_df(df: pd.DataFrame) -> pd.DataFrame:
    """Apply Bogotá/ZF filter, normalize columns, write processed_inventory.json, and persist to Supabase."""
    if not df.empty and "Bodega" in df.columns:
        df = df[df["Bodega"].astype(str).str.upper().str.contains("BOGOT|ZF|BOG")]
        print(f"Filtrado estricto: BOGOTÁ/ZF. Items finales: {len(df)}")

    df = df.drop_duplicates(subset=["Material", "Subproducto", "CantDisponible"]).copy()
    if "categoria" not in df.columns and "categoria_nativa" in df.columns:
        df["categoria"] = df["categoria_nativa"]
    df["marca"] = df["Subproducto"].apply(lambda x: rule_based_normalization(x).get("marca", "N/A"))
    df["modelo_limpio"] = df["Subproducto"]
    df["especificaciones"] = "-"
    df["tip_venta"] = "-"

    now = datetime.now().isoformat()
    new_records = df.to_dict("records")
    old_records = _load_old_records()
    new_materials = compute_new_materials(old_records, new_records)

    inventory_payload = {
        "last_update": now,
        "records": new_records,
        "new_materials": new_materials,
    }
    tmp_path = PROCESSED_DATA_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(inventory_payload, f, ensure_ascii=False, indent=4)
    os.replace(tmp_path, PROCESSED_DATA_FILE)

    global _inventory_cache
    _inventory_cache = None

    await save_inventory_to_db(df)
    print(f"Éxito: {len(df)} ítems procesados.")
    gc.collect()
    return df


async def process_inventory_excel(file_path: str):
    """Parse a Notus .xlsx inventory export, keep only technology items, cross prices with cuotas.xlsx, and persist."""
    try:
        if not os.path.exists(file_path):
            return None

        raw_df = pd.read_excel(file_path, header=None)
        header_idx = None
        for idx, row in raw_df.iterrows():
            vals = {str(v).strip().lower() for v in row.values if pd.notna(v)}
            if "material" in vals and "subproducto" in vals:
                header_idx = idx
                break

        if header_idx is None:
            raise ValueError("El Excel no tiene las columnas requeridas ('Material' y 'Subproducto').")

        df_in = pd.read_excel(file_path, header=header_idx)
        df_in.columns = [str(c).strip() for c in df_in.columns]

        col_map = {c.lower(): c for c in df_in.columns}
        mat_col = col_map.get("material")
        sub_col = col_map.get("subproducto")
        bodega_col = col_map.get("bodega")
        disp_col = col_map.get("cantidaddisponible") or col_map.get("cantidadeninventario")

        if not mat_col or not sub_col or not disp_col:
            raise ValueError("Faltan columnas requeridas en el Excel de Notus (Material, Subproducto, CantidadDisponible).")

        try:
            from supabase_db import download_cuotas_xlsx_from_supabase
            await download_cuotas_xlsx_from_supabase(os.path.join(STORAGE_DIR, "cuotas.xlsx"))
        except Exception as e:
            print(f"⚠ No se pudo descargar cuotas_latest.xlsx antes de cruzar precios (usando local): {e}")

        prices_map = _load_prices_from_cuotas_xlsx()
        data = []
        skipped_phones = 0

        for _, row in df_in.iterrows():
            raw_mat = row.get(mat_col)
            raw_sub = row.get(sub_col)
            if pd.isna(raw_mat) or pd.isna(raw_sub):
                continue

            material = re.sub(r"\.0$", "", str(raw_mat).strip())
            subproducto = str(raw_sub).strip()
            if not material or not subproducto or not re.match(r"^\d{6,9}$", material):
                continue

            # Exclude Notus cellphones: 8-digit 700xxxxx codes and/or "... HL" suffix
            sub_upper = subproducto.upper()
            if (len(material) >= 8 and material.startswith("700")) or re.search(r"\bHL\s*$", sub_upper):
                skipped_phones += 1
                continue

            bodega = str(row.get(bodega_col)).strip() if bodega_col and pd.notna(row.get(bodega_col)) else "CEM Bogotá - ZF"
            raw_stock = row.get(disp_col)
            try:
                stock_val = float(raw_stock) if pd.notna(raw_stock) else 0.0
            except (ValueError, TypeError):
                stock_val = 0.0

            precio_val = prices_map.get(material, 0.0)
            categoria = _infer_tech_category(subproducto)

            data.append({
                "Bodega": bodega,
                "Material": material,
                "Subproducto": subproducto,
                "categoria_nativa": categoria,
                "CantDisponible": stock_val,
                "Precio Cuotas": precio_val,
            })

        print(f"DEBUG: Excel Notus -> {len(data)} ítems de tecnología extraídos ({skipped_phones} celulares HL omitidos).")
        if not data:
            return None

        df = pd.DataFrame(data)
        df["categoria"] = df["categoria_nativa"]
        return await _finalize_inventory_df(df)

    except Exception as e:
        print(f"Error procesando Excel de inventario Notus: {e}")
        return None


async def refresh_inventory_prices_from_cuotas(cuotas_path: str | None = None) -> int:
    """Re-cross current inventory prices against cuotas.xlsx and persist changes."""
    prices_map = _load_prices_from_cuotas_xlsx(cuotas_path)
    if not prices_map:
        return 0

    payload: dict = {}
    records: list[dict] = []
    if os.path.exists(PROCESSED_DATA_FILE):
        try:
            with open(PROCESSED_DATA_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and isinstance(loaded.get("records"), list):
                payload = loaded
                records = loaded["records"]
        except Exception as e:
            print(f"⚠ No se pudo leer {PROCESSED_DATA_FILE} para refrescar precios: {e}")

    if not records:
        df_current = await get_latest_inventory()
        if df_current is None or df_current.empty:
            return 0
        records = df_current.to_dict("records")
        payload = {"last_update": datetime.now().isoformat(), "records": records, "new_materials": []}

    updated_count = 0
    for rec in records:
        raw_mat = rec.get("Material")
        if raw_mat is None:
            continue
        mat = re.sub(r"\.0$", "", str(raw_mat).strip())
        if mat not in prices_map:
            continue
        new_price = prices_map[mat]
        old_price = _clean_excel_price(rec.get("Precio Cuotas", 0.0))
        if old_price != new_price:
            rec["Precio Cuotas"] = new_price
            if "Precio Contado" in rec:
                rec["Precio Contado"] = new_price
            updated_count += 1

    if updated_count == 0:
        print("ℹ Precios de inventario ya estaban sincronizados con cuotas.xlsx (0 cambios).")
        return 0

    payload["last_update"] = datetime.now().isoformat()
    payload["records"] = records
    tmp_path = PROCESSED_DATA_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=4)
    os.replace(tmp_path, PROCESSED_DATA_FILE)

    global _inventory_cache, _inventory_cache_mtime
    _inventory_cache = None
    _inventory_cache_mtime = 0

    await save_inventory_to_db(pd.DataFrame(records))
    print(f"✓ Precios actualizados en inventario desde cuotas.xlsx: {updated_count} ítems modificados.")
    return updated_count

def rotate_inventories():
    """
    Keeps only the most recent 5 files.
    NOTE: Removed deletion of PROCESSED_DATA_FILE to avoid 'reversion' to old data
    if a background task takes time or fails. Data will be overwritten when new
    processing actually COMPLETES.
    """
    files = glob.glob(os.path.join(STORAGE_DIR, "*.pdf"))
    if len(files) <= MAX_FILES:
        return

    files.sort(key=os.path.getmtime)
    for i in range(len(files) - MAX_FILES):
        try:
            os.remove(files[i])
            print(f"Limpieza: Eliminado PDF antiguo {files[i]}")
        except: pass

async def get_latest_inventory():
    """
    Returns the most recent processed DataFrame with in-memory caching and request deduplication.
    """
    global _inventory_cache, _inventory_cache_mtime, _last_cloud_check
    
    async with _inventory_lock:
        local_pdfs = glob.glob(os.path.join(STORAGE_DIR, "*.pdf"))
        latest_pdf = max(local_pdfs, key=os.path.getmtime) if local_pdfs else None
        now = time.monotonic()

        # 0. FAST IN-MEMORY CACHE (0 ms) — avoid blocking every /chat call on Supabase
        if _inventory_cache is not None and (now - _last_cloud_check) < _CLOUD_CHECK_TTL_SECONDS:
            if not latest_pdf or _inventory_cache_mtime >= os.path.getmtime(latest_pdf):
                return _inventory_cache
        
        # 1. SUPABASE SYNC CHECK (Source of Truth, throttled by _CLOUD_CHECK_TTL_SECONDS)
        # Check if Supabase has a newer version than our local JSON
        from supabase_db import get_metadata_db, get_inventory_from_db
        try:
            _last_cloud_check = now
            metadata = await get_metadata_db()
            if metadata and metadata.get("last_update"):
                cloud_mtime = datetime.fromisoformat(metadata["last_update"]).timestamp()
                
                # If cloud is newer OR we are missing local JSON, sync it
                should_sync = not os.path.exists(PROCESSED_DATA_FILE)
                if not should_sync:
                    try:
                        with open(PROCESSED_DATA_FILE, "r", encoding="utf-8") as f:
                            local_data = json.load(f)
                            if isinstance(local_data, dict) and "last_update" in local_data:
                                local_mtime = datetime.fromisoformat(local_data["last_update"]).timestamp()
                            else:
                                local_mtime = os.path.getmtime(PROCESSED_DATA_FILE)
                            
                            if cloud_mtime > local_mtime + 5: # 5s buffer
                                print("Supabase tiene una version mas reciente. Sincronizando...")
                                should_sync = True
                    except:
                        should_sync = True
                
                if should_sync:
                    print("Sincronizando inventario desde Supabase DB...")
                    cloud_df = await get_inventory_from_db(columns="*")
                    if cloud_df is not None and not cloud_df.empty:
                        new_records = cloud_df.to_dict('records')
                        old_records = _load_old_records()
                        new_materials = compute_new_materials(old_records, new_records)
                        
                        inventory_payload = {
                            "last_update": metadata.get("last_update"),
                            "records": new_records,
                            "new_materials": new_materials
                        }
                        # Atomic write
                        tmp_path = PROCESSED_DATA_FILE + ".tmp"
                        with open(tmp_path, "w", encoding="utf-8") as f:
                            json.dump(inventory_payload, f, ensure_ascii=False, indent=4)
                        os.replace(tmp_path, PROCESSED_DATA_FILE)
                        _inventory_cache = cloud_df
                        _inventory_cache_mtime = cloud_mtime
                        return _inventory_cache
        except Exception as e:
            print(f"! Error sincronizando con Supabase: {e}")

        # 2. IN-MEMORY CACHE
        if _inventory_cache is not None:
            return _inventory_cache

        # 3. LOCAL JSON (Disk Cache)
        if os.path.exists(PROCESSED_DATA_FILE):
            try:
                with open(PROCESSED_DATA_FILE, "r", encoding="utf-8") as f:
                    local_data = json.load(f)
                
                if isinstance(local_data, dict) and "records" in local_data:
                    local_df = pd.DataFrame(local_data["records"])
                    json_mtime = datetime.fromisoformat(local_data.get("last_update", datetime.now().isoformat())).timestamp()
                else:
                    local_df = pd.DataFrame(local_data) # Legacy support
                    json_mtime = os.path.getmtime(PROCESSED_DATA_FILE)

                if not local_df.empty:
                    print("✓ Cargando inventario local (Caché disco).")
                    _inventory_cache = local_df
                    _inventory_cache_mtime = json_mtime
                    return _inventory_cache
            except Exception as e:
                print(f"Error cargando JSON local: {e}")

        # 4. LOCAL PDF PROCESSING (Last resort only when DB and disk cache are both absent)
        if latest_pdf:
            print(f"Procesando PDF local más reciente: {latest_pdf}")
            _inventory_cache = await process_inventory_pdf(latest_pdf)
            if _inventory_cache is not None:
                _inventory_cache_mtime = os.path.getmtime(latest_pdf)
            return _inventory_cache

        return None
