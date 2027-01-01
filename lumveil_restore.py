"""Luma Restore Studio derived frame analysis & temporal state for Lumveil."""
from __future__ import annotations

import math

LUMA_R = 0.2126
LUMA_G = 0.7152
LUMA_B = 0.0722

RESTORE_MODES = [
    ("global_tone", "グローバル階調（自然・推奨）"),
    ("local_retinex", "局所Retinex（部分暗所向け）"),
]

RESTORE_MODE_LABELS = dict(RESTORE_MODES)

# Derived defaults for each Lumveil AUTO preset (3 simplified levels: 弱 / 標準 / 強).
RESTORE_PRESETS = {
    "弱": {
        "shadow_lift": 0.65,
        "color_restore": 0.92,
        "highlight_protect": 0.92,
        "black_anchor": 0.28,
        "deband": 0.60,
        "detail_sharp": 0.25,
        "grain": 0.15,
        "scene_gate": 0.60,
        "wb_strength": 0.25,
    },
    "標準": {
        "shadow_lift": 1.00,
        "color_restore": 0.96,
        "highlight_protect": 0.88,
        "black_anchor": 0.25,
        "deband": 0.65,
        "detail_sharp": 0.30,
        "grain": 0.20,
        "scene_gate": 0.50,
        "wb_strength": 0.35,
    },
    "強": {
        "shadow_lift": 1.55,
        "color_restore": 1.05,
        "highlight_protect": 0.78,
        "black_anchor": 0.20,
        "deband": 0.78,
        "detail_sharp": 0.34,
        "grain": 0.24,
        "scene_gate": 0.32,
        "wb_strength": 0.40,
    },
}

LEGACY_MODE_ALIASES = {
    "控えめ": "弱",
    "見やすさ優先": "強",
    "極暗": "強",
}


def normalize_rt_mode(name: str | None) -> str:
    """Map legacy AUTO mode labels to the simplified 弱 / 標準 / 強 labels."""
    if not name:
        return "標準"
    mapped = LEGACY_MODE_ALIASES.get(name, name)
    return mapped if mapped in RESTORE_PRESETS else "標準"


def get_restore_preset(name: str | None) -> dict:
    """Return the restore preset dict for a current or legacy mode name."""
    return RESTORE_PRESETS[normalize_rt_mode(name)]


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


def _smoothstep(x: float) -> float:
    c = _clamp(x, 0.0, 1.0)
    return c * c * (3.0 - 2.0 * c)


