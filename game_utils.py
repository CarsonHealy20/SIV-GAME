"""Shared constants and helpers for Python Civ.

Everything in here is game-data or console plumbing that used to be repeated
inline throughout ``main.py``.
"""

import random
import re

from rich.console import Console

console = Console()

# Terrain groups
WATER_TILES = ('🟦', '🌊')
MOUNTAIN_TILES = ('⛰️', '🌋')
ROUGH_TERRAIN = ('⛰️', '🌲', '🌋', '🌊', '🐴')
CAMP_BLOCKED_TILES = ('⛰️', '🌊', '🟦', '🐴')

ORTHOGONAL_DIRS = ((0, 1), (0, -1), (1, 0), (-1, 0))

# [HP, Attack, Movement Points]
UNIT_STATS = {
    'Settler': [10, 0, 2],
    'Worker': [10, 0, 2],
    'Warrior': [20, 10, 2],
    'Scout': [15, 5, 3],
    'Swordsman': [30, 15, 2],
    'Knight': [25, 20, 3],
    'Warship': [30, 20, 3],
    'Transport': [30, 0, 4],
    'Caravan': [18, 0, 2],
    'Barbarian': [20, 8, 2]
}
DEFAULT_UNIT_STATS = [10, 1, 1]

UNIT_COSTS = {
    'Settler': 20,
    'Worker': 12,
    'Warrior': 15,
    'Scout': 25,
    'Swordsman': 35,
    'Knight': 45,
    'Warship': 60,
    'Transport': 55,
    'Caravan': 30,
    'Barbarian': 0
}
DEFAULT_UNIT_COST = 10

# Training menu: option key -> unit type
TRAINABLE_UNITS = {
    '1': 'Settler',
    '2': 'Warrior',
    '3': 'Scout',
    '4': 'Swordsman',
    '5': 'Knight',
    '6': 'Warship',
    '7': 'Worker',
    '8': 'Transport',
    '9': 'Caravan'
}

# Research menu: option key -> (tech name, science cost, description)
TECHS = {
    '1': ('Exploration', 15, 'Unlocks Scout'),
    '2': ('Agriculture', 30, '+2 City Food'),
    '3': ('Masonry', 30, '+2 City Wood'),
    '4': ('Mathematics', 50, 'Cities generate +3 Science'),
    '5': ('Bronze Working', 60, 'Unlocks Swordsman'),
    '6': ('Horseback Riding', 80, 'Unlocks Knight'),
    '7': ('Navigation', 100, 'Unlocks Warship & Transport')
}

# City structures: option key -> build specification
CITY_BUILDINGS = {
    '1': {
        'flag': 'walls',
        'label': 'City Walls (50 Wood) - Adds +50 HP to the City',
        'costs': {'wood': 50},
        'name': 'Walls',
        'bonus_hp': 50,
        'success': "🧱 Walls built in {city}! (HP: {hp}/{max_hp})",
        'failure': "❌ Not enough Wood for City Walls."
    },
    '2': {
        'flag': 'library',
        'label': 'Library (25 Science) - +2 Science each city production',
        'costs': {'science': 25},
        'name': 'Library',
        'success': "📚 Library built in {city}! +2 Science per city production.",
        'failure': "❌ Not enough Science for a Library."
    },
    '3': {
        'flag': 'lumber_yard',
        'label': 'Lumber Yard (30 Wood) - +4 Wood each city production',
        'costs': {'wood': 30},
        'name': 'Lumber Yard',
        'success': "🪵 Lumber Yard built in {city}! +4 Wood per production.",
        'failure': "❌ Not enough Wood for a Lumber Yard."
    },
    '4': {
        'flag': 'barracks',
        'label': 'Barracks (40 Gold) - stronger city defense and morale',
        'costs': {'gold': 40},
        'name': 'Barracks',
        'success': "🪖 Barracks built in {city}! City defense and morale improved.",
        'failure': "❌ Not enough Gold for Barracks."
    },
    '5': {
        'flag': 'harbor',
        'label': 'Harbor (35 Wood, 25 Gold) - +3 Gold each city production',
        'costs': {'wood': 35, 'gold': 25},
        'name': 'Harbor',
        'success': "⚓ Harbor built in {city}! +3 Gold per city production.",
        'failure': "❌ Not enough resources for a Harbor."
    }
}

# Diplomacy trade menu: option key -> resources spent/received
TRADE_DEALS = {
    '2': {
        'spend': {'wood': 30},
        'gain': {'food': 20},
        'message': "🤝 Traded 30 Wood for 20 Food with the AI."
    },
    '3': {
        'spend': {'food': 30},
        'gain': {'wood': 20},
        'message': "🤝 Traded 30 Food for 20 Wood with the AI."
    }
}

