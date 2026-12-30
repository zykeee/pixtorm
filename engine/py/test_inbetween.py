"""Model-free unit tests for local in-between generation, budget expansion and safety net."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "vendor" / "solstice_nodes"))

try:
    import inbetween as ib
    import motion_recipes as recipes
    import recipe_ops as ops

    HAVE_DEPS = True
except Exception as exc:  # pragma: no cover - optional local Python deps
    IMPORT_ERROR = exc
    HAVE_DEPS = False


def _base():
    img = np.zeros((32, 32, 4), np.uint8)
    img[6:28, 10:22] = (200, 40, 40, 255)
    img[10:18, 16:24] = (40, 200, 40, 255)
    img[24:28, 12:20] = (40, 40, 200, 255)
    return img


def _pose(color, y0=6, x0=10, y1=28, x1=22):
    img = np.zeros((32, 32, 4), np.uint8)
    img[y0:y1, x0:x1] = color
    return img


def _colors(frame):
    px = frame[..., :3][frame[..., 3] > 127]
    return {tuple(int(v) for v in row) for row in px}


@unittest.skipUnless(HAVE_DEPS, "Solstice Python dependencies are not installed")
class InbetweenTests(unittest.TestCase):
    def test_parse_mode(self):
        self.assertEqual(ib.parse_mode(None), "auto")
        self.assertEqual(ib.parse_mode(""), "auto")
        self.assertEqual(ib.parse_mode(True), "auto")
        self.assertEqual(ib.parse_mode(False), "off")
        self.assertEqual(ib.parse_mode("off"), "off")
        self.assertEqual(ib.parse_mode("none"), "off")
        self.assertEqual(ib.parse_mode("deterministic"), "deterministic")
        self.assertEqual(ib.parse_mode("neural"), "neural")
        self.assertEqual(ib.parse_mode("weird"), "auto")

    def test_allocate_inbetween_counts(self):
        self.assertEqual(ib.allocate_inbetween_counts(0, 5), [])
        self.assertEqual(ib.allocate_inbetween_counts(4, 0), [0, 0, 0, 0])
        self.assertEqual(ib.allocate_inbetween_counts(4, 4), [1, 1, 1, 1])
        self.assertEqual(ib.allocate_inbetween_counts(4, 8), [2, 2, 2, 2])
        self.assertEqual(sum(ib.allocate_inbetween_counts(4, 5)), 5)
        self.assertTrue(all(c <= 2 for c in ib.allocate_inbetween_counts(4, 5)))
        spread = ib.allocate_inbetween_counts(6, 2)
        self.assertEqual(sum(spread), 2)
        self.assertEqual(spread.count(1), 2)
        self.assertLessEqual(max(ib.allocate_inbetween_counts(3, 20)), 2)

    def test_off_returns_frames_unchanged(self):
        base = _base()
        p1 = _pose((40, 200, 40, 255), y0=8)
        p2 = _pose((40, 40, 200, 255), y0=10)
        res = ib.expand_keyframes([base, p1, p2, base], base, mode="off")
        self.assertEqual(len(res.frames), 4)
        self.assertEqual(res.meta["method"], "none")
        self.assertEqual(res.meta["inserted"], 0)
        for got, want in zip(res.frames, [base, p1, p2, base]):
            self.assertTrue(np.array_equal(got, want))

    def test_expand_budget_endpoints_and_palette_alignment(self):
        base = _base()
        poses = [
            _pose((200, 40, 40, 255), y0=6),
            _pose((40, 200, 40, 255), y0=10, x0=8, x1=20),
            _pose((40, 40, 200, 255), y0=8, x0=12, x1=24),
        ]
        frames = [base, poses[0], poses[1], poses[2], base]
        res = ib.expand_keyframes(frames, base, mode="deterministic", palette_lock=True, max_frames=12)
        self.assertEqual(len(res.frames), 12)
        self.assertEqual(res.meta["method"], "deterministic")
        self.assertEqual(res.meta["model"], "deterministic")
        self.assertEqual(res.meta["inserted"], 7)
        self.assertEqual(res.meta["transitions"], 4)
        self.assertTrue(np.array_equal(res.frames[0], base))
        self.assertTrue(np.array_equal(res.frames[-1], base))
        base_colors = ib.palette_of(base)
        bb = ib.bbox(base)
        for frame in res.frames:
            self.assertEqual(frame.shape, (32, 32, 4))
            self.assertTrue(set(frame[..., 3].ravel().tolist()) <= {0, 255})
            self.assertTrue(_colors(frame) <= base_colors)
            fb = ib.bbox(frame)
            self.assertEqual(fb[2], bb[2])
            self.assertLessEqual(
                abs((fb[1] + fb[3]) / 2.0 - (bb[1] + bb[3]) / 2.0), 0.5)

    def test_small_budget_and_identical_transitions(self):
        base = _base()
        p = _pose((40, 200, 40, 255), y0=10)
        # 11 frames, 1 frame budget -> only one in-between inserted.
        frames = [base] + [p] * 9 + [base]
        res = ib.expand_keyframes(frames, base, mode="deterministic", max_frames=12)
        self.assertEqual(len(res.frames), 12)
        self.assertEqual(res.meta["inserted"], 1)
        self.assertEqual(res.meta["transitions"], 2)
        # identical consecutive frames are not transitions
        same = ib.expand_keyframes([base, base, p, p], base, mode="deterministic", max_frames=12)
        self.assertEqual(same.meta["transitions"], 1)
        self.assertEqual(same.meta["inserted"], 2)
        self.assertEqual(len(same.frames), 6)

    def test_auto_skips_large_pose_changes(self):
        base = _base()
        a = _pose((255, 255, 255, 255), y0=4, x0=4, x1=12)
        b = _pose((255, 255, 0, 255), y0=18, x0=20, x1=28)
        self.assertGreater(ib.transition_change(a, b), ib.AUTO_MAX_CHANGE)
        auto = ib.expand_keyframes([base, a, b, base], base, mode="auto", max_frames=12)
        self.assertEqual(auto.meta["inserted"], 0)
        self.assertEqual(auto.meta["method"], "none")
        self.assertEqual(auto.meta["skipped_transitions"], 3)
        explicit = ib.expand_keyframes([base, a, b, base], base, mode="deterministic", max_frames=12)
        self.assertGreater(explicit.meta["inserted"], 0)

        # Small changes are still interpolated in auto mode.
        c = _pose((40, 200, 40, 255), y0=8, x0=10, x1=22)
        d = _pose((40, 200, 40, 255), y0=9, x0=10, x1=22)
        self.assertLess(ib.transition_change(c, d), ib.AUTO_MAX_CHANGE)
        small = ib.expand_keyframes([c, d], base, mode="auto", max_frames=12)
        self.assertGreater(small.meta["inserted"], 0)

    def test_loop_inserts_seam_inbetween(self):
        base = _base()
        p1 = _pose((200, 40, 40, 255), y0=6)
        p2 = _pose((40, 200, 40, 255), y0=10)
        p3 = _pose((40, 40, 200, 255), y0=8, x0=12, x1=24)
        res = ib.expand_keyframes([p1, p2, p3], base, mode="deterministic", max_frames=6, loop=True)
        self.assertEqual(len(res.frames), 6)
        self.assertEqual(res.meta["transitions"], 3)
        self.assertEqual(res.meta["inserted"], 3)
        # last frame is the seam in-between (p3 -> p1), not p1 itself
        self.assertFalse(np.array_equal(res.frames[-1], p1))
        self.assertTrue(_colors(res.frames[-1]) <= ib.palette_of(base))

    def test_deterministic_fallback_validity(self):
        base = _base()
        a = _pose((255, 255, 255, 255), y0=6, x0=6, x1=16)
        b = _pose((255, 255, 0, 255), y0=12, x0=14, x1=26)
        mid = ib.deterministic_inbetween(a, b, base, 0.5, palette_lock=True)
        self.assertEqual(mid.shape, (32, 32, 4))
        self.assertTrue(_colors(mid) <= ib.palette_of(base))
        self.assertEqual(ib.palette_fraction(mid, base), 1.0)
        self.assertEqual(ib.palette_fraction(a, base), 0.0)
        bb, fb = ib.bbox(base), ib.bbox(mid)
        self.assertEqual(fb[2], bb[2])
        self.assertLessEqual(abs((fb[1] + fb[3]) / 2.0 - (bb[1] + bb[3]) / 2.0), 0.5)
        self.assertTrue(set(mid[..., 3].ravel().tolist()) <= {0, 255})
        # identical endpoints simply finalize the frame
        same = ib.deterministic_inbetween(a, a, base, 0.5, palette_lock=True)
        self.assertTrue(_colors(same) <= ib.palette_of(base))
        # intermediate weights stay palette locked
        for t in (1.0 / 3.0, 2.0 / 3.0):
            for variant in (ib.deterministic_inbetween(a, b, base, t),
                            ib.deterministic_inbetween(b, a, base, t)):
                self.assertTrue(_colors(variant) <= ib.palette_of(base))

    def test_custom_recipe_inbetween_flags_and_safety_net(self):
        from unittest import mock

        base = _base()
        off_pose = np.zeros((32, 32, 4), np.uint8)
        off_pose[2:20, 2:10] = (255, 255, 255, 255)  # off-palette, off-centre, off-baseline
        off_pose2 = np.zeros((32, 32, 4), np.uint8)
        off_pose2[4:22, 18:24] = (12, 240, 77, 255)
        plan = {
            "id": "test", "label": "Test", "poses": ["one", "two"],
            "sequence": ["base", 1, 2, "base"], "frameMs": 100, "loop": False,
        }
        params = {
            "view": "side", "category": "character", "frames": 4, "seed": 1,
            "pose_plan": plan, "palette_lock": True, "inbetween": "deterministic",
        }
        with mock.patch.object(ops, "pose_keyframes", return_value=[off_pose, off_pose2]):
            res = recipes.run_motion(recipes.get_recipe("custom"), None, base, "a hero, side view", params)
        self.assertEqual(res.meta["inbetween"]["method"], "deterministic")
        self.assertEqual(res.meta["inbetween"]["inserted"], 6)
        self.assertEqual(len(res.frames), 10)
        base_colors = ib.palette_of(base)
        bb = ib.bbox(base)
        for frame in res.frames:
            self.assertTrue(_colors(frame) <= base_colors)
            fb = ib.bbox(frame)
            self.assertEqual(fb[2], bb[2])
            self.assertLessEqual(abs((fb[1] + fb[3]) / 2.0 - (bb[1] + bb[3]) / 2.0), 0.5)
        self.assertTrue(np.array_equal(res.frames[0], base))
        self.assertTrue(np.array_equal(res.frames[-1], base))

        params_off = dict(params, inbetween="off")
        with mock.patch.object(ops, "pose_keyframes", return_value=[off_pose, off_pose2]):
            off = recipes.run_motion(recipes.get_recipe("custom"), None, base, "a hero, side view", params_off)
        self.assertEqual(off.meta["inbetween"]["method"], "none")
        self.assertEqual(off.meta["inbetween"]["inserted"], 0)
        self.assertEqual(len(off.frames), 4)
        for frame in off.frames:
            self.assertTrue(_colors(frame) <= base_colors)
            self.assertEqual(ib.bbox(frame)[2], bb[2])

    def test_fixed_pose_recipe_safety_net(self):
        from unittest import mock

        base = _base()
        off = np.zeros((32, 32, 4), np.uint8)
        off[1:17, 1:9] = (250, 5, 250, 255)
        off2 = np.zeros((32, 32, 4), np.uint8)
        off2[2:24, 18:30] = (5, 250, 5, 255)
        off3 = np.zeros((32, 32, 4), np.uint8)
        off3[5:28, 12:20] = (5, 5, 250, 255)
        with mock.patch.object(ops, "pose_keyframes", return_value=[off, off2, off3]):
            res = recipes.run_motion(
                recipes.get_recipe("slash"), None, base, "a knight with a sword, side view",
                {"view": "side", "category": "character", "frames": 4, "seed": 1, "palette_lock": True},
            )
        self.assertEqual(len(res.frames), 4)
        base_colors = ib.palette_of(base)
        bb = ib.bbox(base)
        for frame in res.frames:
            self.assertTrue(_colors(frame) <= base_colors)
            self.assertEqual(ib.bbox(frame)[2], bb[2])
            self.assertLessEqual(
                abs((ib.bbox(frame)[1] + ib.bbox(frame)[3]) / 2.0 - (bb[1] + bb[3]) / 2.0), 0.5)

    def test_neural_checkpoint_smoke_if_present(self):
        path = ib.resolve_model_path()
        if path is None:
            self.skipTest("no local inbetween checkpoint")
        model = ib.load_neural(path)
        base = _base()
        a = _pose((200, 40, 40, 255), y0=6, x0=8, x1=18)
        b = _pose((40, 200, 40, 255), y0=10, x0=14, x1=24)
        out1 = ib.neural_inbetween(a, b, base, 0.5, model, palette_lock=True)
        out2 = ib.neural_inbetween(a, b, base, 0.5, model, palette_lock=True)
        self.assertEqual(out1.shape, (32, 32, 4))
        self.assertTrue(np.array_equal(out1, out2))
        self.assertTrue(_colors(out1) <= ib.palette_of(base))
        self.assertEqual(ib.palette_fraction(out1, base), 1.0)
        bb, fb = ib.bbox(base), ib.bbox(out1)
        self.assertEqual(fb[2], bb[2])
        self.assertLessEqual(abs((fb[1] + fb[3]) / 2.0 - (bb[1] + bb[3]) / 2.0), 0.5)

        expanded = ib.expand_keyframes([base, a, b, base], base, mode="neural", max_frames=12)
        self.assertIn(expanded.meta["method"], ("neural", "deterministic"))
        self.assertGreater(expanded.meta["inserted"], 0)
        self.assertEqual(len(expanded.frames), 4 + expanded.meta["inserted"])
        self.assertLessEqual(len(expanded.frames), 12)


if __name__ == "__main__":
    unittest.main()
