#!/usr/bin/env python3
"""AI Studio — Colab VM Bootstrap & Watchdog (Stage 2).

Uploaded to `/content/ai_studio_boot.py` and executed inside the Google Colab VM.
Supports:
- Fast hybrid weight loading (8-thread HF direct when public URL is available + Drive 5TB backup/fallback).
- Architecture-isolated Drive LoRA sync (`models/loras/<arch>/`) and `prompt_packs/` hot-load.
- Same-origin `/studio/` unified workbench & `AIStudioOptionalLora` ComfyUI App Mode node.
- In-memory-only short-lived Drive token passed to ComfyUI (lease file immediately deleted from disk).
- Independent VM self-destruct Watchdog (idle timeout + max session cap).
"""
import hashlib
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PLAN_PATH = os.environ.get("AISTUDIO_PLAN", "/content/ai_studio_plan.json")
LEASE_PATH = os.environ.get("AISTUDIO_LEASE", "/content/ai_studio_lease.json")
KIT_INIT_UPLOAD = "/content/ai_studio_kit_init.py"
STUDIO_HTML_UPLOAD = "/content/ai_studio_studio.html"
CATALOG_JSON_UPLOAD = "/content/ai_studio_catalog.json"
TAGS_GZ_UPLOAD = "/content/ai_studio_tags.json.gz"
PREVIEWS_TAR_UPLOAD = "/content/ai_studio_previews.tar.gz"
ASSETS_TAR_UPLOAD = "/content/ai_studio_assets.tar.gz"

COMFY_DIR = "/content/ComfyUI"
LOG_DIR = "/content/ai_studio_logs"
HB_FILE = "/content/ai_studio_heartbeat"
TS_SOCK = "/tmp/tailscaled.sock"
TS_STATE = "/tmp/ts_state"
PORT = 8188
RESUMABLE_CHUNK = 32 * 1024 * 1024  # 32 MiB chunks for higher Drive upload throughput


def log(msg):
    print(f"[ai-studio-vm] {msg}", flush=True)


def run_sh(cmd, check=True, env=None):
    p = subprocess.Popen(
        ["bash", "-lc", cmd],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    tail = []
    for line in p.stdout:
        tail.append(line.rstrip("\n"))
        if len(tail) > 40:
            tail.pop(0)
    rc = p.wait()
    if check and rc != 0:
        raise RuntimeError(f"Command failed (rc={rc}): {cmd}\n" + "\n".join(tail[-15:]))
    return rc, "\n".join(tail)


def probe_hardware():
    info = {"gpu_name": "none", "vram_total_mb": 0, "ram_total_gb": 0.0, "disk_free_gb": 0.0}
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=10,
        ).strip()
        if out:
            parts = [x.strip() for x in out.splitlines()[0].split(",")]
            info["gpu_name"] = parts[0]
            info["vram_total_mb"] = int(float(parts[1])) if len(parts) > 1 else 0
    except Exception:
        pass
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    info["ram_total_gb"] = round(kb / (1024 * 1024), 1)
                    break
    except Exception:
        pass
    try:
        du = shutil.disk_usage("/content")
        info["disk_free_gb"] = round(du.free / (1024**3), 1)
    except Exception:
        pass
    return info


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(8 << 20), b""):
            h.update(blk)
    return h.hexdigest()


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlparse(newurl).netloc != urllib.parse.urlparse(req.full_url).netloc:
            new.headers = {k: v for k, v in new.headers.items() if k.lower() != "authorization"}
        return new


