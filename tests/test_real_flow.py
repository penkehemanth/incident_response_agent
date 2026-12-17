"""Automated integration tests for IncidentIQ Real live monitor, allowlist executor, and verification."""

import asyncio
from pathlib import Path
from fastapi.testclient import TestClient

from backend import config as config_mod
from backend.database import init_db
from backend.main import create_app
from backend.schemas import ApprovalRequest, ExecuteActionRequest, TargetCreateRequest, VerifyOutcomeRequest
from execution.real_executor import execute_real_remediation, process_approval, verify_real_remediation
from monitor.watcher import check_target_and_ingest, register_target


def test_real_target_monitor_allowlist_and_live_probe(tmp_path, monkeypatch):
    """Test real target registration, log reading, allowlist blocking, and HTTP verification."""
    db_file = tmp_path / "real_test.db"
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_file))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("HINDSIGHT_API_KEY", "")
    config_mod.get_settings.cache_clear()

    app = create_app(start_background_monitor=False)
    with TestClient(app) as client:
        # Health & default TGT-001 check
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["mode"] == "REAL_WORLD_MONITOR"

        t_list = client.get("/api/targets")
        assert t_list.status_code == 200
        assert any(t["id"] == "TGT-001" for t in t_list.json()["targets"])

        # Reject invalid/outside-allowlist log path
        bad_target = client.post(
            "/api/targets",
            json={
                "name": "Evil path",
                "service": "Test",
                "health_url": "http://127.0.0.1:9001/health",
                "log_file_path": "C:/Windows/System32/drivers/etc/hosts",
            },
        )
        assert bad_target.status_code == 400

        # Probing unreachable local port auto-creates & investigates real incident
        dead = client.post(
            "/api/targets",
            json={
                "target_id": "TGT-DEAD",
                "name": "Unreachable Port Test",
                "service": "Dead API",
                "health_url": "http://127.0.0.1:59999/health",
            },
        )
        assert dead.status_code == 200

        chk = client.post("/api/targets/TGT-DEAD/check")
        assert chk.status_code == 200
        chk_body = chk.json()
        assert chk_body["probe"]["status"] == "DOWN"
        inc_id = chk_body["incident_created"]
        assert inc_id is not None

        # Deduplication: second check on same down target does not spam duplicate incident
        chk2 = client.post("/api/targets/TGT-DEAD/check")
        assert chk2.status_code == 200
        assert chk2.json()["incident_created"] is None
        assert chk2.json()["existing_open_incident"] == inc_id

        # Inspect created incident & remediations
        inc = client.get(f"/api/incidents/{inc_id}").json()
        rem_id = inc["remediations"][0]["id"]

        # Unapproved execution MUST return 403
        unauth = client.post(f"/api/incidents/{inc_id}/execute", json={"remediation_id": rem_id, "actor": "SRE"})
        assert unauth.status_code == 403

        # Approve, but attempt non-allowlisted webhook host -> MUST return 403!
        app_res = client.post(
            f"/api/incidents/{inc_id}/approve",
            json={"remediation_id": rem_id, "decision": "APPROVE", "actor": "SRE"},
        )
        assert app_res.status_code == 200

        evil_hook = client.post(
            f"/api/incidents/{inc_id}/execute",
            json={
                "remediation_id": rem_id,
                "actor": "SRE",
                "custom_webhook_url": "https://evil.example.com/reboot",
            },
        )
        assert evil_hook.status_code == 403

        # Execute valid allowlisted action (diagnostic probe) -> verify fails since port 59999 is still dead
        ok_exec = client.post(
            f"/api/incidents/{inc_id}/execute",
            json={"remediation_id": rem_id, "actor": "SRE"},
        )
        assert ok_exec.status_code == 200
        assert ok_exec.json()["remediation"]["status"] == "Executed"

        ver = client.post(
            f"/api/incidents/{inc_id}/verify",
            json={"remediation_id": rem_id, "actor": "SRE"},
        )
        assert ver.status_code == 200
        assert ver.json()["remediation"]["status"] == "Failed"
        assert ver.json()["remediation"]["verification_result"]["passed"] is False

    config_mod.get_settings.cache_clear()


