"""Native Windows & cross-platform compatibility adapter for google-colab-cli.

Key Windows mitigation:
Upstream `google-colab-cli`'s `_LockedFileStore.__init__` initializes `filelock.ReadWriteLock`
before creating the parent directory, which raises FileNotFoundError on fresh Windows profiles.
We wrap StateStore construction with `ensure_state_store()` and provide empirical self-tests
to verify real CLI and SDK behavior on native Windows (without WSL2 or Docker).
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def ensure_state_store(sessions_path: Path):
    """Create parent directory before constructing google-colab-cli StateStore."""
    from colab_cli.state import StateStore

    sessions_path.parent.mkdir(parents=True, exist_ok=True)
    return StateStore(str(sessions_path))


def default_colab_cli_config_dir() -> Path:
    return Path.home() / ".config" / "colab-cli"


def parse_ccu_balance(text: str) -> float | None:
    """Parse remaining CU balance from `colab usage` output (JSON or human text)."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    try:
        data = json.loads(stripped)
        if isinstance(data, dict):
            for key in ("currentBalance", "balance", "remaining", "ccu"):
                if key in data and data[key] is not None:
                    return float(data[key])
    except (ValueError, TypeError):
        pass
    m = re.search(r"(?:balance|remaining|compute units?)[^0-9]*([0-9]+(?:\.[0-9]+)?)", stripped, re.I)
    return float(m.group(1)) if m else None


def parse_sessions_text(text: str) -> list[dict[str, str]]:
    """Parse `colab sessions` lines into structured session records."""
    rows: list[dict[str, str]] = []
    for line in (text or "").splitlines():
        if " | " not in line:
            continue
        m = re.match(r"^\s*\[([^\]]+)\]\s+(.+)$", line)
        if not m:
            continue
        name = m.group(1).strip()
        parts = [p.strip() for p in m.group(2).split("|")]
        entry: dict[str, str] = {"name": name, "endpoint": parts[0] if parts else ""}
        for seg in parts[1:]:
            if ":" in seg:
                k, v = seg.split(":", 1)
                entry[k.strip().lower()] = v.strip()
        rows.append(entry)
    return rows


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def run_windows_cli_probe(temp_dir: Path) -> list[CheckResult]:
    """Empirically verify native Windows compatibility of google-colab-cli and OpenSSH.

    Zero cloud API calls or GPU allocations are made by this probe.
    """
    results: list[CheckResult] = []
    results.append(
        CheckResult(
            name="platform_python",
            ok=sys.version_info >= (3, 12),
            detail=f"{platform.system()} {platform.release()} | Python {platform.python_version()}",
        )
    )

    colab_bin = shutil.which("colab")
    if not colab_bin:
        candidate = Path(sys.executable).parent / ("colab.exe" if os.name == "nt" else "colab")
        if candidate.is_file():
            colab_bin = str(candidate)
    if colab_bin:
        proc = subprocess.run([colab_bin, "--help"], capture_output=True, text=True, timeout=20)
        ok = proc.returncode == 0 and ("sessions" in proc.stdout.lower() or "new" in proc.stdout.lower())
        results.append(
            CheckResult(
                name="colab_cli_help",
                ok=ok,
                detail=f"bin={colab_bin}, rc={proc.returncode}",
            )
        )
        proc_ssh = subprocess.run([colab_bin, "ssh", "--help"], capture_output=True, text=True, timeout=20)
        ok_ssh = proc_ssh.returncode == 0 and "--proxy-mode" in proc_ssh.stdout
        results.append(
            CheckResult(
                name="colab_cli_ssh_proxy_mode",
                ok=ok_ssh,
                detail=f"rc={proc_ssh.returncode}, proxy_mode={'--proxy-mode' in proc_ssh.stdout}",
            )
        )
    else:
        results.append(CheckResult(name="colab_cli_help", ok=False, detail="colab executable not found"))

    try:
        from colab_cli.state import StateStore

        missing_parent = temp_dir / "nested_uncreated" / "sessions.json"
        if missing_parent.parent.exists():
            shutil.rmtree(missing_parent.parent)
        upstream_bug_reproduced = False
        try:
            StateStore(str(missing_parent))
        except FileNotFoundError:
            upstream_bug_reproduced = True
        except Exception as exc:
            upstream_bug_reproduced = "no such file" in str(exc).lower()

        fixed_store = ensure_state_store(temp_dir / "nested_fixed" / "sessions.json")
        listed = fixed_store.list()
        results.append(
            CheckResult(
                name="windows_statestore_adapter",
                ok=isinstance(listed, dict),
                detail=(
                    f"upstream_missing_dir_bug_reproduced={upstream_bug_reproduced}, "
                    f"ensure_state_store_ok=True, entries={len(listed)}"
                ),
            )
        )
    except Exception as exc:
        results.append(CheckResult(name="windows_statestore_adapter", ok=False, detail=repr(exc)))

    try:
        import keyring

        backend = keyring.get_keyring()
        bname = type(backend).__name__
        ok_kr = "Null" not in bname and "Fail" not in bname
        results.append(CheckResult(name="os_keyring_backend", ok=ok_kr, detail=bname))
    except Exception as exc:
        results.append(CheckResult(name="os_keyring_backend", ok=False, detail=repr(exc)))

    ssh_bin = shutil.which("ssh")
    keygen_bin = shutil.which("ssh-keygen")
    if ssh_bin and keygen_bin:
        p = subprocess.run([ssh_bin, "-V"], capture_output=True, text=True, timeout=10)
        ver = (p.stderr or p.stdout).strip()
        results.append(CheckResult(name="windows_openssh", ok=True, detail=f"{ssh_bin} | {ver}"))
    else:
        results.append(
            CheckResult(
                name="windows_openssh",
                ok=False,
                detail=f"ssh={ssh_bin}, ssh-keygen={keygen_bin}",
            )
        )

    try:
        from colab_cli.client import Accelerator, Client, Prod, Shape
        from colab_cli.runtime import ColabRuntime

        results.append(
            CheckResult(
                name="colab_cli_sdk_import",
                ok=all([Accelerator, Client, Prod, Shape, ColabRuntime]),
                detail="google-colab-cli core SDK imported cleanly on native Windows",
            )
        )
    except Exception as exc:
        results.append(CheckResult(name="colab_cli_sdk_import", ok=False, detail=repr(exc)))

    return results


