import os
import json
import re
import pandas as pd
from config import STORAGE_DIR, SPECS_DIR, KNOWLEDGE_FILE, SPECS_MAPPING_FILE, QUOTA_MAPPING_FILE
from utils import normalize_str, resolve_spec_match, log_debug, load_nonempty_json_dict, atomic_write_json


CATEGORY_GROUPS = (
    {"tv", "televisor", "television", "televisores"},
    {"prt", "portatil", "portatiles", "laptop", "laptops", "port", "notebook", "computador", "computadores"},
    {"tab", "tablet", "tablets", "tableta", "tabletas"},
    {"cel", "celular", "celulares", "telefono", "telefonos", "smartphone"},
    {"reloj", "relojes", "sw", "smartwatch", "watch"},
    {"ptn", "patineta", "patinetas", "scooter", "scooters"},
    {"aud", "audifono", "audifonos", "auricular", "auriculares", "cascos", "buds"},
    {"consola", "consolas"},
)

CATEGORIA_ALIASES = {
    term: [alias for alias in sorted(group) if alias != term]
    for group in CATEGORY_GROUPS
    for term in group
}

# Short category/product codes that must match on token boundaries so e.g. "prt" does not match "sprt".
SHORT_CODE_BOUNDARY_KEYWORDS = {"tv", "prt", "port", "tab", "cel", "sw", "ptn", "aud"}


def _matches_categoria(term_norm: str, categoria_norm: str) -> bool:
    """Check if a normalized keyword or intent category matches an item's normalized category."""
    if not term_norm or not categoria_norm:
        return False
    if term_norm in categoria_norm or categoria_norm in term_norm:
        return True
    for alias in CATEGORIA_ALIASES.get(term_norm, []):
        if alias in categoria_norm or categoria_norm in alias:
            return True
    return False


def _keyword_in_text(k: str, text_norm: str) -> bool:
    """Match keyword against normalized text, using token boundaries for short category codes."""
    if not k or not text_norm:
        return False
    if k in SHORT_CODE_BOUNDARY_KEYWORDS:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", text_norm))
    return k in text_norm

