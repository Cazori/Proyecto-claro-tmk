"""Sync inventory .xlsx from Notus ILS (CEM Bogotá - ZF) and upload it to Cleo.

Usage:
    python backend/notus_sync.py                  # Download from Notus and upload to Render
    python backend/notus_sync.py --dry-run        # Download only, do not upload
    python backend/notus_sync.py --cleo-url http://localhost:8000
    python backend/notus_sync.py --headed         # Show browser window
"""
import argparse
import os
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

BACKEND_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BACKEND_DIR / "storage"
STATE_FILE = STORAGE_DIR / "notus_state.json"

NOTUS_HOME_URL = "https://appsnotus.logytechmobile.com/notus.cem.externo/Home.aspx"
NOTUS_LOGIN_URL = "https://appsnotus.logytechmobile.com/notus.cem.externo/login.aspx"
DEFAULT_CLEO_URL = "https://cleo-api-kf0i.onrender.com"

EXIT_PASSWORD_CHANGE = 2
EXIT_ACCOUNT_LOCKED = 3
EXIT_INVALID_CREDENTIALS = 4
EXIT_CAPTCHA = 5

_LOCKED_PHRASES = (
    "usuario bloqueado",
    "cuenta bloqueada",
    "esta bloquead",
    "encuentra bloquead",
    "sido bloquead",
    "bloqueado por",
    "bloqueada por",
    "exceso de intentos",
    "excedio el numero de intentos",
    "supero el numero de intentos",
    "intentos maximos",
    "usuario suspendido",
    "cuenta suspendida",
    "usuario inactivo",
    "cuenta inactiva",
    "account locked",
    "user locked",
)

_PASSWORD_CHANGE_URL_MARKERS = (
    "cambioclave",
    "cambiarclave",
    "cambiopassword",
    "cambiarpassword",
    "changepassword",
    "resetpassword",
    "expir",
)

_PASSWORD_CHANGE_PHRASES = (
    "cambiar contrasena",
    "cambio de contrasena",
    "cambiar clave",
    "cambio de clave",
    "cambiar su contrasena",
    "cambiar su clave",
    "debe cambiar",
    "contrasena vencida",
    "clave vencida",
    "contrasena expirada",
    "clave expirada",
    "contrasena caducada",
    "clave caducada",
    "contrasena ha expirado",
    "clave ha expirado",
    "actualizar contrasena",
    "actualizar clave",
    "password expired",
    "must change password",
    "change your password",
)

_INVALID_CREDENTIALS_PHRASES = (
    "usuario o contrasena incorrect",
    "usuario o clave incorrect",
    "contrasena incorrect",
    "clave incorrect",
    "credenciales invalid",
    "credenciales incorrect",
    "usuario o contrasena invalid",
    "usuario o clave invalid",
    "usuario invalido",
    "usuario no existe",
    "error de autenticacion",
    "acceso denegado",
    "no autorizado",
    "invalid credentials",
    "invalid username",
    "invalid password",
    "login failed",
)


class NotusAuthError(RuntimeError):
    """Raised when Notus requires user intervention (no further login retries)."""

    def __init__(self, code: str, exit_code: int, label: str, message: str):
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code
        self.label = label


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_only).strip().lower()


def _detect_auth_issue(url: str, body_text: str) -> tuple[str, int, str] | None:
    norm_url = _normalize_text(url)
    norm_body = _normalize_text(body_text)

    if any(phrase in norm_body for phrase in _LOCKED_PHRASES):
        return (
            "ACCOUNT_LOCKED",
            EXIT_ACCOUNT_LOCKED,
            "Cuenta bloqueada o inactiva en Notus",
        )

    if any(marker in norm_url for marker in _PASSWORD_CHANGE_URL_MARKERS) or any(
        phrase in norm_body for phrase in _PASSWORD_CHANGE_PHRASES
    ):
        return (
            "PASSWORD_CHANGE_REQUIRED",
            EXIT_PASSWORD_CHANGE,
            "Notus pidió cambio de contraseña (vencida o requerida)",
        )

    if any(phrase in norm_body for phrase in _INVALID_CREDENTIALS_PHRASES):
        return (
            "INVALID_CREDENTIALS",
            EXIT_INVALID_CREDENTIALS,
            "Credenciales inválidas en Notus",
        )

    return None


def _extract_body_text(page) -> str:
    try:
        return " | ".join(
            line.strip() for line in page.inner_text("body").splitlines() if line.strip()
        )[:600]
    except Exception:
        return ""


def _save_debug_screenshot(page) -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    debug_shot = STORAGE_DIR / "notus_login_debug.png"
    try:
        page.screenshot(path=str(debug_shot), full_page=True)
    except Exception:
        pass


