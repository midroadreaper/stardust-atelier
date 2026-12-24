"""Regression tests for open-source readiness, privacy guarantees, and safe Drive/stop behavior."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

from ai_studio.controller import stop_studio
from ai_studio.drive_sync import resolve_drive_root_id
from ai_studio.vm_bootstrap import VM_BOOT_SCRIPT, VM_KIT_INIT_SCRIPT


class _FakeDrive:
    def __init__(self, found):
        self._found = found
        self.created = []

    def find_folder(self, name, parent_id=None):
        return list(self._found)

    def ensure_folder(self, name, parent_id):
        rec = {"id": f"created_{name}_{parent_id}", "name": name, "ownedByMe": True}
        self.created.append(rec)
        return rec


def test_resolve_drive_root_never_adopts_third_party_shared_folder(monkeypatch) -> None:
    monkeypatch.delenv("AI_STUDIO_DRIVE_ROOT_ID", raising=False)
    fake = _FakeDrive([{"id": "stranger_shared_id", "name": "AI-Studio", "ownedByMe": False}])
    rid = resolve_drive_root_id(fake, "")
    assert rid == "created_AI-Studio_root"
    assert len(fake.created) == 1


def test_resolve_drive_root_prefers_owned_or_explicit(monkeypatch) -> None:
    monkeypatch.delenv("AI_STUDIO_DRIVE_ROOT_ID", raising=False)
    fake = _FakeDrive([
        {"id": "stranger_shared_id", "name": "AI-Studio", "ownedByMe": False},
        {"id": "my_owned_id", "name": "AI-Studio", "ownedByMe": True},
    ])
    assert resolve_drive_root_id(fake, "") == "my_owned_id"
    assert resolve_drive_root_id(fake, "explicit_id") == "explicit_id"


def test_stop_studio_does_not_confirm_burn_zero_or_charge_ledger_when_sessions_query_fails(tmp_path: Path) -> None:
    state_dir = tmp_path / "data" / "state"
    state_dir.mkdir(parents=True)
    active = state_dir / "active_session.json"
    active.write_text('{"session_name": "ai-studio-anima", "cu_before": 105.0}', encoding="utf-8")

    def _fake_colab(root, *args, **kwargs):
        if args and args[0] == "sessions":
            return subprocess.CompletedProcess(["colab", *args], returncode=1, stdout="", stderr="network error")
        return subprocess.CompletedProcess(["colab", *args], returncode=0, stdout="Current balance: 100.00 compute units\n", stderr="")

    with patch("ai_studio.controller.run_colab_cmd", side_effect=_fake_colab):
        res = stop_studio(session_name="ai-studio-anima", clean_orphans=False, root=tmp_path)

    assert res["sessions_query_ok"] is False
    assert res["burn_rate_zero_confirmed"] is False
    assert res["ok"] is False
    assert active.exists()
    assert not (state_dir / "ledger_main.json").exists()


def test_cli_status_reports_unknown_when_sessions_query_fails(capsys) -> None:
    from ai_studio.cli import main

    fake_status = {
        "active": False,
        "sessions_query_ok": False,
        "cu_balance": 100.0,
        "cu_today_logged": 0.0,
        "cu_month_logged": 0.0,
        "estimated_burn_zero": False,
        "live_sessions": [],
        "orphans": [],
        "saved_session": None,
        "local_tunnel_reachable": False,
    }
    with patch("ai_studio.cli.get_studio_status", return_value=fake_status):
        rc = main(["status"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "状态未知" in out
    assert "燃速 0.00/hr" not in out


def test_privacy_mode_and_cross_session_cards_guards_in_vm_scripts() -> None:
    assert "privacy_mode_no_drive_write" in VM_KIT_INIT_SCRIPT
    assert "name = 'user_lora_cards.json'" in VM_KIT_INIT_SCRIPT
    assert "name = 'user_lora_cards.json'" in VM_BOOT_SCRIPT
