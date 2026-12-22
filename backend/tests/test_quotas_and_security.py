import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from tenacity import wait_none

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402
import process_quotas as pq  # noqa: E402
import supabase_db  # noqa: E402
from routers import inventory as inventory_router  # noqa: E402
from routers import knowledge as knowledge_router  # noqa: E402
from routers import quotas as quotas_router  # noqa: E402
from routers import specs as specs_router  # noqa: E402
from services.inventory_service import InventoryService  # noqa: E402


def _write_sample_quotas_xlsx(path: Path, rows: list[dict]) -> None:
    df = pd.DataFrame(rows)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Cuotas")


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    storage_dir = tmp_path / "storage"
    specs_dir = tmp_path / "specs"
    storage_dir.mkdir()
    specs_dir.mkdir()

    quota_file = storage_dir / "quota_mapping.json"
    quotas_xlsx = storage_dir / "cuotas.xlsx"
    specs_map_file = storage_dir / "specs_mapping.json"
    knowledge_file = tmp_path / "expert_knowledge.json"
    knowledge_file.write_text("[]", encoding="utf-8")

    monkeypatch.setattr(pq, "STORAGE_DIR", str(storage_dir))
    monkeypatch.setattr(pq, "QUOTAS_EXCEL", str(quotas_xlsx))
    monkeypatch.setattr(pq, "OUTPUT_MAPPING", str(quota_file))

    monkeypatch.setattr(quotas_router, "STORAGE_DIR", str(storage_dir))
    monkeypatch.setattr(quotas_router, "QUOTA_MAPPING_FILE", str(quota_file))

    monkeypatch.setattr(specs_router, "STORAGE_DIR", str(storage_dir))
    monkeypatch.setattr(specs_router, "SPECS_DIR", str(specs_dir))
    monkeypatch.setattr(specs_router, "SPECS_MAPPING_FILE", str(specs_map_file))

    monkeypatch.setattr(inventory_router, "STORAGE_DIR", str(storage_dir))
    monkeypatch.setattr(knowledge_router, "KNOWLEDGE_FILE", str(knowledge_file))

    import services.inventory_service as inv_svc_mod
    monkeypatch.setattr(inv_svc_mod, "QUOTA_MAPPING_FILE", str(quota_file))
    monkeypatch.setattr(inv_svc_mod, "SPECS_MAPPING_FILE", str(specs_map_file))
    monkeypatch.setattr(inv_svc_mod, "SPECS_DIR", str(specs_dir))
    monkeypatch.setattr(inv_svc_mod, "KNOWLEDGE_FILE", str(knowledge_file))

    return {
        "storage_dir": storage_dir,
        "specs_dir": specs_dir,
        "quota_file": quota_file,
        "quotas_xlsx": quotas_xlsx,
        "specs_map_file": specs_map_file,
        "knowledge_file": knowledge_file,
    }


class TestProcessQuotas:
    def test_process_quotas_succeeds_without_processed_inventory_json(self, isolated_storage):
        _write_sample_quotas_xlsx(
            isolated_storage["quotas_xlsx"],
            [
                {"Material": "7023258", "6 Meses": "$ 270,480", "12 Meses": 142828},
                {"Material": "SKU-ABC", "6 Meses": 100000},
            ],
        )

        # processed_inventory.json intentionally does NOT exist
        assert not (isolated_storage["storage_dir"] / "processed_inventory.json").exists()

        result = pq.process_quotas()
        assert result == {
            "7023258": {"6": 270480, "12": 142828},
            "SKU-ABC": {"6": 100000},
        }
        saved = json.loads(isolated_storage["quota_file"].read_text(encoding="utf-8"))
        assert saved == result

    def test_process_quotas_aborts_on_empty_mapping_without_touching_existing_file(self, isolated_storage):
        existing = {"7019643": {"6": 270480}}
        isolated_storage["quota_file"].write_text(json.dumps(existing), encoding="utf-8")

        # Excel has Material + month column, but all values are "No Aplica" / invalid -> empty mapping
        _write_sample_quotas_xlsx(
            isolated_storage["quotas_xlsx"],
            [{"Material": "7023258", "6 Meses": "No Aplica", "12 Meses": None}],
        )

        with pytest.raises(ValueError, match="vacío|No se encontraron cuotas"):
            pq.process_quotas()

        # Existing quota_mapping.json must remain untouched
        assert json.loads(isolated_storage["quota_file"].read_text(encoding="utf-8")) == existing

    def test_process_quotas_aborts_when_month_columns_missing(self, isolated_storage):
        existing = {"7019643": {"6": 270480}}
        isolated_storage["quota_file"].write_text(json.dumps(existing), encoding="utf-8")

        _write_sample_quotas_xlsx(
            isolated_storage["quotas_xlsx"],
            [{"Material": "7023258", "Precio": 100000}],
        )

        with pytest.raises(ValueError, match="columnas de cuotas"):
            pq.process_quotas()

        assert json.loads(isolated_storage["quota_file"].read_text(encoding="utf-8")) == existing


