import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Stub dotenv/playwright if not installed in this lightweight environment
if "dotenv" not in sys.modules:
    dotenv_stub = types.ModuleType("dotenv")
    dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = dotenv_stub
if "playwright" not in sys.modules:
    pw_mod = types.ModuleType("playwright")
    pw_sync = types.ModuleType("playwright.sync_api")
    pw_sync.sync_playwright = MagicMock()
    sys.modules["playwright"] = pw_mod
    sys.modules["playwright.sync_api"] = pw_sync

import notus_sync


class _FakeLocator:
    def __init__(self, visible: bool = False):
        self.visible = visible
        self.clicks = 0

    @property
    def first(self):
        return self

    def count(self) -> int:
        return 1 if self.visible else 0

    def is_visible(self) -> bool:
        return self.visible

    def click(self) -> None:
        self.clicks += 1


class _FakePage:
    def __init__(self, steps: list[tuple[str, str]], initial_url: str = "", initial_text: str = ""):
        self.url = initial_url or notus_sync.NOTUS_LOGIN_URL
        self._text = initial_text
        self._steps = list(steps)
        self.fills: list[tuple[str, str]] = []
        self.login_btn = _FakeLocator(visible=True)
        self.captcha_loc = _FakeLocator(visible=False)
        self.screenshots = 0

    def inner_text(self, selector: str) -> str:
        return self._text

    def fill(self, selector: str, value: str) -> None:
        self.fills.append((selector, value))

    def locator(self, selector: str):
        if "Captcha" in selector and "pcCaptcha" in selector:
            return self.captcha_loc
        return _FakeClickProxy(self)

    def wait_for_url(self, predicate, timeout=15000):
        if not predicate(self.url):
            raise TimeoutError("still on login")

    def wait_for_load_state(self, state, timeout=10000):
        pass

    def wait_for_timeout(self, ms: int):
        pass

    def screenshot(self, path: str, full_page: bool = True):
        self.screenshots += 1


class _FakeClickProxy:
    def __init__(self, page: _FakePage):
        self._page = page

    @property
    def first(self):
        return self

    def click(self):
        self._page.login_btn.click()
        if self._page._steps:
            next_url, next_text = self._page._steps.pop(0)
            self._page.url = next_url
            self._page._text = next_text


@pytest.mark.parametrize(
    ("url", "text", "expected_code", "expected_exit"),
    [
        (
            notus_sync.NOTUS_LOGIN_URL,
            "Su cuenta está bloqueada por exceso de intentos fallidos.",
            "ACCOUNT_LOCKED",
            notus_sync.EXIT_ACCOUNT_LOCKED,
        ),
        (
            notus_sync.NOTUS_LOGIN_URL,
            "Usuario bloqueado, contacte al administrador.",
            "ACCOUNT_LOCKED",
            notus_sync.EXIT_ACCOUNT_LOCKED,
        ),
        (
            notus_sync.NOTUS_LOGIN_URL,
            "Debe cambiar su contraseña para continuar.",
            "PASSWORD_CHANGE_REQUIRED",
            notus_sync.EXIT_PASSWORD_CHANGE,
        ),
        (
            "https://appsnotus.logytechmobile.com/notus.cem.externo/CambioClave.aspx",
            "Ingrese nueva clave",
            "PASSWORD_CHANGE_REQUIRED",
            notus_sync.EXIT_PASSWORD_CHANGE,
        ),
        (
            notus_sync.NOTUS_LOGIN_URL,
            "Usuario o contraseña incorrectos.",
            "INVALID_CREDENTIALS",
            notus_sync.EXIT_INVALID_CREDENTIALS,
        ),
    ],
)
def test_detect_auth_issue(url, text, expected_code, expected_exit):
    res = notus_sync._detect_auth_issue(url, text)
    assert res is not None
    code, exit_code, _ = res
    assert code == expected_code
    assert exit_code == expected_exit


def test_detect_auth_issue_silent_login_returns_none():
    assert (
        notus_sync._detect_auth_issue(
            notus_sync.NOTUS_LOGIN_URL,
            "Bienvenido a Notus | Usuario | Contraseña | Ingresar",
        )
        is None
    )


def test_login_stops_on_first_attempt_for_password_change():
    page = _FakePage(
        steps=[
            (
                notus_sync.NOTUS_LOGIN_URL,
                "Su contraseña ha expirado. Debe cambiar su contraseña.",
            )
        ]
    )
    with pytest.raises(notus_sync.NotusAuthError) as exc_info:
        notus_sync._login_if_needed(page, "user", "pass")
    assert exc_info.value.code == "PASSWORD_CHANGE_REQUIRED"
    assert exc_info.value.exit_code == notus_sync.EXIT_PASSWORD_CHANGE
    assert page.login_btn.clicks == 1


def test_login_stops_on_first_attempt_for_redirect_to_cambio_clave():
    page = _FakePage(
        steps=[
            (
                "https://appsnotus.logytechmobile.com/notus.cem.externo/CambioClave.aspx",
                "Actualice sus datos",
            )
        ]
    )
    with pytest.raises(notus_sync.NotusAuthError) as exc_info:
        notus_sync._login_if_needed(page, "user", "pass")
    assert exc_info.value.code == "PASSWORD_CHANGE_REQUIRED"
    assert page.login_btn.clicks == 1


def test_login_stops_on_first_attempt_for_account_locked():
    page = _FakePage(
        steps=[
            (
                notus_sync.NOTUS_LOGIN_URL,
                "Usuario bloqueado por intentos fallidos.",
            )
        ]
    )
    with pytest.raises(notus_sync.NotusAuthError) as exc_info:
        notus_sync._login_if_needed(page, "user", "pass")
    assert exc_info.value.code == "ACCOUNT_LOCKED"
    assert page.login_btn.clicks == 1


def test_login_retries_once_on_silent_reload_and_succeeds():
    page = _FakePage(
        steps=[
            (notus_sync.NOTUS_LOGIN_URL, "Bienvenido | Usuario | Contraseña | Ingresar"),
            (notus_sync.NOTUS_HOME_URL, "Menú principal"),
        ]
    )
    notus_sync._login_if_needed(page, "user", "pass")
    assert page.login_btn.clicks == 2


def test_login_raises_if_already_on_password_change_page():
    page = _FakePage(
        steps=[],
        initial_url="https://appsnotus.logytechmobile.com/notus.cem.externo/CambioClave.aspx",
        initial_text="Cambio de clave requerido",
    )
    with pytest.raises(notus_sync.NotusAuthError) as exc_info:
        notus_sync._login_if_needed(page, "user", "pass")
    assert exc_info.value.code == "PASSWORD_CHANGE_REQUIRED"
    assert page.login_btn.clicks == 0
