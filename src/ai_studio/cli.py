"""Cross-platform CLI entrypoint for AI Studio (native Windows 11 + Linux/Dot cloud computer)."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from . import __version__
from .colab_win import format_probe_report, run_windows_cli_probe, run_windows_ssh_e2e_probe
from .config import default_secrets_dir, project_root
from .controller import (
    cleanup_orphan_runtimes,
    get_studio_status,
    run_desktop_session,
    run_mobile_quick_tunnel_cpu_probe,
    run_mobile_tailscale_cpu_probe,
    start_studio,
    stop_studio,
)
from .drive_api import authorize_desktop_oauth, run_main_account_small_file_probe
from .stage1b import run_stage1b_anima_mvp
from .studio_web.preview_server import run_preview_server
from .tailscale_cfg import save_tailscale_authkey, tailscale_status_summary


def _print_output(data: dict, as_json: bool, summary_lines: list[str] | None = None) -> None:
    if as_json or not summary_lines:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        for line in summary_lines:
            print(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ai-studio", description="AI Studio control CLI")
    parser.add_argument("--version", action="version", version=f"ai-studio {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # --- Stage 2 Daily Control Plane ---
    p_start = sub.add_parser("start", help="Start AI Studio on Colab, mount /studio/, and open encrypted SSH tunnel")
    p_start.add_argument("--profile", default="anima", help="Approved model family (default: anima)")
    p_start.add_argument("--gpu", default="L4", help="Accelerator tier (default: L4)")
    p_start.add_argument("--high-mem", action="store_true", help="Request High-RAM shape (e.g. T4/A100 High-RAM)")
    p_start.add_argument("--port", type=int, default=8188, help="Local forwarded port (default: 8188)")
    p_start.add_argument("--session", default="ai-studio-anima", help="Colab session name")
    p_start.add_argument("--no-clean-orphans", action="store_true", help="Skip cleaning [?] orphan runtimes before start")
    p_start.add_argument("--no-archive", action="store_true", help="Start in Privacy Mode (auto-archive to Drive OFF)")
    p_start.add_argument("--no-tunnel", action="store_true", help="Skip local OpenSSH tunnel (headless/cloud control mode)")
    p_start.add_argument("--mobile", action="store_true", help="Enable mobile HTTPS access (default: zero-account auth-gated Quick Tunnel, compatible with iOS Shadowrocket)")
    p_start.add_argument("--mobile-mode", choices=["quick", "tailscale"], default="quick", help="Mobile transport: quick (default, no VPN conflict) or tailscale")
    p_start.add_argument("--ts-hostname", default="ai-studio-gpu", help="Tailscale ephemeral hostname (when --mobile-mode tailscale)")
    p_start.add_argument("--open", action="store_true", help="Open http://127.0.0.1:<port>/studio/ in default browser")
    p_start.add_argument("--json", action="store_true", help="Output machine-readable JSON (for ChatGPT Dot / automation)")

    p_status = sub.add_parser("status", help="Show active AI Studio session, CU balance, tunnel status, and orphans")
    p_status.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    p_stop = sub.add_parser("stop", help="Safely flush Drive archive, close SSH tunnel, and release Colab GPU")
    p_stop.add_argument("--session", default=None, help="Specific session name or endpoint to stop")
    p_stop.add_argument("--all", action="store_true", help="Stop every active runtime on this Colab account")
    p_stop.add_argument("--no-orphans", action="store_true", help="Do not clean [?] unregistered orphan runtimes")
    p_stop.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    p_orph = sub.add_parser("clean-orphans", help="Detect and release unregistered [?] Colab orphan runtimes (prevent HTTP 412)")
    p_orph.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    p_desk = sub.add_parser("desktop", help="Launch AI Studio with foreground auto-reconnect OpenSSH tunnel & safe Ctrl+C stop")
    p_desk.add_argument("--profile", default="anima", help="Approved model family (default: anima)")
    p_desk.add_argument("--gpu", default="L4", help="Accelerator tier (default: L4)")
    p_desk.add_argument("--high-mem", action="store_true", help="Request High-RAM shape (e.g. T4/A100 High-RAM)")
    p_desk.add_argument("--port", type=int, default=8188, help="Local forwarded port (default: 8188)")
    p_desk.add_argument("--session", default="ai-studio-anima", help="Colab session name")
    p_desk.add_argument("--no-archive", action="store_true", help="Start in Privacy Mode (auto-archive OFF)")
    p_desk.add_argument("--mobile", action="store_true", help="Also enable mobile HTTPS URL (default: Quick Tunnel + 192-bit auth gate)")
    p_desk.add_argument("--mobile-mode", choices=["quick", "tailscale"], default="quick", help="Mobile transport: quick (default) or tailscale")

    p_ts = sub.add_parser("ts-setup", help="Save or inspect private Tailscale Reusable+Ephemeral Auth Key (stored in gitignored secrets/)")
    p_ts.add_argument("--key", default="", help="Tailscale Auth Key starting with tskey-auth-...")
    p_ts.add_argument("--status", action="store_true", help="Show masked Tailscale Auth Key status")

    p_pm = sub.add_parser("probe-mobile", help="Empirically verify mobile HTTPS access on a cheap CPU runtime (<0.01 CU)")
    p_pm.add_argument("--mode", choices=["quick", "tailscale"], default="quick", help="Probe mode: quick (Plan B, default) or tailscale (Plan A)")
    p_pm.add_argument("--hold", type=int, default=0, help="Seconds to keep probe page live for phone browser test")
    p_pm.add_argument("--hostname", default="ai-studio-probe", help="Ephemeral Tailscale hostname (tailscale mode only)")

    p_prev = sub.add_parser("preview-studio", help="Run a zero-GPU local preview of the /studio/ unified workbench")
    p_prev.add_argument("--port", type=int, default=8199, help="Local preview port (default: 8199)")

    # --- Diagnostics & Stage 1 Utilities ---
    sub.add_parser("probe-win", help="Empirically test native Windows google-colab-cli & OpenSSH compatibility")
    sub.add_parser("probe-ssh", help="End-to-end native Windows colab CLI + OpenSSH tunnel probe on a CPU runtime")

    p_1b = sub.add_parser("run-stage1b", help="Run Stage 1B Anima L4 MVP closed loop and release GPU")
    p_1b.add_argument("--gpu", default="L4", help="Accelerator tier (default: L4)")
    p_1b.add_argument("--port", type=int, default=8188, help="Local forwarded ComfyUI port")
    p_1b.add_argument("--save-dir", type=Path, default=None, help="Optional local folder to copy generated test images")

    p_auth = sub.add_parser("drive-auth", help="Authorize the 5TB main Google account for Drive API (PKCE OAuth)")
    p_auth.add_argument("--client", required=True, type=Path, help="Path to Google Cloud Desktop OAuth client JSON")
    p_auth.add_argument(
        "--out",
        type=Path,
        default=default_secrets_dir() / "gdrive_main_oauth.json",
        help="Output path for private OAuth token JSON (gitignored)",
    )
    p_auth.add_argument("--no-browser", action="store_true", help="Print OAuth URL without auto-opening browser")

    p_ver = sub.add_parser(
        "drive-verify",
        help="Run Stage 1A small-file verification on AI-Studio folder (permissions, ownership, quota)",
    )
    p_ver.add_argument(
        "--token",
        type=Path,
        default=default_secrets_dir() / "gdrive_main_oauth.json",
        help="Path to main-account Drive OAuth token JSON",
    )
    p_ver.add_argument("--folder", default="AI-Studio", help="Root folder name in main Google Drive")
    p_ver.add_argument("--cleanup", action="store_true", help="Delete the tiny probe file immediately after verifying")

    args = parser.parse_args(argv)

    if args.cmd == "start":
        res = start_studio(
            profile_id=args.profile,
            accelerator=args.gpu,
            high_mem=args.high_mem,
            local_port=args.port,
            session_name=args.session,
            clean_orphans=not args.no_clean_orphans,
            auto_archive_drive=not args.no_archive,
            open_browser=args.open,
            open_tunnel=not args.no_tunnel,
            enable_mobile=args.mobile,
            mobile_mode=args.mobile_mode,
            ts_hostname=args.ts_hostname,
        )
        lines = [
            f"[AI Studio] 已就绪！模型={res.get('profile_id')} GPU={res.get('hardware', {}).get('gpu_name', res.get('accelerator'))}",
            f"  电脑工作台 (新手推荐): {res.get('studio_url') or '(无本地隧道)'}",
            f"  手机一键直达链接 (已加 192 位强口令锁): {res.get('mobile_entry_url') or '(未开启 --mobile)'}",
            f"  ComfyUI 原生界面 (App Mode): {res.get('comfy_url') or res.get('mobile_comfy_url') or '(无)'}",
            f"  隐私归档模式: {'自动归档至 5TB Drive' if res.get('auto_archive_drive') else '隐私模式（不存云盘）'}",
            "  用完请执行 `ai-studio stop` 或在网页右上角点击「安全停机释放 GPU」。",
        ]
        _print_output(res, args.json, lines)
        return 0 if res.get("ok") else 1

    if args.cmd == "status":
        res = get_studio_status()
        if not res.get("sessions_query_ok", True):
            run_state_label = "状态未知（Colab 会话查询失败，请勿误判燃速归零）"
        elif res["active"]:
            run_state_label = "运行中"
        else:
            run_state_label = "已停机（燃速 0.00/hr）"
        lines = [
            f"[AI Studio] 运行状态: {run_state_label}",
            f"  剩余算力: {res.get('cu_balance')} CU | 今日记录: {res.get('cu_today_logged')} CU | 本月记录: {res.get('cu_month_logged')} CU",
            f"  活跃实例数: {len(res.get('live_sessions') or [])} | 未登记孤儿 [?]: {len(res.get('orphans') or [])}",
        ]
        if res.get("saved_session"):
            s = res["saved_session"]
            lines.append(
                f"  本地入口: {s.get('studio_url')} (隧道连通={res.get('local_tunnel_reachable')}, 已运行 {res.get('elapsed_min')} 分钟)"
            )
        _print_output(res, args.json, lines)
        return 0

    if args.cmd == "stop":
        res = stop_studio(
            session_name=args.session,
            stop_all=args.all,
            clean_orphans=not args.no_orphans,
        )
        lines = [
            f"[AI Studio] 停机完成: {'燃速已归零 (0.00/hr)' if res['burn_rate_zero_confirmed'] else '仍有残留实例，请检查'}",
            f"  已释放实例: {res.get('stopped') or ['(无活跃实例)']}",
            f"  剩余算力: {res.get('cu_after')} CU | 本次实测消耗: {res.get('cu_spent_measured')} CU",
        ]
        _print_output(res, args.json, lines)
        return 0 if res.get("ok") else 1

    if args.cmd == "clean-orphans":
        res = cleanup_orphan_runtimes(project_root())
        _print_output(res, args.json)
        return 0 if not res.get("errors") else 1

    if args.cmd == "desktop":
        res = run_desktop_session(
            profile_id=args.profile,
            accelerator=args.gpu,
            high_mem=args.high_mem,
            local_port=args.port,
            session_name=args.session,
            auto_archive_drive=not args.no_archive,
            enable_mobile=args.mobile,
            mobile_mode=args.mobile_mode,
        )
        return 0 if res.get("ok") else 1

    if args.cmd == "ts-setup":
        if args.status or not args.key:
            info = tailscale_status_summary()
            print(json.dumps(info, indent=2, ensure_ascii=False))
            return 0
        saved = save_tailscale_authkey(args.key)
        print(json.dumps(saved, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "probe-mobile":
        if args.mode == "tailscale":
            res = run_mobile_tailscale_cpu_probe(hold_seconds=args.hold, hostname=args.hostname)
            ok = bool(res.get("tailscale", {}).get("enabled"))
        else:
            res = run_mobile_quick_tunnel_cpu_probe(hold_seconds=args.hold)
            ok = res.get("unauth_http_status") == 401 and res.get("auth_http_status") == 200 and bool(res.get("auth_html_ok"))
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if ok else 1

    if args.cmd == "preview-studio":
        run_preview_server(port=args.port)
        return 0

    if args.cmd == "probe-win":
        with tempfile.TemporaryDirectory(prefix="ai_studio_probe_") as td:
            results = run_windows_cli_probe(Path(td))
            print(format_probe_report(results))
            return 0 if all(r.ok for r in results) else 1

    if args.cmd == "probe-ssh":
        report = run_windows_ssh_e2e_probe(root_dir=project_root())
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report.get("win_openssh_tunnel", {}).get("ok") else 1

    if args.cmd == "run-stage1b":
        report = run_stage1b_anima_mvp(
            accelerator=args.gpu,
            local_port=args.port,
            save_local_dir=args.save_dir,
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if len(report.get("generations") or []) >= 2 else 1

    if args.cmd == "drive-auth":
        out = authorize_desktop_oauth(args.client, args.out, open_browser=not args.no_browser)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "drive-verify":
        report = run_main_account_small_file_probe(args.token, root_folder_name=args.folder, cleanup=args.cleanup)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