def download_range(url, out_path, headers=None, conns=8, chunk_mb=128):
    base_hdrs = {"User-Agent": "ai-studio/0.2", "Accept-Encoding": "identity", **(headers or {})}
    opener = urllib.request.build_opener(_SafeRedirect)
    probe_req = urllib.request.Request(url, headers={**base_hdrs, "Range": "bytes=0-0"})
    with opener.open(probe_req, timeout=60) as r:
        cr = r.headers.get("Content-Range")
        if r.status != 206 or not cr:
            raise RuntimeError(f"Range unsupported (status={r.status})")
        total = int(cr.rsplit("/", 1)[1])

    chunk = max(16, chunk_mb) * 1024 * 1024
    nchunks = max(1, int(math.ceil(total / float(chunk))))
    bounds = [(i * chunk, min(total, (i + 1) * chunk) - 1) for i in range(nchunks)]

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp_path = out_path + ".part"
    fd = os.open(tmp_path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
    os.ftruncate(fd, total)

    q = queue.Queue()
    for i, b in enumerate(bounds):
        q.put((i, b))
    errors = []
    lock = threading.Lock()

    def worker():
        while True:
            try:
                idx, (s_b, e_b) = q.get_nowait()
            except queue.Empty:
                return
            need = e_b - s_b + 1
            have = 0
            for attempt in range(1, 7):
                try:
                    req = urllib.request.Request(
                        url,
                        headers={**base_hdrs, "Range": f"bytes={s_b + have}-{e_b}"},
                    )
                    op = urllib.request.build_opener(_SafeRedirect)
                    with op.open(req, timeout=120) as resp:
                        if resp.status != 206:
                            raise RuntimeError(f"HTTP {resp.status}")
                        buf = bytearray()
                        while True:
                            blk = resp.read(2 << 20)
                            if not blk:
                                break
                            buf.extend(blk)
                            if len(buf) >= (8 << 20):
                                os.pwrite(fd, bytes(buf), s_b + have)
                                have += len(buf)
                                buf.clear()
                        if buf:
                            os.pwrite(fd, bytes(buf), s_b + have)
                            have += len(buf)
                    if have == need:
                        break
                except Exception as exc:
                    if attempt >= 6:
                        with lock:
                            errors.append(f"chunk {idx}: {exc!r}")
                        return
                    time.sleep(min(15, 2 * attempt))

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(min(conns, nchunks))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    os.close(fd)
    if errors:
        raise RuntimeError("; ".join(errors[:3]))
    if os.path.getsize(tmp_path) != total:
        raise RuntimeError(f"Size mismatch: got {os.path.getsize(tmp_path)}, expected {total}")
    os.replace(tmp_path, out_path)
    return total


def drive_download_file(access_token, file_id, out_path):
    url = f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(file_id, safe='')}?alt=media"
    try:
        return download_range(url, out_path, headers={"Authorization": f"Bearer {access_token}"}, conns=4, chunk_mb=64)
    except Exception:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        tmp = out_path + ".part"
        with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as fh:
            shutil.copyfileobj(r, fh, 8 << 20)
        os.replace(tmp, out_path)
        return os.path.getsize(out_path)


def drive_list_folder(access_token, folder_id):
    q = f"'{folder_id}' in parents and trashed = false"
    url = "https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode(
        {"q": q, "fields": "files(id,name,size,sha256Checksum)", "pageSize": 100}
    )
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode("utf-8")).get("files") or []


def drive_resumable_upload(access_token, parent_id, filename, local_path):
    total_size = os.path.getsize(local_path)
    meta = json.dumps({"name": filename, "parents": [parent_id], "mimeType": "application/octet-stream"}).encode()
    init_req = urllib.request.Request(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,name,size,quotaBytesUsed,owners(emailAddress),sha256Checksum",
        data=meta,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "application/octet-stream",
            "X-Upload-Content-Length": str(total_size),
        },
        method="POST",
    )
    with urllib.request.urlopen(init_req, timeout=60) as resp:
        upload_url = resp.headers.get("Location") or resp.headers.get("location")
    if not upload_url:
        raise RuntimeError("Resumable upload init missing Location")

    offset = 0
    final_meta = None
    with open(local_path, "rb") as fh:
        while offset < total_size:
            chunk = fh.read(RESUMABLE_CHUNK)
            if not chunk:
                break
            end = offset + len(chunk) - 1
            for attempt in range(1, 5):
                req = urllib.request.Request(
                    upload_url,
                    data=chunk,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {offset}-{end}/{total_size}",
                    },
                    method="PUT",
                )
                try:
                    with urllib.request.urlopen(req, timeout=300) as resp:
                        if resp.status in (200, 201):
                            final_meta = json.loads(resp.read().decode("utf-8"))
                    break
                except urllib.error.HTTPError as err:
                    if err.code == 308:
                        break
                    if attempt >= 4:
                        raise RuntimeError(f"Drive upload HTTP {err.code}: {err.read().decode(errors='replace')[:200]}") from None
                    time.sleep(2 * attempt)
                except Exception:
                    if attempt >= 4:
                        raise
                    time.sleep(2 * attempt)
            offset += len(chunk)
    if not final_meta:
        raise RuntimeError("Drive resumable upload did not return metadata")
    return final_meta


