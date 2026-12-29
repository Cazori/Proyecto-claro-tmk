import asyncio
import json
from config import get_ai_pool

class AIService:
    @staticmethod
    async def generate_response(prompt: str) -> str:
        """Generates a response using the AI pool."""
        pool = get_ai_pool()
        if not pool:
            return ""
        return await pool.generate(prompt)

    @staticmethod
    async def analyze_intent(query: str, timeout: float = 8.0) -> dict:
        """Analyzes the user's search intent with a hard timeout so /chat never hangs."""
        intent_prompt = f"""
        Eres un experto en clasificar intenciones de búsqueda para un inventario de tecnología.
        
        CAMPOS DISPONIBLES EN BD:
        - categoria: OBLIGATORIO usar EXACTAMENTE uno de estos valores: TELEVISOR, AUDIFONOS, CONSOLA, TABLET, ASPIRADORA, PATINETA, BARRA SONIDO, PORTATIL, TORRE SONIDO, SMARTWATCH, PARLANTE, COMBO, CAMARA, COMPUTADOR, CELULAR. (Si no coincide, usa null).
        - marca: (Samsung, Apple, HP, Lenovo, Xiaomi, Huawei, Honor, Sony, etc.)
        - modelo: (Referencia específica o palabras clave del producto)
        
        CONSULTA USUARIO: "{query}"
        
        TU TAREA:
        Extrae los valores para filtrar el DataFrame deduciendo sinónimos hacia las categorías oficiales.
        
        REGLAS Y SINÓNIMOS CRÍTICOS:
        1. Para TV/Televisores: Si el usuario busca "tv55", "tv", "smart tv", la categoría es "TELEVISOR". Si busca pulgadas (ej: "tv55", "de 43"), el campo 'modelo' DEBE incluir el número seguido de comilla doble (ej: '55"').
        2. Para Audífonos: "aud", "auriculares", "buds", "cascos" -> categoria "AUDIFONOS".
        3. Para Relojes/Smartwatch: "relojes", "reloj", "watch", "smartwatch" -> categoria "SMARTWATCH".
        4. Para Laptops/Computadores: "laptop", "pc", "compu", "portatil" -> categoria "PORTATIL" o "COMPUTADOR".
        
        EJEMPLOS:
        - "tv55" -> {{"categoria": "TELEVISOR", "marca": null, "modelo": "55\\""}}
        - "aud lenovo" -> {{"categoria": "AUDIFONOS", "marca": "Lenovo", "modelo": null}}
        - "relojes samsung" -> {{"categoria": "SMARTWATCH", "marca": "Samsung", "modelo": null}}
        - "iphone 15" -> {{"categoria": "CELULAR", "marca": "Apple", "modelo": "iphone 15"}}
        - "smart tv 43 pulgadas" -> {{"categoria": "TELEVISOR", "marca": null, "modelo": "43\\""}}
        
        Responde ÚNICAMENTE en JSON con esta estructura:
        {{
            "categoria": "Valor exacto de la lista oficial o null",
            "marca": "Valor o null",
            "modelo": "Valor o null",
            "intencion_general": "Resumen breve"
        }}
        """
        
        try:
            pool = get_ai_pool()
            if pool:
                response_text = await asyncio.wait_for(
                    pool.generate(intent_prompt, per_provider_timeout=5.0),
                    timeout=timeout,
                )
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0].strip()
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0].strip()
                return json.loads(response_text)
        except asyncio.TimeoutError:
            print(f"Timeout AIService.analyze_intent ({timeout}s) para query: {query}")
        except Exception as e:
            print(f"Error AIService.analyze_intent: {e}")
        
        return {"categoria": None, "marca": None, "modelo": None}

    @staticmethod
    async def generate_sales_tip(model_name: str, specs: str) -> str:
        """Generates a brief sales tip for a product."""
        prompt = f"""
        Eres un experto en ventas de tecnología para Claro. 
        Crea un "Tip de Venta" o "Speech" breve (máximo 20 palabras) para este producto:
        PRODUCTO: {model_name}
        ESPECIFICACIONES: {specs if specs else 'No disponibles'}
        
        El tip debe ser persuasivo, técnico pero fácil de entender, y resaltar un beneficio clave.
        Responde ÚNICAMENTE con el texto del tip, sin comillas ni introducciones.
        """
        
        try:
            pool = get_ai_pool()
            if pool:
                response = await pool.generate(prompt)
                return response.strip()
        except Exception as e:
            print(f"Error AIService.generate_sales_tip: {e}")
            
        return "Destaca la excelente relación calidad-precio y la garantía de Claro."

    @staticmethod
    async def normalize_products_batch(descriptions: list) -> dict:
        """Normalizes product descriptions in batch."""
        pool = get_ai_pool()
        if not descriptions or not pool:
            return {}

        prompt = """
        Analiza esta lista de descripciones de productos tecnológicos.
        Para cada uno, extrae:
        - categoria: (TV, Celular, Laptop, Reloj, Audífonos, Parlante, Patineta, Tablet, Accesorio, Otro)
        - marca: La marca (Samsung, Huawei, etc.)
        - modelo_limpio: Nombre del modelo
        - especificaciones: Características clave
        - tip_venta: Un argumento de venta breve (máx 15 palabras) resaltando una ventaja técnica clave.
        Responde ÚNICAMENTE en JSON con las descripciones originales como llaves.
        LISTA: """ + json.dumps(descriptions)

        try:
            pool = get_ai_pool()
            response_text = await pool.generate(prompt)
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()
            return json.loads(response_text)
        except Exception as e:
            print(f"Error AIService.normalize_products_batch: {e}")
            
        return {}

ai_service = AIService()
