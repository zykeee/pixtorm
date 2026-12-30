import unittest

import planner_sidecar as planner


class PlannerHelpersTests(unittest.TestCase):
    def test_detect_gear_and_anatomy(self):
        self.assertEqual(planner.detect_gear("a knight holding a sword and a shield"), ["shield", "sword"])
        self.assertEqual(planner.detect_gear("a red fox with a white-tipped tail and fur"), [])
        self.assertEqual(planner.infer_body("a red fox with a white-tipped tail"), "quadruped")
        self.assertEqual(planner.infer_body("a young mage in blue robes"), "biped")
        self.assertEqual(planner.infer_body("a green slime"), "blob")
        self.assertEqual(planner.infer_body("a small blue bird"), "winged")
        self.assertEqual(planner.infer_species("a red fox with a white-tipped tail"), "fox")

    def test_clean_pose_strips_views_and_non_ascii(self):
        self.assertEqual(planner._clean_pose("Side view, crouching low 摇 tail"), "crouching low tail")
        self.assertEqual(planner._clean_pose("leaping forward, side view"), "leaping forward")

    def test_normalize_action_rejects_missing_equipment(self):
        raw = {
            "id": "slash", "label": "Slash", "intent": "attack",
            "description": "Swing a sword.", "poses": ["raising a sword overhead"],
            "sequence": ["base", 1, "base"], "frame_ms": 90, "loop": False,
        }
        self.assertIsNone(planner.normalize_action(raw, planner._allowed_equipment([])))
        self.assertIsNotNone(planner.normalize_action(raw, planner._allowed_equipment(["sword"])))

    def test_normalize_sequence(self):
        self.assertEqual(planner._normalize_sequence(None, 2, True, "move"), [1, 2, 1, 2])
        self.assertEqual(planner._normalize_sequence(None, 3, True, "move"),
                         [1, 2, 3, 2])
        self.assertEqual(planner._normalize_sequence(["base", 1], 2, False, "emote"),
                         ["base", 1, "base"])
        self.assertEqual(planner._normalize_sequence(["base", 1, 2, "base"], 2, False, "attack"),
                         ["base", 1, 2, "base"])
        long_loop = planner._normalize_sequence([1, 2] * 10, 2, True, "move")
        self.assertEqual(len(long_loop), 12)
        self.assertEqual(long_loop, ([1, 2] * 6))
        long_one_shot = planner._normalize_sequence(["base"] + [1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2],
                                                    2, False, "attack")
        self.assertEqual(len(long_one_shot), 12)
        self.assertEqual(long_one_shot[0], "base")
        self.assertEqual(long_one_shot[-1], "base")

    def test_normalize_action_keeps_up_to_four_poses(self):
        raw = {
            "id": "pounce", "label": "Pounce", "intent": "attack",
            "description": "Crouch and leap.", "poses": ["a", "b", "c", "d", "e"],
            "sequence": ["base", 1, 2, 3, 4, "base"], "frame_ms": 100, "loop": False,
        }
        action = planner.normalize_action(raw, planner._allowed_equipment([]))
        self.assertEqual(action["poses"], ["a", "b", "c", "d"])
        self.assertEqual(action["sequence"], ["base", 1, 2, 3, 4, "base"])

    def test_normalize_plan_fixes_profile_and_drops_bad_actions(self):
        raw = {
            "profile": {"species": "quadruped", "body": "quadruped", "gear": ["white-tipped tail"],
                        "abilities": ["pounce"]},
            "actions": [
                {"id": "pounce", "label": "Pounce", "intent": "attack",
                 "description": "Crouch low and leap forward.", "poses": ["crouching low", "leaping forward"],
                 "sequence": ["base", 1, 2, "base"], "frame_ms": 110, "loop": True},
                {"id": "slash", "label": "Slash", "intent": "attack",
                 "description": "Swing a sword.", "poses": ["swinging a sword downward"],
                 "sequence": ["base", 1, "base"], "frame_ms": 90, "loop": False},
                {"id": "wag", "label": "Wag", "intent": "support",
                 "description": "Gently摇 the tail.", "poses": ["tail wagging left", "tail wagging right"],
                 "sequence": ["base", 1, 2], "frame_ms": 130, "loop": True},
            ],
        }
        plan = planner.normalize_plan(raw, "a red fox with a white-tipped tail", "character", "side")
        self.assertEqual(plan["profile"]["species"], "fox")
        self.assertEqual(plan["profile"]["gear"], [])
        self.assertEqual([a["id"] for a in plan["actions"]], ["pounce", "wag"])
        pounce = plan["actions"][0]
        self.assertFalse(pounce["loop"])
        self.assertEqual(pounce["sequence"], ["base", 1, 2, "base"])
        wag = plan["actions"][1]
        self.assertEqual(wag["intent"], "emote")
        self.assertNotIn("摇", wag["description"])

    def test_rules_plan_is_character_aware(self):
        fox = planner.rules_plan("a red fox with a white-tipped tail", "character", "side")
        fox_ids = [a["id"] for a in fox["actions"]]
        self.assertIn("pounce", fox_ids)
        self.assertNotIn("slash", fox_ids)
        self.assertNotIn("block", fox_ids)
        text = " ".join(" ".join(a["poses"]) + " " + a["description"] for a in fox["actions"]).lower()
        for word in ("sword", "shield", "bow", "staff"):
            self.assertNotIn(word, text)

        knight = planner.rules_plan("a knight in silver armor holding a sword and a shield",
                                    "character", "side")
        knight_ids = [a["id"] for a in knight["actions"]]
        self.assertIn("slash", knight_ids)
        self.assertIn("block", knight_ids)
        slash = next(a for a in knight["actions"] if a["id"] == "slash")
        self.assertIn("sword", " ".join(slash["poses"]).lower())

        mage = planner.rules_plan("a young mage in blue robes holding a glowing staff", "character", "front")
        self.assertIn("cast", [a["id"] for a in mage["actions"]])

    def test_rules_plan_actions_are_dense_and_valid(self):
        for prompt, view in (
            ("a red fox with a white-tipped tail", "side"),
            ("a young mage in blue robes holding a glowing staff", "front"),
            ("a knight in silver armor holding a sword and a shield", "side"),
            ("a green slime", "front"),
            ("a small blue bird", "front"),
            ("a ghost in chains", "front"),
            ("a robot guard", "side"),
            ("a snake with scales", "side"),
        ):
            plan = planner.rules_plan(prompt, "character", view)
            for action in plan["actions"]:
                poses = action["poses"]
                self.assertIn(len(poses), (3, 4), f"{prompt}: {action['id']} has {len(poses)} poses")
                sequence = action["sequence"]
                self.assertGreaterEqual(len(sequence), 2)
                self.assertLessEqual(len(sequence), 12)
                for token in sequence:
                    if token != "base":
                        self.assertTrue(1 <= token <= len(poses))
                if not action["loop"]:
                    self.assertEqual(sequence[0], "base")
                    self.assertEqual(sequence[-1], "base")
        fox = planner.rules_plan("a red fox with a white-tipped tail", "character", "side")
        pounce = next(a for a in fox["actions"] if a["id"] == "pounce")
        self.assertEqual(len(pounce["poses"]), 4)
        self.assertIn("push", " ".join(pounce["poses"]).lower())
        wag = next(a for a in fox["actions"] if a["id"] == "tail_wag")
        self.assertEqual(len(wag["poses"]), 3)
        run = next(a for a in fox["actions"] if a["id"] == "run")
        self.assertEqual(len(run["poses"]), 3)
        self.assertIn(3, run["sequence"])

    def test_rules_plan_custom_instruction(self):
        plan = planner.rules_plan("a red fox with a white-tipped tail", "character", "side",
                                  instruction="wag tail happily")
        self.assertEqual(plan["source"], "rules")
        self.assertEqual(len(plan["actions"]), 1)
        action = plan["actions"][0]
        self.assertEqual(action["poses"], ["wag tail happily"])
        self.assertEqual(action["sequence"], ["base", 1, "base"])

    def test_handle_plan_falls_back_to_rules_without_model(self):
        events = []
        result = planner.handle_plan(
            {"prompt": "a red fox with a white-tipped tail", "category": "character", "view": "side",
             "model_dir": ""},
            events.append,
        )
        self.assertEqual(result["source"], "rules")
        self.assertGreaterEqual(len(result["actions"]), 3)
        self.assertTrue(events)

    def test_parse_json_handles_fences(self):
        parsed = planner._parse_json('```json\n{"profile": {}, "actions": []}\n```')
        self.assertEqual(parsed, {"profile": {}, "actions": []})


if __name__ == "__main__":
    unittest.main()
