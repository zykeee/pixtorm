"""Local-only motion planner sidecar.

Given a character description (and optionally a free-form motion instruction) it returns a
character motion profile plus recommended actions in a JSON plan. The plan is produced by a
downloaded local MLX language model when available, with a deterministic rule-based fallback so the
motion step always has suggestions offline. No network calls are made.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from sidecar_common import serve
from pack_common import (
    PACK_TYPES,
    default_view,
    infer_pack_type,
    normalize_pack_type,
    pack_category,
)

BODY_TYPES = ("biped", "quadruped", "winged", "blob", "serpent", "floating", "construct")
INTENTS = ("move", "leap", "attack", "defend", "ranged", "hurt", "emote")
ONE_SHOT_INTENTS = {"leap", "attack", "defend", "ranged", "hurt"}
INTENT_ALIASES = {
    "movement": "move", "run": "move", "walk": "move", "locomotion": "move",
    "jump": "leap", "dodge": "leap", "pounce": "attack", "defense": "defend",
    "guard": "defend", "block": "defend", "shield": "defend", "magic": "ranged",
    "spell": "ranged", "shoot": "ranged", "hurt": "hurt", "pain": "hurt",
    "reaction": "hurt", "emotion": "emote", "social": "emote", "support": "emote",
    "special": "emote", "idle": "emote",
}

_ITEM_ALIASES = {
    "swords": "sword", "sword": "sword", "axes": "axe", "axe": "axe",
    "blades": "blade", "blade": "blade", "daggers": "dagger", "dagger": "dagger",
    "knives": "knife", "knife": "knife", "spears": "spear", "spear": "spear",
    "lances": "lance", "lance": "lance", "halberds": "halberd", "halberd": "halberd",
    "staves": "staff", "staff": "staff", "wands": "wand", "wand": "wand",
    "bows": "bow", "bow": "bow", "crossbows": "crossbow", "crossbow": "crossbow",
    "arrows": "arrow", "arrow": "arrow", "hammers": "hammer", "hammer": "hammer",
    "maces": "mace", "mace": "mace", "clubs": "club", "club": "club",
    "scythes": "scythe", "scythe": "scythe", "katanas": "katana", "katana": "katana",
    "rapiers": "rapier", "rapier": "rapier", "shields": "shield", "shield": "shield",
    "guns": "gun", "gun": "gun", "pistols": "pistol", "pistol": "pistol",
    "rifles": "rifle", "rifle": "rifle", "muskets": "musket", "musket": "musket",
    "orbs": "orb", "orb": "orb", "torches": "torch", "torch": "torch",
}
_ITEM_RE = re.compile(
    r"\b(" + "|".join(sorted(_ITEM_ALIASES, key=len, reverse=True)) + r")\b", re.IGNORECASE
)
_VIEW_RE = re.compile(
    r"\b(?:front|side|back|three[- ]quarter)\s+view\b", re.IGNORECASE
)
_MELEE = {"sword", "axe", "blade", "dagger", "knife", "spear", "lance", "halberd", "hammer",
          "mace", "club", "scythe", "katana", "rapier"}

_QUAD_WORDS = (
    "fox", "dog", "cat", "wolf", "bear", "horse", "rabbit", "bunny", "deer", "lion", "tiger",
    "cow", "sheep", "goat", "pig", "boar", "mouse", "rat", "squirrel", "raccoon", "hedgehog",
    "elephant", "panther", "leopard", "cheetah", "hyena", "otter", "badger", "panda", "coyote",
    "jaguar", "cougar", "llama", "alpaca", "donkey", "camel", "rhino", "hippo", "giraffe",
)
_BIRD_WORDS = (
    "bird", "eagle", "owl", "crow", "raven", "bat", "dragon", "wyvern", "griffin", "phoenix",
    "chicken", "duck", "penguin", "parrot", "falcon", "hawk", "sparrow", "robin", "pigeon",
    "wasp", "bees", "bee", "moth", "butterfly", "fairy", "angel", "harpy",
)
_BLOB_WORDS = ("slime", "blob", "jelly", "pudding", "ooze", "goo", "puffball", "mochi", "droplet")
_SERPENT_WORDS = ("snake", "serpent", "worm", "eel", "tentacle", "kraken", "naga", "centipede")
_FLOAT_WORDS = ("ghost", "spirit", "wisp", "balloon", "jellyfish", "drone", "floating")
_CONSTRUCT_WORDS = ("robot", "golem", "construct", "statue", "automaton", "mech", "android")
_BIPED_WORDS = (
    "knight", "warrior", "mage", "wizard", "witch", "archer", "rogue", "ninja", "vampire", "king",
    "queen", "boy", "girl", "man", "woman", "person", "hero", "heroine", "monk", "soldier", "orc",
    "thief", "assassin", "paladin", "cleric", "bard", "ranger", "demon", "skeleton", "pirate",
    "captain", "villager", "druid", "guard", "nomad", "blacksmith", "elf", "dwarf", "goblin",
    "imp", "adventurer", "fighter", "priest", "warlock", "sorcerer", "samurai",
)
_TAIL_WORDS = ("tail", "fox", "dog", "cat", "wolf", "lion", "tiger", "rabbit", "bunny", "squirrel",
               "raccoon", "lizard", "dragon", "monkey", "panther", "leopard", "deer", "horse")

SYSTEM_PROMPT = """You plan 32x32 pixel-art character animations for a local sprite editor.
Return ONLY one JSON object (no markdown fences) with this shape:
{
  "profile": {"species": "fox", "body": "quadruped", "gear": [], "abilities": ["pounce", "bite", "tail wag"]},
  "actions": [
    {"id": "pounce", "label": "Pounce", "intent": "attack", "description": "Crouch low, push off, leap forward and bite.",
     "poses": ["crouching low with tail raised", "pushing off the ground with hind legs extended", "leaping forward with jaws open", "landing on all fours"],
     "sequence": ["base", 1, 2, 3, 4, "base"], "frame_ms": 110, "loop": false}
  ]
}
Rules:
- species is the character's noun (fox, knight, mage, bird, slime); body is one of biped, quadruped, winged, blob, serpent, floating, construct.
- gear lists ONLY equipment explicitly named in the character description (sword, shield, staff, bow, armor). A tail, fur, wings or robes are not gear. If none, gear is [].
- NEVER mention equipment that is not in gear anywhere in the actions or poses. A fox attacks by pouncing or biting, not with a sword, bow or shield.
- poses MUST contain 3 or 4 short visual descriptions of the whole body at successive key moments, showing a clear motion progression (setup/start pose, one or two action phases, follow-through/end pose). Simple loops may use 3 poses (e.g. left, passing, right). Never return only 2 poses, and never return more than 4. Use the character's real anatomy (paws, jaws, tail, wings, beak, legs). Never write "front view", "side view" or "back view" inside a pose; the app adds the view.
- sequence frame references are "base" (the original sprite) or 1..N (pose numbers), 2-12 entries total. Use the 3-4 poses in order. loop=true for cycles (use an alternating 3-pose pattern such as [1, 2, 3, 2] when there are 3 poses), loop=false for one-shots (start and end with "base").
- frame_ms is 60-200. Give 4-5 recommended actions: at least one move, one attack, one emote; add defend/ranged only if the character's gear or abilities make them natural.
- For a custom motion request, return the same JSON but with exactly one action that executes the instruction using this character's anatomy/gear, with 3-4 key poses showing the progression."""


