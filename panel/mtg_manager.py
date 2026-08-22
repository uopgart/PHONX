import asyncio
import os
import subprocess

MTG_BIN = os.environ.get("MTG_BIN", "/usr/local/bin/mtg")
CONFIG_DIR = os.environ.get("PANEL_CONFIG_DIR", "./data/configs")
os.makedirs(CONFIG_DIR, exist_ok=True)

# proxy_id -> subprocess.Popen
_running: dict[int, subprocess.Popen] = {}


def generate_fake_tls_secret(domain: str) -> str:
    """Ask mtg to generate a hex FakeTLS secret for the given fronting domain."""
    result = subprocess.run(
        [MTG_BIN, "generate-secret", "--hex", domain],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if result.returncode != 0:
        raise RuntimeError(f"mtg generate-secret failed: {result.stderr.strip()}")
    return result.stdout.strip()


def _config_path(proxy_id: int) -> str:
    return os.path.join(CONFIG_DIR, f"proxy-{proxy_id}.toml")


def write_config(proxy_id: int, port: int, secret_hex: str, ad_tag: str | None) -> str:
    lines = [
        f'bind-to = "0.0.0.0:{port}"',
        f'secret = "{secret_hex}"',
        "",
        "[network]",
        'timeout = "10s"',
        "",
        "[stats]",
        'statsd-enabled = false',
    ]
    if ad_tag:
        # sponsor channel tag, obtained per-proxy from @MTProxybot on Telegram
        lines.insert(2, f'ad-tag = "{ad_tag}"')

    path = _config_path(proxy_id)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path


def is_running(proxy_id: int) -> bool:
    proc = _running.get(proxy_id)
    return proc is not None and proc.poll() is None


def start(proxy_id: int, port: int, secret_hex: str, ad_tag: str | None):
    if is_running(proxy_id):
        return
    config_path = write_config(proxy_id, port, secret_hex, ad_tag)
    proc = subprocess.Popen(
        [MTG_BIN, "run", config_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    _running[proxy_id] = proc


def stop(proxy_id: int):
    proc = _running.get(proxy_id)
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    _running.pop(proxy_id, None)


def status(proxy_id: int) -> str:
    return "running" if is_running(proxy_id) else "stopped"


def build_links(public_host: str, public_port: int, secret_hex: str):
    """Build tg:// and t.me proxy links + a QR code image URL."""
    tg_link = (
        f"tg://proxy?server={public_host}&port={public_port}&secret={secret_hex}"
    )
    tme_link = (
        f"https://t.me/proxy?server={public_host}&port={public_port}&secret={secret_hex}"
    )
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=220x220&data={tme_link}"
    return {"tg": tg_link, "tme": tme_link, "qr": qr_url}