KIT_WEB_JS = r"""
import { app } from "../../scripts/app.js";

app.registerExtension({
  name: "aistudio.appmode",
  async setup() {
    setTimeout(async () => {
      try {
        const info = await (await fetch("/ai_studio/info")).json();
        if (!info.default_workflow) return;
        if (sessionStorage.getItem("aistudio.loaded_wf") === info.default_workflow) return;
        for (let i = 0; i < 60; i++) {
          if (app.canvas && app.graph) break;
          await new Promise(r => setTimeout(r, 100));
        }
        if (!app.canvas || !app.graph) return;
        const res = await fetch("/ai_studio/workflows/" + encodeURIComponent(info.default_workflow));
        if (res.ok) {
          const wf = await res.json();
          await app.loadGraphData(wf, true, true, info.default_workflow);
          sessionStorage.setItem("aistudio.loaded_wf", info.default_workflow);
          if (info.default_view === "app") {
            setTimeout(async () => {
              try {
                const isLinear = !!document.querySelector('[data-testid="linear-mode"], .linear-mode, [class*="linear"]');
                if (!isLinear && app.extensionManager?.command) {
                  await app.extensionManager.command.execute("Comfy.ToggleLinear");
                }
              } catch (e) {}
            }, 350);
          }
        }
      } catch (e) {
        console.warn("[aistudio.appmode]", e);
      }
    }, 600);
  }
});
"""


def _comfy_up():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/system_stats", timeout=3).read()
        return True
    except Exception:
        return False


def _comfy_busy():
    try:
        q = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/queue", timeout=3).read())
        return bool(q.get("queue_running") or q.get("queue_pending"))
    except Exception:
        return False


def _archive_inflight():
    try:
        info = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/ai_studio/info", timeout=3).read())
        return int(info.get("archiving_inflight") or 0) > 0
    except Exception:
        return False