DIFFICULTY_PROFILES = {
    'easy': {
        'enemy_hp': 0.85,
        'enemy_attack': 0.75,
        'enemy_city_hp': 0.90,
        'enemy_spawn_bonus': 0.80,
        'barbarian_cap': 3,
        'barbarian_attack': 0.75,
        'barbarian_spawn_chance': 0.04
    },
    'normal': {
        'enemy_hp': 1.00,
        'enemy_attack': 1.00,
        'enemy_city_hp': 1.00,
        'enemy_spawn_bonus': 1.00,
        'barbarian_cap': 5,
        'barbarian_attack': 1.00,
        'barbarian_spawn_chance': 0.06
    },
    'hard': {
        'enemy_hp': 1.35,
        'enemy_attack': 1.20,
        'enemy_city_hp': 1.15,
        'enemy_spawn_bonus': 1.20,
        'barbarian_cap': 7,
        'barbarian_attack': 1.20,
        'barbarian_spawn_chance': 0.08
    }
}

UNIT_ICONS = {
    'City': '🏙️',
    'Camp': '⛺',
    'Barbarian': '👹',
    'Settler': ' 🧍',
    'Worker': ' 👷',
    'Warrior': ' ⚔️',
    'Scout': ' 🐕',
    'Swordsman': ' 🗡️',
    'Knight': ' 🛡️',
    'Warship': ' ⛵',
    'Transport': ' 🛶',
    'Caravan': ' 🚚'
}

IMPROVEMENT_ICONS = {
    'Farm': ' 🚜',
    'Pasture': ' 🏇',
    'Fort': ' 🧱',
    'Market': ' 🏬',
    'Harbor': ' ⚓',
    'Lumber Yard': ' 🪵',
    'Library': ' 📚',
    'Barracks': ' 🪖',
    'Ruins': ' 🏚️'
}
MINE_ICON = ' ⛏️'
ROAD_ICON = ' 🛤️'
FOG_ICON = " ⬛"

MINERAL_ODDS = ((0.60, "Coal 🪨"), (0.90, "Gold 🪙"), (1.01, "Diamond 💎"))

# Simple emoji padding: ensure emojis have a space before them when displayed
_EMOJI_RE = re.compile(r'(?<!\s)([\U0001F300-\U0001F6FF\U0001F900-\U0001F9FF\u2600-\u27BF])')


def pad_emoji(s):
    if not isinstance(s, str):
        return s
    return _EMOJI_RE.sub(r' \1', s)


def roll_mineral():
    roll = random.random()
    for threshold, mineral in MINERAL_ODDS:
        if roll < threshold:
            return mineral
    return MINERAL_ODDS[-1][1]


def improvement_icon(improvement):
    if improvement and 'Mine' in improvement:
        return MINE_ICON
    return IMPROVEMENT_ICONS.get(improvement)


def in_bounds(x, y, width, height):
    return 0 <= x < width and 0 <= y < height


def iter_area(x, y, width, height, radius=1):
    """Yield every in-bounds tile in the square of `radius` around (x, y)."""
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            nx, ny = x + dx, y + dy
            if in_bounds(nx, ny, width, height):
                yield nx, ny


def random_direction():
    return random.choice(ORTHOGONAL_DIRS)


def direction_from_key(key):
    """Translate a WASD key into a (dx, dy) step, defaulting to no movement."""
    return {'W': (0, -1), 'S': (0, 1), 'A': (-1, 0), 'D': (1, 0)}.get(key, (0, 0))


def spend_moves(unit, amount):
    """Deduct movement points, clamping at zero."""
    unit['moves'] = max(0.0, unit['moves'] - amount)


def select_from_list(items, label, header=None, prompt='> ', auto_select_single=True):
    """Print a numbered menu and return the chosen item (None if invalid)."""
    if not items:
        return None
    if auto_select_single and len(items) == 1:
        return items[0]
    if header:
        print(f"\n{header}")
    for index, item in enumerate(items, start=1):
        print(f"[{index}] {label(item)}")
    try:
        choice = int(input(prompt).strip())
    except ValueError:
        return None
    if 1 <= choice <= len(items):
        return items[choice - 1]
    return None


def coords_to_json(coords):
    """Serialize a collection of (x, y) tiles for JSON storage."""
    return [[int(x), int(y)] for x, y in coords]


def coords_from_json(raw):
    """Rebuild a set of (x, y) tiles from JSON lists."""
    return {(int(x), int(y)) for x, y in raw or []}


def coord_map_to_json(mapping):
    """Serialize a {(x, y): value} mapping using 'x,y' string keys."""
    return {f"{int(x)},{int(y)}": value for (x, y), value in mapping.items()}


def coord_map_from_json(raw):
    """Rebuild a {(x, y): value} mapping from 'x,y' string keys."""
    restored = {}
    for key, value in (raw or {}).items():
        x, y = key.split(',')
        restored[(int(x), int(y))] = value
    return restored


def prompt_coordinates(prompt='> '):
    """Read an `x y` coordinate pair, returning None when the input is invalid."""
    parts = input(prompt).strip().split()
    if len(parts) != 2:
        return None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None
