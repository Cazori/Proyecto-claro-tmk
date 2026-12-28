# Cleo Wear — Arquitectura (Samsung Galaxy Watch8 Classic)

> **Estado:** Diseño aprobado (pre-implementación).  
> **Mockups:** [`wear-mockups/index.html`](../wear-mockups/index.html)  
> **Regla de entorno:** Este mini-PC (`antix1-super-star`, 4 GB RAM) **NUNCA compila Gradle/Android**. Los builds `.apk` se ejecutan en **GitHub Actions CI** o en el **PC Windows (Android Studio)**.

---

## 1. Decisiones Clave

| Aspecto | Decisión | Motivo |
| :--- | :--- | :--- |
| **Plataforma** | App nativa **Wear OS** (Kotlin + Jetpack Compose for Wear OS) | Batería óptima (sin motor Chromium/WebView), fondo `#000000` AMOLED y soporte nativo del bisel físico. |
| **Ubicación** | Carpeta aislada `/wear/` en este repo | **0% impacto** en `frontend/` y `backend/`. |
| **Navegación** | Bisel físico + háptica → Táctil para seleccionar → Atrás/swipe derecha para volver | Uso rápido con una mano en el día a día (sin teclado ni voz). |
| **Filtros** | **Independientes**: `Todos` · `Por marca` · `Por pulgadas` (solo `TELEVISOR`) | Menos toques; pulgadas se extraen en el reloj con regex sobre el catálogo cacheado. |
| **Ficha rápida** | Precio grande, `stock`, `MaterialID`, `especificaciones` y botón `Ver Cuotas` | Se eliminó `tip_venta` para mantener lectura en 2 segundos. |
| **Red / Batería** | Caché local + verificación de `last_update` solo al abrir o refrescar | Sin polling en segundo plano; consulta instantánea incluso con red intermitente. |
| **Distribución** | APK sideloaded por **ADB Wi-Fi** al Galaxy Watch8 Classic | No requiere publicar en Play Store. |

---

## 2. Stack Técnico (ligero y estándar Wear OS)

- **Lenguaje:** Kotlin
- **UI:** Jetpack Compose for Wear OS (`androidx.wear.compose:compose-material3` / `compose-foundation`)
- **Navegación:** `SwipeDismissableNavHost` (gesto nativo de swipe derecha para volver)
- **Bisel giratorio:** `ScalingLazyColumn` / `Picker` con `RotaryScrollableDefaults` + `HapticFeedbackType.TextHandleMove`
- **Red:** Ktor Client (o OkHttp + Retrofit) — solo `GET` JSON
- **Serialización:** `kotlinx.serialization`
- **Caché local:** Archivo JSON en `context.filesDir` + `DataStore` (para `last_update` y `apiBaseUrl`)
- **CI / Build:** `.github/workflows/wear-build.yml` (genera artifact `cleo-wear-debug.apk` en cada push que toque `wear/**`)

---

## 3. Flujo de Pantallas y Rutas

```text
categories                  (01-categorias.svg)
  └─ filter/{category}      (02-filtro-tv.svg)
       ├─ models/{category}/all               (03-modelos.svg)
       ├─ pickBrand/{category}                (02b-selector-marca.svg)
       │    └─ models/{category}/brand/{b}    (03-modelos.svg)
       └─ pickSize/{category} [solo TV]       (02c-selector-pulgadas.svg)
            └─ models/{category}/size/{s}     (03-modelos.svg)
                 └─ detail/{materialId}       (04-ficha.svg — sin tip_venta)
                      └─ quotas/{materialId}  (05-cuotas.svg)
```

---

## 4. Estructura de Carpetas Propuesta (`/wear`)

```text
wear/
├── ARCHITECTURE.md
├── build.gradle.kts
├── settings.gradle.kts
├── gradle.properties
└── app/
    ├── build.gradle.kts
    └── src/main/
        ├── AndroidManifest.xml          # standalone="true", uses-feature watch
        └── java/com/cleo/wear/
            ├── MainActivity.kt
            ├── ui/
            │   ├── theme/CleoWearTheme.kt       # #000000 AMOLED, #EF4444 acento
            │   ├── nav/CleoNavHost.kt
            │   ├── components/
            │   │   ├── WatchScaffold.kt         # PositionIndicator + Vignette
            │   │   └── RotaryPickerItem.kt      # Ítem grande con focus + háptica
            │   └── screens/
            │       ├── CategoriesScreen.kt
            │       ├── FilterScreen.kt
            │       ├── ValuePickerScreen.kt     # Reutilizado para Marca y Pulgadas
            │       ├── ModelsScreen.kt
            │       ├── ProductDetailScreen.kt
            │       └── QuotasScreen.kt
            ├── data/
            │   ├── api/CleoApiClient.kt         # metadata, all-products, find-product, quotas
            │   ├── cache/CatalogCache.kt        # JSON local + control de last_update
            │   ├── model/Models.kt              # DTOs y dominio
            │   └── CatalogRepository.kt         # Extracción de categorías, marcas y pulgadas
            └── util/
                └── InchExtractor.kt             # Regex: (\d{2})\s*["”'`]|(\d{2})\s*pulg
```

---

## 5. Contrato con `backend/` (0 cambios requeridos)

| Endpoint | Uso en Cleo Wear | Estrategia de caché |
| :--- | :--- | :--- |
| `GET /inventory-metadata` | Comparar `last_update` al abrir la app | Solo consulta ligero (< 200 bytes) |
| `GET /all-products` | Construir categorías, conteos, marcas y pulgadas | Cacheado en `filesDir/catalog.json`; se refresca solo si cambia `last_update` |
| `GET /find-product?material=` | Ficha detallada (`price`, `stock`, `especificaciones`, sin `tip_venta`) | Cacheado en memoria/disco por `materialId` durante la sesión del catálogo |
| `GET /quotas` | Planes de pago por `MaterialID` | Cacheado junto con el catálogo o por `last_update` |

> **Nota de seguridad:** Si el backend se expone fuera de red local, validar que los endpoints de lectura no requieran exponer el token admin en el APK (usar solo-lectura o configurar HTTPS + token dedicado de lectura en `DataStore`).

---

## 6. Estrategia de Batería (Galaxy Watch8 Classic)

1. **Sin `WorkManager` periódico ni servicios en segundo plano:** la app solo sincroniza cuando el usuario la abre (y solo descarga si `last_update` cambió).
2. **Negro puro `#000000`:** en pantalla AMOLED apaga los píxeles de fondo.
3. **Sin imágenes pesadas:** solo texto vectorial y badges; cero carga de `specs/` imágenes por defecto.
4. **Haptic feedback ligero:** solo en cambio de ítem seleccionado con el bisel.

---

## 7. Próximos Pasos (Fases)

1. **Scaffold del proyecto `/wear`** (Gradle Kotlin DSL + Manifest + tema + modelos).
2. **Implementar capa `data/`** (`CleoApiClient`, `CatalogCache`, `InchExtractor`, `CatalogRepository`) — con tests unitarios puros (JUnit).
3. **Implementar las 6 pantallas Compose** replicando `wear-mockups/*.svg` con navegación de bisel.
4. **Añadir workflow CI** (`.github/workflows/wear-build.yml`) para compilar el APK fuera de este mini-PC.
5. **Instalar por ADB Wi-Fi** en el Galaxy Watch8 Classic y ajustar tamaños/háptica en muñeca real.