def format_probe_report(results: list[CheckResult]) -> str:
    return json.dumps([asdict(r) for r in results], indent=2, ensure_ascii=False)


def run_windows_ssh_e2e_probe(
    *,
    root_dir: Path,
    session_name: str = "win-ssh-probe",
    local_port: int = 18188,
) -> dict[str, Any]:
    """Empirically verify native Windows `colab` CLI + OpenSSH port forwarding on a CPU VM.

    Serves a static JSON file via `python3 -m http.server`, forwards it to 127.0.0.1,
    and guarantees `colab stop` inside `finally` (never provisions a GPU).
    """
    colab_bin = root_dir / ".venv" / "Scripts" / ("colab.exe" if os.name == "nt" else "colab")
    if not colab_bin.is_file():
        found = shutil.which("colab")
        if not found:
            raise FileNotFoundError("colab executable not found")
        colab_bin = Path(found)

    cfg_path = root_dir / "data" / "colab-cli" / "sessions.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    key_path = root_dir / "secrets" / "ai_studio_ed25519"
    ssh_bin = shutil.which("ssh") or r"C:\Windows\System32\OpenSSH\ssh.exe"

    def _run_colab(*args: str, stdin_text: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(colab_bin), "--config", str(cfg_path), *args],
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    report: dict[str, Any] = {}
    ssh_proc: subprocess.Popen[str] | None = None
    created = False

    try:
        u = _run_colab("usage", timeout=45)
        u_raw = (u.stdout + "\n" + u.stderr).strip()
        report["usage"] = {
            "rc": u.returncode,
            "raw": u_raw[:400],
            "parsed_balance": parse_ccu_balance(u_raw),
        }

        t0 = time.time()
        n = _run_colab("new", "-s", session_name, timeout=120)
        created = n.returncode == 0
        report["new_cpu"] = {
            "rc": n.returncode,
            "elapsed_s": round(time.time() - t0, 2),
            "output": (n.stdout + "\n" + n.stderr).strip()[-300:],
        }
        if not created:
            return report

        s = _run_colab("sessions", timeout=45)
        url_p = _run_colab("url", "-s", session_name, timeout=30)
        report["sessions"] = {
            "rc": s.returncode,
            "parsed": parse_sessions_text(s.stdout),
            "raw": s.stdout.strip()[:300],
        }
        report["colab_url"] = {
            "rc": url_p.returncode,
            "has_https_colab": "https://colab.research.google.com/" in url_p.stdout,
            "url_prefix": url_p.stdout.strip()[:96],
        }

        remote_setup = "\n".join(
            [
                "import json, os, subprocess, sys, time, urllib.request",
                "os.makedirs('/tmp/probe_www', exist_ok=True)",
                "open('/tmp/probe_www/health.json', 'w').write(json.dumps({'ok': True, 'transport': 'win-openssh-colab-proxy'}))",
                f"subprocess.Popen([sys.executable, '-m', 'http.server', '{local_port}', '--bind', '127.0.0.1', '--directory', '/tmp/probe_www'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)",
                "time.sleep(1.5)",
                f"print(urllib.request.urlopen('http://127.0.0.1:{local_port}/health.json', timeout=5).read().decode())",
            ]
        )
        ex = _run_colab("exec", "-s", session_name, "--timeout", "45", stdin_text=remote_setup, timeout=75)
        report["exec_http_server"] = {
            "rc": ex.returncode,
            "stdout": ex.stdout.strip()[-300:],
            "stderr": ex.stderr.strip()[-200:],
        }

        proxy_cmd = (
            f'"{colab_bin.as_posix()}" --config "{cfg_path.as_posix()}" '
            f'ssh --proxy-mode -i "{key_path.as_posix()}" -s {session_name}'
        )
        ssh_cmd = [
            str(ssh_bin),
            "-N",
            "-L",
            f"127.0.0.1:{local_port}:127.0.0.1:{local_port}",
            "-i",
            str(key_path),
            "-o",
            f"ProxyCommand={proxy_cmd}",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=NUL" if os.name == "nt" else "UserKnownHostsFile=/dev/null",
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "ConnectTimeout=30",
            "root@colab-runtime",
        ]
        t_ssh = time.time()
        ssh_proc = subprocess.Popen(ssh_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        tunnel_ok = False
        tunnel_body = ""
        last_err = ""
        for _ in range(30):
            if ssh_proc.poll() is not None:
                err_txt = ssh_proc.stderr.read() if ssh_proc.stderr else ""
                last_err = f"ssh exited rc={ssh_proc.returncode}: {err_txt[-400:]}"
                break
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{local_port}/health.json", timeout=3) as resp:
                    tunnel_body = resp.read().decode("utf-8")
                    tunnel_ok = resp.status == 200 and "win-openssh-colab-proxy" in tunnel_body
                    break
            except Exception as exc:
                last_err = str(exc)
                time.sleep(1)

        report["win_openssh_tunnel"] = {
            "ok": tunnel_ok,
            "elapsed_s": round(time.time() - t_ssh, 2),
            "response": tunnel_body,
            "error": "" if tunnel_ok else last_err,
        }
    finally:
        if ssh_proc is not None and ssh_proc.poll() is None:
            ssh_proc.terminate()
            try:
                ssh_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                ssh_proc.kill()
        if created:
            st = _run_colab("stop", "-s", session_name, timeout=60)
            report["stop_cpu"] = {
                "rc": st.returncode,
                "output": (st.stdout + "\n" + st.stderr).strip()[-200:],
            }
    return report
