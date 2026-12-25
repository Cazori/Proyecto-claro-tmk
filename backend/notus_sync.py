"""Sync inventory .xlsx from Notus ILS (CEM Bogotá - ZF) and upload it to Cleo.

Usage:
    python backend/notus_sync.py                  # Download from Notus and upload to Render
    python backend/notus_sync.py --dry-run        # Download only, do not upload
    python backend/notus_sync.py --cleo-url http://localhost:8000
    python backend/notus_sync.py --headed         # Show browser window
"""
import argparse
import os
import sys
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


def _login_if_needed(page, user: str, password: str) -> None:
    if "login.aspx" not in page.url.lower():
        return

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

        # If a CAPTCHA modal is visible, stop cleanly without attempting to bypass it
        captcha_input = page.locator("#pcCaptcha_captcha_TB_I")
        if captcha_input.count() > 0 and captcha_input.is_visible():
            raise RuntimeError(
                "Notus mostró un CAPTCHA en el login. Inicia sesión manualmente con --headed una vez para guardar la sesión."
            )

        if "login.aspx" not in page.url.lower():
            return

        if attempt == 0:
            page.wait_for_timeout(1200)

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    debug_shot = STORAGE_DIR / "notus_login_debug.png"
    try:
        page.screenshot(path=str(debug_shot), full_page=True)
    except Exception:
        pass
    body_text = ""
    try:
        body_text = " | ".join(
            line.strip() for line in page.inner_text("body").splitlines() if line.strip()
        )[:300]
    except Exception:
        pass
    raise RuntimeError(
        f"No se pudo iniciar sesión en Notus (URL: {page.url}, texto: {body_text!r})."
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

    xlsx_path = download_notus_excel(user, password, headed=args.headed)
    print(f"✓ Descargado desde Notus: {xlsx_path} ({xlsx_path.stat().st_size} bytes)")

    if args.dry_run:
        return

    res = upload_to_cleo(xlsx_path, args.cleo_url)
    print(f"✓ Subido a Cleo ({args.cleo_url}): {res}")


if __name__ == "__main__":
    main()