PACK_SYSTEM_PROMPT = """You design cohesive 32x32 pixel-art asset packs for a local sprite editor.
Return ONLY one JSON object (no markdown fences) with this shape:
{
  "name": "Frostfall Village",
  "description": "A snowy frontier village of timber lodges, hardy wanderers and frost magic.",
  "assets": [
    {"id": "frost-ranger", "name": "Frost Ranger", "type": "character",
     "prompt": "a hooded ranger in a fur-trimmed winter cloak carrying a wooden bow, front view", "view": "front"}
  ]
}
Rules:
- Plan 12 to 16 assets that form one coherent pack matching the world description. Choose the exact count yourself between 12 and 16.
- name is a short pack title (2-5 words). description is one short sentence about the world and visual style.
- type MUST be exactly one of: character, animal, monster, item, weapon, armor, consumable, prop, plant, building, background, terrain, effect, vehicle, icon.
- id is a short lowercase kebab-case unique identifier. name is a short display name.
- prompt is an English visual description for ONE 32x32 static pixel-art sprite: concrete shapes, colors and materials, a consistent world style and palette across all assets, no text, no UI framing, no multiple separate objects. End prompt with the view phrase matching view, e.g. ", front view".
- view is one of front, side, back. Use side for vehicles and side-facing creatures; front for buildings, backgrounds, terrain, props, items, icons and most characters.
- Include a useful mix of asset types appropriate to the world (characters/creatures, items or props, a plant or effect, a building or background and terrain, etc.).
- ASCII English only."""


def _log(msg: str) -> None:
    print(f"[planner-sidecar] {msg}", file=sys.stderr, flush=True)


def _ascii(text) -> str:
    if not isinstance(text, str):
        return ""
    out = "".join(ch if 32 <= ord(ch) < 127 else " " for ch in text)
    return re.sub(r"\s+", " ", out).strip()


def _clean_text(text, limit: int, fallback: str = "") -> str:
    out = _ascii(text).strip(" \t\r\n.,;:-")
    if not out:
        out = fallback
    return out[:limit].strip()


def _clean_pose(text, limit: int = 120) -> str:
    out = _VIEW_RE.sub(" ", _ascii(text))
    out = re.sub(r"\s+", " ", out)
    out = out.strip(" ,;:.-")
    return out[:limit].strip()


def _slug(text: str, fallback: str = "motion") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", _ascii(text).lower()).strip("-")
    return (slug[:40] or fallback)


def detect_gear(text) -> list[str]:
    found = []
    for match in _ITEM_RE.finditer(text or ""):
        word = _ITEM_ALIASES[match.group(1).lower()]
        if word not in found:
            found.append(word)
    return sorted(found)


def _allowed_equipment(gear: list[str]) -> set[str]:
    allowed = set(gear)
    if "bow" in allowed or "crossbow" in allowed:
        allowed.add("arrow")
    return allowed


def _equipment_in(text) -> set[str]:
    return {_ITEM_ALIASES[m.group(1).lower()] for m in _ITEM_RE.finditer(text or "")}


def infer_body(prompt: str) -> str:
    p = f" {(prompt or '').lower()} "
    for words, body in (
        (_QUAD_WORDS, "quadruped"),
        (_BIRD_WORDS, "winged"),
        (_BLOB_WORDS, "blob"),
        (_SERPENT_WORDS, "serpent"),
        (_FLOAT_WORDS, "floating"),
        (_CONSTRUCT_WORDS, "construct"),
        (_BIPED_WORDS, "biped"),
    ):
        if any(re.search(r"\b" + re.escape(w) + r"\b", p) for w in words):
            return body
    return "biped"


def infer_species(prompt: str) -> str:
    p = f" {(prompt or '').lower()} "
    for word in (
        _QUAD_WORDS + _BIRD_WORDS + _BLOB_WORDS + _SERPENT_WORDS + _CONSTRUCT_WORDS + _BIPED_WORDS
    ):
        if re.search(r"\b" + re.escape(word) + r"\b", p):
            return word
    return "character"


def _parse_json(raw: str):
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"```$", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    candidate = text[start:end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        try:
            return json.loads(candidate.replace("\n", " ").replace("\t", " "))
        except json.JSONDecodeError:
            return None


def _normalize_intent(value) -> str:
    intent = _ascii(value).lower().strip()
    intent = INTENT_ALIASES.get(intent, intent)
    return intent if intent in INTENTS else "emote"


def _default_sequence(poses_n: int, loop: bool) -> list:
    if poses_n <= 0:
        return ["base", "base"]
    if loop:
        if poses_n == 1:
            return ["base", 1, "base", 1]
        if poses_n == 2:
            return [1, 2, 1, 2]
        forward = list(range(1, poses_n + 1))
        back = list(range(poses_n - 1, 1, -1))
        return (forward + back)[:12]
    seq = ["base"] + list(range(1, min(poses_n, 4) + 1)) + ["base"]
    return seq[:12]


def _normalize_sequence(raw, poses_n: int, loop: bool, intent: str) -> list:
    tokens = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, bool):
                continue
            if isinstance(item, int):
                if 1 <= item <= poses_n:
                    tokens.append(item)
            elif isinstance(item, str):
                t = item.strip().lower()
                if t in ("base", "start", "source", "original"):
                    tokens.append("base")
                elif t.isdigit() and 1 <= int(t) <= poses_n:
                    tokens.append(int(t))
    one_shot = (not loop) or intent in ONE_SHOT_INTENTS
    if len(tokens) < 2:
        tokens = _default_sequence(poses_n, not one_shot)
    if one_shot:
        if tokens[0] != "base":
            tokens = ["base"] + tokens
        if tokens[-1] != "base":
            tokens = tokens + ["base"]
        tokens = tokens[:12]
        if tokens[-1] != "base":
            tokens[-1] = "base"
    else:
        tokens = tokens[:12]
        if all(t == "base" for t in tokens):
            tokens = _default_sequence(poses_n, True)
    if len(tokens) < 2:
        tokens = tokens + tokens[-1:] if tokens else ["base", "base"]
    return tokens