def _quantile_sorted(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = _clamp(q, 0.0, 1.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def analyze_restore_frame(
    img,
    highlight_protect: float = 0.88,
    scene_gate: float = 0.50,
    shadow_lift: float = 1.0,
) -> dict:
    """Compute scene gate, bright-region reference, shadow WB, and auto-exposure gamma.

    Expects a small Pillow image (e.g. 64x36). Uses pure Python/Pillow (no numpy required).
    """
    rgb_img = img.convert("RGB")
    if rgb_img.width > 64 or rgb_img.height > 36:
        rgb_img = rgb_img.resize((64, 36))
    pixels = list(rgb_img.getdata())
    n = len(pixels)
    if n == 0:
        return {
            "luma_ds": [],
            "frame_mean": 0.0,
            "p10_luma": 0.0,
            "p50_luma": 0.0,
            "p90_luma": 0.0,
            "deep_dark_frac": 0.0,
            "raw_scene_w": 0.0,
            "bright_luma_ref": 0.48,
            "bright_sat_ref": 0.30,
            "wb_gain": (1.0, 1.0, 1.0),
            "gamma_exp": 1.0,
        }

    hi_cut = 0.42 - 0.18 * _clamp(highlight_protect, 0.0, 1.0)
    lo_cut = max(0.05, hi_cut - 0.16)
    g = _clamp(scene_gate, 0.0, 1.0)
    deep_cut = 0.18 - 0.08 * g

    lumas = [0.0] * n
    deep_dark_count = 0
    bright_luma_sum = 0.0
    bright_sat_sum = 0.0
    bright_r = bright_g = bright_b = 0.0
    bright_w = 0.0
    dark_r = dark_g = dark_b = 0.0
    dark_w = 0.0
    y_sum = 0.0

    inv255 = 1.0 / 255.0
    for i, (r8, g8, b8) in enumerate(pixels):
        r = r8 * inv255
        gr = g8 * inv255
        b = b8 * inv255
        y = r * LUMA_R + gr * LUMA_G + b * LUMA_B
        lumas[i] = y
        y_sum += y
        if y < deep_cut:
            deep_dark_count += 1

        cmax = r if (r >= gr and r >= b) else (gr if gr >= b else b)
        cmin = r if (r <= gr and r <= b) else (gr if gr <= b else b)
        sat = (cmax - cmin) / (cmax + 1e-4)

        dm = _smoothstep((hi_cut - y) / max(1e-3, hi_cut - lo_cut))
        if dm < 0.15:
            bright_w += 1.0
            bright_luma_sum += y
            bright_sat_sum += sat
            bright_r += r
            bright_g += gr
            bright_b += b
        if dm > 0.01:
            dark_w += dm
            dark_r += r * dm
            dark_g += gr * dm
            dark_b += b * dm

    frame_mean = y_sum / n
    sorted_luma = sorted(lumas)
    p10 = _quantile_sorted(sorted_luma, 0.10)
    p50 = _quantile_sorted(sorted_luma, 0.50)
    p90 = _quantile_sorted(sorted_luma, 0.90)
    deep_dark_frac = deep_dark_count / n

    if g <= 0.01:
        raw_scene_w = 1.0
    else:
        mean_ceil = 0.36 - 0.10 * g
        p90_ceil = 0.62 - 0.16 * g
        area_start = 0.18 + 0.16 * g
        w_mean = _clamp((mean_ceil - frame_mean) / max(0.12, mean_ceil - 0.08), 0.0, 1.0)
        w_p90 = _clamp((p90_ceil - p90) / 0.28, 0.0, 1.0)
        w_area = _clamp((deep_dark_frac - area_start) / 0.28, 0.0, 1.0)
        raw_scene_w = max(w_mean, w_p90, w_area)

    if bright_w > 16.0:
        cur_bright_luma = _clamp(bright_luma_sum / bright_w, 0.34, 0.72)
        cur_bright_sat = _clamp(bright_sat_sum / bright_w, 0.15, 0.55)
        bm_r, bm_g, bm_b = bright_r / bright_w, bright_g / bright_w, bright_b / bright_w
        b_gray = max(1e-3, (bm_r + bm_g + bm_b) / 3.0)
        b_norm = (
            _clamp(bm_r / b_gray, 0.75, 1.30),
            _clamp(bm_g / b_gray, 0.75, 1.30),
            _clamp(bm_b / b_gray, 0.75, 1.30),
        )
    else:
        cur_bright_luma = 0.48
        cur_bright_sat = 0.30
        b_norm = (1.0, 1.0, 1.0)

    if dark_w > 8.0:
        dm_r, dm_g, dm_b = dark_r / dark_w, dark_g / dark_w, dark_b / dark_w
        d_gray = max(1e-3, (dm_r + dm_g + dm_b) / 3.0)
        wb_gain = (
            _clamp(b_norm[0] / max(1e-3, dm_r / d_gray), 0.78, 1.28),
            _clamp(b_norm[1] / max(1e-3, dm_g / d_gray), 0.78, 1.28),
            _clamp(b_norm[2] / max(1e-3, dm_b / d_gray), 0.78, 1.28),
        )
    else:
        wb_gain = (1.0, 1.0, 1.0)

    target_mean = _clamp(0.32 * (0.72 + 0.28 * shadow_lift), 0.18, 0.42)
    if frame_mean < target_mean:
        gamma_mean = math.log(target_mean) / math.log(max(frame_mean, 0.015))
        gamma_target = _clamp(gamma_mean, 0.36, 1.0)
    else:
        gamma_target = _clamp(1.0 - 0.32 * raw_scene_w * shadow_lift, 0.68, 1.0)
    gamma_exp = _clamp(
        1.0 - (1.0 - gamma_target) * min(1.0, raw_scene_w * (0.85 + 0.35 * shadow_lift)),
        0.36,
        1.0,
    )

    return {
        "luma_ds": lumas,
        "frame_mean": frame_mean,
        "p10_luma": p10,
        "p50_luma": p50,
        "p90_luma": p90,
        "deep_dark_frac": deep_dark_frac,
        "raw_scene_w": raw_scene_w,
        "bright_luma_ref": cur_bright_luma,
        "bright_sat_ref": cur_bright_sat,
        "wb_gain": wb_gain,
        "gamma_exp": gamma_exp,
    }


class TemporalRestoreState:
    """Flicker-free EMA smoothing with automatic scene-cut reset."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._prev_luma_ds: list[float] | None = None
        self.scene_w: float | None = None
        self.bright_luma_ref: float = 0.48
        self.bright_sat_ref: float = 0.30
        self.wb_gain: tuple[float, float, float] = (1.0, 1.0, 1.0)
        self.gamma_exp: float = 1.0
        self.frame_seed: float = 0.0

    def update(self, stats: dict, temporal_smooth: float = 0.70) -> dict:
        luma_ds = stats.get("luma_ds") or []
        scene_cut = False
        if (
            self._prev_luma_ds is not None
            and len(self._prev_luma_ds) == len(luma_ds)
            and len(luma_ds) > 0
        ):
            diff = sum(abs(a - b) for a, b in zip(luma_ds, self._prev_luma_ds)) / len(luma_ds)
            if diff > 0.18:
                scene_cut = True
        self._prev_luma_ds = luma_ds

        if scene_cut or self.scene_w is None or temporal_smooth <= 0.01:
            alpha = 0.0
        else:
            alpha = _clamp(temporal_smooth, 0.0, 0.95)

        raw_w = float(stats.get("raw_scene_w", 0.0))
        raw_bl = float(stats.get("bright_luma_ref", 0.48))
        raw_bs = float(stats.get("bright_sat_ref", 0.30))
        raw_wb = stats.get("wb_gain", (1.0, 1.0, 1.0))
        raw_gamma = float(stats.get("gamma_exp", 1.0))

        if alpha == 0.0:
            self.scene_w = raw_w
            self.bright_luma_ref = raw_bl
            self.bright_sat_ref = raw_bs
            self.wb_gain = (float(raw_wb[0]), float(raw_wb[1]), float(raw_wb[2]))
            self.gamma_exp = raw_gamma
        else:
            inv = 1.0 - alpha
            self.scene_w = alpha * self.scene_w + inv * raw_w
            self.bright_luma_ref = alpha * self.bright_luma_ref + inv * raw_bl
            self.bright_sat_ref = alpha * self.bright_sat_ref + inv * raw_bs
            self.wb_gain = (
                alpha * self.wb_gain[0] + inv * float(raw_wb[0]),
                alpha * self.wb_gain[1] + inv * float(raw_wb[1]),
                alpha * self.wb_gain[2] + inv * float(raw_wb[2]),
            )
            self.gamma_exp = alpha * self.gamma_exp + inv * raw_gamma

        if self.scene_w < 0.005:
            self.scene_w = 0.0
        self.frame_seed = (self.frame_seed + 1.0) % 1000.0

        return {
            "scene_cut": scene_cut,
            "scene_w": self.scene_w,
            "bright_luma_ref": self.bright_luma_ref,
            "bright_sat_ref": self.bright_sat_ref,
            "wb_gain": self.wb_gain,
            "gamma_exp": self.gamma_exp,
            "frame_seed": self.frame_seed,
        }


def build_restore_shader_opts(
    *,
    enable: float,
    mode: str,
    preset: dict,
    temporal: dict,
    overlay: bool = False,
) -> dict[str, float]:
    """Build lv_* shader parameter dict for lumveil_luma_restore.glsl."""
    wb = temporal.get("wb_gain", (1.0, 1.0, 1.0))
    wb_g = max(1e-3, float(wb[1]))
    return {
        "lv_enable": _clamp(enable, 0.0, 1.0),
        "lv_mode": 1.0 if mode == "local_retinex" else 0.0,
        "lv_shadow_lift": _clamp(preset.get("shadow_lift", 1.0), 0.0, 2.0),
        "lv_color_restore": _clamp(preset.get("color_restore", 0.96), 0.0, 2.0),
        "lv_highlight_protect": _clamp(preset.get("highlight_protect", 0.88), 0.0, 1.0),
        "lv_black_anchor": _clamp(preset.get("black_anchor", 0.25), 0.0, 1.0),
        "lv_deband": _clamp(preset.get("deband", 0.65), 0.0, 1.0),
        "lv_detail_sharp": _clamp(preset.get("detail_sharp", 0.30), 0.0, 1.0),
        "lv_grain": _clamp(preset.get("grain", 0.20), 0.0, 1.0),
        "lv_wb_strength": _clamp(preset.get("wb_strength", 0.35), 0.0, 1.0),
        "lv_wb_r": _clamp(float(wb[0]) / wb_g, 0.75, 1.30),
        "lv_wb_b": _clamp(float(wb[2]) / wb_g, 0.75, 1.30),
        "lv_bright_luma": _clamp(temporal.get("bright_luma_ref", 0.48), 0.30, 0.75),
        "lv_gamma_exp": _clamp(temporal.get("gamma_exp", 1.0), 0.36, 1.0),
        "lv_overlay": 1.0 if overlay else 0.0,
    }
