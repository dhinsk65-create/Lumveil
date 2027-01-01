"""Unit & libmpv integration tests for Lumveil v2.2.0 features."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import lumveil_gpu
import lumveil_restore


class LumaRestoreModuleTests(unittest.TestCase):
    def test_dark_frame_opens_scene_gate_and_lowers_gamma(self):
        img = Image.new("RGB", (64, 36), (12, 14, 18))
        stats = lumveil_restore.analyze_restore_frame(img, highlight_protect=0.88, scene_gate=0.50, shadow_lift=1.0)
        self.assertGreater(stats["raw_scene_w"], 0.8)
        self.assertLess(stats["gamma_exp"], 0.8)

    def test_bright_frame_keeps_scene_gate_closed(self):
        img = Image.new("RGB", (64, 36), (190, 195, 200))
        stats = lumveil_restore.analyze_restore_frame(img, highlight_protect=0.88, scene_gate=0.50, shadow_lift=1.0)
        self.assertEqual(stats["raw_scene_w"], 0.0)
        self.assertAlmostEqual(stats["gamma_exp"], 1.0, places=4)

    def test_temporal_state_smooths_and_resets_on_scene_cut(self):
        state = lumveil_restore.TemporalRestoreState()
        dark = lumveil_restore.analyze_restore_frame(Image.new("RGB", (64, 36), (15, 15, 15)))
        bright = lumveil_restore.analyze_restore_frame(Image.new("RGB", (64, 36), (220, 220, 220)))

        s1 = state.update(dark, temporal_smooth=0.70)
        self.assertAlmostEqual(s1["scene_w"], dark["raw_scene_w"], places=4)

        # Sudden bright cut (> 0.18 mean diff) resets immediately
        s2 = state.update(bright, temporal_smooth=0.90)
        self.assertTrue(s2["scene_cut"])
        self.assertEqual(s2["scene_w"], 0.0)

    def test_shader_opts_stay_within_vo_gpu_param_limit(self):
        state = lumveil_restore.TemporalRestoreState()
        stats = lumveil_restore.analyze_restore_frame(Image.new("RGB", (64, 36), (20, 20, 25)))
        t = state.update(stats)
        opts = lumveil_restore.build_restore_shader_opts(
            enable=0.9,
            mode="local_retinex",
            preset=lumveil_restore.RESTORE_PRESETS["標準"],
            temporal=t,
            overlay=True,
        )
        self.assertLessEqual(len(opts), 16)
        self.assertEqual(opts["lv_mode"], 1.0)
        self.assertEqual(opts["lv_overlay"], 1.0)
        self.assertIn("lv_wb_r", opts)
        self.assertIn("lv_wb_b", opts)

    def test_legacy_mode_aliases_normalize_to_simplified_labels(self):
        self.assertEqual(lumveil_restore.normalize_rt_mode("控えめ"), "弱")
        self.assertEqual(lumveil_restore.normalize_rt_mode("見やすさ優先"), "強")
        self.assertEqual(lumveil_restore.normalize_rt_mode("極暗"), "強")
        self.assertEqual(lumveil_restore.normalize_rt_mode("標準"), "標準")
        self.assertEqual(lumveil_restore.normalize_rt_mode("不明な値"), "標準")
        self.assertEqual(lumveil_restore.get_restore_preset("控えめ"), lumveil_restore.RESTORE_PRESETS["弱"])
        self.assertEqual(lumveil_restore.get_restore_preset("極暗"), lumveil_restore.RESTORE_PRESETS["強"])


class GpuDetectionModuleTests(unittest.TestCase):
    def test_vendor_classification_and_summary(self):
        info = lumveil_gpu.summarize_adapters([
            "Intel(R) Graphics",
            "NVIDIA GeForce RTX 5070 Ti",
            "Microsoft Basic Display Adapter",
        ])
        self.assertEqual(info["primary_vendor"], "nvidia")
        self.assertTrue(info["has_nvidia"])
        self.assertTrue(info["has_intel"])
        self.assertFalse(info["has_amd"])
        self.assertEqual(len(info["adapters"]), 2)

        amd_info = lumveil_gpu.summarize_adapters(["AMD Radeon RX 9070 XT"])
        self.assertEqual(amd_info["primary_vendor"], "amd")
        self.assertTrue(amd_info["has_amd"])
        self.assertFalse(amd_info["has_nvidia"])

    def test_recommended_hwdec_and_vf_chain_mutual_exclusion(self):
        self.assertEqual(lumveil_gpu.recommended_hwdec(None, use_amf_frc=True), "d3d11va")
        self.assertEqual(lumveil_gpu.recommended_hwdec(None, use_rtx_vsr=True), "d3d11va")
        self.assertEqual(lumveil_gpu.recommended_hwdec(None, use_denoise=True), "d3d11va-copy")
        self.assertEqual(lumveil_gpu.recommended_hwdec(None), "auto-safe")

        self.assertEqual(lumveil_gpu.build_vf_chain(amf_frc_effective=True, rtx_vsr_effective=True, denoise=True), "amf_frc=fallback=yes")
        self.assertEqual(lumveil_gpu.build_vf_chain(rtx_vsr_effective=True, denoise=True), "d3d11vpp=scaling-mode=nvidia")
        self.assertEqual(lumveil_gpu.build_vf_chain(denoise=True), "hqdn3d")
        self.assertEqual(lumveil_gpu.build_vf_chain(), "")


class ShaderAndAtomicRetryTests(unittest.TestCase):
    def test_atomic_write_json_retries_transient_permission_error(self):
        import lumveil

        real_replace = os.replace
        calls = {"n": 0}

        def flaky_replace(src, dst):
            calls["n"] += 1
            if calls["n"] < 3:
                raise PermissionError("simulated AV lock")
            return real_replace(src, dst)

        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            target = Path(tmp) / "settings.json"
            with patch.object(os, "replace", side_effect=flaky_replace):
                lumveil._atomic_write_json(target, {"v": "2.2.0"})
            self.assertEqual(calls["n"], 3)
            self.assertIn("2.2.0", target.read_text(encoding="utf-8"))

    def test_luma_restore_shader_loads_without_errors_in_mpv(self):
        os.environ["PATH"] = str(ROOT) + os.pathsep + os.environ.get("PATH", "")
        import mpv
        import time

        shader = str(ROOT / "shaders" / "lumveil_luma_restore.glsl")
        for vo in ("gpu", "gpu-next"):
            logs = []

            def handler(level, prefix, text):
                if level in ("error", "fatal"):
                    logs.append(f"[{level}] {prefix}: {text.strip()}")

            player = mpv.MPV(vo=vo, gpu_api="d3d11", ao="null", loglevel="error",
                             log_handler=handler, osc="no", pause=True, idle="yes")
            try:
                player.command("change-list", "glsl-shaders", "append", shader)
                player.command("set", "glsl-shader-opts", "lv_enable=0.800,lv_mode=0.000,lv_shadow_lift=1.000")
                player.play("av://lavfi:testsrc=size=320x180:rate=10:duration=0.4")
                time.sleep(0.35)
            finally:
                player.terminate()
            self.assertEqual(logs, [], f"vo={vo} reported shader errors: {logs}")


if __name__ == "__main__":
    unittest.main()