def test_live_sample_target_fault_and_heal_cycle(tmp_path, monkeypatch):
    """End-to-end test against a real running local sample_target_app HTTP server."""
    import threading
    import time
    import socket
    import uvicorn
    from sample_target_app.app import app as target_app, STATE

    # Find an unused port cleanly
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = uvicorn.Server(uvicorn.Config(target_app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    time.sleep(1.0)

    db_file = str(tmp_path / "live_cycle.db")
    monkeypatch.setenv("SQLITE_DB_PATH", db_file)
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("HINDSIGHT_API_KEY", "")
    monkeypatch.setenv("TARGET_SERVICE_URL", f"http://127.0.0.1:{port}")
    config_mod.get_settings.cache_clear()
    init_db(db_file)

    try:
        import httpx

        # 1. Trigger REAL fault on live sample target (db_pool -> HTTP 503)
        r = httpx.post(f"http://127.0.0.1:{port}/chaos/db-pool-exhaust", timeout=5.0)
        assert r.status_code == 200

        async def run_live():
            cfg = config_mod.get_settings()
            register_target(
                TargetCreateRequest(
                    target_id="TGT-LIVE",
                    name="Live Test Target",
                    service="Payment API",
                    health_url=f"http://127.0.0.1:{port}/health",
                    log_file_path="logs/target_service.log",
                    remediation_map={"simulate_db_pool_tuning": f"http://127.0.0.1:{port}/admin/reset-db-pool"},
                ),
                db_path=db_file,
                settings=cfg,
            )

            # 2. Concurrent probes on same target MUST serialize and create ONLY ONE incident
            r1, r2 = await asyncio.gather(
                check_target_and_ingest("TGT-LIVE", auto_investigate=True, db_path=db_file, settings=cfg),
                check_target_and_ingest("TGT-LIVE", auto_investigate=True, db_path=db_file, settings=cfg),
            )
            created_ids = [x["incident_created"] for x in (r1, r2) if x["incident_created"]]
            existing_ids = [x["existing_open_incident"] for x in (r1, r2) if x["existing_open_incident"]]
            assert len(created_ids) == 1
            assert len(existing_ids) == 1
            assert r1["probe"]["http_code"] == 503
            inc_id = created_ids[0]

            from backend.database import get_connection
            with get_connection(db_file) as conn:
                rem = conn.execute(
                    "SELECT id FROM remediations WHERE incident_id = ? AND simulation_key = 'simulate_db_pool_tuning'",
                    (inc_id,),
                ).fetchone()
            assert rem is not None
            rem_id = rem["id"]

            # 3. Approve -> Execute real HTTP POST /admin/reset-db-pool -> Verify live HTTP 200!
            process_approval(inc_id, ApprovalRequest(remediation_id=rem_id, decision="APPROVE", actor="SRE"), db_path=db_file)
            ex = await execute_real_remediation(inc_id, ExecuteActionRequest(remediation_id=rem_id, actor="SRE"), db_path=db_file, settings=cfg)
            assert ex.simulation_result["webhook_response"]["healed"] is True
            assert ex.simulation_result["post_metrics"]["http_code"] == 200

            ver = await verify_real_remediation(inc_id, VerifyOutcomeRequest(remediation_id=rem_id, actor="SRE"), db_path=db_file)
            assert ver.status == "Verified"
            assert ver.verification_result["passed"] is True
            assert ver.verification_result["live_probe"]["http_code"] == 200

        asyncio.run(run_live())
    finally:
        STATE["fault"] = None
        server.should_exit = True
        thread.join(timeout=3.0)
        config_mod.get_settings.cache_clear()