class InventoryService:
    @staticmethod
    async def get_latest_inventory_df():
        """
        Retrieves the latest inventory DataFrame.
        Imported here to avoid circular dependencies with processor.py if needed,
        though better to refactor processor.py to use this.
        """
        from processor import get_latest_inventory
        return await get_latest_inventory()

    @staticmethod
    def filter_available_stock(df: pd.DataFrame) -> pd.DataFrame:
        """Returns only rows with positive available stock (CantDisponible > 0)."""
        if df is None or df.empty:
            return pd.DataFrame() if df is None else df.iloc[0:0]
        if "CantDisponible" not in df.columns:
            return df
        stock_series = pd.to_numeric(df["CantDisponible"], errors="coerce").fillna(0)
        return df[stock_series > 0]

    @staticmethod
    def filter_inventory(df: pd.DataFrame, valid_keywords: list) -> pd.DataFrame:
        """Filters the inventory based on keywords."""
        if df is None or df.empty or not valid_keywords:
            return pd.DataFrame()
        df = InventoryService.filter_available_stock(df)
        if df.empty:
            return df

        def matches_keywords(row):
            categoria_norm = normalize_str(row.get("categoria", ""))
            marca_norm = normalize_str(row.get("marca", ""))
            subprod_norm = normalize_str(row.get("Subproducto", ""))
            material_norm = normalize_str(row.get("Material", ""))
            modelo_norm = normalize_str(row.get("modelo_limpio", ""))
            specs_norm = normalize_str(row.get("especificaciones", ""))

            for raw_k in valid_keywords:
                k = normalize_str(raw_k)
                if not k:
                    continue
                if '"' in k:
                    if k not in subprod_norm:
                        return False
                elif not (
                    _keyword_in_text(k, subprod_norm)
                    or _keyword_in_text(k, material_norm)
                    or _keyword_in_text(k, modelo_norm)
                    or _keyword_in_text(k, specs_norm)
                    or (bool(marca_norm) and (k in marca_norm or marca_norm in k))
                    or _matches_categoria(k, categoria_norm)
                    or (k == "ptn" and any(s in subprod_norm for s in ["ptn", "ptnet", "patinet", "scter"]))
                    or (k == "ps5" and any(s in subprod_norm for s in ["ps5", "playstation 5", "play 5"]))
                    or (k == "ps4" and any(s in subprod_norm for s in ["ps4", "playstation 4", "play 4"]))
                ):
                    return False
            return True

        mask = df.apply(matches_keywords, axis=1)
        return df[mask]

    @staticmethod
    def apply_intent_filters(df: pd.DataFrame, intent: dict) -> pd.DataFrame:
        """Applies filters based on AI-analyzed intent."""
        if df is None or df.empty or not isinstance(intent, dict):
            return pd.DataFrame() if df is None else df.iloc[0:0]

        has_any_filter = any(
            bool(intent.get(field)) for field in ("categoria", "marca", "modelo")
        )
        if not has_any_filter:
            log_debug("AI PATH: Intención vacía (sin filtros); devolviendo 0 resultados.")
            return df.iloc[0:0]

        results = InventoryService.filter_available_stock(df).copy()
        if results.empty:
            return results

        if intent.get("categoria"):
            cat_raw = normalize_str(intent["categoria"])

            def matches_category(row):
                item_cat = normalize_str(row.get("categoria", ""))
                return _matches_categoria(cat_raw, item_cat)

            results = results[results.apply(matches_category, axis=1)]
            log_debug(f"AI PATH: After Categoria ({cat_raw}): {len(results)}")

        if intent.get("marca") and not results.empty:
            brand_filter = normalize_str(intent["marca"])
            results = results[
                results["marca"].apply(
                    lambda x: bool(normalize_str(x))
                    and (brand_filter in normalize_str(x) or normalize_str(x) in brand_filter)
                )
            ]
            log_debug(f"AI PATH: After Marca ({brand_filter}): {len(results)}")

        if intent.get("modelo") and not results.empty:
            mod_raw = normalize_str(intent["modelo"]).replace("pulgadas", '"').replace("pulgada", '"').replace("pulgs", '"')
            mod_keywords = [w for w in mod_raw.split() if len(w) > 1 and w != '"']
            if mod_keywords:
                mask = results.apply(
                    lambda row: all(
                        _keyword_in_text(k, normalize_str(row.get("Subproducto", "")))
                        or _keyword_in_text(k, normalize_str(row.get("Material", "")))
                        or _keyword_in_text(k, normalize_str(row.get("modelo_limpio", "")))
                        or _keyword_in_text(k, normalize_str(row.get("marca", "")))
                        or _keyword_in_text(k, normalize_str(row.get("especificaciones", "")))
                        for k in mod_keywords
                    ),
                    axis=1,
                )
                results = results[mask]

        log_debug(f"AI PATH: Final results: {len(results)}")
        return results

    @staticmethod
    async def _load_quotas_map() -> dict:
        """Load quotas mapping from disk, falling back to Supabase if missing or empty."""
        local_quotas = load_nonempty_json_dict(QUOTA_MAPPING_FILE)
        if local_quotas is not None:
            return local_quotas

        try:
            from supabase_db import get_quotas_from_db
            cloud_quotas = await get_quotas_from_db()
            if isinstance(cloud_quotas, dict) and len(cloud_quotas) > 0:
                atomic_write_json(QUOTA_MAPPING_FILE, cloud_quotas, indent=2)
                return cloud_quotas
        except Exception as e:
            log_debug(f"Quotas Supabase fallback failed: {e}")

        return {}

    @staticmethod
    def _build_inventory_rows(results: pd.DataFrame, quotas_map: dict | None = None) -> list:
        """Builds a list of dicts with all display fields for each inventory item.

        Shared by the text context and the deterministic Markdown renderer so the
        formatting logic (specs, images, quotas, sales tips) lives in one place.
        """
        try:
            available_specs = os.listdir(SPECS_DIR) if os.path.exists(SPECS_DIR) else []
        except Exception:
            available_specs = []

        manual_map = load_nonempty_json_dict(SPECS_MAPPING_FILE) or {}

        expert_tips = {}
        try:
            if os.path.exists(KNOWLEDGE_FILE):
                with open(KNOWLEDGE_FILE, "r", encoding="utf-8") as f:
                    expert_data = json.load(f)
                    if isinstance(expert_data, list):
                        expert_tips = {
                            item['sku']: item.get('tip_venta')
                            for item in expert_data
                            if isinstance(item, dict) and item.get('tip_venta')
                        }
        except Exception:
            expert_tips = {}

        if quotas_map is None:
            quotas_map = load_nonempty_json_dict(QUOTA_MAPPING_FILE) or {}

        # Sort and limit
        results = results.sort_values(by=["CantDisponible"], ascending=False)
        results = results.drop_duplicates(subset=["Material"], keep="first")

        # Ensure 'Precio Cuotas' column exists defensively to prevent KeyErrors
        if "Precio Cuotas" not in results.columns:
            if "Precio Contado" in results.columns:
                results["Precio Cuotas"] = results["Precio Contado"]
            else:
                results["Precio Cuotas"] = 0.0

        results = results.sort_values(by=["CantDisponible", "Precio Cuotas"], ascending=[False, False]).head(500)

        rows = []
        for _, item in results.iterrows():
            match = resolve_spec_match(item['Material'], item['Subproducto'], available_specs, manual_map)
            has_image = "NO"
            if match and isinstance(match, str):
                if any(match.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                    has_image = "SI"

            ficha_tag = "SI" if match else "NO"
            try:
                raw_price = item.get('Precio Cuotas', 0)
                precio = f"${float(raw_price):,.0f}" if pd.notnull(raw_price) and str(raw_price).replace('.', '', 1).isdigit() else str(raw_price)
            except Exception:
                precio = str(item.get('Precio Cuotas', '-'))

            sku_str = str(item['Material'])
            final_tip = expert_tips.get(sku_str, item.get('tip_venta', '-'))
            if not final_tip or final_tip == "nan" or pd.isna(final_tip):
                final_tip = "-"

            try:
                stock_val = int(float(item.get('CantDisponible', 0)))
            except Exception:
                stock_val = 0

            # Get quotas for this material
            mat_id_str = str(item['Material']).strip()
            mat_digits = re.sub(r"[^\d]", "", mat_id_str)
            mat_no_zeros = mat_id_str.lstrip('0')
            mat_digits_no_zeros = mat_digits.lstrip('0') if mat_digits else ""
            item_quotas = (
                quotas_map.get(mat_id_str)
                or (quotas_map.get(mat_no_zeros) if mat_no_zeros else None)
                or (quotas_map.get(mat_digits) if mat_digits else None)
                or (quotas_map.get(mat_digits_no_zeros) if mat_digits_no_zeros else None)
            )
            quotas_info = "N/A"
            if item_quotas:
                quotas_info = ", ".join([f"{m}m: ${val:,.0f}" for m, val in item_quotas.items()])

            rows.append({
                "referencia": str(item['Material']),
                "ficha": ficha_tag,
                "imagen": "VER" if has_image == "SI" else "-",
                "marca": item.get('marca', 'N/A'),
                "modelo": item['Subproducto'],
                "precio": precio,
                "unidades": str(stock_val),
                "caracteristicas": str(item.get('especificaciones', '-')),
                "tip": final_tip,
                "cuotas": quotas_info,
                "categoria": item.get('categoria', ''),
            })
        return rows

    @staticmethod
    async def format_inventory_context(results: pd.DataFrame) -> str:
        """Formats the filtered inventory results into a human-readable string for the AI prompt."""
        if results.empty:
            return "No se encontraron productos que coincidan exactamente con la búsqueda."

        quotas_map = await InventoryService._load_quotas_map()
        rows = InventoryService._build_inventory_rows(results, quotas_map=quotas_map)
        if not rows:
            return "No se encontraron productos que coincidan exactamente con la búsqueda."

        inventory_context = ""
        for r in rows:
            line = f"- [ID: {r['referencia']}] MODELO: {r['modelo']} | FICHA: {r['ficha']} | IMG: {r['imagen']} | CATEGORIA: {r['categoria']} | MARCA: {r['marca']} | DESC: {r['caracteristicas']} | STOCK: {r['unidades']} | PRECIO CUOTAS: {r['precio']} | CUOTAS: {r['cuotas']} | TIP: {r['tip']}\n"
            inventory_context += line

        return inventory_context

    EMPTY_RESPONSE = "No se encontraron resultados ni unidades disponibles para esa consulta en Bogotá. ¿Deseas buscar otro equipo o categoría?"

    @staticmethod
    async def render_inventory_markdown(results: pd.DataFrame, new_materials: set = None) -> str:
        """Deterministically renders inventory results as a Markdown table (no AI).

        This replaces the LLM-based `generate_response` for the result table. It is
        exact, predictable, and cannot hallucinate prices or break the 1-to-1 rule.

        Args:
            results: Filtered inventory DataFrame
            new_materials: Optional set of material IDs that are new (not in previous inventory).
                          When provided, a "Nuevo" column is added with "🆕" for new rows, "-" otherwise.
        """
        if results.empty:
            return InventoryService.EMPTY_RESPONSE

        quotas_map = await InventoryService._load_quotas_map()
        rows = InventoryService._build_inventory_rows(results, quotas_map=quotas_map)
        if not rows:
            return InventoryService.EMPTY_RESPONSE

        if new_materials is None:
            new_materials = set()

        header = "| Referencia | Ficha | Imagen | Marca | Modelo | Precio | Unidades | Caracteristicas | Tip | Nuevo |"
        separator = "|---|---|---|---|---|---|---|---|---|---|"

        def esc(cell: str) -> str:
            # Escape pipe and newlines so they don't break the Markdown table
            return str(cell).replace("|", "/").replace("\n", " ").replace("\r", " ").strip()

        lines = [header, separator]
        for r in rows:
            tip_col = r['tip'] if r['tip'] and r['tip'] != "-" else "-"
            # Determine Nuevo badge for this row
            nuevo_cell = "🆕" if r['referencia'] in new_materials else "-"
            lines.append(
                f"| {esc(r['referencia'])} | {r['ficha']} | {r['imagen']} | {esc(r['marca'])} | "
                f"{esc(r['modelo'])} | {esc(r['precio'])} | {r['unidades']} | {esc(r['caracteristicas'])} | {esc(tip_col)} | {esc(nuevo_cell)} |"
            )
        return "\n".join(lines)

inventory_service = InventoryService()