def normalize_action(raw, allowed_equipment: set[str]) -> dict | None:
    if not isinstance(raw, dict):
        return None
    label = _clean_text(raw.get("label"), 28)
    if not label:
        label = _clean_text(raw.get("id"), 28, "Motion")
    label = label.title() if label.islower() else label
    action_id = _slug(raw.get("id") or label, "motion")
    intent = _normalize_intent(raw.get("intent"))
    description = _clean_text(raw.get("description"), 140, f"{label} motion.")
    raw_poses = raw.get("poses")
    if not isinstance(raw_poses, list):
        return None
    poses = []
    for item in raw_poses:
        pose = _clean_pose(item)
        if pose:
            poses.append(pose)
        if len(poses) >= 4:
            break
    if not poses:
        return None
    text_all = " ".join([label, description] + poses)
    if _equipment_in(text_all) - allowed_equipment:
        return None
    try:
        frame_ms = int(round(float(raw.get("frame_ms", raw.get("frameMs", 110)))))
    except (TypeError, ValueError):
        frame_ms = 110
    frame_ms = max(60, min(200, frame_ms))
    loop_raw = bool(raw.get("loop", False))
    loop = False if intent in ONE_SHOT_INTENTS else loop_raw
    sequence = _normalize_sequence(raw.get("sequence"), len(poses), loop, intent)
    return {
        "id": action_id,
        "label": label,
        "intent": intent,
        "description": description,
        "poses": poses,
        "sequence": sequence,
        "frameMs": frame_ms,
        "loop": loop,
    }


def _profile(prompt: str, instruction: str, raw_profile) -> dict:
    raw_profile = raw_profile if isinstance(raw_profile, dict) else {}
    body = _ascii(raw_profile.get("body")).lower()
    if body not in BODY_TYPES:
        body = infer_body(prompt)
    species = _clean_text(raw_profile.get("species"), 24, infer_species(prompt)).lower()
    if species in BODY_TYPES:
        species = infer_species(prompt)
    prompt_gear = detect_gear(prompt)
    gear = sorted(set(prompt_gear) | set(detect_gear(instruction)))
    abilities = []
    raw_abilities = raw_profile.get("abilities")
    if isinstance(raw_abilities, list):
        for item in raw_abilities:
            ability = _clean_text(item, 24)
            if ability and ability not in abilities:
                abilities.append(ability)
            if len(abilities) >= 6:
                break
    if not abilities:
        abilities = _default_abilities(body, gear, prompt)
    return {"species": species, "body": body, "gear": gear, "abilities": abilities}


def _default_abilities(body: str, gear: list[str], prompt: str) -> list[str]:
    abilities = []
    if any(g in _MELEE for g in gear):
        abilities.append("slash")
    if "staff" in gear or "wand" in gear or "orb" in gear:
        abilities.append("cast")
    if "bow" in gear or "crossbow" in gear:
        abilities.append("shoot")
    if body == "quadruped":
        abilities += ["pounce", "bite"]
    elif body == "winged":
        abilities += ["fly", "dive"]
    elif body == "blob":
        abilities += ["bounce", "slam"]
    elif body == "serpent":
        abilities += ["slither", "strike"]
    elif body == "floating":
        abilities += ["float", "wisp"]
    elif body == "construct":
        abilities += ["stomp", "slam"]
    else:
        abilities += ["punch", "jump"]
    if any(w in (prompt or "").lower() for w in _TAIL_WORDS):
        abilities.append("tail wag")
    return abilities[:6]


def normalize_plan(raw, prompt: str, category: str, view: str, instruction: str | None = None,
                   source: str = "llm") -> dict | None:
    if not isinstance(raw, dict):
        return None
    allowed_gear = _allowed_equipment(detect_gear(prompt) + detect_gear(instruction or ""))
    profile = _profile(prompt, instruction or "", raw.get("profile"))
    raw_actions = raw.get("actions")
    if not isinstance(raw_actions, list):
        return None
    actions = []
    seen = set()
    for item in raw_actions:
        action = normalize_action(item, allowed_gear)
        if action is None:
            continue
        base_id = action["id"]
        suffix = 2
        while action["id"] in seen:
            action["id"] = f"{base_id}-{suffix}"
            suffix += 1
        seen.add(action["id"])
        actions.append(action)
        if len(actions) >= (1 if instruction else 5):
            break
    if instruction:
        if not actions:
            return None
        return {"source": source, "profile": profile, "actions": actions[:1]}
    if len(actions) < 2:
        return None
    return {"source": source, "profile": profile, "actions": actions}


# ---------------------------------------------------------------------------
# Rule-based fallback
# ---------------------------------------------------------------------------

def _melee_name(gear: list[str]) -> str:
    for g in gear:
        if g in _MELEE:
            return g
    return "sword"


def _has_tail(prompt: str) -> bool:
    p = f" {(prompt or '').lower()} "
    return any(re.search(r"\b" + re.escape(w) + r"\b", p) for w in _TAIL_WORDS)


def _rules_action(action_id: str, label: str, intent: str, description: str, poses: list[str],
                  sequence, frame_ms: int, loop: bool) -> dict:
    return {
        "id": action_id, "label": label, "intent": intent, "description": description,
        "poses": poses, "sequence": sequence, "frameMs": frame_ms, "loop": loop,
    }


