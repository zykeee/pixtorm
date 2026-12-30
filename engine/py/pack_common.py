"""Shared pack taxonomy, category/view mapping and model-free batching helpers.

Packs are static sprite sets planned from a world description. The planner (LLM or rules)
chooses one of the fixed `PACK_TYPES`; generation maps each type to an existing Pixtorm
sprite category so storage/engine handling stays compatible.
"""
from __future__ import annotations

PACK_TYPES = (
    "character",
    "animal",
    "monster",
    "item",
    "weapon",
    "armor",
    "consumable",
    "prop",
    "plant",
    "building",
    "background",
    "terrain",
    "effect",
    "vehicle",
    "icon",
)

PACK_CATEGORY = {
    "character": "character",
    "animal": "character",
    "monster": "character",
    "building": "scene",
    "background": "scene",
    "terrain": "scene",
    "item": "item",
    "weapon": "item",
    "armor": "item",
    "consumable": "item",
    "prop": "item",
    "plant": "item",
    "vehicle": "item",
    "icon": "item",
    "effect": "item",
}

PACK_TYPE_ALIASES = {
    "characters": "character",
    "npc": "character",
    "person": "character",
    "human": "character",
    "humanoid": "character",
    "hero": "character",
    "villager": "character",
    "animals": "animal",
    "creature": "animal",
    "beast": "animal",
    "pet": "animal",
    "monsters": "monster",
    "enemy": "monster",
    "boss": "monster",
    "items": "item",
    "treasure": "item",
    "loot": "item",
    "tool": "item",
    "weapons": "weapon",
    "weaponry": "weapon",
    "armors": "armor",
    "armour": "armor",
    "clothing": "armor",
    "clothes": "armor",
    "outfit": "armor",
    "apparel": "armor",
    "equipment": "armor",
    "consumables": "consumable",
    "food": "consumable",
    "potion": "consumable",
    "potions": "consumable",
    "props": "prop",
    "decor": "prop",
    "furniture": "prop",
    "plants": "plant",
    "tree": "plant",
    "flower": "plant",
    "herb": "plant",
    "buildings": "building",
    "structure": "building",
    "architecture": "building",
    "house": "building",
    "backgrounds": "background",
    "backdrop": "background",
    "scene": "background",
    "scenery": "background",
    "terrains": "terrain",
    "tile": "terrain",
    "tileset": "terrain",
    "ground": "terrain",
    "effects": "effect",
    "vfx": "effect",
    "particle": "effect",
    "particles": "effect",
    "magic": "effect",
    "vehicles": "vehicle",
    "mount": "vehicle",
    "cart": "vehicle",
    "ship": "vehicle",
    "icons": "icon",
    "ui": "icon",
    "emblem": "icon",
    "symbol": "icon",
}

PACK_TYPE_KEYWORDS = {
    "character": ("knight", "warrior", "mage", "wizard", "ranger", "archer", "rogue", "ninja", "hero",
                  "villager", "blacksmith", "pirate", "druid", "guard", "king", "queen", "priest", "monk",
                  "person", "man", "woman", "boy", "girl", "soldier", "adventurer", "farmer", "merchant"),
    "animal": ("fox", "wolf", "cat", "dog", "hare", "rabbit", "bird", "chicken", "seagull", "rat", "deer",
               "horse", "bear", "boar", "fish", "crab", "owl", "frog"),
    "monster": ("troll", "goblin", "skeleton", "zombie", "slime", "demon", "kraken", "dragon", "ghost",
                "golem", "scarecrow", "imp", "orc", "spider", "bat", "beast", "monster"),
    "weapon": ("sword", "axe", "bow", "dagger", "spear", "hammer", "staff", "wand", "cutlass", "lance",
               "shield", "crossbow", "mace", "blade"),
    "armor": ("cloak", "tunic", "armor", "armour", "helmet", "boot", "glove", "apron", "chainmail",
              "plate", "hauberk", "robe", "hat"),
    "consumable": ("stew", "pie", "bread", "fish", "potion", "flask", "berries", "berry", "food", "meal",
                   "drink", "elixir"),
    "plant": ("bush", "fern", "flower", "mushroom", "kelp", "tree", "plant", "vine", "herb", "grass",
              "sunflower", "moss"),
    "building": ("lodge", "hut", "house", "cottage", "tower", "arch", "lighthouse", "castle", "temple",
                 "shrine", "mill", "barn", "blacksmith"),
    "background": ("backdrop", "clearing", "forest", "corridor", "square", "harbor", "landscape", "sky",
                   "room", "cave", "valley", "horizon"),
    "terrain": ("path", "tile", "road", "ground", "floor", "grass", "sand", "snow", "stone", "cobblestone",
                "flagstone", "bridge"),
    "effect": ("sparkle", "spray", "flame", "smoke", "spores", "burst", "glow", "splash", "spark", "mist",
               "cloud"),
    "vehicle": ("sled", "cart", "wagon", "boat", "ship", "chariot", "carriage", "raft"),
    "icon": ("icon", "emblem", "crest", "sign", "compass", "anchor", "badge", "marker"),
    "prop": ("signpost", "brazier", "bench", "stall", "basket", "barrel", "crate", "post", "lantern",
             "chest", "table", "chair", "statue", "fence", "torch"),
}


def normalize_pack_type(value) -> str:
    """Map aliases to a fixed taxonomy type; return "" when invalid."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    text = text.replace(" ", "-").replace("_", "-")
    if text in PACK_TYPES:
        return text
    alias = PACK_TYPE_ALIASES.get(text)
    if alias:
        return alias
    alias = PACK_TYPE_ALIASES.get(text.replace("-", ""))
    if alias:
        return alias
    return ""


def infer_pack_type(text) -> str:
    """Best-effort taxonomy type from an asset name/prompt (used when the type is invalid)."""
    lower = str(text or "").lower()
    tokens = set(lower.replace("-", " ").replace("_", " ").split())
    for pack_type, words in PACK_TYPE_KEYWORDS.items():
        if any(word in tokens for word in words):
            return pack_type
    return ""


def pack_category(pack_type: str) -> str:
    return PACK_CATEGORY.get(pack_type, "item")


def default_view(pack_type: str) -> str:
    return "side" if pack_type == "vehicle" else "front"


def batch_assets(asset_indices, candidates_per_asset: int, batch_size: int) -> list[list]:
    """Group asset indices into fixed-order batches whose total candidate rows stay bounded."""
    rows_per_asset = max(1, int(candidates_per_asset))
    max_rows = max(1, int(batch_size))
    batches: list[list] = []
    current: list = []
    rows = 0
    for index in asset_indices:
        if current and rows + rows_per_asset > max_rows:
            batches.append(current)
            current = []
            rows = 0
        current.append(index)
        rows += rows_per_asset
    if current:
        batches.append(current)
    return batches


def split_batch(batch: list) -> tuple[list | None, list | None]:
    """Split a failed batch in half for retry; single-item batches cannot be split."""
    if len(batch) <= 1:
        return None, None
    mid = len(batch) // 2
    return batch[:mid], batch[mid:]
