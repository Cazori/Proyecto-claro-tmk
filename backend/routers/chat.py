import re
import pandas as pd
import json
import os
from fastapi import APIRouter, HTTPException
from config import SYNONYMS, STORAGE_DIR
from utils import log_debug, normalize_str
from services.ai_service import ai_service
from services.inventory_service import inventory_service, CATEGORIA_ALIASES

router = APIRouter()

PROCESSED_DATA_FILE = os.path.join(STORAGE_DIR, "processed_inventory.json")


def _load_new_materials() -> set:
    """Load new_materials set from processed_inventory.json."""
    if not os.path.exists(PROCESSED_DATA_FILE):
        return set()
    try:
        with open(PROCESSED_DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "new_materials" in data:
            return set(data["new_materials"])
    except Exception:
        pass
    return set()

@router.get("/api/pool-stats")
async def get_pool_stats():
    """Get AI pool performance statistics"""
    from config import get_ai_pool
    pool = get_ai_pool()
    if pool:
        return pool.get_stats()
    return {"error": "AI Pool not initialized", "fallback_mode": "single_gemini_model"}

@router.post("/generate-tip")
async def generate_tip(data: dict):
    model_name = data.get("model")
    specs = data.get("specs")
    if not model_name:
        raise HTTPException(status_code=400, detail="Falta el nombre del modelo.")
    
    tip = await ai_service.generate_sales_tip(model_name, specs)
    return {"tip": tip}

def _singularize_keyword(k: str) -> str:
    """Strip Spanish/English plural suffixes (-es / -s) without mangling stems."""
    if k in SYNONYMS or len(k) < 4:
        return k
    if k.endswith("es") and len(k) >= 5:
        stem_es = k[:-2]
        if stem_es in SYNONYMS or k.endswith(
            ("ores", "iles", "ales", "ares", "ones", "ades", "udes", "ches", "shes")
        ):
            return stem_es
        return k[:-1]
    if k.endswith("s") and not k.endswith(("ss", "us", "is")):
        return k[:-1]
    return k


def extract_search_keywords(query: str) -> list[str]:
    """Normalize a user query and extract inventory search keywords for the fast path."""
    query_clean = normalize_str(query)
    for unit in (" pulgadas", " pulgada", " pulgs", "pulgadas", "pulgada", "pulgs"):
        query_clean = query_clean.replace(unit, '"')
    query_clean = query_clean.replace("ram", "g").replace("gb", "g")

    # Separar letras y números pegados (ej: tv55 -> tv 55), preservando modelos como ps4/ps5
    query_clean = re.sub(r'\b(?!ps[45]\b)([a-zA-Z]+)(\d+)\b', r'\1 \2', query_clean)

    raw_keywords = query_clean.split()
    stop_words = {"de", "con", "el", "la", "los", "las", "un", "una", "en", "para", "por"}

    valid_keywords = []
    for raw_k in raw_keywords:
        k = raw_k.strip("?!,;:")
        if not k or k in stop_words or k == '"':
            continue
        if k in ("televisor", "televisores", "television", "televisiones"):
            valid_keywords.append("tv")
            continue
        if k in ("tablet", "tablets", "tableta", "tabletas"):
            valid_keywords.append("tab")
            continue
        if k in ("patineta", "patinetas", "scooter", "scooters"):
            valid_keywords.append("ptn")
            continue

        k_norm = _singularize_keyword(k)
        # Apply mapping (laptop->prt, hp->hewp)
        k_norm = SYNONYMS.get(k_norm, SYNONYMS.get(k, k_norm))

        if len(k_norm) >= 2 or k_norm.isdigit() or '"' in k_norm or k_norm in ("tv", "sw", "bt", "tab", "ptn"):
            valid_keywords.append(k_norm)

    if "tv" in valid_keywords:
        for i, k in enumerate(valid_keywords):
            if k.isdigit() and '"' not in k:
                valid_keywords[i] = k + '"'

    return valid_keywords


DIRECT_LOOKUP_TERMS = {"ps4", "ps5", "playstation", "xbox", "nintendo", "switch"}


def _is_known_catalog_token(k: str) -> bool:
    return (
        k in CATEGORIA_ALIASES
        or k in DIRECT_LOOKUP_TERMS
        or k in SYNONYMS
        or k in SYNONYMS.values()
        or k.isdigit()
        or '"' in k
    )


def _is_direct_catalog_lookup(valid_keywords: list[str]) -> bool:
    """True when the query is a short, direct product/category/brand lookup that
    does not need LLM intent parsing if deterministic filtering found 0 matches."""
    if not valid_keywords or len(valid_keywords) > 2:
        return False
    return all(_is_known_catalog_token(k) for k in valid_keywords)


@router.get("/chat")
async def chat(query: str):
    df = await inventory_service.get_latest_inventory_df()
    if df is None or df.empty:
        return {"response": "No hay inventario disponible en este momento. Sube un inventario para comenzar."}

    available_df = inventory_service.filter_available_stock(df)
    if available_df.empty:
        return {"response": "En este momento no hay unidades disponibles en el inventario de Bogotá."}

    log_debug(f"QUERY RECIBIDA (Original): {query}")

    valid_keywords = extract_search_keywords(query)
    log_debug(f"Keywords procesadas: {valid_keywords}")
    
    results = pd.DataFrame()
    fast_path_used = False
    
    # 1. Fast Path: Keyword matching
    if valid_keywords:
        direct_matches = inventory_service.filter_inventory(available_df, valid_keywords)
        if 0 < len(direct_matches) < 100:
            log_debug(f"FAST PATH: {len(direct_matches)} coincidencias directas.")
            results = direct_matches
            fast_path_used = True
        elif len(direct_matches) == 0 and _is_direct_catalog_lookup(valid_keywords):
            log_debug("FAST PATH VACÍO: Consulta directa sin existencias; omitiendo AI Path.")
            return {"response": inventory_service.EMPTY_RESPONSE}

    # 2. AI Path: Intent analysis (only for natural-language or broad queries, bounded by timeout)
    if not fast_path_used:
        log_debug("AI PATH: Analizando intención de búsqueda...")
        intent = await ai_service.analyze_intent(query)
        log_debug(f"Intención: {intent}")
        results = inventory_service.apply_intent_filters(available_df, intent)
        log_debug(f"AI PATH: {len(results)} resultados encontrados.")

        # Fallback if AI filtering fails but we have keywords
        if results.empty and valid_keywords:
            log_debug("AI PATH VACÍO: Aplicando fallback a palabras clave.")
            results = inventory_service.filter_inventory(available_df, valid_keywords)
            log_debug(f"Fallback: {len(results)} resultados.")

    # 3. Render final response deterministically (no LLM for the result table).
    #    Exact, predictable, cannot hallucinate prices or break the 1-to-1 rule.
    try:
        new_materials = _load_new_materials()
        response_text = await inventory_service.render_inventory_markdown(results, new_materials)
        return {"response": response_text}
    except Exception as e:
        print(f"Error Cleo: {e}")
        error_msg = str(e)
        # Quota errors no longer apply to the render, but keep a safe fallback so the
        # endpoint never 500s on unexpected formatting errors.
        if "429" in error_msg or "quota" in error_msg.lower():
            return {"response": "Cleo ha alcanzado el límite de consultas. Por favor, espera unos minutos o añade más APIs."}
        return {"response": "Lo siento, tuve un problema analizando el inventario."}
