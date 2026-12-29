# Cleo Wear (Galaxy Watch8 Classic)

App nativa en **Kotlin + Jetpack Compose for Wear OS** aislada en `/wear/` (0 cambios en `frontend/` y `backend/`).

> **Regla:** Este mini-PC (`antix1-super-star`, 4 GB RAM) **nunca compila Gradle/Android**. El APK se genera en GitHub Actions o en tu PC Windows.

## Configurar la URL del backend (HTTPS)
- En GitHub Actions: define la variable de repositorio `CLEO_API_BASE_URL` (por ejemplo `https://tu-cleo-backend.onrender.com`) o pásala al ejecutar manualmente `Build Cleo Wear APK`.
- En Android Studio (Windows): pasa `-PCLEO_API_BASE_URL=https://tu-cleo-backend.onrender.com` o edita `defaultConfig` en `app/build.gradle.kts`.

## Instalar en Samsung Galaxy Watch8 Classic (ADB Wi-Fi)
1. En el reloj: *Ajustes → Acerca del reloj → Información de software → toca 7 veces Versión de software* (habilita opciones de desarrollador).
2. Activa *Depuración ADB* y *Depuración inalámbrica* en el reloj.
3. Desde tu PC (con `cleo-wear-debug-apk` descargado de GitHub Actions):
   ```bash
   adb pair <IP_RELOJ>:<PUERTO_EMPAREJAMIENTO>
   adb connect <IP_RELOJ>:<PUERTO>
   adb install -r app-debug.apk
   ```

## Documentación
- Arquitectura: [`ARCHITECTURE.md`](ARCHITECTURE.md)
- Mockups SVG: [`../wear-mockups/index.html`](../wear-mockups/index.html)
