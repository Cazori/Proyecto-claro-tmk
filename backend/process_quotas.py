import gc
import os
import pandas as pd
from utils import atomic_write_json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
QUOTAS_EXCEL = os.path.join(STORAGE_DIR, "cuotas.xlsx")
OUTPUT_MAPPING = os.path.join(STORAGE_DIR, "quota_mapping.json")


def process_quotas(excel_path: str | None = None) -> dict:
    """Parse cuotas.xlsx and atomically write quota_mapping.json.

    Raises FileNotFoundError if Excel is missing and ValueError if the
    workbook lacks a valid 'Material' sheet or yields an empty mapping.
    """
    target_excel = excel_path or QUOTAS_EXCEL
    try:
        if not os.path.exists(target_excel):
            raise FileNotFoundError(f"No se encontró el archivo de cuotas en {target_excel}")

        with pd.ExcelFile(target_excel) as xl:
            sheet_names = xl.sheet_names
            print(f"📄 Hojas encontradas en el Excel: {sheet_names}")

            target_sheet = None
            header_row_idx = None

            # Find the sheet containing the 'Material' header column
            for sheet in sheet_names:
                temp_df = pd.read_excel(xl, sheet_name=sheet, header=None).head(30)
                for i, row in temp_df.iterrows():
                    if "Material" in [str(v).strip() for v in row.values if pd.notna(v)]:
                        target_sheet = sheet
                        header_row_idx = i
                        print(f"🎯 Hoja detectada: '{target_sheet}' (Encabezados en fila {header_row_idx})")
                        break
                if target_sheet:
                    break

            if not target_sheet:
                raise ValueError("No se encontró ninguna hoja con la columna 'Material'.")

            df = pd.read_excel(xl, sheet_name=target_sheet, header=header_row_idx)

        df.columns = [str(c).strip() for c in df.columns]

        column_map = {}
        for col in df.columns:
            str_col = str(col).lower()
            if "mes" not in str_col:
                continue
            if "36" in str_col:
                column_map["36"] = col
            elif "24" in str_col:
                column_map["24"] = col
            elif "18" in str_col:
                column_map["18"] = col
            elif "12" in str_col:
                column_map["12"] = col
            elif "6" in str_col and "36" not in str_col:
                column_map["6"] = col

        print(f"🔍 Columnas de cuotas detectadas: {column_map}")
        if not column_map:
            raise ValueError("No se detectaron columnas de cuotas (6, 12, 18, 24, 36 meses).")

        final_mapping = {}
        matched_count = 0

        for _, row in df.iterrows():
            if "Material" not in row or pd.isna(row["Material"]):
                continue
            raw_mat = str(row["Material"]).split(".")[0].strip()
            if not raw_mat:
                continue

            plans = {}
            for months, real_col in column_map.items():
                val = row[real_col]
                if pd.notna(val) and val != "No Aplica":
                    try:
                        if isinstance(val, str):
                            val = val.replace("$", "").replace(",", "").strip()
                        plans[months] = int(float(val))
                    except Exception:
                        continue

            if plans:
                final_mapping[raw_mat] = plans
                matched_count += 1

        if not final_mapping:
            raise ValueError("No se encontraron cuotas válidas en el archivo Excel (mapeo vacío).")

        # Atomic write only after non-empty validation passes
        atomic_write_json(OUTPUT_MAPPING, final_mapping, indent=2)

        print(f"✅ Proceso completado. Se mapearon cuotas para {matched_count} equipos.")
        del df
        gc.collect()
        return final_mapping

    except Exception as e:
        print(f"❌ Error procesando Excel: {e}")
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    process_quotas()