def _ts_logout_quiet():
    if os.path.exists(TS_SOCK) and shutil.which("tailscale"):
        subprocess.run(["tailscale", f"--socket={TS_SOCK}", "logout"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)


def setup_quick_tunnel_mobile(access_token):
    """Launch official zero-account cloudflared Quick Tunnel in front of auth-gated 127.0.0.1:8188."""
    if not access_token:
        raise RuntimeError("Refusing to start public Quick Tunnel without a strong access token.")
    t0 = time.time()
    cf_bin = "/usr/local/bin/cloudflared"
    if not os.path.isfile(cf_bin):
        url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
        tmp = cf_bin + ".part"
        req = urllib.request.Request(url, headers={"User-Agent": "ai-studio/0.2"})
        with urllib.request.urlopen(req, timeout=90) as r, open(tmp, "wb") as fh:
            shutil.copyfileobj(r, fh, 1 << 20)
        with open(tmp, "rb") as fh:
            magic = fh.read(4)
        if magic != b"\x7fELF":
            os.remove(tmp)
            raise RuntimeError("Downloaded cloudflared binary failed ELF header check")
        os.chmod(tmp, 0o755)
        os.replace(tmp, cf_bin)

    os.makedirs(LOG_DIR, exist_ok=True)
    cf_log = f"{LOG_DIR}/cloudflared.log"
    subprocess.run(["bash", "-lc", "pkill -f 'cloudflared tunnel' || true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(
        [
            cf_bin,
            "tunnel",
            "--no-autoupdate",
            "--url",
            f"http://127.0.0.1:{PORT}",
        ],
        stdout=open(cf_log, "w"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    public_base = ""
    pat = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
    for _ in range(60):
        if os.path.isfile(cf_log):
            txt = open(cf_log, "r", encoding="utf-8", errors="replace").read()
            m = pat.search(txt)
            if m:
                public_base = m.group(0)
                break
        time.sleep(0.5)
    if not public_base:
        tail = open(cf_log, errors="replace").read()[-400:] if os.path.isfile(cf_log) else ""
        raise RuntimeError(f"cloudflared did not emit a trycloudflare.com URL: {tail}")

    return {
        "enabled": True,
        "mode": "quick_tunnel",
        "https": True,
        "base_url": public_base,
        "studio_url": f"{public_base}/studio/",
        "entry_url": f"{public_base}/ai_studio/auth?token={urllib.parse.quote(access_token, safe='')}",
        "comfy_url": f"{public_base}/",
        "setup_s": round(time.time() - t0, 2),
    }


def setup_tailscale_mobile(ts_authkey, hostname="ai-studio-gpu"):
    """Install official Tailscale static binaries and expose 127.0.0.1:8188 via userspace Tailscale Serve."""
    if not ts_authkey:
        return {"enabled": False, "reason": "no_authkey"}

    t0 = time.time()
    if not (shutil.which("tailscale") and shutil.which("tailscaled")):
        meta = json.loads(urllib.request.urlopen("https://pkgs.tailscale.com/stable/?mode=json", timeout=20).read().decode("utf-8"))
        tgz_name = (meta.get("Tarballs") or {}).get("amd64")
        if not tgz_name:
            raise RuntimeError("Could not resolve official Tailscale amd64 tarball")
        tgz_url = f"https://pkgs.tailscale.com/stable/{tgz_name}"
        tgz_path = "/tmp/tailscale_static.tgz"
        with urllib.request.urlopen(tgz_url, timeout=60) as r, open(tgz_path, "wb") as fh:
            shutil.copyfileobj(r, fh, 1 << 20)
        with tarfile.open(tgz_path, "r:gz") as tf:
            for member in tf.getmembers():
                base = os.path.basename(member.name)
                if member.isfile() and base in ("tailscale", "tailscaled"):
                    dst = f"/usr/local/bin/{base}"
                    with tf.extractfile(member) as src_f, open(dst, "wb") as out_f:
                        shutil.copyfileobj(src_f, out_f)
                    os.chmod(dst, 0o755)
        try:
            os.remove(tgz_path)
        except Exception:
            pass

    os.makedirs(TS_STATE, exist_ok=True)
    if not os.path.exists(TS_SOCK):
        subprocess.Popen(
            [
                "tailscaled",
                "--tun=userspace-networking",
                f"--statedir={TS_STATE}",
                f"--socket={TS_SOCK}",
            ],
            stdout=open(f"{LOG_DIR}/tailscaled.log", "w"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        for _ in range(30):
            if os.path.exists(TS_SOCK):
                break
            time.sleep(0.5)
        if not os.path.exists(TS_SOCK):
            raise RuntimeError("tailscaled socket failed to start in userspace-networking mode")

    key_tmp = "/tmp/.ai_studio_ts_key"
    try:
        fd = os.open(key_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(ts_authkey.strip() + "\n")
        up = subprocess.run(
            [
                "tailscale",
                f"--socket={TS_SOCK}",
                "up",
                f"--auth-key=file:{key_tmp}",
                f"--hostname={hostname}",
                "--accept-dns=false",
                "--ssh=false",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if up.returncode != 0:
            raise RuntimeError(f"tailscale up failed (rc={up.returncode}): {(up.stdout + up.stderr)[-400:]}")
    finally:
        if os.path.exists(key_tmp):
            os.remove(key_tmp)

    st_raw = subprocess.check_output(
        ["tailscale", f"--socket={TS_SOCK}", "status", "--json"],
        text=True,
        timeout=20,
    )
    st = json.loads(st_raw)
    self_node = st.get("Self") or {}
    dns_name = str(self_node.get("DNSName") or "").rstrip(".")
    ts_ips = list(self_node.get("TailscaleIPs") or [])
    ts_ip = ts_ips[0] if ts_ips else ""

    https_ok = False
    serve_note = ""
    sv_https = subprocess.run(
        ["tailscale", f"--socket={TS_SOCK}", "serve", "--bg", f"http://127.0.0.1:{PORT}"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if sv_https.returncode == 0 and dns_name:
        https_ok = True
    else:
        serve_note = (sv_https.stdout + sv_https.stderr).strip()[-240:]
        # Fallback to Tailnet-private HTTP :80 if HTTPS Certificates are not enabled yet in Tailscale Admin
        sv_http = subprocess.run(
            ["tailscale", f"--socket={TS_SOCK}", "serve", "--bg", "--http=80", f"http://127.0.0.1:{PORT}"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if sv_http.returncode != 0:
            raise RuntimeError(
                f"tailscale serve failed (https={serve_note}; http={(sv_http.stdout + sv_http.stderr)[-200:]})"
            )

    host_use = dns_name or ts_ip
    scheme = "https" if https_ok else "http"
    return {
        "enabled": True,
        "https": https_ok,
        "hostname": hostname,
        "dns_name": dns_name,
        "tailscale_ip": ts_ip,
        "studio_url": f"{scheme}://{host_use}/studio/" if host_use else "",
        "comfy_url": f"{scheme}://{host_use}/" if host_use else "",
        "setup_s": round(time.time() - t0, 2),
        "note": "" if https_ok else "Tailnet 尚未启用 HTTPS 证书，已自动回退至私网 HTTP；建议在 Tailscale 后台 DNS 页面开启 MagicDNS 与 HTTPS Certificates。",
    }


def run_watchdog():
    idle_s = int(os.environ.get("AISTUDIO_IDLE_S", "900"))
    max_s = int(os.environ.get("AISTUDIO_MAX_S", "7200"))
    t0 = float(os.environ.get("AISTUDIO_T0", str(time.time())))
    open(HB_FILE, "w").write(str(time.time()))
    while True:
        time.sleep(30)
        now = time.time()
        if now - t0 >= max_s:
            if not _archive_inflight():
                break
        try:
            last = float(open(HB_FILE).read().strip())
        except Exception:
            last = now
        if now - last >= idle_s and not _comfy_busy() and not _archive_inflight():
            break
    try:
        _ts_logout_quiet()
    except Exception:
        pass
    subprocess.run(["bash", "-lc", "pkill -f 'cloudflared tunnel' || true"])
    subprocess.run(["bash", "-lc", "pkill -f 'main.py --listen' || true"])
    try:
        from google.colab import runtime
        runtime.unassign()
    except Exception:
        pass


def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    t_start = time.time()
    plan = json.load(open(PLAN_PATH, "r", encoding="utf-8"))
    lease = json.load(open(LEASE_PATH, "r", encoding="utf-8")) if os.path.exists(LEASE_PATH) else {}
    access_token = lease.get("access_token", "")
    ts_authkey = lease.get("ts_authkey", "")
    mobile_access_token = lease.get("mobile_access_token", "")
    # Immediately remove lease file from disk after loading into RAM
    if os.path.exists(LEASE_PATH):
        os.remove(LEASE_PATH)

    timings = {}
    hw = probe_hardware()
    log(f"hardware: {json.dumps(hw)}")

    model_results = []
    model_errors = []
    model_lock = threading.Lock()

    def process_model(m):
        dst = os.path.join(COMFY_DIR, "models", m["dest"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        expect_sha = (m.get("sha256") or "").lower()
        t0 = time.time()
        source_used = "existing"
        prefer_hf = bool(plan.get("prefer_hf_direct", True)) and bool(m.get("url"))

        if os.path.isfile(dst) and (not expect_sha or sha256_file(dst).lower() == expect_sha):
            dl_s = 0.0
        elif prefer_hf:
            try:
                source_used = "huggingface"
                download_range(m["url"], dst, conns=8, chunk_mb=128)
                dl_s = round(time.time() - t0, 2)
            except Exception:
                if m.get("fallback_url"):
                    try:
                        source_used = "fallback_url"
                        download_range(m["fallback_url"], dst, conns=4, chunk_mb=64)
                        dl_s = round(time.time() - t0, 2)
                    except Exception:
                        if m.get("drive_file_id") and access_token:
                            source_used = "drive_fallback"
                            drive_download_file(access_token, m["drive_file_id"], dst)
                            dl_s = round(time.time() - t0, 2)
                        else:
                            raise
                elif m.get("drive_file_id") and access_token:
                    source_used = "drive_fallback"
                    drive_download_file(access_token, m["drive_file_id"], dst)
                    dl_s = round(time.time() - t0, 2)
                else:
                    raise
        elif m.get("drive_file_id") and access_token:
            source_used = "drive"
            drive_download_file(access_token, m["drive_file_id"], dst)
            dl_s = round(time.time() - t0, 2)
        else:
            source_used = "huggingface"
            download_range(m["url"], dst, conns=8, chunk_mb=128)
            dl_s = round(time.time() - t0, 2)

        actual_sha = sha256_file(dst).lower()
        if expect_sha and actual_sha != expect_sha:
            os.remove(dst)
            raise RuntimeError(f"SHA-256 mismatch for {m['filename']}: {actual_sha} != {expect_sha}")

        drive_file_id = m.get("drive_file_id") or ""
        upload_s = 0.0
        owners = []
        quota_bytes = 0
        if not drive_file_id and access_token and m.get("drive_folder_id") and plan.get("persist_models_to_drive", True):
            tu = time.time()
            meta = drive_resumable_upload(access_token, m["drive_folder_id"], m["filename"], dst)
            upload_s = round(time.time() - tu, 2)
            drive_file_id = meta.get("id", "")
            owners = [o.get("emailAddress") for o in (meta.get("owners") or [])]
            quota_bytes = int(meta.get("quotaBytesUsed") or 0)
            remote_sha = str(meta.get("sha256Checksum") or "").lower()
            if remote_sha and remote_sha != actual_sha:
                raise RuntimeError(f"Drive archived SHA-256 mismatch for {m['filename']}")

        with model_lock:
            model_results.append({
                "id": m["id"],
                "filename": m["filename"],
                "dest": m["dest"],
                "size_bytes": os.path.getsize(dst),
                "sha256": actual_sha,
                "source": source_used,
                "download_s": dl_s,
                "drive_upload_s": upload_s,
                "drive_file_id": drive_file_id,
                "drive_owners": owners,
                "drive_quota_bytes": quota_bytes,
            })
        log(f"model ok: {m['filename']} src={source_used} dl={dl_s}s upload={upload_s}s")

    t_clone = time.time()
    comfy_cfg = plan["comfyui"]
    if not os.path.isdir(f"{COMFY_DIR}/.git"):
        if os.path.exists(COMFY_DIR):
            shutil.rmtree(COMFY_DIR)
        run_sh(f"git clone -q {comfy_cfg['repo']} {COMFY_DIR} && cd {COMFY_DIR} && git checkout -q {comfy_cfg['commit']}")
    else:
        run_sh(f"cd {COMFY_DIR} && git checkout -q {comfy_cfg['commit']}")
    timings["clone_s"] = round(time.time() - t_clone, 2)

    dl_threads = []

    def _wrap_model(m):
        try:
            process_model(m)
        except Exception as exc:
            with model_lock:
                model_errors.append(f"{m['id']}: {exc!r}")

    vram_mb = int(hw.get("vram_total_mb") or 0)

    def _model_matches_hw(m):
        min_v = int(m.get("min_vram_mb") or 0)
        max_v = int(m.get("max_vram_mb") or 0)
        if vram_mb > 0:
            if min_v and vram_mb < min_v:
                return False
            if max_v and vram_mb > max_v:
                return False
        elif min_v:
            return False
        return True

    selected_models = [m for m in (plan.get("models") or []) if _model_matches_hw(m)]
    if len(selected_models) != len(plan.get("models") or []):
        log(
            f"hardware-adaptive models (vram={vram_mb}MB): "
            + ", ".join(m["id"] for m in selected_models)
        )

    for m in selected_models:
        t = threading.Thread(target=_wrap_model, args=(m,), daemon=True)
        t.start()
        dl_threads.append(t)

    t_deps = time.time()
    run_sh(f"{sys.executable} -m pip install -q -U uv")
    frontend = comfy_cfg.get("frontend_package") or ""
    filter_rx = "^(torch|torchvision|torchaudio" + ("|comfyui[-_]frontend[-_]package" if frontend else "") + ")([<>=~ ]|$)"
    run_sh(
        f"cd {COMFY_DIR} && grep -viE {filter_rx!r} requirements.txt > /tmp/comfy_req.txt && "
        f"(uv pip install --system -q -r /tmp/comfy_req.txt {frontend} || pip install -q -r /tmp/comfy_req.txt {frontend})"
    )
    timings["deps_s"] = round(time.time() - t_deps, 2)

    # Install ai_studio_kit custom node & same-origin /studio/ UI
    kit_dir = f"{COMFY_DIR}/custom_nodes/ai_studio_kit"
    os.makedirs(f"{kit_dir}/web", exist_ok=True)
    if os.path.isfile(KIT_INIT_UPLOAD):
        shutil.copy2(KIT_INIT_UPLOAD, f"{kit_dir}/__init__.py")
    if os.path.isfile(STUDIO_HTML_UPLOAD):
        shutil.copy2(STUDIO_HTML_UPLOAD, f"{kit_dir}/web/studio.html")
    if os.path.isfile(CATALOG_JSON_UPLOAD):
        shutil.copy2(CATALOG_JSON_UPLOAD, f"{kit_dir}/web/catalog.json")
    if os.path.isfile(TAGS_GZ_UPLOAD):
        shutil.copy2(TAGS_GZ_UPLOAD, f"{kit_dir}/web/tags.json.gz")
    if os.path.isfile(PREVIEWS_TAR_UPLOAD):
        prev_dir = os.path.join(kit_dir, "web", "previews")
        os.makedirs(prev_dir, exist_ok=True)
        try:
            with tarfile.open(PREVIEWS_TAR_UPLOAD, "r:gz") as tf:
                for member in tf.getmembers():
                    if not member.isfile():
                        continue
                    fname = os.path.basename(member.name)
                    if not fname or ".." in member.name or not fname.lower().endswith((".webp", ".png", ".jpg", ".jpeg")):
                        continue
                    src_f = tf.extractfile(member)
                    if src_f is not None:
                        with open(os.path.join(prev_dir, fname), "wb") as out_f:
                            shutil.copyfileobj(src_f, out_f)
        except Exception as exc:
            log(f"preview assets unpack skipped: {exc}")
    if os.path.isfile(ASSETS_TAR_UPLOAD):
        assets_dir = os.path.join(kit_dir, "web", "assets")
        os.makedirs(assets_dir, exist_ok=True)
        try:
            with tarfile.open(ASSETS_TAR_UPLOAD, "r:gz") as tf:
                for member in tf.getmembers():
                    if not member.isfile():
                        continue
                    fname = os.path.basename(member.name)
                    if not fname or ".." in member.name or not fname.lower().endswith((".js", ".css")):
                        continue
                    src_f = tf.extractfile(member)
                    if src_f is not None:
                        with open(os.path.join(assets_dir, fname), "wb") as out_f:
                            shutil.copyfileobj(src_f, out_f)
        except Exception as exc:
            log(f"web assets unpack skipped: {exc}")
    open(f"{kit_dir}/web/aistudio.js", "w", encoding="utf-8").write(KIT_WEB_JS)

    wf_dir = f"{COMFY_DIR}/user/default/workflows"
    os.makedirs(wf_dir, exist_ok=True)
    default_wf_name = None
    for wf in plan.get("workflows") or []:
        wname = f"{wf['id']}.json"
        open(f"{wf_dir}/{wname}", "w", encoding="utf-8").write(json.dumps(wf["graph"], ensure_ascii=False))
        if wf.get("default"):
            default_wf_name = wname
    open(f"{COMFY_DIR}/user/default/ai_studio_kit.json", "w", encoding="utf-8").write(
        json.dumps(
            {
                "profile_id": plan.get("profile_id", "anima"),
                "default_workflow": default_wf_name,
                "default_view": "app",
                "hardware": hw,
                "selected_models": [m["filename"] for m in selected_models],
            },
            ensure_ascii=False,
        )
    )

    # Restore custom user LoRA cards JSON (exact query, unaffected by 100-item folder pagination) and preview covers
    if access_token and plan.get("drive_prompt_packs_folder_id"):
        try:
            prev_dir = os.path.join(kit_dir, "web", "previews")
            os.makedirs(prev_dir, exist_ok=True)
            pp_id = plan["drive_prompt_packs_folder_id"]
            cards_q = urllib.parse.quote(f"name = 'user_lora_cards.json' and '{pp_id}' in parents and trashed = false", safe="")
            cards_req = urllib.request.Request(
                f"https://www.googleapis.com/drive/v3/files?q={cards_q}&fields=files(id,name)&pageSize=5",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            with urllib.request.urlopen(cards_req, timeout=30) as resp:
                cards_hits = json.loads(resp.read().decode("utf-8")).get("files") or []
            if cards_hits:
                drive_download_file(access_token, cards_hits[0]["id"], os.path.join(kit_dir, "web", "user_lora_cards.json"))
            for item in drive_list_folder(access_token, pp_id):
                pname = item.get("name") or ""
                if not pname.startswith("custom_lora_") or not pname.lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
                    continue
                out_p = os.path.join(prev_dir, os.path.basename(pname))
                if not os.path.isfile(out_p):
                    drive_download_file(access_token, item["id"], out_p)
        except Exception as exc:
            log(f"custom lora previews sync skipped: {exc}")

    # Architecture-isolated LoRA sync from Drive (if any `.safetensors` exist in AI-Studio/models/loras/<arch>/)
    lora_sub = plan.get("lora_arch_dir") or "anima"
    lora_local_dir = f"{COMFY_DIR}/models/loras/{lora_sub}"
    os.makedirs(lora_local_dir, exist_ok=True)
    planned_filenames = {str(m.get("filename") or "").lower() for m in (plan.get("models") or [])}
    synced_loras = []
    if access_token and plan.get("drive_lora_folder_id"):
        try:
            for item in drive_list_folder(access_token, plan["drive_lora_folder_id"]):
                name = item.get("name") or ""
                if not name.lower().endswith(".safetensors") or name.lower() in planned_filenames:
                    continue
                out_p = os.path.join(lora_local_dir, name)
                if not os.path.isfile(out_p):
                    drive_download_file(access_token, item["id"], out_p)
                synced_loras.append(f"{lora_sub}/{name}")
        except Exception as exc:
            log(f"optional lora sync skipped: {exc}")

    t_wait = time.time()
    for t in dl_threads:
        t.join()
    timings["models_wait_s"] = round(time.time() - t_wait, 2)

    if model_errors:
        raise RuntimeError("Model sync failed: " + "; ".join(model_errors))

    t_boot = time.time()
    if not _comfy_up():
        cenv = {
            **os.environ,
            **{k: str(v) for k, v in (comfy_cfg.get("env") or {}).items()},
            "AISTUDIO_DRIVE_TOKEN": access_token,
            "AISTUDIO_ACCESS_TOKEN": mobile_access_token,
            "AISTUDIO_DRIVE_OUTPUTS_ID": str(plan.get("drive_outputs_folder_id") or ""),
            "AISTUDIO_DRIVE_LORA_ID": str(plan.get("drive_lora_folder_id") or ""),
            "AISTUDIO_DRIVE_PROMPT_PACKS_ID": str(plan.get("drive_prompt_packs_folder_id") or ""),
            "AISTUDIO_LORA_ARCH_DIR": lora_sub,
            "AISTUDIO_AUTO_ARCHIVE": "1" if plan.get("auto_archive_drive", True) else "0",
        }
        cmd = [sys.executable, "main.py", "--listen", "127.0.0.1", "--port", str(PORT), *(comfy_cfg.get("args") or [])]
        subprocess.Popen(
            cmd,
            cwd=COMFY_DIR,
            env=cenv,
            stdout=open(f"{LOG_DIR}/comfyui.log", "w"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        for _ in range(180):
            if _comfy_up():
                break
            time.sleep(1)
        else:
            tail = open(f"{LOG_DIR}/comfyui.log", errors="replace").read()[-1200:]
            raise RuntimeError(f"ComfyUI failed to boot on :{PORT}:\n{tail}")
    timings["comfy_boot_s"] = round(time.time() - t_boot, 2)

    mobile_info = {"enabled": False, "mode": "none"}
    mobile_mode = str(plan.get("mobile_mode") or ("tailscale" if plan.get("mobile_tailscale") else "none"))
    if mobile_mode == "quick_tunnel":
        log("configuring zero-account auth-gated Quick Tunnel for mobile access...")
        mobile_info = setup_quick_tunnel_mobile(mobile_access_token)
        timings["mobile_tunnel_s"] = mobile_info.get("setup_s", 0.0)
        log(f"quick tunnel ready (auth-gated): {mobile_info.get('studio_url')}")
    elif mobile_mode == "tailscale" and ts_authkey:
        log("configuring private Tailscale L3 mobile access...")
        mobile_info = setup_tailscale_mobile(
            ts_authkey,
            hostname=str(plan.get("ts_hostname") or "ai-studio-gpu"),
        )
        mobile_info["mode"] = "tailscale"
        timings["tailscale_s"] = mobile_info.get("setup_s", 0.0)
        log(f"tailscale ready: {mobile_info.get('studio_url')}")

    timings["total_s"] = round(time.time() - t_start, 2)

    wd_env = {
        **os.environ,
        "AISTUDIO_WATCHDOG_ONLY": "1",
        "AISTUDIO_T0": str(t_start),
        "AISTUDIO_IDLE_S": str(int(plan.get("idle_timeout_min", 15)) * 60),
        "AISTUDIO_MAX_S": str(int(plan.get("max_session_min", 120)) * 60),
    }
    subprocess.Popen(
        [sys.executable, os.path.abspath(__file__)],
        env=wd_env,
        stdout=open(f"{LOG_DIR}/watchdog.log", "w"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    ready_payload = {
        "hardware": hw,
        "timings": timings,
        "models": model_results,
        "synced_loras": synced_loras,
        "mobile": mobile_info,
        "tailscale": mobile_info if mobile_mode == "tailscale" else {"enabled": False},
        "lease_deleted": not os.path.exists(LEASE_PATH),
    }
    print("AISTUDIO_READY " + json.dumps(ready_payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    if os.environ.get("AISTUDIO_WATCHDOG_ONLY") == "1":
        run_watchdog()
    else:
        main()
