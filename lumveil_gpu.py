"""GPU vendor detection and cross-vendor (NVIDIA / AMD / Intel) playback helpers."""
from __future__ import annotations

import subprocess
import sys

VO_OPTIONS = [
    ("gpu", "GPU標準（D3D11・安定）"),
    ("gpu-next", "GPU次世代（libplacebo・高品質）"),
]

HWDEC_OPTIONS = [
    ("auto-safe", "オン（推奨・自動）"),
    ("d3d11va", "D3D11直結（NVIDIA/AMD共通）"),
    ("d3d11va-copy", "D3D11コピー（フィルタ併用向け）"),
    ("nvdec", "NVDEC（NVIDIA専用）"),
    ("auto", "オン（強制・実験的）"),
    ("no", "オフ（CPUで処理）"),
]

_VENDOR_LABEL = {
    "nvidia": "NVIDIA",
    "amd": "AMD",
    "intel": "Intel",
    "unknown": "不明",
}

_DISPLAY_CLASS_GUID = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def classify_vendor(adapter_name: str) -> str:
    lower = (adapter_name or "").lower()
    if "nvidia" in lower or "geforce" in lower or "quadro" in lower or "rtx " in lower or "gtx " in lower:
        return "nvidia"
    if "amd" in lower or "radeon" in lower or "ati " in lower:
        return "amd"
    if "intel" in lower or "uhd graphics" in lower or "iris" in lower or "arc " in lower:
        return "intel"
    return "unknown"


def summarize_adapters(adapters: list[str]) -> dict:
    cleaned = []
    seen = set()
    for name in adapters:
        s = (name or "").strip()
        if not s or s.lower() in seen:
            continue
        if "basic display" in s.lower() or "virtual" in s.lower() or "remote desktop" in s.lower():
            continue
        seen.add(s.lower())
        cleaned.append(s)

    vendors = {classify_vendor(n) for n in cleaned}
    vendors.discard("unknown")

    # Prefer discrete GPU vendor ordering when multiple adapters are present
    primary_vendor = "unknown"
    primary_name = cleaned[0] if cleaned else "未検出"
    for target in ("nvidia", "amd", "intel"):
        for n in cleaned:
            if classify_vendor(n) == target:
                primary_vendor = target
                primary_name = n
                break
        if primary_vendor != "unknown":
            break

    return {
        "adapters": cleaned,
        "vendors": vendors,
        "primary_vendor": primary_vendor,
        "primary_vendor_label": _VENDOR_LABEL.get(primary_vendor, "不明"),
        "primary_name": primary_name,
        "has_nvidia": "nvidia" in vendors,
        "has_amd": "amd" in vendors,
        "has_intel": "intel" in vendors,
    }


def _detect_via_registry() -> list[str]:
    if sys.platform != "win32":
        return []
    import winreg

    names: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS_GUID) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as sk:
                        val, _ = winreg.QueryValueEx(sk, "DriverDesc")
                        if isinstance(val, str) and val.strip():
                            names.append(val.strip())
                except OSError:
                    continue
    except OSError:
        return []
    return names


def _detect_via_powershell() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3.0,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and res.stdout:
            return [line.strip() for line in res.stdout.splitlines() if line.strip()]
    except Exception:
        pass
    return []


def detect_gpus() -> dict:
    """Detect installed GPUs quickly via Windows registry with CIM fallback."""
    adapters = _detect_via_registry()
    if not adapters:
        adapters = _detect_via_powershell()
    return summarize_adapters(adapters)


def recommended_hwdec(
    gpu_info: dict | None,
    *,
    use_amf_frc: bool = False,
    use_rtx_vsr: bool = False,
    use_denoise: bool = False,
) -> str:
    """Return the most stable hwdec mode for the active vendor & filter combination."""
    if use_amf_frc or use_rtx_vsr:
        return "d3d11va"
    if use_denoise:
        return "d3d11va-copy"
    return "auto-safe"


def build_vf_chain(
    *,
    amf_frc_effective: bool = False,
    rtx_vsr_effective: bool = False,
    denoise: bool = False,
) -> str:
    """Return mutually-exclusive mpv video filter string."""
    if amf_frc_effective:
        return "amf_frc=fallback=yes"
    if rtx_vsr_effective:
        return "d3d11vpp=scaling-mode=nvidia"
    if denoise:
        return "hqdn3d"
    return ""
