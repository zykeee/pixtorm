import unittest

import pack_common as common
import planner_sidecar as planner


class PackCommonTests(unittest.TestCase):
    def test_taxonomy_categories(self):
        self.assertEqual(len(common.PACK_TYPES), 15)
        self.assertEqual(common.pack_category("character"), "character")
        self.assertEqual(common.pack_category("animal"), "character")
        self.assertEqual(common.pack_category("monster"), "character")
        self.assertEqual(common.pack_category("building"), "scene")
        self.assertEqual(common.pack_category("background"), "scene")
        self.assertEqual(common.pack_category("terrain"), "scene")
        for pack_type in ("item", "weapon", "armor", "consumable", "prop", "plant", "vehicle", "icon", "effect"):
            self.assertEqual(common.pack_category(pack_type), "item")

    def test_normalize_pack_type_aliases_and_rejects(self):
        self.assertEqual(common.normalize_pack_type("Weapon"), "weapon")
        self.assertEqual(common.normalize_pack_type("creature"), "animal")
        self.assertEqual(common.normalize_pack_type("scenery"), "background")
        self.assertEqual(common.normalize_pack_type("ui"), "icon")
        self.assertEqual(common.normalize_pack_type("nonsense"), "")
        self.assertEqual(common.infer_pack_type("a mossy wooden signpost"), "prop")

    def test_batch_assets_bounded(self):
        batches = common.batch_assets([0, 1, 2, 3, 4], 4, 8)
        self.assertEqual(batches, [[0, 1], [2, 3], [4]])
        self.assertEqual(common.batch_assets([0, 1, 2], 4, 4), [[0], [1], [2]])
        # A single asset larger than the budget still forms one batch (never dropped).
        self.assertEqual(common.batch_assets([0, 1], 8, 4), [[0], [1]])
        left, right = common.split_batch([0, 1, 2, 3])
        self.assertEqual((left, right), ([0, 1], [2, 3]))
        self.assertEqual(common.split_batch([0]), (None, None))


class PackPlannerTests(unittest.TestCase):
    def test_rules_pack_plan_is_valid_and_deterministic(self):
        world = "A snowbound frontier village with frozen lakes and hardy rangers."
        plan = planner.rules_pack_plan(world)
        self.assertEqual(plan["source"], "rules")
        self.assertIn("Frost", plan["name"])
        self.assertGreaterEqual(len(plan["assets"]), 12)
        self.assertLessEqual(len(plan["assets"]), 16)
        types = [a["type"] for a in plan["assets"]]
        self.assertEqual(set(types), set(common.PACK_TYPES))
        self.assertEqual(len({a["id"] for a in plan["assets"]}), len(types))
        for asset in plan["assets"]:
            self.assertIn(asset["type"], common.PACK_TYPES)
            self.assertEqual(asset["category"], common.pack_category(asset["type"]))
            self.assertIn(asset["view"], ("front", "side", "back"))
            self.assertTrue(asset["prompt"].endswith(f", {asset['view']} view"))
            self.assertTrue(asset["prompt"].isascii())
        self.assertEqual(plan, planner.rules_pack_plan(world))
        self.assertNotEqual(plan["name"], planner.rules_pack_plan("a pirate harbor island")["name"])

    def test_rules_pack_plan_handles_non_ascii_world(self):
        plan = planner.rules_pack_plan("一个被雪覆盖的边境村庄")
        self.assertEqual(len(plan["assets"]), 15)
        self.assertTrue(plan["name"].isascii())
        self.assertTrue(plan["description"].isascii())
        self.assertEqual(plan["world"], "一个被雪覆盖的边境村庄")

    def test_normalize_pack_plan_clamps_dedupes_and_maps_types(self):
        raw = {
            "name": "Dust & Ruin 废墟",
            "description": "A dusty desert ruin pack.",
            "assets": [
                {"id": "Dune Runner", "name": "Dune Runner", "type": "npc",
                 "prompt": "a desert runner in tan wraps", "view": "side"},
                {"id": "dune-runner", "name": "Second Runner", "type": "character",
                 "prompt": "a second desert runner", "view": "side"},
                {"id": "sand-wyrm", "name": "Sand Wyrm", "type": "creature",
                 "prompt": "a coiled sand wyrm with pale scales"},
                {"id": "ruin-wall", "name": "Ruin Wall", "type": "structure",
                 "prompt": "a broken sandstone wall"},
                {"id": "sun-amulet", "name": "Sun Amulet", "type": "treasure",
                 "prompt": "a golden sun amulet"},
                {"type": "unknown", "name": "Mystery Blob", "prompt": "a weird lump"},
                {"type": "unknown", "name": "Totally Void", "prompt": "qqq zzz"},
            ],
        }
        plan = planner.normalize_pack_plan(raw, "a desert ruin world", source="llm")
        self.assertIsNotNone(plan)
        self.assertGreaterEqual(len(plan["assets"]), 12)
        self.assertLessEqual(len(plan["assets"]), 16)
        self.assertEqual(plan["name"], "Dust & Ruin")
        ids = [a["id"] for a in plan["assets"]]
        self.assertEqual(len(ids), len(set(ids)))
        first = plan["assets"][0]
        self.assertEqual(first["type"], "character")
        self.assertEqual(first["view"], "side")
        self.assertTrue(first["prompt"].endswith(", side view"))
        self.assertEqual(first["id"], "dune-runner")
        self.assertEqual(plan["assets"][1]["id"], "dune-runner-2")
        self.assertEqual(plan["assets"][2]["type"], "animal")
        self.assertEqual(plan["assets"][2]["category"], "character")
        self.assertNotIn("Mystery Blob", [a["name"] for a in plan["assets"]])
        for asset in plan["assets"]:
            self.assertIn(asset["type"], common.PACK_TYPES)
            self.assertTrue(asset["prompt"].isascii())
            self.assertTrue(asset["prompt"].endswith(f", {asset['view']} view"))

    def test_normalize_pack_plan_truncates_to_16(self):
        assets = [
            {"id": f"asset-{i}", "name": f"Asset {i}", "type": "item",
             "prompt": f"a small item number {i}", "view": "front"}
            for i in range(20)
        ]
        plan = planner.normalize_pack_plan({"name": "Many", "description": "Lots.", "assets": assets},
                                           "a big world")
        self.assertEqual(len(plan["assets"]), 16)

    def test_normalize_pack_plan_rejects_non_list(self):
        self.assertIsNone(planner.normalize_pack_plan({"assets": "nope"}, "world"))
        self.assertIsNone(planner.normalize_pack_plan(None, "world"))

    def test_handle_pack_plan_falls_back_to_rules_without_model(self):
        events = []
        result = planner.handle_pack_plan(
            {"world": "A quiet fishing village on a cold coast", "model_dir": ""},
            events.append,
        )
        self.assertEqual(result["source"], "rules")
        self.assertGreaterEqual(len(result["assets"]), 12)
        self.assertLessEqual(len(result["assets"]), 16)
        self.assertEqual(result["world"], "A quiet fishing village on a cold coast")
        self.assertTrue(events)
        self.assertTrue(any(e.get("stage") == "Planned pack" for e in events))

    def test_handle_pack_plan_requires_world(self):
        with self.assertRaises(ValueError):
            planner.handle_pack_plan({"world": "   "}, lambda _e: None)


if __name__ == "__main__":
    unittest.main()