class TestQuotasEndpoints:
    @pytest.mark.parametrize("disk_state", ["missing", "empty", "invalid_json"])
    def test_get_quotas_fallbacks_to_supabase_and_writes_atomically(
        self, client, isolated_storage, monkeypatch, disk_state
    ):
        quota_file = isolated_storage["quota_file"]
        if disk_state == "empty":
            quota_file.write_text("{}", encoding="utf-8")
        elif disk_state == "invalid_json":
            quota_file.write_text("{corrupt-json", encoding="utf-8")

        cloud_data = {"7023258": {"6": 250000, "12": 130000}}

        async def fake_get_quotas():
            return cloud_data

        monkeypatch.setattr(supabase_db, "get_quotas_from_db", fake_get_quotas)

        resp = client.get("/quotas")
        assert resp.status_code == 200
        assert resp.json() == cloud_data
        assert json.loads(quota_file.read_text(encoding="utf-8")) == cloud_data

    def test_get_quotas_returns_503_when_local_missing_and_supabase_fails(
        self, client, isolated_storage, monkeypatch
    ):
        async def failing_get_quotas():
            raise RuntimeError("Supabase unreachable")

        monkeypatch.setattr(supabase_db, "get_quotas_from_db", failing_get_quotas)

        resp = client.get("/quotas")
        assert resp.status_code == 503

    def test_get_quotas_returns_503_when_local_empty_and_supabase_fails(
        self, client, isolated_storage, monkeypatch
    ):
        isolated_storage["quota_file"].write_text("{}", encoding="utf-8")

        async def failing_get_quotas():
            raise supabase_db.SupabaseUnavailableError("circuit open")

        monkeypatch.setattr(supabase_db, "get_quotas_from_db", failing_get_quotas)

        resp = client.get("/quotas")
        assert resp.status_code == 503

    def test_upload_quotas_fails_clearly_if_cloud_save_fails(
        self, client, isolated_storage, monkeypatch
    ):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "secret-token")

        xlsx_src = isolated_storage["storage_dir"] / "upload_test.xlsx"
        _write_sample_quotas_xlsx(xlsx_src, [{"Material": "7023258", "6 Meses": 250000}])

        async def failing_save(_mapping):
            raise RuntimeError("DB write failed")

        async def noop_upload(_path, _name):
            return None

        monkeypatch.setattr(supabase_db, "save_quotas_to_db", failing_save)
        monkeypatch.setattr(supabase_db, "upload_spec_to_supabase", noop_upload)

        with open(xlsx_src, "rb") as f:
            resp = client.post(
                "/upload-quotas",
                headers={"X-Admin-Token": "secret-token"},
                files={"file": ("cuotas.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )

        assert resp.status_code == 503
        assert "Supabase" in resp.json()["detail"]

    def test_upload_quotas_rejects_empty_mapping_without_overwriting_disk_or_cloud(
        self, client, isolated_storage, monkeypatch
    ):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "secret-token")
        existing = {"7019643": {"6": 270480}}
        isolated_storage["quota_file"].write_text(json.dumps(existing), encoding="utf-8")

        xlsx_src = isolated_storage["storage_dir"] / "empty_upload.xlsx"
        _write_sample_quotas_xlsx(xlsx_src, [{"Material": "7023258", "6 Meses": "No Aplica"}])

        called = {"save": False}

        async def fake_save(_mapping):
            called["save"] = True

        async def fake_upload(_path):
            return None

        monkeypatch.setattr(supabase_db, "save_quotas_to_db", fake_save)
        monkeypatch.setattr(supabase_db, "upload_cuotas_xlsx_to_supabase", fake_upload)

        with open(xlsx_src, "rb") as f:
            resp = client.post(
                "/upload-quotas",
                headers={"X-Admin-Token": "secret-token"},
                files={"file": ("cuotas.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )

        assert resp.status_code == 400
        assert called["save"] is False
        assert json.loads(isolated_storage["quota_file"].read_text(encoding="utf-8")) == existing

    def test_process_quotas_persists_to_supabase(self, client, isolated_storage, monkeypatch):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "secret-token")
        _write_sample_quotas_xlsx(
            isolated_storage["quotas_xlsx"],
            [{"Material": "7023258", "12 Meses": 140000}],
        )

        saved_payloads = []

        async def fake_save(mapping):
            saved_payloads.append(mapping)

        async def fake_upload(_path):
            return None

        monkeypatch.setattr(supabase_db, "save_quotas_to_db", fake_save)
        monkeypatch.setattr(supabase_db, "upload_cuotas_xlsx_to_supabase", fake_upload)

        resp = client.post("/process-quotas", headers={"X-Admin-Token": "secret-token"})
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        assert saved_payloads == [{"7023258": {"12": 140000}}]

    def test_upload_quotas_refreshes_existing_inventory_prices(
        self, client, isolated_storage, monkeypatch
    ):
        import processor

        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "secret-token")
        processed_json = isolated_storage["storage_dir"] / "processed_inventory.json"
        processed_json.write_text(
            json.dumps(
                {
                    "last_update": "2026-12-15T10:00:00",
                    "records": [
                        {
                            "Material": "7023258",
                            "Subproducto": "TV TEST",
                            "CantDisponible": 5,
                            "Precio Cuotas": 1000000.0,
                            "Precio Contado": 1000000.0,
                        },
                        {
                            "Material": "7099999",
                            "Subproducto": "SIN CAMBIO",
                            "CantDisponible": 2,
                            "Precio Cuotas": 500000.0,
                        },
                    ],
                    "new_materials": [],
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(processor, "STORAGE_DIR", str(isolated_storage["storage_dir"]))
        monkeypatch.setattr(processor, "PROCESSED_DATA_FILE", str(processed_json))

        saved_inv_dfs = []

        async def fake_save_inv(df):
            saved_inv_dfs.append(df.copy())

        async def fake_save_quotas(_mapping):
            return None

        async def fake_upload(_path):
            return None

        async def fake_upload_spec(_path, _name):
            return None

        monkeypatch.setattr(processor, "save_inventory_to_db", fake_save_inv)
        monkeypatch.setattr(supabase_db, "save_quotas_to_db", fake_save_quotas)
        monkeypatch.setattr(supabase_db, "upload_cuotas_xlsx_to_supabase", fake_upload)
        monkeypatch.setattr(supabase_db, "upload_spec_to_supabase", fake_upload_spec)

        xlsx_src = isolated_storage["storage_dir"] / "new_cuotas.xlsx"
        _write_sample_quotas_xlsx(
            xlsx_src,
            [
                {
                    "Material": "7023258",
                    "Precio con IVA": 1250000,
                    "Pago Contado": 1200000,
                    "6 Meses": 220000,
                }
            ],
        )

        with open(xlsx_src, "rb") as f:
            resp = client.post(
                "/upload-quotas",
                headers={"X-Admin-Token": "secret-token"},
                files={
                    "file": (
                        "cuotas.xlsx",
                        f,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )

        assert resp.status_code == 200
        updated = json.loads(processed_json.read_text(encoding="utf-8"))
        by_mat = {r["Material"]: r for r in updated["records"]}
        assert by_mat["7023258"]["Precio Cuotas"] == 1250000.0
        assert by_mat["7023258"]["Precio Contado"] == 1250000.0
        assert by_mat["7099999"]["Precio Cuotas"] == 500000.0
        assert len(saved_inv_dfs) == 1


class TestSupabaseQuotasRetryAndCircuit:
    def test_save_quotas_retries_then_succeeds(self, monkeypatch):
        monkeypatch.setattr(supabase_db, "_supabase_down_until", 0.0)
        monkeypatch.setattr(supabase_db._save_quotas_attempt.retry, "wait", wait_none())

        attempts = {"count": 0}
        mock_sb = MagicMock()

        def execute_side_effect():
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise ConnectionError("transient error")
            return MagicMock()

        mock_sb.table.return_value.upsert.return_value.execute.side_effect = execute_side_effect
        monkeypatch.setattr(supabase_db, "_sb", lambda: mock_sb)

        asyncio.run(supabase_db.save_quotas_to_db({"7023258": {"6": 200000}}))
        assert attempts["count"] == 3

    def test_get_quotas_raises_on_persistent_failure_and_trips_circuit(self, monkeypatch):
        monkeypatch.setattr(supabase_db, "_supabase_down_until", 0.0)
        monkeypatch.setattr(supabase_db._get_quotas_attempt.retry, "wait", wait_none())

        mock_sb = MagicMock()
        mock_sb.table.return_value.select.return_value.eq.return_value.execute.side_effect = TimeoutError("down")
        monkeypatch.setattr(supabase_db, "_sb", lambda: mock_sb)

        with pytest.raises(TimeoutError):
            asyncio.run(supabase_db.get_quotas_from_db())

        assert mock_sb.table.return_value.select.return_value.eq.return_value.execute.call_count == 3
        assert supabase_db._supabase_down_until > 0.0

    def test_open_circuit_breaker_raises_immediately_without_retries(self, monkeypatch):
        import time

        monkeypatch.setattr(supabase_db, "_supabase_down_until", time.monotonic() + 120.0)
        with pytest.raises(supabase_db.SupabaseUnavailableError):
            asyncio.run(supabase_db.get_quotas_from_db())
        with pytest.raises(supabase_db.SupabaseUnavailableError):
            asyncio.run(supabase_db.save_quotas_to_db({"7023258": {"6": 100}}))


class TestInventoryAndStartupQuotasFallback:
    def test_inventory_service_falls_back_to_supabase_when_quotas_missing(
        self, isolated_storage, monkeypatch
    ):
        cloud_quotas = {"7023258": {"6": 270480, "12": 142828}}

        async def fake_get_quotas():
            return cloud_quotas

        monkeypatch.setattr(supabase_db, "get_quotas_from_db", fake_get_quotas)

        df = pd.DataFrame(
            [
                {
                    "Material": "007023258",
                    "Subproducto": "PRT ACER",
                    "categoria": "PORTATIL",
                    "marca": "Acer",
                    "especificaciones": "8GB",
                    "CantDisponible": 5,
                    "Precio Cuotas": 1500000,
                }
            ]
        )

        context = asyncio.run(InventoryService.format_inventory_context(df))
        assert "6m: $270,480" in context
        assert json.loads(isolated_storage["quota_file"].read_text(encoding="utf-8")) == cloud_quotas

    def test_startup_event_syncs_quotas_atomically(self, isolated_storage, monkeypatch):
        import config

        monkeypatch.setattr(config, "STORAGE_DIR", str(isolated_storage["storage_dir"]))
        monkeypatch.setattr(config, "SPECS_MAPPING_FILE", str(isolated_storage["specs_map_file"]))
        monkeypatch.setattr(config, "KNOWLEDGE_FILE", str(isolated_storage["knowledge_file"]))
        monkeypatch.setattr(config, "QUOTA_MAPPING_FILE", str(isolated_storage["quota_file"]))

        fake_pool = MagicMock()
        fake_pool.providers = [MagicMock(name="mock")]
        monkeypatch.setattr(config, "get_ai_pool", lambda: fake_pool)

        async def noop_none(*_args, **_kwargs):
            return None

        async def fake_quotas():
            return {"7023258": {"6": 270480}}

        monkeypatch.setattr(supabase_db, "get_metadata_db", noop_none)
        monkeypatch.setattr(supabase_db, "get_specs_mapping_from_db", noop_none)
        monkeypatch.setattr(supabase_db, "get_knowledge_from_db", noop_none)
        monkeypatch.setattr(supabase_db, "get_inventory_from_db", noop_none)
        monkeypatch.setattr(supabase_db, "download_latest_inventory_pdf_from_supabase", noop_none)
        monkeypatch.setattr(supabase_db, "get_quotas_from_db", fake_quotas)

        asyncio.run(main.startup_event())
        assert json.loads(isolated_storage["quota_file"].read_text(encoding="utf-8")) == {
            "7023258": {"6": 270480}
        }


class TestAdminAuth:
    PROTECTED_CALLS = [
        ("GET", "/admin/verify", {}),
        ("POST", "/upload-quotas", {"files": {"file": ("cuotas.xlsx", b"bad", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}}),
        ("POST", "/process-quotas", {}),
        ("POST", "/update-knowledge", {"json": {"sku": "7023258", "tip_venta": "Tip"}}),
        ("POST", "/link-spec", {"json": {"material_id": "7023258", "filename": "demo.jpg"}}),
        ("POST", "/apply-auto-tips", {"json": {"category": "PORTATIL", "tip": "Buen equipo"}}),
        ("POST", "/upload-spec", {"files": {"file": ("demo.jpg", b"img", "image/jpeg")}}),
    ]

    def test_default_token_fallback_when_env_unset(self, client, monkeypatch):
        monkeypatch.delenv("CLEO_ADMIN_TOKEN", raising=False)
        assert client.get("/admin/verify", headers={"X-Admin-Token": "TEC123"}).status_code == 200
        assert client.get("/admin/verify", headers={"X-Admin-Token": "wrong"}).status_code == 403

    @pytest.mark.parametrize("method,path,kwargs", PROTECTED_CALLS)
    def test_missing_token_returns_401(self, client, monkeypatch, method, path, kwargs):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "top-secret")
        resp = client.request(method, path, **kwargs)
        assert resp.status_code == 401

    @pytest.mark.parametrize("method,path,kwargs", PROTECTED_CALLS)
    def test_wrong_token_returns_403(self, client, monkeypatch, method, path, kwargs):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "top-secret")
        resp = client.request(method, path, headers={"X-Admin-Token": "wrong"}, **kwargs)
        assert resp.status_code == 403

    def test_authorized_headers_succeed(self, client, isolated_storage, monkeypatch):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "top-secret")

        async def noop_save(*_args, **_kwargs):
            return None

        monkeypatch.setattr(knowledge_router, "save_knowledge_to_db", noop_save)

        assert client.get("/admin/verify", headers={"X-Admin-Token": "top-secret"}).status_code == 200
        assert (
            client.get("/admin/verify", headers={"Authorization": "Bearer top-secret"}).status_code
            == 200
        )

        resp = client.post(
            "/update-knowledge",
            headers={"Authorization": "Bearer top-secret"},
            json={"sku": "7023258", "tip_venta": "Excelente equipo"},
        )
        assert resp.status_code == 200


class TestSpecsPathTraversalAndCORS:
    @pytest.mark.parametrize(
        "bad_filename",
        [
            "../.env",
            "..\\.env",
            "..%2F.env",
            "sub/demo.jpg",
            "sub\\demo.jpg",
            "..demo.jpg",
            "evil.exe",
            "script.py",
            "file.txt",
        ],
    )
    def test_get_spec_rejects_traversal_and_bad_extensions(
        self, client, isolated_storage, bad_filename
    ):
        resp = client.get(f"/specs/{bad_filename}")
        assert resp.status_code in (400, 404)
        # Inputs that match the single-segment {filename} route must be rejected with 400
        if "/" not in bad_filename and "%2F" not in bad_filename.upper():
            assert resp.status_code == 400

        # Direct sanitizer check guarantees 400 for every vector even before URL routing
        with pytest.raises(specs_router.HTTPException) as exc_info:
            specs_router.sanitize_spec_filename(bad_filename)
        assert exc_info.value.status_code == 400

    @pytest.mark.parametrize("bad_filename", ["../.env", "..\\.env", "a/b.jpg", "payload.sh", "bad.txt"])
    def test_upload_and_link_spec_reject_traversal_and_bad_extensions(
        self, client, isolated_storage, monkeypatch, bad_filename
    ):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "top-secret")
        headers = {"X-Admin-Token": "top-secret"}

        upload_resp = client.post(
            "/upload-spec",
            headers=headers,
            files={"file": (bad_filename, b"data", "application/octet-stream")},
        )
        assert upload_resp.status_code == 400

        link_resp = client.post(
            "/link-spec",
            headers=headers,
            json={"material_id": "7023258", "filename": bad_filename},
        )
        assert link_resp.status_code == 400

    def test_valid_spec_upload_and_fetch(self, client, isolated_storage, monkeypatch):
        monkeypatch.setenv("CLEO_ADMIN_TOKEN", "top-secret")

        async def noop_upload(_path, _name):
            return None

        monkeypatch.setattr(specs_router, "upload_spec_to_supabase", noop_upload)

        upload_resp = client.post(
            "/upload-spec",
            headers={"X-Admin-Token": "top-secret"},
            files={"file": ("producto_test.webp", b"WEBPDATA", "image/webp")},
        )
        assert upload_resp.status_code == 200
        assert (isolated_storage["specs_dir"] / "producto_test.webp").exists()

        get_resp = client.get("/specs/producto_test.webp")
        assert get_resp.status_code == 200
        assert get_resp.content == b"WEBPDATA"

    def test_cors_never_combines_wildcard_with_credentials(self):
        cors_mw = [m for m in main.app.user_middleware if "CORSMiddleware" in str(m.cls)]
        assert len(cors_mw) == 1
        opts = cors_mw[0].kwargs
        if "*" in opts["allow_origins"]:
            assert opts["allow_credentials"] is False
        else:
            assert opts["allow_credentials"] is True
            assert "http://localhost:5173" in opts["allow_origins"]