def _rules_preset_actions(profile: dict, prompt: str, view: str) -> list[dict]:
    body = profile["body"]
    gear = profile["gear"]
    actions: list[dict] = []
    if body == "quadruped":
        actions.append(_rules_action(
            "run", "Run", "move", "Bound forward on all fours in a fast cycle.",
            ["bounding forward with front legs reaching out",
             "gathering all four legs under the body mid-stride",
             "pushing off with hind legs stretched behind"],
            [1, 2, 3, 2, 1, 2, 3, 2], 80, True,
        ))
        if any(g in _MELEE for g in gear):
            w = _melee_name(gear)
            actions.append(_rules_action(
                "slash", "Slash", "attack", f"Lunge and strike with the {w}.",
                [f"crouching low and raising the {w}",
                 f"springing forward while swinging the {w} down",
                 f"landing with the {w} at the side"],
                ["base", 1, 2, 3, "base"], 100, False,
            ))
        else:
            actions.append(_rules_action(
                "pounce", "Pounce", "attack", "Crouch low, push off, leap forward and bite.",
                ["crouching low with tail raised",
                 "pushing off the ground with hind legs extended",
                 "leaping forward with jaws open",
                 "landing on all fours after the pounce"],
                ["base", 1, 2, 3, 4, "base"], 100, False,
            ))
        if _has_tail(prompt):
            actions.append(_rules_action(
                "tail_wag", "Tail Wag", "emote", "Wag the tail happily from side to side.",
                ["tail swaying to the left", "tail centered and raised", "tail swaying to the right"],
                [1, 2, 3, 2, 1, 2, 3, 2], 120, True,
            ))
        else:
            actions.append(_rules_action(
                "cheer", "Cheer", "emote", "Lift the head and hop happily.",
                ["head lifted up happily", "front paws lifting off the ground",
                 "landing with a happy bounce"],
                ["base", 1, 2, 3, "base"], 120, False,
            ))
        return actions
    if body == "winged":
        actions += [
            _rules_action("fly", "Fly", "move", "Flap wings and glide forward.",
                          ["wings spread wide, flapping down", "wings level, gliding forward",
                           "wings raised high, flapping up"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 80, True),
            _rules_action("dive", "Dive", "attack", "Tuck wings and dive at the target.",
                          ["tucking wings close, leaning forward",
                           "diving fast with beak and talons out",
                           "pulling up after the dive"],
                          ["base", 1, 2, 3, "base"], 90, False),
            _rules_action("chirp", "Chirp", "emote", "Flutter and chirp happily.",
                          ["head tilted with beak open chirping", "wings fluttering softly",
                           "head lifted chirping happily"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 120, True),
        ]
        return actions
    if body == "blob":
        actions += [
            _rules_action("bounce", "Bounce", "move", "Stretch and bounce forward.",
                          ["stretching tall before a bounce", "squashing flat on the ground",
                           "rebounding upward"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 100, True),
            _rules_action("slam", "Slam", "attack", "Rise up and smash down.",
                          ["rising tall and wobbling", "leaning back at the peak",
                           "crashing flat down on the ground"],
                          ["base", 1, 2, 3, "base"], 110, False),
            _rules_action("wobble", "Wobble", "emote", "Wobble side to side happily.",
                          ["leaning to the left", "upright and centered", "leaning to the right"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 140, True),
        ]
        return actions
    if body in ("serpent", "floating", "construct"):
        move = {
            "serpent": _rules_action("slither", "Slither", "move", "Slither in an S curve.",
                                     ["body bent into an S curve", "head reaching forward",
                                      "body straightened gliding"],
                                     [1, 2, 3, 2, 1, 2, 3, 2], 90, True),
            "floating": _rules_action("float", "Float", "move", "Drift gently through the air.",
                                      ["drifting slightly upward", "floating level",
                                       "drifting slightly downward"],
                                      [1, 2, 3, 2, 1, 2, 3, 2], 140, True),
            "construct": _rules_action("march", "March", "move", "Stomp forward heavily.",
                                       ["one heavy step forward", "standing tall mid-stride",
                                        "the other heavy step forward"],
                                       [1, 2, 3, 2, 1, 2, 3, 2], 120, True),
        }[body]
        attack = {
            "serpent": _rules_action("strike", "Strike", "attack", "Coil back and strike forward.",
                                     ["coiling back", "striking forward with open jaws",
                                      "returning to a coil"],
                                     ["base", 1, 2, 3, "base"], 90, False),
            "floating": _rules_action("spin", "Spin", "attack", "Twirl and swat the target.",
                                      ["spinning up with a swirl", "sweeping forward with a wispy arc",
                                       "settling back after the spin"],
                                      ["base", 1, 2, 3, "base"], 100, False),
            "construct": _rules_action("slam", "Slam", "attack", "Raise an arm and smash down.",
                                       ["raising a heavy arm high", "leaning into the swing",
                                        "smashing the arm down to the ground"],
                                       ["base", 1, 2, 3, "base"], 110, False),
        }[body]
        emote = _rules_action("cheer", "Cheer", "emote", "Liven up happily.",
                              ["bobbing up happily", "holding a proud pose",
                               "relaxing with a happy stance"],
                              ["base", 1, 2, 3, "base"], 120, True)
        return [move, attack, emote]
    if any(g in _MELEE for g in gear):
        w = _melee_name(gear)
        actions += [
            _rules_action("run", "Run", "move", "Run forward with arms and legs pumping.",
                          ["running with left leg forward", "passing with both legs under the body",
                           "running with right leg forward"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 80, True),
            _rules_action("slash", "Slash", "attack", f"Wind up and swing the {w} downward.",
                          [f"raising the {w} overhead, winding up to strike", f"swinging the {w} downward",
                           f"following through with the {w} low"],
                          ["base", 1, 2, 3, "base"], 90, False),
        ]
        if "shield" in gear:
            actions.append(_rules_action(
                "block", "Block", "defend", "Raise the shield into a guard stance.",
                ["holding the shield up in front of the body", "bracing behind the shield",
                 "stepping back into a ready guard"],
                [1, 2, 3, 2, 1, 2, 3, 2], 120, True,
            ))
        actions.append(_rules_action("cheer", "Cheer", "emote", "Celebrate with arms raised.",
                                     ["cheering with both arms raised", "holding a proud stance",
                                      "relaxing with a happy smile"],
                                     ["base", 1, 2, 3, "base"], 120, False))
        return actions
    if "staff" in gear or "wand" in gear or "orb" in gear:
        weapon = next((g for g in gear if g in ("staff", "wand", "orb")), "staff")
        actions += [
            _rules_action("run", "Run", "move", "Run forward carrying the gear.",
                          ["running with left leg forward", "passing with both legs under the body",
                           "running with right leg forward"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 80, True),
            _rules_action("cast", "Cast", "ranged", f"Raise the {weapon} and cast a spell.",
                          [f"raising the {weapon} overhead with glowing magic",
                           f"thrusting the {weapon} forward with a bright spark",
                           f"lowering the {weapon} after the spell"],
                          ["base", 1, 2, 3, "base"], 110, False),
            _rules_action("ward", "Ward", "defend", "Raise a glowing barrier of magic.",
                          [f"holding the {weapon} out with a glowing aura",
                           "magic swirling around the body",
                           "steadying the glowing barrier"],
                          ["base", 1, 2, 3, "base"], 130, False),
            _rules_action("cheer", "Cheer", "emote", "Celebrate with a happy pose.",
                          ["cheering happily with both arms raised", "holding a proud pose",
                           "relaxing with a happy stance"],
                          ["base", 1, 2, 3, "base"], 120, False),
        ]
        return actions
    if "bow" in gear or "crossbow" in gear:
        actions += [
            _rules_action("run", "Run", "move", "Run forward with the bow in hand.",
                          ["running with left leg forward", "passing with both legs under the body",
                           "running with right leg forward"],
                          [1, 2, 3, 2, 1, 2, 3, 2], 80, True),
            _rules_action("shoot", "Shoot", "ranged", "Draw the bow and loose an arrow.",
                          ["drawing an arrow back on the bow", "aiming steady with the bow drawn",
                           "loosing the arrow forward"],
                          ["base", 1, 2, 3, "base"], 90, False),
            _rules_action("cheer", "Cheer", "emote", "Celebrate with arms raised.",
                          ["cheering happily with both arms raised", "holding a proud pose",
                           "relaxing with a happy stance"],
                          ["base", 1, 2, 3, "base"], 120, False),
        ]
        return actions
    actions += [
        _rules_action("run", "Run", "move", "Run forward with arms and legs pumping.",
                      ["running with left leg forward", "passing with both legs under the body",
                       "running with right leg forward"],
                      [1, 2, 3, 2, 1, 2, 3, 2], 80, True),
        _rules_action("jump", "Jump", "leap", "Crouch and leap into the air.",
                      ["crouching down, preparing to jump", "jumping high with legs tucked",
                       "landing back on both feet"],
                      ["base", 1, 2, 3, "base"], 90, False),
        _rules_action("punch", "Punch", "attack", "Step in and throw a punch.",
                      ["pulling back an arm", "punching straight forward", "returning to a ready stance"],
                      ["base", 1, 2, 3, "base"], 90, False),
        _rules_action("cheer", "Cheer", "emote", "Celebrate with both arms raised.",
                      ["cheering happily with both arms raised", "holding a proud pose",
                       "relaxing with a happy stance"],
                      ["base", 1, 2, 3, "base"], 120, False),
    ]
    return actions


def rules_plan(prompt: str, category: str, view: str, instruction: str | None = None) -> dict:
    profile = _profile(prompt, instruction or "", None)
    if instruction and instruction.strip():
        text = _clean_pose(instruction, 120) or _clean_text(instruction, 120, "custom motion")
        label = _clean_text(" ".join(text.split()[:3]), 28, "Custom Motion")
        label = label.title() if label.islower() else label
        action = _rules_action(
            _slug(text), label, "emote", f"{text}.",
            [text], ["base", 1, "base"], 120, False,
        )
        return {"source": "rules", "profile": profile, "actions": [action]}
    actions = _rules_preset_actions(profile, prompt, view)
    return {"source": "rules", "profile": profile, "actions": actions[:5]}


# ---------------------------------------------------------------------------
# Pack planning (static asset packs)
# ---------------------------------------------------------------------------

_PACK_THEMES = [
    {
        "key": "winter",
        "match": ("snow", "ice", "frost", "winter", "frozen", "tundra", "blizzard", "arctic", "snowy"),
        "name": "Frostbound Frontier",
        "description": "A frozen frontier of snowbound timber villages, frost magic and hardy wanderers.",
        "style": "cold blue and white palette, crisp pixel outlines, snow-dusted details",
        "assets": [
            ("character", "Frost Ranger", "a hooded ranger in a fur-trimmed winter cloak carrying a wooden bow"),
            ("animal", "Snow Hare", "a small white snow hare with long ears and thick winter fur"),
            ("monster", "Ice Troll", "a hulking blue ice troll with frosted tusks and icy fists"),
            ("item", "Frost Crystal Charm", "a glowing pale blue frost crystal on a leather cord"),
            ("weapon", "Bone Ice Axe", "a bone-handled ice axe with a jagged pale blue blade"),
            ("armor", "Fur-Lined Cloak", "a thick fur-lined winter cloak with a wooden clasp"),
            ("consumable", "Hot Spiced Stew", "a wooden bowl of steaming hot spiced stew"),
            ("prop", "Snow-Covered Signpost", "a crooked wooden signpost capped with fresh snow"),
            ("plant", "Frostberry Bush", "a small frostberry bush with pale blue berries and icy leaves"),
            ("building", "Snowy Timber Lodge", "a snowy timber lodge with a steep roof and warm window"),
            ("background", "Snowy Pine Forest Backdrop", "a snowy pine forest clearing under a pale winter sky"),
            ("terrain", "Snow-Covered Stone Path", "a snow-covered stone path tile with grey flagstones"),
            ("effect", "Swirling Frost Sparkle", "a swirling burst of pale blue frost sparkles"),
            ("vehicle", "Wooden Sled", "a sturdy wooden sled with iron runners and a fur blanket"),
            ("icon", "Frost Compass Icon", "a small frosty compass icon with a blue crystal needle"),
        ],
    },
    {
        "key": "forest",
        "match": ("forest", "wood", "woodland", "grove", "tree", "jungle", "moss", "elf", "druid", "nature"),
        "name": "Verdant Wildwood",
        "description": "An ancient forest of mossy ruins, woodland folk and sunlit clearings.",
        "style": "deep greens and warm browns, soft dappled light, organic pixel shapes",
        "assets": [
            ("character", "Woodland Druid", "a woodland druid in a leaf-green robe holding a wooden staff"),
            ("animal", "Red Fox", "a small red fox with a white-tipped tail and bright eyes"),
            ("monster", "Moss Goblin", "a hunched moss goblin covered in leaves and twigs"),
            ("item", "Acorn Pouch", "a small leather pouch overflowing with acorns"),
            ("weapon", "Vine-Wrapped Bow", "a curved wooden bow wrapped in green vines"),
            ("armor", "Leafweave Tunic", "a leafweave tunic in green and brown tones"),
            ("consumable", "Honey Berry Pie", "a golden honey berry pie with a woven crust"),
            ("prop", "Mossy Log Bench", "a moss-covered fallen log shaped into a bench"),
            ("plant", "Giant Fern", "a tall bright green fern with curled fronds"),
            ("building", "Treehouse Hut", "a wooden treehouse hut nestled among broad branches"),
            ("background", "Sunlit Forest Clearing", "a sunlit forest clearing ringed by tall trees"),
            ("terrain", "Forest Moss Tile", "a forest floor tile with moss, roots and small stones"),
            ("effect", "Floating Pollen Spores", "soft golden pollen spores drifting in a glowing cluster"),
            ("vehicle", "Wooden Handcart", "a two-wheeled wooden handcart loaded with firewood"),
            ("icon", "Leaf Emblem Icon", "a simple green leaf emblem inside a round badge"),
        ],
    },
    {
        "key": "dungeon",
        "match": ("dungeon", "crypt", "tomb", "undead", "skeleton", "dark", "cave", "mine", "ruin", "cursed"),
        "name": "Cursed Depths",
        "description": "Forgotten crypts of cracked stone, restless bones and cold blue flames.",
        "style": "charcoal grey and ghostly teal palette, hard pixel shadows, worn stone texture",
        "assets": [
            ("character", "Torchbearer Knight", "a weary knight in dark plate armor holding a lit torch"),
            ("animal", "Bone Rat", "a small rat with pale bone patches and red eyes"),
            ("monster", "Skeleton Guard", "a skeleton guard in a rusted helmet holding a chipped blade"),
            ("item", "Iron Key", "a heavy ornate iron key with a skull-shaped bow"),
            ("weapon", "Rusted Short Sword", "a short sword with a rusted blade and wrapped grip"),
            ("armor", "Chainmail Hauberk", "a steel chainmail hauberk with a frayed leather belt"),
            ("consumable", "Healing Herb Flask", "a small glass flask of glowing green healing tonic"),
            ("prop", "Cracked Stone Brazier", "a cracked stone brazier holding cold blue embers"),
            ("plant", "Glowing Cave Mushroom", "a cluster of glowing teal cave mushrooms"),
            ("building", "Crumbling Stone Arch", "a crumbling stone archway with carved runes"),
            ("background", "Dark Dungeon Corridor", "a dark dungeon corridor with stone pillars and blue torches"),
            ("terrain", "Cracked Flagstone Tile", "a cracked grey flagstone tile with dark seams"),
            ("effect", "Ghostly Blue Flame", "a small ghostly blue flame flickering upward"),
            ("vehicle", "Bone Chariot", "a grim bone-built chariot with iron wheels"),
            ("icon", "Skull Crest Icon", "a stylized pale skull crest icon on a dark shield"),
        ],
    },
    {
        "key": "ocean",
        "match": ("ocean", "sea", "island", "pirate", "harbor", "coast", "beach", "ship", "sail", "port"),
        "name": "Tidewreck Harbor",
        "description": "A windswept harbor of weathered docks, plucky pirates and brine-soaked treasure.",
        "style": "teal and sun-bleached wood palette, salty highlights, bold pixel silhouettes",
        "assets": [
            ("character", "Harbor Pirate", "a grinning pirate captain in a faded blue coat and tricorn hat"),
            ("animal", "Seagull", "a white seagull with grey wings and a yellow beak"),
            ("monster", "Kraken Spawn", "a small purple kraken spawn with curling tentacles"),
            ("item", "Message in a Bottle", "a corked glass bottle holding a rolled parchment"),
            ("weapon", "Cutlass", "a curved steel cutlass with a brass guard"),
            ("armor", "Barnacle Plate", "a weathered breastplate crusted with pale barnacles"),
            ("consumable", "Salted Fish", "a salted dried fish on a small wooden board"),
            ("prop", "Dock Post", "a weathered wooden dock post wrapped with rope and seaweed"),
            ("plant", "Sea Kelp", "a clump of olive green sea kelp with wavy fronds"),
            ("building", "Lighthouse", "a striped stone lighthouse with a glowing lantern room"),
            ("background", "Moonlit Harbor Dock", "a moonlit harbor dock with moored boats and distant lights"),
            ("terrain", "Sandy Beach Tile", "a sandy beach tile with small shells and wet shoreline"),
            ("effect", "Splashing Water Spray", "a bright white and teal splashing water spray"),
            ("vehicle", "Small Sailboat", "a small wooden sailboat with a patched cream sail"),
            ("icon", "Anchor Emblem Icon", "a simple pale anchor emblem inside a round badge"),
        ],
    },
    {
        "key": "village",
        "match": ("village", "town", "farm", "kingdom", "castle", "medieval", "market", "tavern", "cottage",
                  "harvest", "city", "blacksmith"),
        "name": "Hearthvale Village",
        "description": "A cozy medieval village of timber cottages, market stalls and honest crafts.",
        "style": "warm earthy palette, golden window light, chunky rustic pixel details",
        "assets": [
            ("character", "Village Blacksmith", "a broad blacksmith in a leather apron holding a smithing hammer"),
            ("animal", "Farm Chicken", "a plump white farm chicken with a red comb"),
            ("monster", "Scarecrow Golem", "a lopsided scarecrow golem stitched from burlap and sticks"),
            ("item", "Woven Basket", "a round woven wicker basket with a sturdy handle"),
            ("weapon", "Smithing Hammer", "a heavy iron smithing hammer with a wooden handle"),
            ("armor", "Leather Apron", "a worn brown leather blacksmith apron with pockets"),
            ("consumable", "Fresh Bread Loaf", "a crusty golden loaf of fresh bread"),
            ("prop", "Wooden Market Stall", "a small wooden market stall with a striped cloth awning"),
            ("plant", "Sunflower Patch", "a small patch of tall yellow sunflowers"),
            ("building", "Timber Cottage", "a cozy timber cottage with a thatched roof and stone chimney"),
            ("background", "Sunny Village Square", "a sunny village square with cobblestones and distant cottages"),
            ("terrain", "Cobblestone Road", "a cobblestone road tile with warm grey stones"),
            ("effect", "Chimney Smoke Puff", "a soft white puff of chimney smoke curling upward"),
            ("vehicle", "Hay Wagon", "a wooden hay wagon piled high with golden hay"),
            ("icon", "Tavern Sign Icon", "a hanging wooden tavern sign icon with a golden mug"),
        ],
    },
]

_GENERIC_PACK = {
    "key": "generic",
    "name": "Adventure Pack",
    "description": "A varied fantasy pack of characters, creatures, items and scenery for a small world.",
    "style": "cohesive fantasy palette, crisp pixel outlines, readable silhouettes",
}


def _detect_theme(world: str) -> dict:
    lower = f" {(world or '').lower()} "
    best = None
    best_score = 0
    for theme in _PACK_THEMES:
        score = 0
        for word in theme["match"]:
            if re.search(r"\b" + re.escape(word) + r"\b", lower):
                score += 1
        if score > best_score:
            best = theme
            best_score = score
    if best is not None:
        return best
    fallback = dict(_PACK_THEMES[index_of_village()])
    fallback.update(_GENERIC_PACK)
    return fallback


def index_of_village() -> int:
    for i, theme in enumerate(_PACK_THEMES):
        if theme["key"] == "village":
            return i
    return 0


def _clean_pack_prompt(text, limit: int = 180) -> str:
    out = _VIEW_RE.sub(" ", _ascii(text))
    out = re.sub(r"\s+", " ", out).strip(" ,;:.-")
    return out[:limit].strip()


def _pack_prompt_with_view(text, view: str) -> str:
    base = _clean_pack_prompt(text)
    return f"{base}, {view} view" if base else ""


def normalize_pack_asset(raw, seen_ids: set[str]) -> dict | None:
    if not isinstance(raw, dict):
        return None
    raw_name = _clean_text(raw.get("name"), 48)
    raw_id = _clean_text(raw.get("id"), 48)
    raw_prompt = raw.get("prompt")
    if not isinstance(raw_prompt, str):
        raw_prompt = raw.get("description") if isinstance(raw.get("description"), str) else ""
    raw_type = raw.get("type", raw.get("packType"))
    pack_type = normalize_pack_type(raw_type)
    if not pack_type:
        pack_type = infer_pack_type(f"{raw_name} {raw_id} {raw_prompt}")
    if not pack_type:
        return None

    view = _ascii(raw.get("view")).lower()
    if view not in ("front", "side", "back"):
        prompt_view = _VIEW_RE.search(_ascii(raw_prompt))
        view = prompt_view.group(0).split()[0].lower() if prompt_view else default_view(pack_type)
        if view not in ("front", "side", "back"):
            view = default_view(pack_type)

    base_prompt = _clean_pack_prompt(raw_prompt)
    name = raw_name or _clean_text(raw_id, 48) or _clean_text(base_prompt.split(",")[0], 48, "Asset")
    if not base_prompt:
        base_prompt = name
    prompt = _pack_prompt_with_view(f"{base_prompt}", view)

    slug_base = _clean_text(raw_id or name or base_prompt, 48, "asset")
    asset_id = _slug(slug_base, "asset")
    suffix = 2
    base_id = asset_id
    while asset_id in seen_ids:
        asset_id = f"{base_id}-{suffix}"
        suffix += 1
    seen_ids.add(asset_id)
    return {
        "id": asset_id,
        "name": name[:48],
        "type": pack_type,
        "category": pack_category(pack_type),
        "prompt": prompt,
        "view": view,
    }


def _fallback_pack_name(world: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z]+", _ascii(world)) if len(w) > 2][:3]
    if words:
        return " ".join(w.capitalize() for w in words) + " Pack"
    return "Adventure Pack"


def rules_pack_plan(world: str) -> dict:
    """Deterministic themed pack: 15 assets, one per fixed taxonomy type."""
    theme = _detect_theme(world)
    seen: set[str] = set()
    assets = []
    for pack_type, name, phrase in theme["assets"]:
        view = default_view(pack_type)
        prompt = _pack_prompt_with_view(f"{phrase}, {theme['style']}", view)
        asset_id = _slug(name, pack_type)
        base_id = asset_id
        suffix = 2
        while asset_id in seen:
            asset_id = f"{base_id}-{suffix}"
            suffix += 1
        seen.add(asset_id)
        assets.append({
            "id": asset_id,
            "name": name,
            "type": pack_type,
            "category": pack_category(pack_type),
            "prompt": prompt,
            "view": view,
        })
    description = _clean_text(theme["description"], 160)
    world_ascii = _clean_text(world, 70)
    if world_ascii and len(description) + len(world_ascii) + 16 <= 180:
        description = f"{description} World: {world_ascii}"
    return {
        "source": "rules",
        "name": _clean_text(theme["name"], 48, _fallback_pack_name(world)),
        "description": description,
        "world": (world or "").strip()[:2000],
        "assets": assets,
    }


def normalize_pack_plan(raw, world: str, source: str = "llm") -> dict | None:
    if not isinstance(raw, dict):
        return None
    raw_assets = raw.get("assets")
    if not isinstance(raw_assets, list):
        return None
    seen: set[str] = set()
    assets: list[dict] = []
    for item in raw_assets:
        asset = normalize_pack_asset(item, seen)
        if asset is None:
            continue
        assets.append(asset)
        if len(assets) >= 16:
            break
    if len(assets) < 12:
        fallback = rules_pack_plan(world)
        for item in fallback["assets"]:
            if len(assets) >= 12:
                break
            extra = normalize_pack_asset(item, seen)
            if extra is None:
                continue
            assets.append(extra)
    if len(assets) < 12:
        return None
    assets = assets[:16]
    fallback = rules_pack_plan(world)
    name = _clean_text(raw.get("name"), 48, fallback["name"])
    description = _clean_text(raw.get("description"), 180, fallback["description"])
    return {
        "source": source,
        "name": name,
        "description": description,
        "world": (world or "").strip()[:2000],
        "assets": assets,
    }


# ---------------------------------------------------------------------------
# MLX local LLM
# ---------------------------------------------------------------------------

_MLX = {"path": None, "model": None, "tokenizer": None, "generate": None, "error": None}


def _load_llm(model_dir: str, emit):
    if not model_dir:
        return None
    path = str(Path(model_dir))
    if _MLX["path"] == path and _MLX["model"] is not None:
        return _MLX
    for name in ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json"):
        if not (Path(path) / name).is_file():
            _MLX["error"] = f"planner model is incomplete (missing {name})"
            return None
    try:
        from mlx_lm import generate, load
    except Exception as exc:  # noqa: BLE001
        _MLX["error"] = f"mlx_lm unavailable: {exc}"
        _log(_MLX["error"])
        return None
    emit({"stage": "Loading planner", "percent": 4, "message": "Qwen3 planner"})
    t0 = time.time()
    model, tokenizer = load(path)
    _MLX.update({"path": path, "model": model, "tokenizer": tokenizer, "generate": generate,
                 "error": None})
    _log(f"loaded planner in {(time.time() - t0):.2f}s")
    return _MLX


def llm_plan(model_dir: str, prompt: str, category: str, view: str, instruction: str | None,
             emit) -> dict | None:
    state = _load_llm(model_dir, emit)
    if state is None:
        return None
    gear = sorted(set(detect_gear(prompt) + detect_gear(instruction or "")))
    user = (
        f"Character: {prompt}\nView: {view}\nCategory: {category}\n"
        f"Character equipment: {', '.join(gear) if gear else 'none'}\n"
    )
    if instruction and instruction.strip():
        user += f"Motion instruction: {instruction.strip()}\nPlan this custom motion as exactly one action with 3-4 key poses showing the progression."
        max_tokens = 560
    else:
        user += "Give 4-5 recommended actions with 3-4 key poses each."
        max_tokens = 1100
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    emit({"stage": "Planning motion", "percent": 25, "message": "Qwen3 planner"})
    t0 = time.time()
    chat = state["tokenizer"].apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    raw = state["generate"](
        state["model"], state["tokenizer"], prompt=chat, max_tokens=max_tokens, verbose=False
    )
    elapsed = (time.time() - t0)
    emit({"stage": "Validating plan", "percent": 85, "message": f"{elapsed:.1f}s"})
    parsed = _parse_json(raw)
    if parsed is None:
        _log(f"planner returned non-JSON output: {raw[:160]!r}")
        return None
    plan = normalize_plan(parsed, prompt, category, view, instruction=instruction, source="llm")
    if plan is None:
        _log("planner output rejected by validation")
    return plan


def handle_plan(params: dict, emit) -> dict:
    prompt = _clean_text(params.get("prompt"), 600)
    category = _ascii(params.get("category")).lower() or "character"
    view = _ascii(params.get("view")).lower() or "side"
    if view not in ("front", "side", "back"):
        view = "side"
    instruction_raw = params.get("instruction")
    instruction = _clean_text(instruction_raw, 200) if isinstance(instruction_raw, str) else None
    if instruction == "":
        instruction = None
    if not prompt:
        raise ValueError("prompt required")
    if category != "character":
        raise ValueError("motion planning currently supports character sprites only")
    model_dir = str(params.get("model_dir") or os.environ.get("PIXTORM_PLANNER_MODEL", "")).strip()
    t0 = time.time()
    source = "rules"
    plan = None
    if model_dir:
        try:
            plan = llm_plan(model_dir, prompt, category, view, instruction, emit)
            if plan is not None:
                source = "llm"
        except Exception as exc:  # noqa: BLE001
            _log(f"planner failed, using rules: {type(exc).__name__}: {exc}")
            plan = None
    if plan is None:
        plan = rules_plan(prompt, category, view, instruction=instruction)
        source = "rules"
    plan["source"] = source
    plan["timingMs"] = round((time.time() - t0) * 1000.0, 1)
    emit({"stage": "Planned motion", "percent": 100, "message": source})
    return plan


def llm_pack_plan(model_dir: str, world: str, emit) -> dict | None:
    state = _load_llm(model_dir, emit)
    if state is None:
        return None
    user = (
        f"World description:\n{world}\n\n"
        "Plan one cohesive 12-16 asset static pixel-art pack for this world. "
        "Return only the JSON object."
    )
    messages = [
        {"role": "system", "content": PACK_SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    emit({"stage": "Planning pack", "percent": 20, "message": "Qwen3 planner"})
    t0 = time.time()
    chat = state["tokenizer"].apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    raw = state["generate"](
        state["model"], state["tokenizer"], prompt=chat, max_tokens=1800, verbose=False
    )
    elapsed = time.time() - t0
    emit({"stage": "Validating pack", "percent": 85, "message": f"{elapsed:.1f}s"})
    parsed = _parse_json(raw)
    if parsed is None:
        _log(f"pack planner returned non-JSON output: {raw[:160]!r}")
        return None
    plan = normalize_pack_plan(parsed, world, source="llm")
    if plan is None:
        _log("pack planner output rejected by validation")
    return plan


def handle_pack_plan(params: dict, emit) -> dict:
    raw_world = params.get("world") or params.get("prompt") or ""
    world = str(raw_world).strip()[:2000]
    if not world:
        raise ValueError("world description is required")
    model_dir = str(params.get("model_dir") or os.environ.get("PIXTORM_PLANNER_MODEL", "")).strip()
    t0 = time.time()
    source = "rules"
    plan = None
    if model_dir:
        try:
            plan = llm_pack_plan(model_dir, world, emit)
            if plan is not None:
                source = "llm"
        except Exception as exc:  # noqa: BLE001
            _log(f"pack planner failed, using rules: {type(exc).__name__}: {exc}")
            plan = None
    if plan is None:
        plan = rules_pack_plan(world)
        source = "rules"
    plan["source"] = source
    plan["timingMs"] = round((time.time() - t0) * 1000.0, 1)
    emit({"stage": "Planned pack", "percent": 100, "message": f"{source} · {len(plan['assets'])} assets"})
    return plan


def handle(method: str, params: dict, emit):
    if method == "motion.plan":
        return handle_plan(params, emit)
    if method == "pack.plan":
        return handle_pack_plan(params, emit)
    if method == "ping":
        return {"ok": True}
    raise ValueError(f"unknown method: {method}")


if __name__ == "__main__":
    serve(handle)