def _write_github_outputs(exc: NotusAuthError) -> None:
    summary_path = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if summary_path:
        try:
            with open(summary_path, "a", encoding="utf-8") as fh:
                fh.write(
                    f"### 🚨 Notus Sync detenido automáticamente\n\n"
                    f"- **Motivo:** {exc.label}\n"
                    f"- **Código:** `{exc.code}` (exit `{exc.exit_code}`)\n"
                    f"- **Detalle:** {exc}\n"
                    f"- **Acción:** no se reintentó el login para proteger la cuenta.\n"
                )
        except Exception:
            pass

    output_path = os.getenv("GITHUB_OUTPUT", "").strip()
    if output_path:
        try:
            with open(output_path, "a", encoding="utf-8") as fh:
                fh.write("auth_error=true\n")
                fh.write(f"auth_code={exc.code}\n")
                fh.write(f"auth_exit_code={exc.exit_code}\n")
                fh.write(f"auth_label={exc.label}\n")
        except Exception:
            pass


def _login_if_needed(page, user: str, password: str) -> None:
    # Detect auth issues even before attempting login (e.g. stale session redirected to password change)
    initial_text = _extract_body_text(page)
    initial_issue = _detect_auth_issue(page.url, initial_text)
    if initial_issue is not None:
        code, exit_code, label = initial_issue
        _save_debug_screenshot(page)
        raise NotusAuthError(
            code,
            exit_code,
            label,
            f"{label} (URL: {page.url}, texto: {initial_text[:300]!r}).",
        )

    if "login.aspx" not in page.url.lower():
        return

    body_text = ""
    for attempt in range(2):
        page.fill("#txtUsuario", user)
        page.fill("#txtPassword", password)

        # Click login submit button (either input[type=submit] or button)
        login_btn = page.locator("#btnIngresar, input[type='submit']:not([id*='Captcha']):not([id*='Pop']), button:has-text('Ingresar'), button:has-text('Iniciar')").first
        login_btn.click()
        try:
            page.wait_for_url(lambda u: "login.aspx" not in u.lower(), timeout=15000)
        except Exception:
            page.wait_for_load_state("networkidle", timeout=10000)

        # If a CAPTCHA modal is visible, stop cleanly without retrying or attempting to bypass it
        captcha_input = page.locator("#pcCaptcha_captcha_TB_I")
        if captcha_input.count() > 0 and captcha_input.is_visible():
            _save_debug_screenshot(page)
            raise NotusAuthError(
                "CAPTCHA_REQUIRED",
                EXIT_CAPTCHA,
                "Notus mostró un CAPTCHA en el login",
                "Notus mostró un CAPTCHA en el login. Inicia sesión manualmente con --headed una vez para guardar la sesión.",
            )

        body_text = _extract_body_text(page)
        issue = _detect_auth_issue(page.url, body_text)
        if issue is not None:
            code, exit_code, label = issue
            _save_debug_screenshot(page)
            raise NotusAuthError(
                code,
                exit_code,
                label,
                f"{label} (URL: {page.url}, intento: {attempt + 1}, texto: {body_text[:300]!r}).",
            )

        if "login.aspx" not in page.url.lower():
            return

        # Only retry once when login.aspx reloads silently with NO error/lockout/password-change message
        if attempt == 0:
            print(
                "ℹ Notus volvió a mostrar login.aspx sin mensaje de error; ejecutando 2.º intento...",
                file=sys.stderr,
            )
            page.wait_for_timeout(1200)

    _save_debug_screenshot(page)
    raise RuntimeError(
        f"No se pudo iniciar sesión en Notus tras 2 intentos silenciosos (URL: {page.url}, texto: {body_text[:300]!r})."
    )


def _navigate_to_inventory_frame(page):
    # Open Consulta Inventario Tecnologia in Notus via CargarMenu or direct navigation
    inv_frame = next(
        (f for f in page.frames if "ConsultaInventarioTecnologia.aspx" in f.url),
        None,
    )
    if inv_frame is None:
        page.evaluate(
            "if (typeof CargarMenu === 'function') { CargarMenu('MensajeriaEspecializada/ConsultaInventarioTecnologia.aspx'); }"
        )
        page.wait_for_timeout(3000)
        inv_frame = next(
            (f for f in page.frames if "ConsultaInventarioTecnologia.aspx" in f.url),
            None,
        )
    if inv_frame is None:
        # Fallback: navigate directly to ConsultaInventarioTecnologia.aspx
        page.goto(
            "https://appsnotus.logytechmobile.com/notus.cem.externo/MensajeriaEspecializada/ConsultaInventarioTecnologia.aspx",
            wait_until="networkidle",
            timeout=25000,
        )
        inv_frame = page.main_frame
    return inv_frame


