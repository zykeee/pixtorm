"""Unit tests for the local motion recipe registry and deterministic pixel helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "vendor" / "solstice_nodes"))

try:
    import motion_recipes as recipes
    import recipe_ops as ops

    HAVE_DEPS = True
except Exception as exc:  # pragma: no cover - optional local Python deps
    IMPORT_ERROR = exc
    HAVE_DEPS = False


def _blank():
    return np.zeros((32, 32, 4), np.uint8)


def _sprite():
    img = _blank()
    img[4:28, 10:22] = (200, 40, 40, 255)
    img[8:20, 16:28] = (40, 200, 40, 255)
    img[0:4, 12:20] = (240, 240, 240, 255)
    return img


@unittest.skipUnless(HAVE_DEPS, "Solstice Python dependencies are not installed")
class RecipeRegistryTests(unittest.TestCase):
    def test_registry_covers_legacy_and_new_actions(self):
        for motion in ("static", "walk", "hop", "idle", "run", "jump", "hurt", "emote",
                       "slash", "cast", "shoot", "block"):
            self.assertIn(motion, recipes.RECIPES)
        for motion in ("run", "jump", "hurt", "emote", "slash", "cast", "shoot", "block"):
            recipe = recipes.get_recipe(motion)
            self.assertTrue(recipe.transforms)
            self.assertTrue(recipe.description)
            self.assertEqual(recipe.categories, ("character",))
        self.assertEqual(recipes.get_recipe("static").frame_ms, 120)
        self.assertEqual(recipes.get_recipe("run").frame_ms, 80)
        self.assertTrue(recipes.get_recipe("run").loop)
        self.assertFalse(recipes.get_recipe("jump").loop)
        for motion in ("run", "jump", "hurt", "emote", "slash", "cast", "shoot", "block"):
            self.assertFalse(recipes.get_recipe(motion).experimental)

    def test_recipe_catalog_is_serializable(self):
        catalog = recipes.recipe_catalog()
        ids = {r["id"] for r in catalog}
        self.assertIn("walk", ids)
        self.assertIn("slash", ids)
        self.assertTrue(all(isinstance(r["description"], str) for r in catalog))

    def test_coerce_frames_preserves_legacy_behaviour(self):
        walk = recipes.get_recipe("walk")
        hop = recipes.get_recipe("hop")
        idle = recipes.get_recipe("idle")
        self.assertEqual(recipes.coerce_frames(walk, None), 6)
        self.assertEqual(recipes.coerce_frames(walk, 4), 4)
        self.assertEqual(recipes.coerce_frames(walk, 8), 8)
        self.assertEqual(recipes.coerce_frames(hop, None), 4)
        self.assertEqual(recipes.coerce_frames(idle, 2), 2)
        self.assertEqual(recipes.coerce_frames(idle, 5), 4)
        self.assertEqual(recipes.coerce_frames(recipes.get_recipe("static"), 8), 1)
        self.assertEqual(recipes.coerce_frames(recipes.get_recipe("jump"), 4), 6)

    def test_validate_request_views_and_categories(self):
        slash = recipes.get_recipe("slash")
        with self.assertRaisesRegex(ValueError, "requires a side view"):
            recipes.validate_request(slash, {"view": "front", "category": "character"})
        view, frames = recipes.validate_request(slash, {"view": "side", "category": "character"})
        self.assertEqual((view, frames), ("side", 4))

        with self.assertRaisesRegex(ValueError, "not available for category 'item'"):
            recipes.validate_request(slash, {"view": "side", "category": "item"})

        emote = recipes.get_recipe("emote")
        with self.assertRaisesRegex(ValueError, "supports views: front, side"):
            recipes.validate_request(emote, {"view": "back", "category": "character"})

        jump = recipes.get_recipe("jump")
        with self.assertRaisesRegex(ValueError, "requires a side view|supports views"):
            recipes.validate_request(jump, {"view": "back", "category": "character"})

        walk = recipes.get_recipe("walk")
        self.assertEqual(recipes.validate_request(walk, {"view": "auto", "category": "item"})[0], "auto")

    def test_unknown_motion_errors(self):
        with self.assertRaisesRegex(ValueError, "unsupported motion: nope"):
            recipes.get_recipe("nope")


@unittest.skipUnless(HAVE_DEPS, "Solstice Python dependencies are not installed")
class DeterministicOpsTests(unittest.TestCase):
    def test_rotate_identity_and_quarter_turn(self):
        img = _sprite()
        self.assertTrue(np.array_equal(ops.rotate_rgba(img, 0, (16, 16)), img))
        dot = _blank()
        dot[8, 16] = (255, 255, 255, 255)
        rot = ops.rotate_rgba(dot, 90, (16, 16))
        ys, xs = np.nonzero(rot[..., 3] > 127)
        self.assertEqual(len(ys), 1)
        self.assertEqual((int(xs[0]), int(ys[0])), (24, 16))

    def test_shift_lean_and_tilt(self):
        img = _sprite()
        shifted = ops.shift_rgba(img, 0, 1)
        self.assertTrue(np.array_equal(shifted[:, 1:], img[:, :-1]))
        self.assertTrue(np.array_equal(ops.lean_upper(img, 20, 1)[:20], shifted[:20]))
        self.assertTrue(np.array_equal(ops.lean_upper(img, 20, 1)[20:], img[20:]))
        tilted = ops.tilt_upper(img, 20, 2)
        self.assertTrue(np.array_equal(tilted[20:], img[20:]))
        self.assertFalse(np.array_equal(tilted[:20], img[:20]))

    def test_flash_and_glow_stay_in_base_palette(self):
        img = _sprite()
        base_colors = set(map(tuple, img[..., :3][img[..., 3] > 127]))
        flashed = ops.flash_frame(img, img, 0.5)
        flash_colors = set(map(tuple, flashed[..., :3][flashed[..., 3] > 127]))
        self.assertTrue(flash_colors <= base_colors)
        colors = ops.palette_colors(img)
        self.assertEqual(colors[0], (240, 240, 240))
        glow = ops.add_glow(img, 30, 2, 2, colors)
        glow_colors = set(map(tuple, glow[..., :3][glow[..., 3] > 127]))
        self.assertTrue(glow_colors <= base_colors)
        self.assertGreater(int((glow[..., 3] > 127).sum()), int((img[..., 3] > 127).sum()))

    def test_copy_and_composite(self):
        img = _sprite()
        mask = np.zeros((32, 32), bool)
        mask[8:20, 16:28] = True
        layer = ops.cut_mask(img, mask)
        body = ops.erase_mask(img, mask)
        opaque = int((img[..., 3] > 127).sum())
        cut = int((mask & (img[..., 3] > 127)).sum())
        self.assertEqual(int((layer[..., 3] > 127).sum()), cut)
        self.assertEqual(int((body[..., 3] > 127).sum()), opaque - cut)
        rebuilt = ops.composite_over(body, layer)
        self.assertTrue(np.array_equal(rebuilt, img))

    def test_paper_doll(self):
        base = _blank()
        base[20:30, 10:20] = (10, 20, 30, 255)
        layer = _blank()
        layer[10:25, 10:20] = (200, 100, 50, 255)
        front = ops.paper_doll(base, layer)
        behind = ops.paper_doll(base, layer, behind=True)
        self.assertTrue(np.array_equal(front[22, 15], layer[22, 15]))
        self.assertTrue(np.array_equal(behind[22, 15], base[22, 15]))
        self.assertEqual(tuple(behind[15, 15]), (200, 100, 50, 255))

    def test_weapon_caption_helpers(self):
        prompt = "a red knight in silver armor holding a small sword, side view"
        self.assertEqual(ops.find_weapon(prompt), "sword")
        self.assertEqual(ops.melee_weapon(prompt), "sword")
        self.assertEqual(ops.melee_weapon("a mage with staves, front view"), "staff")
        self.assertEqual(ops.melee_weapon("a knight with a shield, side view"), "sword")
        self.assertEqual(ops.melee_weapon("a simple slime, side view"), "sword")
        query = ops.weapon_query_caption(prompt, "golden")
        self.assertEqual(query, "a red knight in silver armor holding a golden sword, side view")
        stripped = ops.strip_weapon_caption(prompt)
        self.assertEqual(stripped, "a red knight in silver armor, side view")
        self.assertIsNone(ops.weapon_query_caption("a simple slime, side view"))

    def test_pose_prompt_inserts_before_view(self):
        self.assertEqual(
            ops.pose_prompt("a hooded ninja, side view", "swinging a sword downward"),
            "a hooded ninja, swinging a sword downward, side view",
        )
        self.assertEqual(ops.pose_prompt("a cat", "running"), "a cat, running")

    def test_align_to_base_keeps_feet_on_baseline(self):
        base = _sprite()
        other = _blank()
        other[6:24, 4:12] = (10, 20, 30, 255)
        aligned = ops.align_to_base(base, other)
        b = ops._bbox(base)
        a = ops._bbox(aligned)
        self.assertEqual(a[2], b[2])
        self.assertEqual(round((a[1] + a[3]) / 2), round((b[1] + b[3]) / 2))

    def test_pose_handlers_assemble_keyframe_sequences(self):
        from unittest import mock

        base = _blank()
        base[4:14, 8:24] = (200, 10, 10, 255)
        base[14:24, 8:24] = (10, 200, 10, 255)
        base[24:28, 8:24] = (10, 10, 200, 255)

        def frame(color, y=4):
            f = _blank()
            f[y:28, 8:24] = color
            return f

        a, b, c = frame((200, 10, 10, 255)), frame((10, 200, 10, 255)), frame((10, 10, 200, 255))

        with mock.patch.object(ops, "pose_keyframes", return_value=[a, b]):
            r = recipes.run_motion(recipes.get_recipe("run"), None, base, "a hero",
                                   {"view": "side", "category": "character", "frames": 6, "seed": 1})
            self.assertEqual(len(r.frames), 6)
            self.assertTrue(np.array_equal(r.frames[0], a))
            self.assertTrue(np.array_equal(r.frames[1], b))
            self.assertTrue(np.array_equal(r.frames[2], a))

            j = recipes.run_motion(recipes.get_recipe("jump"), None, base, "a hero",
                                   {"view": "side", "category": "character", "frames": 6, "seed": 1})
            self.assertEqual(len(j.frames), 6)
            self.assertTrue(np.array_equal(j.frames[0], base))
            self.assertTrue(np.array_equal(j.frames[-1], base))
            self.assertLess(int(np.nonzero(j.frames[2][..., 3] > 127)[0].min()),
                            int(np.nonzero(a[..., 3] > 127)[0].min()))

        with mock.patch.object(ops, "pose_keyframes", return_value=[a, b, c]):
            s = recipes.run_motion(recipes.get_recipe("slash"), None, base, "a knight with a staff",
                                   {"view": "side", "category": "character", "frames": 4, "seed": 1})
            self.assertEqual(len(s.frames), 4)
            self.assertTrue(np.array_equal(s.frames[0], base))
            self.assertEqual(s.meta["weapon"], "staff")

        with mock.patch.object(ops, "pose_keyframes", return_value=[a]):
            e = recipes.run_motion(recipes.get_recipe("emote"), None, base, "a hero",
                                   {"view": "front", "category": "character", "frames": 4,
                                    "seed": 1, "expression": "happy"})
            self.assertEqual(len(e.frames), 4)
            self.assertEqual(e.mode, "happy")

            k = recipes.run_motion(recipes.get_recipe("block"), None, base, "a hero",
                                   {"view": "front", "category": "character", "frames": 4, "seed": 1})
            self.assertEqual(len(k.frames), 4)
            self.assertFalse(np.array_equal(k.frames[0], k.frames[1]))

        pose_plan = {
            "id": "pounce", "label": "Pounce", "poses": ["crouching low", "leaping forward"],
            "sequence": ["base", 1, 2, "base"], "frameMs": 110, "loop": False,
        }
        with mock.patch.object(ops, "pose_keyframes", return_value=[a, b]):
            custom_res = recipes.run_motion(
                recipes.get_recipe("custom"), None, base, "a red fox, side view",
                {"view": "side", "category": "character", "frames": 4, "seed": 1,
                 "pose_plan": pose_plan, "inbetween": "off"},
            )
            self.assertEqual(len(custom_res.frames), 4)
            self.assertTrue(np.array_equal(custom_res.frames[0], base))
            self.assertTrue(np.array_equal(custom_res.frames[1], a))
            self.assertTrue(np.array_equal(custom_res.frames[2], b))
            self.assertTrue(np.array_equal(custom_res.frames[3], base))
            self.assertEqual(custom_res.frame_ms, 110)
            self.assertFalse(custom_res.loop)
            self.assertEqual(custom_res.meta["label"], "Pounce")
            self.assertTrue(custom_res.meta["custom"])
            self.assertEqual(custom_res.meta["inbetween"]["method"], "none")
            self.assertEqual(custom_res.meta["inbetween"]["inserted"], 0)

            pose_plan_long = {
                "id": "long", "label": "Long", "poses": ["a", "b", "c", "d"],
                "sequence": ["base", 1, 2, 3, 4, 3, 2, 1, 2, 3, 4, 1, 2, 3],
                "frameMs": 100, "loop": True,
            }
            poses_drawn = [a, b, c, c]
            with mock.patch.object(ops, "pose_keyframes", return_value=poses_drawn):
                capped = recipes.run_motion(
                    recipes.get_recipe("custom"), None, base, "a hero",
                    {"view": "side", "category": "character", "frames": 4, "seed": 1,
                     "pose_plan": pose_plan_long, "inbetween": "off"},
                )
            self.assertEqual(len(capped.meta["custom_plan"]["sequence"]), 12)
            self.assertEqual(len(capped.frames), 12)

    def test_arm_mask_and_pivot(self):
        img = _sprite()
        right = ops.arm_region_mask(img, "right")
        left = ops.arm_region_mask(img, "left")
        self.assertGreater(int(right.sum()), 0)
        self.assertGreater(int(left.sum()), 0)
        mask = np.zeros((32, 32), bool)
        mask[8:18, 4:13] = True
        px_r, py = ops.mask_pivot(img, mask, "right")
        px_l, _ = ops.mask_pivot(img, mask, "left")
        self.assertEqual(px_r, 4.0)
        self.assertEqual(px_l, 12.0)
        self.assertTrue(0 <= py < 32)


if __name__ == "__main__":
    unittest.main()
