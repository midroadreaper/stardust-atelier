"""Stage 1A CPU unit tests: cost guardrails, model roster, security, Windows Colab CLI, Drive logic."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_studio.anima_workflow import build_anima_api_prompt, build_anima_app_mode_workflow
from ai_studio.colab_win import (
    ensure_state_store,
    parse_ccu_balance,
    parse_sessions_text,
    run_windows_cli_probe,
)
from ai_studio.config import APPROVED_MODEL_FAMILIES, BudgetPolicy, validate_model_family
from ai_studio.drive_api import evaluate_ownership_and_quota, summarize_quota_tb
from ai_studio.guard import (
    AccountLedger,
    GuardSnapshot,
    RuntimeState,
    admit_wake,
    evaluate_guard,
)
from ai_studio.security import redact_secrets, safe_resolve_under
from ai_studio.stage1b import load_profile
from ai_studio.vm_bootstrap import VM_BOOT_SCRIPT


def test_model_roster_strictly_enforced():
    for m in APPROVED_MODEL_FAMILIES:
        assert validate_model_family(m) == m
    for forbidden in ("minimax-h3-image", "noobai", "pony", "z-image", "wan", "ltx", "flux-klein"):
        with pytest.raises(ValueError):
            validate_model_family(forbidden)


def test_budget_policy_defaults_match_user_lock():
    p = BudgetPolicy()
    assert p.idle_timeout_min == 15
    assert p.max_session_hours == 2.0
    assert p.first_gpu_test_limit_min == 60
    assert p.daily_cu_budget == 15.0
    assert p.monthly_cu_budget == 150.0


def test_guard_idle_first_gpu_cap_and_archive_defer():
    policy = BudgetPolicy()
    t0 = 1_700_000_000.0

    # Normal ready within idle window -> keep running
    snap_ok = GuardSnapshot(
        now=t0 + 600,
        state=RuntimeState.READY,
        state_since=t0,
        session_started=t0,
        last_activity=t0 + 100,
        queue_busy=False,
        archiving_pending=False,
        extends_used=0,
        cu_today=1.0,
        cu_month=10.0,
        cu_balance=190.0,
        is_first_gpu_test=True,
    )
    assert evaluate_guard(policy, snap_ok).stop is False

    # 15 min idle while archive is still uploading -> defer stop until archive finishes
    snap_archive = GuardSnapshot(
        now=t0 + 16 * 60,
        state=RuntimeState.READY,
        state_since=t0,
        session_started=t0,
        last_activity=t0,
        queue_busy=False,
        archiving_pending=True,
        extends_used=0,
        cu_today=1.0,
        cu_month=10.0,
        cu_balance=190.0,
        is_first_gpu_test=True,
    )
    dec_defer = evaluate_guard(policy, snap_archive)
    assert dec_defer.stop is False
    assert dec_defer.defer_for_archive is True

    # Archive finished -> stop immediately
    snap_stop = GuardSnapshot(
        now=t0 + 16 * 60,
        state=RuntimeState.READY,
        state_since=t0,
        session_started=t0,
        last_activity=t0,
        queue_busy=False,
        archiving_pending=False,
        extends_used=0,
        cu_today=1.0,
        cu_month=10.0,
        cu_balance=190.0,
        is_first_gpu_test=True,
    )
    dec_stop = evaluate_guard(policy, snap_stop)
    assert dec_stop.stop is True
    assert dec_stop.reason == "idle_timeout"

    # First GPU test 60-min hard cap
    snap_cap = GuardSnapshot(
        now=t0 + 61 * 60,
        state=RuntimeState.READY,
        state_since=t0,
        session_started=t0,
        last_activity=t0 + 60 * 60,
        queue_busy=True,
        archiving_pending=False,
        extends_used=0,
        cu_today=2.0,
        cu_month=10.0,
        cu_balance=190.0,
        is_first_gpu_test=True,
    )
    dec_cap = evaluate_guard(policy, snap_cap)
    assert dec_cap.stop is True
    assert dec_cap.reason == "first_gpu_test_limit"


def test_admit_wake_and_per_account_ledger(tmp_path: Path):
    policy = BudgetPolicy()
    assert admit_wake(policy, cu_today=14.9, cu_month=100.0, cu_balance=50.0) == (True, "")
    assert admit_wake(policy, cu_today=15.0, cu_month=100.0, cu_balance=50.0) == (False, "daily_budget_exceeded")
    assert admit_wake(policy, cu_today=1.0, cu_month=150.0, cu_balance=50.0) == (False, "monthly_budget_exceeded")
    assert admit_wake(policy, cu_today=1.0, cu_month=10.0, cu_balance=4.9) == (False, "low_cu_balance")

    led_a = AccountLedger.load("main@example.com", tmp_path / "main.json")
    led_a.balance = 200.0
    led_a.add(1.54, when=1_700_000_000.0)
    led_a.save()

    reloaded = AccountLedger.load("main@example.com", tmp_path / "main.json")
    assert reloaded.balance == pytest.approx(198.46)
    assert reloaded.today(1_700_000_000.0) == pytest.approx(1.54)


def test_path_traversal_blocked_and_secret_redaction(tmp_path: Path):
    wf_dir = tmp_path / "workflows"
    wf_dir.mkdir()
    ok_path = safe_resolve_under(wf_dir, "anima/t2i.json")
    assert ok_path == (wf_dir / "anima" / "t2i.json").resolve()

    for bad in ("../.cf_token", "../../etc/passwd", "/etc/passwd", "C:\\Windows\\win.ini", "a/../../b", ""):
        with pytest.raises(ValueError):
            safe_resolve_under(wf_dir, bad)

    scrubbed = redact_secrets("Authorization: Bearer ya29.a0AfB_secret_token_1234567890 hf_abcdefghijklmnop12345")
    assert "ya29." not in scrubbed
    assert "hf_" not in scrubbed


def test_colab_cli_parsers_and_native_windows_probe(tmp_path: Path):
    assert parse_ccu_balance('{"currentBalance": 192.81}') == pytest.approx(192.81)
    assert parse_ccu_balance("Remaining Compute Units: 200.00") == pytest.approx(200.0)
    rows = parse_sessions_text("[anima] m-s-abc123 | Hardware: L4 | Shape: Standard | Variant: GPU")
    assert len(rows) == 1
    assert rows[0]["name"] == "anima"
    assert rows[0]["hardware"] == "L4"

    store = ensure_state_store(tmp_path / "fresh" / "sub" / "sessions.json")
    assert isinstance(store.list(), dict)

    probe = run_windows_cli_probe(tmp_path / "probe")
    failed = [r for r in probe if not r.ok]
    assert not failed, f"Windows CLI probe failures: {failed}"


def test_drive_quota_and_ownership_evaluation():
    about = {
        "user": {"displayName": "Main", "emailAddress": "main@gmail.com"},
        "storageQuota": {"limit": str(5 * 1024**4), "usage": str(100 * 1024**3)},
    }
    q = summarize_quota_tb(about)
    assert q["is_5tb_tier"] is True
    assert q["limit_tb"] == pytest.approx(5.0)

    main_file = {
        "id": "f1",
        "name": "probe_main_api.json",
        "size": "256",
        "quotaBytesUsed": "256",
        "owners": [{"emailAddress": "main@gmail.com", "me": True}],
        "sha256Checksum": "abc",
    }
    res_main = evaluate_ownership_and_quota(main_file, "main@gmail.com")
    assert res_main["owned_by_main"] is True
    assert res_main["quota_charged_to_main"] is True

    sub_file = {
        "id": "f2",
        "name": "probe_sub_mount.txt",
        "size": "512",
        "quotaBytesUsed": "512",
        "owners": [{"emailAddress": "second@gmail.com", "me": False}],
    }
    res_sub = evaluate_ownership_and_quota(sub_file, "main@gmail.com")
    assert res_sub["owned_by_main"] is False
    assert res_sub["quota_charged_to_main"] is False


def test_anima_profile_and_vm_bootstrap_syntax():
    prof = load_profile("anima")
    assert prof["family"] == "anima"
    assert prof["accelerator"] == "L4"
    assert len(prof["models"]) == 4
    for m in prof["models"]:
        assert m["filename"].endswith(".safetensors")
        assert len(m["sha256"]) == 64
        assert m["size_bytes"] > 0

    # Ensure uploaded VM script parses cleanly as valid Python 3
    compile(VM_BOOT_SCRIPT, "ai_studio_boot.py", "exec")


def test_anima_api_and_app_mode_invariants():
    api_turbo = build_anima_api_prompt(prompt="1girl, starry sky", preset="turbo", seed=42)
    assert api_turbo["1"]["inputs"]["unet_name"] == "anima-turbo-v1.2b.safetensors"
    assert api_turbo["2"]["inputs"]["type"] == "stable_diffusion"
    assert api_turbo["7"]["inputs"]["steps"] == 10
    assert api_turbo["7"]["inputs"]["cfg"] == 1.0

    api_lora = build_anima_api_prompt(prompt="1girl", preset="aesthetic", lora_name="anima/char.safetensors")
    assert "10" in api_lora and api_lora["7"]["inputs"]["model"] == ["10", 0]

    app_wf = build_anima_app_mode_workflow()
    assert app_wf["extra"]["linearMode"] is True
    assert len(app_wf["extra"]["linearData"]["inputs"]) >= 8
    assert app_wf["extra"]["linearData"]["outputs"] == [9]
    # Critical ComfyUI App Mode invariant: NEVER serialize a `widgets` key on nodes
    for node in app_wf["nodes"]:
        assert "widgets" not in node, f"Node {node['id']} violates App Mode invariant"