def download_notus_excel(user: str, password: str, headed: bool = False) -> Path:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=not headed)
        except Exception:
            try:
                browser = p.chromium.launch(channel="msedge", headless=not headed)
            except Exception:
                browser = p.chromium.launch(channel="chrome", headless=not headed)
        context_kwargs = {"accept_downloads": True}
        if STATE_FILE.exists():
            context_kwargs["storage_state"] = str(STATE_FILE)
        context = browser.new_context(**context_kwargs)
        page = context.new_page()

        page.goto(NOTUS_HOME_URL, wait_until="networkidle", timeout=30000)
        _login_if_needed(page, user, password)

        # Save refreshed session state
        context.storage_state(path=str(STATE_FILE))

        try:
            frame = _navigate_to_inventory_frame(page)

            # Wait for DevExpress controls to finish mounting
            bodega_input = frame.locator("input[id*='ddlBodega_I']").first
            try:
                bodega_input.wait_for(state="visible", timeout=45000)
            except Exception:
                # Single retry via direct navigation in case CargarMenu iframe stalled
                page.goto(
                    "https://appsnotus.logytechmobile.com/notus.cem.externo/MensajeriaEspecializada/ConsultaInventarioTecnologia.aspx",
                    wait_until="networkidle",
                    timeout=30000,
                )
                frame = page.main_frame
                bodega_input = frame.locator("input[id*='ddlBodega_I']").first
                bodega_input.wait_for(state="visible", timeout=45000)

            # Ensure Bodega = CEM Bogotá - ZF (DevExpress ASPxGridLookup)
            current_bodega = (bodega_input.input_value() or "").strip()
            if "bogot" not in current_bodega.lower():
                drop_btn = frame.locator("[id*='ddlBodega_B-1']").first
                if drop_btn.count() > 0:
                    drop_btn.click()
                else:
                    bodega_input.click()
                frame.wait_for_timeout(800)
                opt = frame.locator("td.dxgv:has-text('CEM Bogotá - ZF'):visible").first
                if opt.count() > 0:
                    opt.click()
                    frame.wait_for_timeout(800)

            # Trigger Filtrar Inventario (DevExpress wraps hidden input.dxb-hb inside clickable div/span)
            filter_btn = frame.locator("#cbPrincipal_flDatosConsultar_btBuscar, div[id*='btBuscar']:visible").first
            filter_btn.wait_for(state="visible", timeout=20000)
            frame.wait_for_timeout(500)
            filter_btn.click()

            export_btn = frame.locator("#cbPrincipal_flDatosConsultar_pnlExportar_lbExportar")
            try:
                export_btn.wait_for(state="visible", timeout=20000)
            except Exception:
                # Retry click once in case DevExpress ignored the first click during init
                filter_btn.click()
                export_btn.wait_for(state="visible", timeout=35000)

            with page.expect_download(timeout=30000) as dl_info:
                export_btn.click()
            download = dl_info.value
            dest = STORAGE_DIR / "notus_latest.xlsx"
            download.save_as(str(dest))

            context.storage_state(path=str(STATE_FILE))
            browser.close()
            return dest
        except Exception:
            try:
                STORAGE_DIR.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(STORAGE_DIR / "notus_login_debug.png"), full_page=True)
            except Exception:
                pass
            browser.close()
            raise


def upload_to_cleo(file_path: Path, cleo_url: str) -> dict:
    import json
    import time
    import urllib.error
    import uuid

    base_url = cleo_url.rstrip("/")
    # Best-effort wakeup ping for Render cold starts before uploading payload
    try:
        with urllib.request.urlopen(f"{base_url}/health", timeout=60):
            pass
    except Exception:
        pass

    boundary = f"----CleoNotus{uuid.uuid4().hex}"
    file_bytes = file_path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    url = f"{base_url}/upload-inventory"
    for attempt in range(2):
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if attempt == 0 and exc.code in (502, 503, 504):
                time.sleep(5)
                continue
            raise
        except (TimeoutError, urllib.error.URLError):
            if attempt == 0:
                time.sleep(5)
                continue
            raise


def main():
    load_dotenv(BACKEND_DIR / ".env")
    parser = argparse.ArgumentParser(description="Sync Notus CEM Bogotá - ZF inventory to Cleo")
    parser.add_argument("--dry-run", action="store_true", help="Download Excel only without uploading to Cleo")
    parser.add_argument("--cleo-url", default=DEFAULT_CLEO_URL, help="Cleo backend base URL")
    parser.add_argument("--headed", action="store_true", help="Run browser visibly")
    args = parser.parse_args()

    user = os.getenv("NOTUS_USER", "").strip()
    password = os.getenv("NOTUS_PASSWORD", "").strip()
    if not user or not password:
        print("ERROR: Configura NOTUS_USER y NOTUS_PASSWORD en backend/.env", file=sys.stderr)
        sys.exit(1)

    try:
        xlsx_path = download_notus_excel(user, password, headed=args.headed)
    except NotusAuthError as exc:
        _write_github_outputs(exc)
        print(f"ERROR [{exc.code}]: {exc}", file=sys.stderr)
        sys.exit(exc.exit_code)
    print(f"✓ Descargado desde Notus: {xlsx_path} ({xlsx_path.stat().st_size} bytes)")

    if args.dry_run:
        return

    res = upload_to_cleo(xlsx_path, args.cleo_url)
    print(f"✓ Subido a Cleo ({args.cleo_url}): {res}")


if __name__ == "__main__":
    main()
