import random
import sys
import os
import re
import json
import shutil
import argparse
from datetime import datetime

from rich.console import Console
from rich.markup import escape as markup_escape
from rich.panel import Panel
from rich.text import Text

console = Console()

MAX_NAME_LENGTH = 32
MAX_MAP_WIDTH = 200
MAX_MAP_HEIGHT = 200
_NAME_RE = re.compile(r"[^A-Za-z0-9 '\-_.]")


def sanitize_name(name, fallback='Unnamed'):
    """Reduce free-text names to a short, printable, markup-free string."""
    if not isinstance(name, str):
        return fallback
    cleaned = _NAME_RE.sub('', name).strip()
    cleaned = cleaned[:MAX_NAME_LENGTH]
    return cleaned or fallback


def safe_export_path(filename, base_dir=None):
    """Resolve a user supplied export name to a plain .txt file inside base_dir."""
    base_dir = os.path.realpath(base_dir or os.getcwd())
    name = os.path.basename(str(filename).strip())
    name = re.sub(r'[^A-Za-z0-9._-]', '_', name).lstrip('.')
    if not name:
        return None
    if not name.lower().endswith('.txt'):
        name += '.txt'
    candidate = os.path.realpath(os.path.join(base_dir, name))
    if os.path.dirname(candidate) != base_dir:
        return None
    return candidate


def select_index(raw, length):
    """Parse a 1-based menu selection, rejecting non-numeric and out-of-range values."""
    try:
        choice = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    if 1 <= choice <= length:
        return choice - 1
    return None


def coerce_int(value, default, minimum=None, maximum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    if minimum is not None:
        result = max(minimum, result)
    if maximum is not None:
        result = min(maximum, result)
    return result


def coerce_list(value, default=None):
    return value if isinstance(value, list) else (default if default is not None else [])


def coerce_dict(value, default):
    return value if isinstance(value, dict) else default


def coerce_coord_set(value):
    coords = set()
    for item in coerce_list(value):
        if isinstance(item, (list, tuple)) and len(item) == 2:
            try:
                coords.add((int(item[0]), int(item[1])))
            except (TypeError, ValueError):
                continue
    return coords

# Simple emoji padding: ensure emojis have a space before them when displayed
_EMOJI_RE = re.compile(r'(?<!\s)([\U0001F300-\U0001F6FF\U0001F900-\U0001F9FF\u2600-\u27BF])')

def pad_emoji(s: str) -> str:
    if not isinstance(s, str):
        return s
    return _EMOJI_RE.sub(r' \1', s)

class Game:
    def __init__(self, seed=None):
        self.messages = []
        self.difficulty = 'normal'
        self.difficulty_profile = self.get_difficulty_profile(self.difficulty)

        # Initialize player economy
        self.gold = 0
        self.bought_lands = set()
        self.caravan_target_ai = 1
    
        self.turn = 1
        self.save_path = os.path.join(os.getcwd(), 'savegame.json')
        # Seed and reproducible map support
        self.seed = seed or os.environ.get('PY_CIV_SEED')
        if self.seed is not None:
            try:
                seed_val = int(self.seed)
            except Exception:
                seed_val = hash(self.seed) & 0xFFFFFFFF
            random.seed(seed_val)
        # Expanded Map Dimensions
        self.map_width = 60 
        self.map_height = 30 

        # Autosave and quicksave/load
        self.autosave = False
        self.autosave_interval = 1
        self.quick_save_path = os.path.join(os.getcwd(), 'savegame_quick.json')

        self.quests = [
            {
                'id': 'found_city',
                'title': 'Found a City',
                'description': 'Create your first city with a Settler.',
                'goal': 1,
                'progress': 0,
                'reward_gold': 50,
                'reward_wood': 10,
                'reward_food': 20,
                'completed': False
            },
            {
                'id': 'train_warrior',
                'title': 'Raise a Warrior',
                'description': 'Train or buy a Warrior for your army.',
                'goal': 1,
                'progress': 0,
                'reward_gold': 25,
                'reward_wood': 15,
                'reward_food': 10,
                'completed': False
            },
            {
                'id': 'barbarian_slayer',
                'title': 'Open the Borderlands',
                'description': 'Defeat any raider threat.',
                'goal': 1,
                'progress': 0,
                'reward_gold': 35,
                'reward_wood': 20,
                'reward_food': 20,
                'completed': False
            }
        ]
        self.world_event_rolls = 0
        # Player (Faction 0)
        self.food = 0
        self.wood = 0
        self.science = 0
        self.happiness = 0
        self.golden_age = 0
        self.unlocked_techs = []
        self.peace_treaty = 0 
        
        # The AI Civilizations Offers and Stats
        self.ai_civs = {
            1: {
                'name': 'The Ember Dominion',
                'city_name': 'Emberhold',
                'offers': {'food': 10, 'wood': 25, 'science': 3, 'gold': 8},
                'personality': 'Aggressive expansionist',
                'diplomacy_style': 'warmongering',
                'trade_bonus': 0.90,
                'war_bonus': 1.25
            },
            2: {
                'name': 'The Azure League',
                'city_name': 'Azuregate',
                'offers': {'food': 18, 'wood': 10, 'science': 6, 'gold': 5},
                'personality': 'Trade-minded diplomat',
                'diplomacy_style': 'trader',
                'trade_bonus': 1.15,
                'war_bonus': 1.00
            },
            3: {
                'name': 'The Thorn Pact',
                'city_name': 'Thornspire',
                'offers': {'food': 12, 'wood': 30, 'science': 4, 'gold': 4},
                'personality': 'Woodland raider confederation',
                'diplomacy_style': 'raider',
                'trade_bonus': 0.85,
                'war_bonus': 1.35
            },
            4: {
                'name': 'The Sunken Crown',
                'city_name': 'Seafall',
                'offers': {'food': 8, 'wood': 12, 'science': 8, 'gold': 10},
                'personality': 'Naval merchant kingdom',
                'diplomacy_style': 'mariner',
                'trade_bonus': 1.10,
                'war_bonus': 1.10
            }
        }
        self.ai_stats = {
            1: {'food': 0, 'wood': 0},
            2: {'food': 0, 'wood': 0},
            3: {'food': 0, 'wood': 0},
            4: {'food': 0, 'wood': 0}
        }
        self.ai_relations = {
            1: {'trust': 50, 'war_ready': False},
            2: {'trust': 50, 'war_ready': False},
            3: {'trust': 50, 'war_ready': False},
            4: {'trust': 50, 'war_ready': False}
        }
        self.ai_spawn_locations = {
            1: (20, 24),
            2: (32, 8),
            3: (45, 22),
            4: (44, 4)
        }
        
        # Global Entities
        self.cities = [] 
        self.territory = {0: set(), 1: set(), 2: set()} 
        self.improvements = {} 
        self.roads = set()
        self.fertile_tiles = set()
        self.barbarians_defeated = 0
        
        # Adjusted Spawns for the Widescreen Map
        self.units = [
            self.create_unit(0, 'Settler', 5, 5),
            self.create_unit(0, 'Worker', 5, 6),
            self.create_unit(1, 'Settler', self.ai_spawn_locations[1][0], self.ai_spawn_locations[1][1]),
            self.create_unit(2, 'Settler', self.ai_spawn_locations[2][0], self.ai_spawn_locations[2][1]),
            self.create_unit(3, 'Settler', self.ai_spawn_locations[3][0], self.ai_spawn_locations[3][1]),
            self.create_unit(4, 'Settler', self.ai_spawn_locations[4][0], self.ai_spawn_locations[4][1])
        ]
        self.barbarians = []
        self.camps = []

        # Achievements and small stats
        self.achievements = {
            'first_city': False,
            'ten_units': False,
            'barbarian_slayer': False,
            'rich_king': False,
            'tech_master': False
        }

        # Self Variables for Map and UI
        self.grid = []
        self.discovered = set()

        # Generate the map and reveal initial surroundings
        self.generate_map()
        self.reveal_surroundings(5, 5, radius=3)
        self.log_event(f"Welcome to Python Civ: 30x60 Widescreen Naval Update! Enemy difficulty: {self.difficulty.capitalize()}")
        self.check_quests()

        # Initial achievement check
        self.check_achievements()




    def choose_difficulty(self):
        difficulty_labels = {
            '1': 'easy',
            '2': 'normal',
            '3': 'hard'
        }

        console.print(Panel(
            "[bold white]Choose your enemy difficulty before the empire begins[/]\n\n"
            "[1] Easy  - weaker enemy armies and fewer raiders\n"
            "[2] Normal - balanced enemy pressure\n"
            "[3] Hard   - stronger enemy cities, units, and raiders",
            title="[bold yellow]Difficulty Select[/]",
            border_style="cyan"
        ))

        while True:
            raw_choice = input("Difficulty: ").strip().lower()
            if raw_choice in difficulty_labels:
                selection = difficulty_labels[raw_choice]
                return selection

            if raw_choice in ['easy', 'e']:
                return 'easy'
            if raw_choice in ['normal', 'n', 'medium', 'm']:
                return 'normal'
            if raw_choice in ['hard', 'h']:
                return 'hard'

            console.print("[bold red]Choose 1, 2, or 3.[/]")

    def get_difficulty_profile(self, difficulty):
        profiles = {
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
        return profiles.get(difficulty, profiles['normal'])

    def check_quests(self):
        player_cities = [c for c in self.cities if c['faction'] == 0]
        warrior_count = sum(1 for u in self.units if u.get('faction') == 0 and u.get('type') == 'Warrior')
        barb_kill_count = getattr(self, 'barbarians_defeated', 0)

        for quest in self.quests:
            if quest['completed']:
                continue

            if quest['id'] == 'found_city' and player_cities:
                quest['progress'] = 1
            elif quest['id'] == 'train_warrior' and warrior_count >= 1:
                quest['progress'] = 1
            elif quest['id'] == 'barbarian_slayer' and barb_kill_count >= 1:
                quest['progress'] = 1

            if quest['progress'] >= quest['goal']:
                quest['completed'] = True
                self.gold += quest.get('reward_gold', 0)
                self.wood += quest.get('reward_wood', 0)
                self.food += quest.get('reward_food', 0)
                self.log_event(f"✨ Quest complete: {quest['title']}! +{quest.get('reward_gold', 0)} Gold, +{quest.get('reward_wood', 0)} Wood, +{quest.get('reward_food', 0)} Food")

    def display_quests(self):
        if not self.quests:
            console.print("[bold yellow]No quests available.[/]")
            return

        quest_lines = []
        for q in self.quests:
            status = "Done" if q['completed'] else f"{q['progress']}/{q['goal']}"
            quest_lines.append(f"- {q['title']}: {status} | {q['description']}")

        console.print(Panel("\n".join(quest_lines), title="[bold magenta]Quest Board[/]", border_style="magenta"))

    def diplomacy_status(self):
        lines = []
        for ai_faction, ai_info in self.ai_civs.items():
            relation = self.ai_relations.get(ai_faction, {'trust': 50, 'war_ready': False})
            trust = relation.get('trust', 50)
            style = ai_info.get('diplomacy_style', 'balanced')
            lines.append(f"AI {ai_faction}: {ai_info['name']} ({ai_info.get('personality', 'Neutral')}) | Trust {trust} | Style {style}")
        return "\n".join(lines)

    def update_ai_relations(self, ai_faction, delta):
        if ai_faction not in self.ai_relations:
            self.ai_relations[ai_faction] = {'trust': 50, 'war_ready': False}

        relation = self.ai_relations[ai_faction]
        relation['trust'] = max(0, min(100, relation.get('trust', 50) + delta))
        if relation['trust'] < 25:
            relation['war_ready'] = True
            self.log_event(f"⚠️ {self.ai_civs.get(ai_faction, {}).get('name', f'AI {ai_faction}')} has declared war-ready hostility!")
        elif relation['trust'] > 55:
            relation['war_ready'] = False

    def _backup_corrupt_save(self, exc):
        if not os.path.exists(self.save_path):
            return

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = os.path.join(os.getcwd(), f'savegame_corrupt_{timestamp}.json')
        try:
            shutil.copy2(self.save_path, backup_path)
            self.log_event(f"⚠️ Corrupt save copied to {os.path.basename(backup_path)} before recovery.")
        except Exception as copy_error:
            self.log_event(f"⚠️ Could not preserve corrupt save: {copy_error}")

    def save_game(self):
        payload = {
            'difficulty': self.difficulty,
            'difficulty_profile': self.difficulty_profile,
            'gold': self.gold,
            'bought_lands': list(self.bought_lands),
            'caravan_target_ai': self.caravan_target_ai,
            'turn': self.turn,
            'map_width': self.map_width,
            'map_height': self.map_height,
            'food': self.food,
            'wood': self.wood,
            'science': self.science,
            'happiness': self.happiness,
            'golden_age': self.golden_age,
            'unlocked_techs': self.unlocked_techs,
            'peace_treaty': self.peace_treaty,
            'ai_civs': self.ai_civs,
            'ai_stats': self.ai_stats,
            'ai_relations': self.ai_relations,
            'cities': self.cities,
            'territory': {k: list(v) for k, v in self.territory.items()},
            'improvements': self.improvements,
            'roads': list(self.roads),
            'fertile_tiles': list(self.fertile_tiles),
            'units': self.units,
            'barbarians': self.barbarians,
            'camps': self.camps,
            'grid': self.grid,
            'discovered': list(self.discovered),
            'messages': self.messages,
            'quests': self.quests,
            'barbarians_defeated': getattr(self, 'barbarians_defeated', 0)
        }
        # Persist new state
        payload['achievements'] = self.achievements
        payload['autosave'] = self.autosave
        payload['seed'] = self.seed

        tmp_path = self.save_path + '.tmp'
        try:
            with open(tmp_path, 'w') as f:
                json.dump(payload, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.save_path)
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise

        self.log_event("💾 Game saved to savegame.json")

    def load_game(self):
        if not os.path.exists(self.save_path):
            self.log_event("❌ No save file found. Save a game first.")
            return False

        try:
            with open(self.save_path, 'r') as f:
                payload = json.load(f)
        except json.JSONDecodeError as exc:
            self._backup_corrupt_save(exc)
            self.log_event(
                f"⚠️ Save file is malformed at line {exc.lineno}, column {exc.colno}: {exc.msg}. "
                "Starting with a fresh default game state."
            )
            self.save_game()
            return False
        except (OSError, UnicodeDecodeError) as exc:
            self.log_event(f"⚠️ Could not read save file: {exc}. Starting with a fresh default game state.")
            self.save_game()
            return False

        if not isinstance(payload, dict):
            self._backup_corrupt_save(None)
            self.log_event("⚠️ Save file has an unexpected structure. Starting with a fresh default game state.")
            self.save_game()
            return False

        self.difficulty = payload.get('difficulty') if payload.get('difficulty') in ('easy', 'normal', 'hard') else 'normal'
        self.difficulty_profile = self.get_difficulty_profile(self.difficulty)
        self.gold = coerce_int(payload.get('gold'), 0)
        self.bought_lands = coerce_coord_set(payload.get('bought_lands'))
        self.caravan_target_ai = coerce_int(payload.get('caravan_target_ai'), 1)
        self.turn = coerce_int(payload.get('turn'), 1, minimum=1)
        self.map_width = coerce_int(payload.get('map_width'), 60, minimum=1, maximum=MAX_MAP_WIDTH)
        self.map_height = coerce_int(payload.get('map_height'), 30, minimum=1, maximum=MAX_MAP_HEIGHT)
        self.food = coerce_int(payload.get('food'), 0)
        self.wood = coerce_int(payload.get('wood'), 0)
        self.science = coerce_int(payload.get('science'), 0)
        self.happiness = coerce_int(payload.get('happiness'), 0, minimum=0, maximum=100)
        self.golden_age = coerce_int(payload.get('golden_age'), 0, minimum=0)
        self.unlocked_techs = [str(t) for t in coerce_list(payload.get('unlocked_techs'))]
        self.peace_treaty = coerce_int(payload.get('peace_treaty'), 0, minimum=0)
        self.ai_civs = self._load_ai_civs(payload.get('ai_civs'))
        self.ai_stats = coerce_dict(payload.get('ai_stats'), self.ai_stats)
        self.ai_relations = coerce_dict(payload.get('ai_relations'), self.ai_relations)
        self.cities = self._load_entities(payload.get('cities'), name_field=True)
        self.territory = self._load_territory(payload.get('territory'))
        self.improvements = coerce_dict(payload.get('improvements'), {})
        self.roads = coerce_coord_set(payload.get('roads'))
        self.fertile_tiles = coerce_coord_set(payload.get('fertile_tiles'))
        self.units = self._load_entities(payload.get('units'))
        self.barbarians = self._load_entities(payload.get('barbarians'))
        self.camps = self._load_entities(payload.get('camps'))
        self.grid = self._load_grid(payload.get('grid'))
        self.discovered = coerce_coord_set(payload.get('discovered'))
        self.messages = [markup_escape(str(m)) for m in coerce_list(payload.get('messages'))][-6:]
        self.quests = self._load_quests(payload.get('quests'))
        self.barbarians_defeated = coerce_int(payload.get('barbarians_defeated'), 0, minimum=0)
        self.achievements = coerce_dict(payload.get('achievements'), self.achievements)
        self.autosave = bool(payload.get('autosave', self.autosave))
        seed = payload.get('seed', self.seed)
        self.seed = seed if seed is None else str(seed)

        self.log_event("🕹️ Save loaded from savegame.json")
        return True

    # Save files are plain files on disk that anyone (or a crashed write) can alter,
    # so every loaded structure is type checked and clamped to the current map bounds.
    def _load_entities(self, raw, name_field=False):
        entities = []
        for item in coerce_list(raw):
            if not isinstance(item, dict):
                continue
            entity = dict(item)
            entity['x'] = coerce_int(entity.get('x'), 0, minimum=0, maximum=self.map_width - 1)
            entity['y'] = coerce_int(entity.get('y'), 0, minimum=0, maximum=self.map_height - 1)
            entity['faction'] = coerce_int(entity.get('faction'), 0, minimum=0)
            entity['type'] = str(entity.get('type', 'Warrior'))
            if name_field:
                entity['name'] = sanitize_name(entity.get('name'), fallback='City')
            entities.append(entity)
        return entities

    def _load_ai_civs(self, raw):
        civs = coerce_dict(raw, None)
        if civs is None:
            return self.ai_civs
        cleaned = {}
        for key, info in civs.items():
            if not isinstance(info, dict):
                continue
            faction = coerce_int(key, None)
            if faction is None:
                continue
            entry = dict(info)
            entry['name'] = sanitize_name(entry.get('name'), fallback=f'AI {faction}')
            entry['personality'] = sanitize_name(entry.get('personality'), fallback='Neutral')
            cleaned[faction] = entry
        return cleaned or self.ai_civs

    def _load_territory(self, raw):
        territory = {0: set(), 1: set(), 2: set()}
        for key, value in coerce_dict(raw, {}).items():
            faction = coerce_int(key, None)
            if faction is None:
                continue
            territory[faction] = coerce_coord_set(value)
        return territory

    def _load_grid(self, raw):
        default_tile = '🌾'
        grid = []
        for row in coerce_list(raw):
            row = [str(tile) for tile in coerce_list(row)]
            row = row[:self.map_width]
            row += [default_tile] * (self.map_width - len(row))
            grid.append(row)
        grid = grid[:self.map_height]
        while len(grid) < self.map_height:
            grid.append([default_tile] * self.map_width)
        return grid

    def _load_quests(self, raw):
        quests = coerce_list(raw, None)
        if not quests:
            return self.quests
        defaults = {q['id']: q for q in self.quests}
        cleaned = []
        for item in quests:
            if not isinstance(item, dict) or item.get('id') not in defaults:
                continue
            quest = dict(defaults[item['id']])
            quest['progress'] = coerce_int(item.get('progress'), 0, minimum=0)
            quest['completed'] = bool(item.get('completed'))
            cleaned.append(quest)
        return cleaned or self.quests

    def quick_save(self):
        try:
            with open(self.quick_save_path, 'w') as f:
                json.dump({'turn': self.turn, 'payload': 'quick', 'timestamp': datetime.now().isoformat()}, f)
            self.save_game()
            self.log_event("💾 Quick-saved game (and saved main save).")
        except Exception as e:
            self.log_event(f"⚠️ Quick-save failed: {e}")

    def quick_load(self):
        if not os.path.exists(self.quick_save_path):
            self.log_event("❌ No quick-save found.")
            return False
        # For simplicity quick-load will load the main save if present
        loaded = self.load_game()
        if loaded:
            self.log_event("🕹️ Quick-load completed (loaded main save).")
        return loaded

    # Log Event System: Maintain a rolling log of the last 6 messages
    def log_event(self, message):
        # Messages can embed player supplied text, so never let them carry rich markup.
        self.messages.append(markup_escape(str(message)))
        if len(self.messages) > 6:
            self.messages.pop(0)

    def award_xp(self, unit, amount=10):
        if unit is None:
            return
        unit['xp'] = unit.get('xp', 0) + amount
        # Level up threshold: 20 * level
        lvl = unit.get('level', 1)
        while unit['xp'] >= lvl * 20:
            unit['xp'] -= lvl * 20
            lvl += 1
            unit['level'] = lvl
            unit['atk'] = int(unit.get('atk', 1) + 2)
            unit['max_hp'] = int(unit.get('max_hp', 10) + 5)
            unit['hp'] = min(unit['max_hp'], unit.get('hp', unit['max_hp']) + 5)
            self.log_event(f"⭐ {unit['type']} leveled up to Level {lvl}! +2 ATK, +5 HP")

    # Unit Creation: Define unit stats based on type
    def create_unit(self, faction, u_type, x, y):
        # Define stats for each unit type: [HP, Attack, Movement Points]
        stats = {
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
        # Default stats for unknown unit types
        hp, atk, moves = stats.get(u_type, [10, 1, 1])
        unit = {'faction': faction, 'type': u_type, 'x': x, 'y': y, 
            'hp': hp, 'max_hp': hp, 'atk': atk, 'moves': float(moves), 'cargo': None,
            'xp': 0, 'level': 1}

        if faction in [1, 2, -1]:
            profile = self.difficulty_profile
            if faction in [1, 2]:
                hp_scale = profile['enemy_hp']
                atk_scale = profile['enemy_attack']
            else:
                hp_scale = profile['enemy_hp'] * profile['barbarian_attack']
                atk_scale = profile['enemy_attack'] * profile['barbarian_attack']

            unit['hp'] = max(1, int(round(unit['hp'] * hp_scale)))
            unit['max_hp'] = unit['hp']
            unit['atk'] = max(0, int(round(unit['atk'] * atk_scale)))

        return unit

    # Update Territory: Calculate and store the territory controlled by each faction
    def update_territory(self):
        self.territory = {0: set(), 1: set(), 2: set()}
        for city in self.cities:
            fac = city['faction']
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    nx, ny = city['x'] + dx, city['y'] + dy
                    if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                        self.territory.setdefault(fac, set()).add((nx, ny))
        for x, y in self.bought_lands:
            self.territory.setdefault(0, set()).add((x, y))

    # Map Generation: Create a randomized map with terrain, rivers, and camps
    def generate_map(self):

        # Generate a randomized map with terrain, rivers, and camps
        for y in range(self.map_height):
            row = []
            for x in range(self.map_width):
                if x >= self.map_width - 20: # Wider Ocean / Island Zone
                    if random.random() < 0.12: # 12% chance for island terrain
                        row.append(random.choice(['🌾', '🌲', '⛰️']))
                    else:
                        row.append('🟦')
                else: # Mainland
                    roll = random.random()
                    if roll < 0.15: row.append('⛰️')
                    elif roll < 0.40: row.append('🌲')
                    else: 
                        if random.random() < 0.08:
                            row.append('🐴')
                        else:
                            row.append('🌾')
            self.grid.append(row)



        # Add rivers to the map    
        for _ in range(3): # More rivers for a wider map
            river_x = random.randint(8, self.map_width - 25)
            start_y = random.randint(3, self.map_height - 6)
            for y in range(start_y, start_y + 5):
                self.grid[y][river_x] = '🌊'
                river_x += random.choice([-1, 0, 1])
                river_x = max(2, min(self.map_width - 22, river_x))
    
        # Place initial spawns for player and AI factions
        spawns = [(5, 5)] + list(self.ai_spawn_locations.values())
        for sx, sy in spawns:
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    nx, ny = sx + dx, sy + dy
                    if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                        self.grid[ny][nx] = '🌾' if (dx, dy) == (0,0) else random.choice(['🌾', '🌲'])

        # Place random camps on the map, avoiding player and AI starting zones
        placed_camps = 0
        # Limit attempts to avoid infinite loops in case of crowded maps
        attempts = 0
        # Place 5 camps randomly on the map, avoiding player and AI starting zones
        while placed_camps < 5 and attempts < 200: 
            attempts += 1
            cx, cy = random.randint(2, self.map_width - 22), random.randint(2, self.map_height - 3)

            # Avoid placing camps on mountains, rivers, water, or horse tiles
            if self.grid[cy][cx] in ['⛰️', '🌊', '🟦', '🐴']:
                continue

            # Ensure camps are not too close to player or AI starting positions
            dist_player = max(abs(cx - 5), abs(cy - 5))
            dist_ai = [max(abs(cx - sx), abs(cy - sy)) for sx, sy in self.ai_spawn_locations.values()]

            # Only place the camp if it's at least 5 tiles away from all starting positions
            if dist_player >= 5 and all(d >= 5 for d in dist_ai):
                self.camps.append({'x': cx, 'y': cy})
                placed_camps += 1

    # Unit Economics: Define costs and sell values for units
    def get_unit_cost(self, unit_type):
        unit_costs = {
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
        return unit_costs.get(unit_type, 10)

    # Unit Sell Value: Calculate the sell value of a unit, ensuring a minimum of 5 Gold
    def get_unit_sell_value(self, unit):
        return max(5, self.get_unit_cost(unit['type']) // 2)

    # Buy/Sell Units: Handle the purchase and sale of units, updating Gold and logging events
    def buy_unit(self, city, unit_type):
        cost = self.get_unit_cost(unit_type)
        if self.gold < cost:
            self.log_event(f"❌ Not enough Gold for a {unit_type}. Needs {cost} Gold.")
            return False

        self.gold -= cost
        spawn = self.create_unit(0, unit_type, city['x'], city['y'])
        self.units.append(spawn)
        self.log_event(f"🏪 Bought {unit_type} in {city['name']} for {cost} Gold.")
        return True

    # Sell Unit: Remove a unit from the player's control and refund Gold based on its sell value
    def sell_unit(self, unit):
        if unit not in self.units:
            self.log_event("❌ That unit is no longer available.")
            return False
        value = self.get_unit_sell_value(unit)
        self.units.remove(unit)
        self.gold += value
        self.log_event(f"💸 Sold {unit['type']} for {value} Gold to cover debt.")
        return True

    # Buy Land Next to City: Allow players to purchase adjacent land tiles, ensuring they are valid and not water
    def buy_land_next_to_city(self, city, x, y):
        if not (0 <= x < self.map_width and 0 <= y < self.map_height):
            self.log_event("❌ Land purchase out of bounds.")
            return False
        if (x, y) == (city['x'], city['y']):
            self.log_event("❌ You cannot buy the city tile itself.")
            return False
        if abs(x - city['x']) + abs(y - city['y']) != 1:
            self.log_event("❌ You can only buy land next to a city.")
            return False
        if (x, y) in self.bought_lands or (x, y) in self.territory.get(0, set()):
            self.log_event("❌ That land is already controlled by you.")
            return False
        if self.grid[y][x] in ['🟦', '🌊']:
            self.log_event("❌ You cannot buy water.")
            return False

        cost = 15
        if self.gold < cost:
            self.log_event(f"❌ Not enough Gold to buy land. Needs {cost} Gold.")
            return False

        self.gold -= cost
        self.bought_lands.add((x, y))
        self.update_territory()
        self.log_event(f"🏞️ Bought land at ({x}, {y}) for {cost} Gold.")
        return True


    def sell_land(self, x, y):
        if not (0 <= x < self.map_width and 0 <= y < self.map_height):
            self.log_event("❌ Land sale out of bounds.")
            return False
        if (x, y) not in self.bought_lands:
            self.log_event("❌ That square is not bought land.")
            return False

        sell_price = 10
        self.bought_lands.remove((x, y))
        self.gold += sell_price
        self.update_territory()
        self.log_event(f"🏷️ Sold land at ({x}, {y}) for {sell_price} Gold.")
        return True

    def enforce_negative_gold(self):
        while self.gold < 0:
            player_units = [u for u in self.units if u.get('faction') == 0]
            if not player_units:
                self.log_event("💀 You are out of Gold and out of units. Your empire has fallen into bankruptcy.")
                self.check_victory()
                return

            self.display_ui()
            print("\nYour empire is in negative Gold. Sell a unit to pay your debt:")
            for idx, unit in enumerate(player_units, start=1):
                value = self.get_unit_sell_value(unit)
                print(f"[{idx}] {unit['type']} at ({unit['x']}, {unit['y']}) - sells for {value} Gold")

            index = select_index(input("Choose unit to sell: "), len(player_units))
            if index is None:
                self.log_event("❌ Invalid unit sale choice.")
                continue

            sale_unit = player_units[index]
            if sale_unit not in self.units:
                self.log_event("❌ That unit is already gone.")
                continue

            self.sell_unit(sale_unit)

    # Reveal Surroundings: Update the discovered tiles based on a radius around a target position
    def reveal_surroundings(self, target_x, target_y, radius=1):
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                nx, ny = target_x + dx, target_y + dy
                if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                    self.discovered.add((nx, ny))

    # Get Icon: Return the appropriate emoji icon for a given entity type
    def get_icon(self, entity):
        if entity['type'] == 'City': return '🏙️'
        if entity['type'] == 'Camp': return '⛺'
        if entity['type'] == 'Barbarian': return '👹'
        
        icons = {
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
        return icons.get(entity['type'], '❓')

    # Display UI: Render the game state to the console using rich panels and text formatting
    def display_ui(self):
        console.clear()
        
        peace_status = f" | 🕊️ Peace: {self.peace_treaty}T" if self.peace_treaty > 0 else ""
        golden_status = f" | ✨ [bold yellow]GOLDEN AGE: {self.golden_age}T[/]" if self.golden_age > 0 else ""
        
        header_text = (
            f"👑 [bold yellow]TURN {self.turn:<3}[/] | "
            f"💰 [bold yellow]Gold:[/] {self.gold:<3} | "
            f"🌲 [bold green]Wood:[/] {self.wood:<3} | "
            f"🌾 [bold yellow]Food:[/] {self.food:<3} | "
            f"🧪 [bold cyan]Sci:[/] {self.science:<3} | "
            f"😊 [bold magenta]Happy:[/] {self.happiness}/100{peace_status}{golden_status}"
        )
        header_text = pad_emoji(header_text)
        if self.unlocked_techs:
            tech_str = markup_escape(", ".join(self.unlocked_techs))
            header_text += f"\n💡 [bold magenta]Techs:[/] {tech_str}"
            header_text = pad_emoji(header_text)

        ai_lines = []
        for ai_faction, ai_info in self.ai_civs.items():
            offers = ai_info.get('offers', {})
            offer_text = ", ".join(f"{k}: +{v}" for k, v in offers.items())
            relation = self.ai_relations.get(ai_faction, {'trust': 50, 'war_ready': False})
            trust = relation.get('trust', 50)
            war_tag = "⚔️" if relation.get('war_ready') else "🤝"
            ai_lines.append(f"{markup_escape(str(ai_info['name']))} (AI {ai_faction}): {markup_escape(offer_text)} | Trust {trust} {war_tag}")
        if ai_lines:
            header_text += f"\n🤖 [bold cyan]AI Civs:[/] " + " | ".join(ai_lines)
            header_text = pad_emoji(header_text)

        title_text = pad_emoji("[bold gold1]🏛️ PYTHON CIV: NAVAL UPDATE 🏛️[/]")
        header_panel = Panel(
            header_text,
            title=title_text,
            border_style="gold1"
        )
        
        # Adding no_wrap = True prevents the terminal from forcefully wrapping the text
        map_text = Text(no_wrap=True) 
        
        def get_entity_at(x, y):
            for c in self.cities:
                if c['x'] == x and c['y'] == y: return {'type': 'City', 'faction': c['faction']}
            for u in self.units:
                if u['x'] == x and u['y'] == y: return u
            for b in self.barbarians:
                if b['x'] == x and b['y'] == y: return b
            for c in self.camps:
                if c['x'] == x and c['y'] == y: return {'type': 'Camp'}
            return None

        for y in range(self.map_height):
            for x in range(self.map_width):
                entity = get_entity_at(x, y)
                tile_str = ""
                
                # Using pure emojis with NO extra spaces padded on the end
                if entity and ((x, y) in self.discovered or entity.get('faction') == 0):
                    tile_str = self.get_icon(entity)
                elif (x, y) in self.discovered:
                    imp = self.improvements.get((x, y))
                    if imp == 'Farm': tile_str = ' 🚜'
                    elif imp == 'Pasture': tile_str = ' 🏇'
                    elif imp and 'Mine' in imp: tile_str = ' ⛏️'
                    elif imp == 'Fort': tile_str = ' 🧱'
                    elif imp == 'Market': tile_str = ' 🏬'
                    elif imp == 'Harbor': tile_str = ' ⚓'
                    elif imp == 'Lumber Yard': tile_str = ' 🪵'
                    elif imp == 'Library': tile_str = ' 📚'
                    elif imp == 'Barracks': tile_str = ' 🪖'
                    elif imp == 'Ruins': tile_str = ' 🏚️'
                    elif (x, y) in self.roads: tile_str = ' 🛤️'
                    else:
                        tile_str = self.grid[y][x]
                else:
                    # The black square emoji for undiscovered fog of war
                    tile_str = " ⬛"
                    
                # Apply territory background colors to the emoji
                # ensure the tile string has a leading space before any emoji
                tile_str = pad_emoji(tile_str)

                if (x, y) in self.discovered and tile_str != " ⬛":
                    if (x, y) in self.territory.get(0, set()):
                        map_text.append(tile_str, style="on green")
                    elif (x, y) in self.territory.get(1, set()):
                        map_text.append(tile_str, style="on red")
                    elif (x, y) in self.territory.get(2, set()):
                        map_text.append(tile_str, style="on magenta")
                    else:
                        map_text.append(tile_str)
                else:
                    map_text.append(tile_str)
                    
            map_text.append("\n")
            
        map_panel = Panel(map_text, title=pad_emoji("[bold green]🗺️ World Map[/]"), border_style="green", expand=False)
        
        log_content = "\n".join([f"• {msg}" for msg in self.messages])
        log_content = pad_emoji(log_content)
        log_panel = Panel(log_content, title=pad_emoji("[bold cyan]📜 Event Log[/]"), border_style="cyan", height=8)

        quest_lines = []
        for quest in self.quests:
            status = "✅" if quest['completed'] else "⏳"
            quest_lines.append(f"{status} {markup_escape(str(quest['title']))}: {quest['progress']}/{quest['goal']}")
        quest_panel = Panel("\n".join(quest_lines), title="[bold magenta]Quest Board[/]", border_style="magenta")

        console.print(header_panel)
        console.print(map_panel)
        console.print(quest_panel)
        console.print(log_panel)

    def trigger_world_event(self):
        event_roll = random.random()
        if event_roll < 0.08:
            event = random.choice(['merchants', 'bad_weather', 'rebels'])
            if event == 'merchants':
                self.gold += 10
                self.log_event("🌍 Merchant caravans found your roads. +10 Gold.")
            elif event == 'bad_weather':
                self.food -= 5
                self.log_event("🌧️ A harsh storm hit your stores. -5 Food.")
            else:
                self.wood -= 10
                self.log_event("⚠️ Rebels raided your supply store. -10 Wood.")

    def trigger_disasters(self):
        if random.random() < 0.10:
            disaster_type = random.choice(['volcano', 'flood'])
            
            if disaster_type == 'volcano':
                mountains = [(x, y) for y in range(self.map_height) for x in range(self.map_width) if self.grid[y][x] in ['⛰️', '🌋']]
                if mountains:
                    vx, vy = random.choice(mountains)
                    self.grid[vy][vx] = ' 🌋'
                    self.log_event(f"🌋 VOLCANO ERUPTION at ({vx}, {vy})! Nearby soil enriched (+3 Food)!")
                    
                    for dy in range(-1, 2):
                        for dx in range(-1, 2):
                            nx, ny = vx + dx, vy + dy
                            if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                                self.fertile_tiles.add((nx, ny))
                                if (nx, ny) in self.improvements and self.improvements[(nx, ny)] != 'Ruins':
                                    self.improvements[(nx, ny)] = 'Ruins'
                                    self.log_event(f"💥 Volcano destroyed an improvement at ({nx}, {ny})!")
                                if (nx, ny) in self.roads:
                                    self.roads.remove((nx, ny))
                                for u in self.units[:]:
                                    if u['x'] == nx and u['y'] == ny:
                                        u['hp'] -= 12
                                        self.log_event(f"💥 Unit at ({nx}, {ny}) took 12 lava damage!")
                                        if u['hp'] <= 0:
                                            self.log_event(f"💀 A unit perished in lava!")
                                            self.units.remove(u)
                                            
            elif disaster_type == 'flood':
                rivers = [(x, y) for y in range(self.map_height) for x in range(self.map_width) if self.grid[y][x] == '🌊']
                if rivers:
                    rx, ry = random.choice(rivers)
                    self.log_event(f"🌊 FLOODING at ({rx}, {ry})! River banks overflowing with silt (+3 Food)!")
                    
                    for dy in range(-1, 2):
                        for dx in range(-1, 2):
                            nx, ny = rx + dx, ry + dy
                            if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                                self.fertile_tiles.add((nx, ny))
                                if (nx, ny) in self.improvements and self.improvements[(nx, ny)] != 'Ruins':
                                    self.improvements[(nx, ny)] = 'Ruins'
                                    self.log_event(f"🌊 Flood washed away an improvement at ({nx}, {ny})!")
                                if (nx, ny) in self.roads:
                                    self.roads.remove((nx, ny))
                                for u in self.units[:]:
                                    if u['x'] == nx and u['y'] == ny:
                                        u['hp'] -= 8
                                        self.log_event(f"🌊 Unit at ({nx}, {ny}) took 8 flood damage!")
                                        if u['hp'] <= 0:
                                            self.log_event(f"💀 A unit was swept away in the flood!")
                                            self.units.remove(u)

    def resolve_combat(self, attacker, target_x, target_y):
        if attacker['atk'] == 0: return False 
        
        is_barb = attacker.get('type') == 'Barbarian'
        attacker_faction = attacker.get('faction')
        
        for c in self.cities[:]:
            if c['x'] == target_x and c['y'] == target_y and c['faction'] != attacker_faction:
                ai_factions = set(self.ai_civs.keys())
                if self.peace_treaty > 0 and ((attacker_faction == 0 and c['faction'] in ai_factions) or (attacker_faction in ai_factions and c['faction'] == 0)):
                    if attacker_faction == 0: self.log_event("❌ You cannot attack cities while a Peace Treaty is active!")
                    return True 
                    
                c['hp'] -= attacker['atk']
                if is_barb:
                    self.log_event(f"💥 Barbarian attacked {c['name']}! (City HP: {c['hp']}/{c['max_hp']})")
                else:
                    self.log_event(f"💥 {attacker['type']} attacked {c['name']}! (City HP: {c['hp']}/{c['max_hp']})")

                if attacker_faction == 0 and c['faction'] in self.ai_civs:
                    self.update_ai_relations(c['faction'], -10)
                    self.log_event(f"⚔️ {self.ai_civs[c['faction']]['name']} grows resentful of your attack.")

                if attacker_faction in self.ai_civs and c['faction'] == 0:
                    self.update_ai_relations(attacker_faction, -5)
                
                if c['hp'] <= 0:
                    self.log_event(f"🏛️ {c['name']} has been DESTROYED! The city was reduced to ruins.")
                    self.cities.remove(c)
                    self.update_territory()
                    self.improvements[(target_x, target_y)] = 'Ruins'
                else:
                    attacker['hp'] -= 5 
                    self.log_event(f"🏹 City defenses fired back! ({attacker['type']} HP: {attacker['hp']}/{attacker['max_hp']})")
                return True

        for b in self.barbarians[:]:
            if b['x'] == target_x and b['y'] == target_y:
                if is_barb: return False
                
                atk_dmg = attacker['atk']
                if self.improvements.get((target_x, target_y)) == 'Fort':
                    atk_dmg = max(1, atk_dmg // 2)
                    self.log_event("🧱 Fort defenses reduced incoming damage!")
                
                b['hp'] -= atk_dmg
                self.log_event(f"⚔️ {attacker['type']} dealt {atk_dmg} DMG to Barbarian! (HP: {b['hp']}/{b['max_hp']})")
                if b['hp'] <= 0:
                    self.log_event("💀 The Barbarian was destroyed!")
                    self.barbarians.remove(b)
                    self.barbarians_defeated = getattr(self, 'barbarians_defeated', 0) + 1
                    # Award XP to attacker if applicable
                    if attacker.get('faction') == 0:
                        self.award_xp(attacker, amount=15)
                    self.check_quests()
                else:
                    attacker['hp'] -= b['atk']
                    self.log_event(f"🩸 Barbarian retaliated for {b['atk']} DMG!")
                return True
                
        for c in self.camps[:]:
            if c['x'] == target_x and c['y'] == target_y:
                if is_barb: return False 
                self.log_event(f"🔥 {attacker['type']} plundered a Camp! +50 Wood/Food!")
                if attacker_faction == 0:
                    self.wood += 50
                    self.food += 50
                self.camps.remove(c)
                return True
                
        for u in self.units[:]:
            if u['x'] == target_x and u['y'] == target_y and u.get('faction') != attacker_faction:
                if self.peace_treaty > 0 and not is_barb and u.get('faction') != -1:
                     if attacker_faction == 0: self.log_event("❌ You cannot attack units while a Peace Treaty is active!")
                     return True
                     
                atk_dmg = attacker['atk']
                if self.improvements.get((target_x, target_y)) == 'Fort':
                    atk_dmg = max(1, atk_dmg // 2)
                    if not is_barb: self.log_event("🧱 Fort defenses halved the incoming damage!")
                     
                u['hp'] -= atk_dmg
                if is_barb:
                    self.log_event(f"👹 Barbarian attacked a {u['type']} for {atk_dmg} DMG!")
                else:
                    self.log_event(f"⚔️ {attacker['type']} attacked {u['type']} for {atk_dmg} DMG!")
                
                if u['hp'] <= 0:
                    self.log_event(f"💀 A {u['type']} was killed in battle!")
                    # Award XP to attacker if player
                    if attacker.get('faction') == 0:
                        self.award_xp(attacker, amount=10)
                    self.units.remove(u)
                elif not is_barb and u['atk'] > 0:
                    attacker['hp'] -= u['atk']
                    self.log_event(f"🩸 {u['type']} hit back for {u['atk']} DMG!")
                return True
                
        return False

    def display_stats(self):
        total_units = len([u for u in self.units if u.get('faction') == 0])
        total_cities = len([c for c in self.cities if c.get('faction') == 0])
        total_barbs = len(self.barbarians)
        stats = (
            f"Empire Stats:\n- Turn: {self.turn}\n- Gold: {self.gold}\n- Food: {self.food}\n- Wood: {self.wood}\n- Science: {self.science}\n"
            f"- Cities: {total_cities}\n- Units: {total_units}\n- Barbarians alive: {total_barbs}\n"
        )
        ach_lines = [f"{k}: {'✅' if v else '❌'}" for k, v in self.achievements.items()]
        stats += "\nAchievements:\n" + "\n".join(ach_lines)
        console.print(Panel(stats, title="[bold white]Empire Summary[/]", border_style='blue'))

    def export_map(self, filename=None):
        if filename is None:
            filename = os.path.join(os.getcwd(), f"map_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
        else:
            filename = safe_export_path(filename)
            if filename is None:
                self.log_event("❌ Invalid export filename. Use a simple name without directories.")
                return
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"PYTHON CIV MAP EXPORT - Turn {self.turn}\n")
                for y in range(self.map_height):
                    row = ''.join(self.grid[y])
                    f.write(row + '\n')
                f.write('\nCities:\n')
                for c in self.cities:
                    f.write(f"- {c['name']} (F:{c['faction']}) at ({c['x']},{c['y']}) HP:{c.get('hp')}/{c.get('max_hp')}\n")
                f.write('\nUnits:\n')
                for u in self.units:
                    f.write(f"- {u['type']} (F:{u['faction']}) at ({u['x']},{u['y']}) HP:{u.get('hp')}/{u.get('max_hp')} LVL:{u.get('level',1)} XP:{u.get('xp',0)}\n")
            self.log_event(f"🗺️ Map exported to {os.path.basename(filename)}")
        except Exception as e:
            self.log_event(f"⚠️ Map export failed: {e}")

    def check_achievements(self):
        # First city
        if not self.achievements.get('first_city') and any(c for c in self.cities if c['faction'] == 0):
            self.achievements['first_city'] = True
            self.log_event("🏅 Achievement: Founded your first city!")
        # Ten units
        if not self.achievements.get('ten_units') and len([u for u in self.units if u['faction']==0]) >= 10:
            self.achievements['ten_units'] = True
            self.log_event("🏅 Achievement: Commanded 10 units!")
        # Barbarian slayer
        if not self.achievements.get('barbarian_slayer') and getattr(self, 'barbarians_defeated',0) >= 1:
            self.achievements['barbarian_slayer'] = True
            self.log_event("🏅 Achievement: Defeated a barbarian!")
        # Rich king
        if not self.achievements.get('rich_king') and self.gold >= 200:
            self.achievements['rich_king'] = True
            self.log_event("🏅 Achievement: Amassed 200 Gold!")
        # Tech master
        if not self.achievements.get('tech_master') and len(self.unlocked_techs) >= 5:
            self.achievements['tech_master'] = True
            self.log_event("🏅 Achievement: Researched 5 technologies!")

    def move_entity(self, entity, dx, dy):
        nx, ny = entity['x'] + dx, entity['y'] + dy
        if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
            terrain = self.grid[ny][nx]
            is_water_unit = entity.get('type') in ['Warship', 'Transport']
            
            if self.resolve_combat(entity, nx, ny):
                if entity.get('faction') == 0 and entity in self.units and entity['hp'] <= 0:
                    self.log_event(f"🪦 Your {entity['type']} died in combat!")
                    self.units.remove(entity)
                return 1.0 
            
            is_city = any(c['x'] == nx and c['y'] == ny for c in self.cities)
            
            if is_water_unit and terrain not in ['🟦', '🌊'] and not is_city:
                return 0 
            if not is_water_unit and terrain == '🟦' and not is_city:
                return 0 
                
            if any(c['x'] == nx and c['y'] == ny and c['faction'] == entity.get('faction', -1) for c in self.cities):
                return 0 
                    
            if (nx, ny) in self.roads:
                cost = 0.5
            else:
                cost = 2.0 if terrain in ['⛰️', '🌲', '🌋', '🌊', '🐴'] else 1.0
                
            if entity.get('faction') == 0 and entity['moves'] < cost:
                return -1 
                
            entity['x'] = nx
            entity['y'] = ny

            if entity.get('faction') == 0 and entity.get('type') == 'Caravan':
                for city in self.cities:
                    if city['x'] == nx and city['y'] == ny and city['faction'] in [1, 2]:
                        self.gold += 15
                        self.log_event(f"🤝 Caravan traded with {city['name']}! +15 Gold.")
                        break
            
            if entity.get('type') == 'Barbarian':
                if (nx, ny) in self.improvements and self.improvements[(nx, ny)] != 'Ruins':
                    self.improvements[(nx, ny)] = 'Ruins'
                    self.log_event(f"🔥 A Barbarian pillaged an improvement at ({nx}, {ny})!")
            
            return cost
        return 0

    def auto_move_caravans(self):
        ai_faction = self.caravan_target_ai
        ai_cities = [c for c in self.cities if c['faction'] == ai_faction]
        if not ai_cities:
            self.log_event(f"❌ No cities for AI faction {ai_faction} are on the map yet.")
            return

        caravan_units = [u for u in self.units if u.get('faction') == 0 and u.get('type') == 'Caravan']
        for unit in caravan_units:
            if unit not in self.units or unit['moves'] <= 0:
                continue

            target_city = min(ai_cities, key=lambda c: abs(c['x'] - unit['x']) + abs(c['y'] - unit['y']))
            while unit['moves'] > 0 and unit in self.units:
                if unit['x'] == target_city['x'] and unit['y'] == target_city['y']:
                    unit['moves'] = 0.0
                    break

                dx = 0
                dy = 0
                if target_city['x'] != unit['x']:
                    dx = 1 if target_city['x'] > unit['x'] else -1
                elif target_city['y'] != unit['y']:
                    dy = 1 if target_city['y'] > unit['y'] else -1

                move_cost = self.move_entity(unit, dx, dy)
                if move_cost > 0:
                    unit['moves'] -= move_cost
                    if unit['moves'] < 0:
                        unit['moves'] = 0.0
                    self.reveal_surroundings(unit['x'], unit['y'], 2)
                else:
                    self.log_event(f"⚠️ Caravan cannot route toward {target_city['name']} this turn.")
                    unit['moves'] = 0.0
                    break

    def ai_turn(self):
        if self.peace_treaty > 0:
            self.peace_treaty -= 1
            if self.peace_treaty == 0:
                self.log_event("⚠️ The Peace Treaty has expired! AIs are hostile again.")

        for ai_faction in self.ai_civs.keys():
            ai_cities = [c for c in self.cities if c['faction'] == ai_faction]
            ai_info = self.ai_civs.get(ai_faction, {})
            style = ai_info.get('diplomacy_style', 'balanced')
            relation = self.ai_relations.get(ai_faction, {'trust': 50, 'war_ready': False})

            for city in ai_cities:
                self.ai_stats[ai_faction]['wood'] += 5
                self.ai_stats[ai_faction]['food'] += 5

                if style == 'trader':
                    self.ai_stats[ai_faction]['wood'] += 3
                    self.gold += 1
                elif style == 'raider':
                    self.ai_stats[ai_faction]['wood'] += 2
                elif style == 'mariner':
                    self.ai_stats[ai_faction]['food'] += 2
                    self.ai_stats[ai_faction]['wood'] += 2

                if relation.get('war_ready'):
                    if self.ai_stats[ai_faction]['wood'] >= 25:
                        self.ai_stats[ai_faction]['wood'] -= 25
                        self.units.append(self.create_unit(ai_faction, 'Warrior', city['x'], city['y']))
                elif self.ai_stats[ai_faction]['food'] >= 60:
                    self.ai_stats[ai_faction]['food'] -= 60
                    self.units.append(self.create_unit(ai_faction, 'Settler', city['x'], city['y']))
                elif self.ai_stats[ai_faction]['wood'] >= 30:
                    self.ai_stats[ai_faction]['wood'] -= 30
                    if style == 'mariner' and random.random() < 0.30:
                        self.units.append(self.create_unit(ai_faction, 'Warship', city['x'], city['y']))
                    else:
                        self.units.append(self.create_unit(ai_faction, 'Warrior', city['x'], city['y']))

            ai_units = [u for u in self.units if u['faction'] == ai_faction]
            for unit in ai_units:
                if unit['type'] == 'Settler' and len(ai_cities) < 3:
                    if random.random() < 0.2 and not any(c['x'] == unit['x'] and c['y'] == unit['y'] for c in self.cities):
                        ai_info = self.ai_civs.get(ai_faction, {'city_name': f'AI-{ai_faction} City'})
                        city_name = f"{ai_info.get('city_name', f'AI-{ai_faction} City')} City"
                        city_hp = max(1, int(round(20 * self.difficulty_profile['enemy_city_hp'])))
                        self.cities.append({'faction': ai_faction, 'name': city_name, 'x': unit['x'], 'y': unit['y'], 'hp': city_hp, 'max_hp': city_hp, 'walls': False})
                        self.units.remove(unit)
                        self.update_territory()
                    else:
                        dx, dy = random.choice([(0,1), (0,-1), (1,0), (-1,0)])
                        self.move_entity(unit, dx, dy)
                elif style == 'raider' and unit['type'] in ['Warrior', 'Settler']:
                    dx, dy = random.choice([(0,1), (0,-1), (1,0), (-1,0)])
                    if random.random() < 0.20:
                        self.move_entity(unit, dx, dy)
                    else:
                        self.move_entity(unit, dx, dy)
                elif style == 'trader' and unit['type'] == 'Warrior' and random.random() < 0.15:
                    self.log_event(f"🤝 {ai_info.get('name', f'AI {ai_faction}')} sends a trade patrol to patrol the border.")
                    dx, dy = random.choice([(0,1), (0,-1), (1,0), (-1,0)])
                    self.move_entity(unit, dx, dy)
                else:
                    dx, dy = random.choice([(0,1), (0,-1), (1,0), (-1,0)])
                    self.move_entity(unit, dx, dy)

    def barbarian_turn(self):
        profile = self.difficulty_profile
        max_barbarians = profile['barbarian_cap']
        spawn_chance = profile['barbarian_spawn_chance']
        if len(self.barbarians) < max_barbarians: 
            for camp in self.camps:
                if random.random() < spawn_chance and len(self.barbarians) < max_barbarians:
                    self.barbarians.append(self.create_unit(-1, 'Barbarian', camp['x'], camp['y']))
                    self.log_event("⚠️ A Barbarian emerged from a camp!")
                
        for barb in self.barbarians[:]:
            dx, dy = random.choice([(0,1), (0,-1), (1,0), (-1,0)])
            self.move_entity(barb, dx, dy)

    def city_production(self):
        player_cities = [c for c in self.cities if c['faction'] == 0]
        turn_happiness = 0
        
        for city in player_cities:
            wood_yield, food_yield = 0, 0
            science_yield = 3 if 'Mathematics' in self.unlocked_techs else 1
            
            if 'Masonry' in self.unlocked_techs: wood_yield += 2
            if 'Agriculture' in self.unlocked_techs: food_yield += 2
            
            adjacents = [(0,1), (0,-1), (1,0), (-1,0)]
            for dx, dy in adjacents:
                nx, ny = city['x'] + dx, city['y'] + dy
                if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                    terrain = self.grid[ny][nx]
                    if terrain == '🌲': wood_yield += 3
                    if terrain == '🌾': food_yield += 3
                    if terrain == '🌊': food_yield += 5 
                    if terrain == '🟦': food_yield += 2 
                    if terrain == '🐴': food_yield += 1; wood_yield += 1
                    
                    if (nx, ny) in self.fertile_tiles:
                        food_yield += 3
                    
                    imp = self.improvements.get((nx, ny))
                    if imp == 'Farm': 
                        food_yield += 2
                    elif imp == 'Pasture':
                        food_yield += 3
                        wood_yield += 2
                    elif imp and 'Mine (Coal' in imp: 
                        wood_yield += 4
                    elif imp and 'Mine (Gold' in imp: 
                        wood_yield += 2
                        food_yield += 5
                        turn_happiness += 2
                    elif imp and 'Mine (Diamond' in imp: 
                        wood_yield += 2
                        science_yield += 5
                        turn_happiness += 3
            
            coins_yield = 2
            if any(self.improvements.get((city['x'] + dx, city['y'] + dy)) == 'Market' for dx, dy in adjacents):
                coins_yield += 3

            if self.golden_age > 0:
                wood_yield *= 2
                food_yield *= 2
                coins_yield *= 2

            if city.get('lumber_yard'):
                wood_yield += 4
            if city.get('harbor'):
                coins_yield += 3
            if city.get('library'):
                science_yield += 2
            if city.get('barracks'):
                self.happiness += 1
                
            self.wood += wood_yield
            self.food += food_yield
            self.science += science_yield
            self.gold += coins_yield
            self.log_event(f"🏰 {city['name']} produced {wood_yield}W, {food_yield}F, {science_yield} Sci, {coins_yield} Gold.")

        self.happiness += turn_happiness
        
        if self.golden_age > 0:
            self.golden_age -= 1
            if self.golden_age == 0:
                self.log_event("📉 The Golden Age has ended. Production returns to normal.")
        elif self.happiness >= 100:
            self.happiness -= 100
            self.golden_age = 10
            self.log_event("✨ YOUR EMPIRE ENTERS A GOLDEN AGE! Yields doubled for 10 turns!")

    def check_victory(self):
        player_units_alive = any(u['faction'] == 0 for u in self.units)
        player_alive = any(c['faction'] == 0 for c in self.cities) or any(u['faction'] == 0 and u['type'] == 'Settler' for u in self.units)
        ai_alive = any(c['faction'] in self.ai_civs.keys() for c in self.cities) or any(u['faction'] in self.ai_civs.keys() and u['type'] == 'Settler' for u in self.units)

        if not player_units_alive:
            self.display_ui()
            console.print(Panel("[bold red]DEFEAT! YOU HAVE NO UNITS LEFT TO MAINTAIN YOUR EMPIRE...[/]", style="red"))
            sys.exit()

        if not ai_alive:
            self.display_ui()
            console.print(Panel("[bold yellow]VICTORY! YOU HAVE CONQUERED ALL RIVAL EMPIRES![/]", style="green"))
            sys.exit()
            
        if not player_alive:
            self.display_ui()
            console.print(Panel("[bold red]DEFEAT! YOUR EMPIRE HAS FALLEN TO RUIN...[/]", style="red"))
            sys.exit()

    def play(self):
        save_exists = os.path.exists(self.save_path)

        if save_exists:
            console.print(Panel(
                "[bold white]A saved empire was found.[/]\n\n[L] Load Save | [N] Start New Campaign",
                title="[bold yellow]Startup[/]",
                border_style="cyan"
            ))
            while True:
                startup_choice = input("Start: ").strip().upper()
                if startup_choice in ['L', 'LOAD']:
                    self.load_game()
                    break
                if startup_choice in ['N', 'NEW']:
                    self.difficulty = self.choose_difficulty()
                    self.difficulty_profile = self.get_difficulty_profile(self.difficulty)
                    break
                console.print("[bold red]Choose L to load or N to start a new game.[/]")
        else:
            self.difficulty = self.choose_difficulty()
            self.difficulty_profile = self.get_difficulty_profile(self.difficulty)

        while True:
            player_units = [u for u in self.units if u['faction'] == 0]
            
            for unit in player_units:
                if unit not in self.units:
                    continue

                stats = self.create_unit(0, unit['type'], 0, 0)
                unit['moves'] = stats['moves']

                if unit['type'] == 'Caravan':
                    continue

                while unit['moves'] > 0 and unit in self.units:
                    self.display_ui()
                    icon = self.get_icon(unit)
                    
                    cmd_text = (
                        f"[bold yellow]Orders for {icon} {unit['type']} at ({unit['x']}, {unit['y']})[/]\n"
                        f"Stats: ❤️ [bold red]{unit['hp']}/{unit['max_hp']}[/] | ⚔️ [bold yellow]{unit['atk']}[/] | 🏃 [bold cyan]{unit['moves']:g} Moves[/]\n\n"
                        "[bold white][W/A/S/D][/] Move | [bold white][Enter][/] Rest/Heal"
                    )
                    
                    if unit['type'] == 'Settler': cmd_text += " | [bold white][F][/] Found City"
                    if unit['type'] == 'Worker':
                        terrain = self.grid[unit['y']][unit['x']]
                        pos = (unit['x'], unit['y'])
                        imp = self.improvements.get(pos)
                        
                        if imp == 'Ruins': 
                            cmd_text += " | [bold white][E][/] Clean Ruins"
                        else:
                            if terrain == '🌾' and not imp: cmd_text += " | [bold white][B][/] Farm"
                            if terrain == '🐴' and not imp: cmd_text += " | [bold white][P][/] Pasture"
                            if terrain in ['⛰️', '🌋'] and not imp: cmd_text += " | [bold white][B][/] Mine"
                            if terrain in ['🌾', '⛰️', '🌲'] and not imp: cmd_text += " | [bold white][X][/] Fort"
                            if terrain in ['🌾', '🌲', '🐴'] and not imp: cmd_text += " | [bold white][M][/] Market"
                        
                        if terrain == '🌲': cmd_text += " | [bold white][C][/] Chop"
                        if pos not in self.roads and terrain not in ['🟦', '🌊']: cmd_text += " | [bold white][R][/] Road"
                    
                    # Transport controls
                    if unit['type'] == 'Transport':
                        if not unit['cargo']:
                            land_unit_here = any(u for u in self.units if u['faction'] == 0 and u['x'] == unit['x'] and u['y'] == unit['y'] and u != unit and u['type'] not in ['Warship', 'Transport'])
                            if land_unit_here:
                                cmd_text += " | [bold white][L][/] Load Unit"
                        else:
                            cmd_text += f" | [bold white][U][/] Unload {unit['cargo']['type']}"
                        
                    cmd_text = pad_emoji(cmd_text)
                    console.print(Panel(cmd_text, border_style="bright_blue", title=pad_emoji("[bold white]Unit Controls[/]")))
                    
                    choice = input("> ").upper()
                    
                    if choice in ['W', 'A', 'S', 'D']:
                        dx, dy = 0, 0
                        if choice == 'W': dy = -1
                        elif choice == 'S': dy = 1
                        elif choice == 'A': dx = -1
                        elif choice == 'D': dx = 1
                        
                        move_cost = self.move_entity(unit, dx, dy)
                        if move_cost > 0:
                            unit['moves'] -= move_cost
                            if unit['moves'] < 0: unit['moves'] = 0.0
                            
                            view_radius = 2 if unit['type'] in ['Scout', 'Warship', 'Transport'] else 1
                            self.reveal_surroundings(unit['x'], unit['y'], view_radius)
                        elif move_cost == -1:
                            self.log_event("❌ Not enough movement points to enter that terrain!")
                        else:
                            self.log_event("❌ Blocked by terrain or friendly city.")
                            
                    elif choice == 'F' and unit['type'] == 'Settler':
                        city_name = sanitize_name(input("Enter a name for your new city: "), fallback=f"City {len(self.cities) + 1}")
                        self.cities.append({'faction': 0, 'name': city_name, 'x': unit['x'], 'y': unit['y'], 'hp': 20, 'max_hp': 20, 'walls': False})
                        self.units.remove(unit)
                        self.update_territory()
                        self.log_event(f"🏰 {city_name} founded! Borders expanded.")
                        self.check_achievements()
                        break
                        
                    elif choice == 'L' and unit['type'] == 'Transport' and not unit['cargo']:
                        passenger = next((u for u in self.units if u['faction'] == 0 and u['x'] == unit['x'] and u['y'] == unit['y'] and u != unit and u['type'] not in ['Warship', 'Transport']), None)
                        if passenger:
                            unit['cargo'] = passenger
                            self.units.remove(passenger)
                            unit['moves'] = 0.0
                            self.log_event(f"🛳️ Loaded {passenger['type']} onto the Transport!")
                        else:
                            self.log_event("❌ No friendly land unit to load here.")
                            
                    elif choice == 'U' and unit['type'] == 'Transport' and unit['cargo']:
                        dir_choice = input("Unload which direction? (W/A/S/D): ").upper()
                        dx, dy = 0, 0
                        if dir_choice == 'W': dy = -1
                        elif dir_choice == 'S': dy = 1
                        elif dir_choice == 'A': dx = -1
                        elif dir_choice == 'D': dx = 1
                        
                        nx, ny = unit['x'] + dx, unit['y'] + dy
                        if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                            if self.grid[ny][nx] not in ['🟦', '🌊']:
                                passenger = unit['cargo']
                                passenger['x'] = nx
                                passenger['y'] = ny
                                self.units.append(passenger)
                                unit['cargo'] = None
                                unit['moves'] -= 1
                                self.log_event(f"🏝️ Unloaded {passenger['type']} onto land!")
                            else:
                                self.log_event("❌ Must unload onto a land tile.")
                        else:
                            self.log_event("❌ Invalid location.")
                            
                    # Worker actions...
                    elif choice == 'C' and unit['type'] == 'Worker' and unit['moves'] >= 1:
                        terrain = self.grid[unit['y']][unit['x']]
                        if terrain == '🌲':
                            self.grid[unit['y']][unit['x']] = '🌾'
                            self.wood += 20
                            unit['moves'] -= 1
                            if unit['moves'] < 0: unit['moves'] = 0.0
                            self.log_event("🪓 Forest chopped! +20 Wood added to stockpile.")
                        else:
                            self.log_event("❌ Not a forest tile!")
                            
                    elif choice == 'R' and unit['type'] == 'Worker' and unit['moves'] >= 1:
                        pos = (unit['x'], unit['y'])
                        if pos in self.roads:
                            self.log_event("❌ A road already exists here!")
                        else:
                            self.roads.add(pos)
                            unit['moves'] -= 1
                            if unit['moves'] < 0: unit['moves'] = 0.0
                            self.log_event("🛤️ Road built! Movement costs reduced.")

                    elif choice == 'X' and unit['type'] == 'Worker' and unit['moves'] >= 2:
                        pos = (unit['x'], unit['y'])
                        if pos in self.improvements:
                            self.log_event("❌ There is already an improvement here!")
                        else:
                            self.improvements[pos] = 'Fort'
                            unit['moves'] = 0.0
                            self.log_event("🧱 Fort built! Stationed units will take 50% less damage.")
                            
                    elif choice == 'E' and unit['type'] == 'Worker' and unit['moves'] >= 1:
                        pos = (unit['x'], unit['y'])
                        if self.improvements.get(pos) == 'Ruins':
                            del self.improvements[pos]
                            unit['moves'] -= 1
                            if unit['moves'] < 0: unit['moves'] = 0.0
                            self.log_event("🧹 Ruins cleared! The land is ready for new construction.")
                        else:
                            self.log_event("❌ No ruins to clean up here.")

                    elif choice == 'P' and unit['type'] == 'Worker' and unit['moves'] >= 2:
                        terrain = self.grid[unit['y']][unit['x']]
                        pos = (unit['x'], unit['y'])
                        if pos in self.improvements:
                            self.log_event("❌ There is already an improvement here!")
                        elif terrain == '🐴':
                            self.improvements[pos] = 'Pasture'
                            unit['moves'] = 0.0
                            self.log_event("🏇 Pasture built! (+3 Food, +2 Wood if near city)")
                        else:
                            self.log_event("❌ Cannot build a Pasture here!")
                    
                    elif choice == 'M' and unit['type'] == 'Worker' and unit['moves'] >= 2:
                        terrain = self.grid[unit['y']][unit['x']]
                        pos = (unit['x'], unit['y'])
                        if pos in self.improvements:
                            self.log_event("❌ There is already an improvement here!")
                        elif terrain in ['🌾', '🌲', '🐴']:
                            self.improvements[pos] = 'Market'
                            unit['moves'] = 0.0
                            self.log_event("🏬 Market built! Cities adjacent to this Market earn extra Gold.")
                        else:
                            self.log_event("❌ Cannot build a Market here!")
                    
                    elif choice == 'B' and unit['type'] == 'Worker' and unit['moves'] >= 2:
                        terrain = self.grid[unit['y']][unit['x']]
                        pos = (unit['x'], unit['y'])
                        if pos in self.improvements:
                            self.log_event("❌ There is already an improvement here!")
                        elif terrain == '🌾':
                            self.improvements[pos] = 'Farm'
                            unit['moves'] = 0.0
                            self.log_event("🚜 Farm built! (+2 Food if near city)")
                        elif terrain in ['⛰️', '🌋']:
                            roll = random.random()
                            if roll < 0.60: mineral = "Coal 🪨"
                            elif roll < 0.90: mineral = "Gold 🪙"
                            else: mineral = "Diamond 💎"
                                
                            imp_name = f"Mine ({mineral})"
                            self.improvements[pos] = imp_name
                            unit['moves'] = 0.0
                            self.log_event(f"⛏️ Struck {mineral}! ({imp_name} built)")
                        else:
                            self.log_event("❌ Cannot build on this terrain!")
                    
                    else:
                        unit['moves'] = 0.0 
                        if unit['hp'] < unit['max_hp']:
                            unit['hp'] = min(unit['max_hp'], unit['hp'] + 5)
                            self.log_event(f"💤 {unit['type']} rested and healed to {unit['hp']} HP.")
            
            player_cities = [c for c in self.cities if c['faction'] == 0]
            if len(player_cities) > 0:
                for c in player_cities:
                    c['has_trained'] = False
                    
                while True: 
                    self.display_ui()
                    emp_menu = (
                        "[bold yellow]Empire Management Options:[/]\n"
                        "[bold white][T][/] Train Units | [bold white][L][/] Buy Land | [bold white][V][/] Sell Land | [bold white][S][/] Sell Unit | [bold white][B][/] Build Walls | [bold white][R][/] Research Tech | [bold white][D][/] Diplomacy | [bold white][G][/] Select Caravan AI | [bold white][Q][/] Quest Board | [bold white][Y][/] Save | [bold white][O][/] Load | [bold white][E][/] End Turn"
                    )
                    emp_menu = pad_emoji(emp_menu)
                    console.print(Panel(emp_menu, border_style="magenta", title=pad_emoji("[bold white]End of Turn[/]")))
                    choice = input("> ").upper()
                    
                    if choice == 'E':
                        break

                    elif choice == 'Q':
                        self.display_quests()

                    elif choice == 'Y':
                        self.save_game()

                    elif choice == 'O':
                        self.load_game()

                    elif choice == 'G':
                        print("\nSelect which AI your Caravans should trade with:")
                        print("Available AI factions: " + " | ".join(f"[{f}] {self.ai_civs[f]['name']}" for f in self.ai_civs.keys()))
                        try:
                            ai_choice = int(input("> ").strip())
                            if ai_choice in self.ai_civs.keys():
                                self.caravan_target_ai = ai_choice
                                self.log_event(f"🚚 Caravan route selected for AI faction {ai_choice}.")
                            else:
                                self.log_event(f"❌ Invalid AI selection. Choose from {list(self.ai_civs.keys())}.")
                        except ValueError:
                            self.log_event("❌ Invalid AI selection.")

                    elif choice == 'L':
                        if not player_cities:
                            self.log_event("❌ You need a city before buying land.")
                            continue

                        if len(player_cities) > 1:
                            print("\nSelect a city to buy land beside:")
                            for i, c in enumerate(player_cities):
                                print(f"[{i+1}] {c['name']} ({c['x']}, {c['y']})")
                            city_index = select_index(input("> "), len(player_cities))
                            if city_index is None:
                                self.log_event("❌ Invalid city selection.")
                                continue
                            city = player_cities[city_index]
                        else:
                            city = player_cities[0]

                        print("\nEnter the exact square to buy next to your city:")
                        print(f"City {city['name']} is at ({city['x']}, {city['y']})")
                        print("Format: x y")
                        try:
                            raw = input("> ").strip()
                            parts = raw.split()
                            if len(parts) != 2:
                                self.log_event("❌ Use two numbers: x y")
                                continue
                            x, y = int(parts[0]), int(parts[1])
                        except (ValueError, IndexError):
                            self.log_event("❌ Invalid coordinates.")
                            continue

                        self.buy_land_next_to_city(city, x, y)
                        self.enforce_negative_gold()

                    elif choice == 'V':
                        if not self.bought_lands:
                            self.log_event("❌ You have no bought land to sell.")
                            continue

                        print("\nYour bought land:")
                        for i, (x, y) in enumerate(sorted(self.bought_lands), start=1):
                            print(f"[{i}] ({x}, {y})")

                        print("\nEnter the exact square to sell:")
                        print("Format: x y")
                        try:
                            raw = input("> ").strip()
                            parts = raw.split()
                            if len(parts) != 2:
                                self.log_event("❌ Use two numbers: x y")
                                continue
                            x, y = int(parts[0]), int(parts[1])
                        except (ValueError, IndexError):
                            self.log_event("❌ Invalid coordinates.")
                            continue

                        self.sell_land(x, y)
                        self.enforce_negative_gold()

                    elif choice == 'S':
                        player_units = [u for u in self.units if u.get('faction') == 0]
                        if not player_units:
                            self.log_event("❌ You have no units to sell.")
                            self.enforce_negative_gold()
                            continue

                        print("\nSell one of your units:")
                        for idx, unit in enumerate(player_units, start=1):
                            value = self.get_unit_sell_value(unit)
                            print(f"[{idx}] {unit['type']} at ({unit['x']}, {unit['y']}) sells for {value} Gold")

                        selection = select_index(input("> "), len(player_units))
                        if selection is None:
                            self.log_event("❌ Invalid unit sale choice.")
                            continue

                        sale_unit = player_units[selection]
                        self.sell_unit(sale_unit)
                        self.enforce_negative_gold()
                    
                    elif choice == 'T':
                        avail_cities = [c for c in player_cities if not c.get('has_trained')]
                        
                        if not avail_cities:
                            self.log_event("❌ All of your cities have already trained a unit this turn!")
                            continue
                            
                        if len(avail_cities) > 1:
                            print("\nSelect City to Train in:")
                            for i, c in enumerate(avail_cities):
                                print(f"[{i+1}] {c['name']} (Location: {c['x']}, {c['y']})")
                            spawn_index = select_index(input("> "), len(avail_cities))
                            if spawn_index is None:
                                self.log_event("❌ Invalid city selection.")
                                continue
                            spawn = avail_cities[spawn_index]
                        else:
                            spawn = avail_cities[0]
                            
                        print(f"\nTraining in {spawn['name']}:")
                        print("[1] Settler (20 Gold) [2] Warrior (15 Gold) [7] Worker (12 Gold)")
                        print("[3] Scout (25 Gold) [4] Swordsman (35 Gold)")
                        print("[5] Knight (45 Gold) [6] Warship (60 Gold)")
                        print("[8] Transport (55 Gold) [9] Caravan (30 Gold)")
                        
                        train_choice = input("> ")
                        success = False
                        
                        unit_cost = {
                            '1': ('Settler', 20),
                            '2': ('Warrior', 15),
                            '3': ('Scout', 25),
                            '4': ('Swordsman', 35),
                            '5': ('Knight', 45),
                            '6': ('Warship', 60),
                            '7': ('Worker', 12),
                            '8': ('Transport', 55),
                            '9': ('Caravan', 30)
                        }

                        if train_choice in unit_cost:
                            unit_name, cost = unit_cost[train_choice]
                            if self.gold >= cost:
                                self.gold -= cost
                                self.units.append(self.create_unit(0, unit_name, spawn['x'], spawn['y']))
                                success = True
                                self.log_event(f"🏪 Bought {unit_name} in {spawn['name']} for {cost} Gold.")
                            else:
                                self.log_event(f"❌ Not enough Gold for {unit_name}. Needs {cost} Gold.")
                        else:
                            self.log_event("❌ Invalid choice or insufficient resources.")
                            
                        if success:
                            spawn['has_trained'] = True
                            self.enforce_negative_gold()
                            self.log_event(f"✔️ Trained a unit in {spawn['name']}!")
                            self.check_achievements()
                    
                    elif choice == 'B':
                        if len(player_cities) > 1:
                            print("\nSelect City to Build in:")
                            for i, c in enumerate(player_cities):
                                print(f"[{i+1}] {c['name']} (Walls: {'Yes' if c.get('walls') else 'No'}, Library: {'Yes' if c.get('library') else 'No'}, Lumber Yard: {'Yes' if c.get('lumber_yard') else 'No'}, Barracks: {'Yes' if c.get('barracks') else 'No'}, Harbor: {'Yes' if c.get('harbor') else 'No'})")
                            cap_index = select_index(input("> "), len(player_cities))
                            if cap_index is None:
                                self.log_event("❌ Invalid city selection.")
                                continue
                            cap = player_cities[cap_index]
                        else:
                            cap = player_cities[0]

                        print(f"\n--- Build Structures in {cap['name']} ---")
                        print("[1] City Walls (50 Wood) - Adds +50 HP to the City")
                        print("[2] Library (25 Science) - +2 Science each city production")
                        print("[3] Lumber Yard (30 Wood) - +4 Wood each city production")
                        print("[4] Barracks (40 Gold) - stronger city defense and morale")
                        print("[5] Harbor (35 Wood, 25 Gold) - +3 Gold each city production")
                        build_choice = input("> ")

                        if build_choice == '1':
                            if cap.get('walls'):
                                self.log_event("❌ Walls already built here!")
                            elif self.wood >= 50:
                                self.wood -= 50
                                cap['walls'] = True
                                cap['max_hp'] += 50
                                cap['hp'] += 50
                                self.log_event(f"🧱 Walls built in {cap['name']}! (HP: {cap['hp']}/{cap['max_hp']})")
                            else:
                                self.log_event("❌ Not enough Wood for City Walls.")

                        elif build_choice == '2':
                            if cap.get('library'):
                                self.log_event("❌ Library already built here!")
                            elif self.science >= 25:
                                self.science -= 25
                                cap['library'] = True
                                self.log_event(f"📚 Library built in {cap['name']}! +2 Science per city production.")
                            else:
                                self.log_event("❌ Not enough Science for a Library.")

                        elif build_choice == '3':
                            if cap.get('lumber_yard'):
                                self.log_event("❌ Lumber Yard already built here!")
                            elif self.wood >= 30:
                                self.wood -= 30
                                cap['lumber_yard'] = True
                                self.log_event(f"🪵 Lumber Yard built in {cap['name']}! +4 Wood per production.")
                            else:
                                self.log_event("❌ Not enough Wood for a Lumber Yard.")

                        elif build_choice == '4':
                            if cap.get('barracks'):
                                self.log_event("❌ Barracks already built here!")
                            elif self.gold >= 40:
                                self.gold -= 40
                                cap['barracks'] = True
                                self.log_event(f"🪖 Barracks built in {cap['name']}! City defense and morale improved.")
                            else:
                                self.log_event("❌ Not enough Gold for Barracks.")

                        elif build_choice == '5':
                            if cap.get('harbor'):
                                self.log_event("❌ Harbor already built here!")
                            elif self.wood >= 35 and self.gold >= 25:
                                self.wood -= 35
                                self.gold -= 25
                                cap['harbor'] = True
                                self.log_event(f"⚓ Harbor built in {cap['name']}! +3 Gold per city production.")
                            else:
                                self.log_event("❌ Not enough resources for a Harbor.")

                        else:
                            self.log_event("❌ Invalid building choice.")
                            
                    elif choice == 'R':
                        print("\n--- Research Tree ---")
                        if 'Exploration' not in self.unlocked_techs: print("[1] Exploration (15 🧪) - Unlocks Scout")
                        if 'Agriculture' not in self.unlocked_techs: print("[2] Agriculture (30 🧪) - +2 City Food")
                        if 'Masonry' not in self.unlocked_techs:     print("[3] Masonry (30 🧪) - +2 City Wood")
                        if 'Mathematics' not in self.unlocked_techs: print("[4] Mathematics (50 🧪) - Cities generate +3 Science")
                        if 'Bronze Working' not in self.unlocked_techs: print("[5] Bronze Working (60 🧪) - Unlocks Swordsman")
                        if 'Horseback Riding' not in self.unlocked_techs: print("[6] Horseback Riding (80 🧪) - Unlocks Knight")
                        if 'Navigation' not in self.unlocked_techs: print("[7] Navigation (100 🧪) - Unlocks Warship & Transport")
                        
                        tech_choice = input("> ")
                        tech_map = {
                            '1': ('Exploration', 15), 
                            '2': ('Agriculture', 30), 
                            '3': ('Masonry', 30), 
                            '4': ('Mathematics', 50), 
                            '5': ('Bronze Working', 60),
                            '6': ('Horseback Riding', 80),
                            '7': ('Navigation', 100)
                        }
                        
                        if tech_choice in tech_map:
                            tech_name, cost = tech_map[tech_choice]
                            if self.science >= cost and tech_name not in self.unlocked_techs:
                                self.science -= cost
                                self.unlocked_techs.append(tech_name)
                                self.log_event(f"💡 You discovered {tech_name}!")
                                self.check_achievements()
                            else:
                                self.log_event("❌ Not enough Science or already unlocked.")
                    
                    elif choice == 'D':
                        print("\n--- Diplomacy ---")
                        print(self.diplomacy_status())
                        print("[1] Bribe for Peace Treaty (10 Turns) - Cost: 50 Food")
                        print("[2] Trade Deal: Give 30 Wood to receive 20 Food")
                        print("[3] Trade Deal: Give 30 Food to receive 20 Wood")
                        print("[4] Visit an AI faction and boost trust (+5)")
                        dip_choice = input("> ")
                    elif choice == 'K':
                        # Quick-save
                        self.quick_save()

                    elif choice == 'J':
                        # Quick-load
                        self.quick_load()

                    elif choice == 'I':
                        # Empire stats
                        self.display_stats()

                    elif choice == 'A':
                        # Toggle autosave
                        self.autosave = not self.autosave
                        self.log_event(f"💾 Autosave {'enabled' if self.autosave else 'disabled' }.")

                    elif choice == 'X':
                        # Export map to file
                        print("Enter filename or press Enter for auto-name:")
                        fname = input('> ').strip()
                        self.export_map(fname or None)

                        if dip_choice == '4':
                            print("Choose an AI faction to negotiate with:")
                            for fid in self.ai_civs.keys():
                                print(f"[{fid}] {self.ai_civs[fid]['name']} - Trust {self.ai_relations.get(fid, {'trust':50}).get('trust', 50)}")
                            try:
                                ai_choice = int(input("> ").strip())
                                if ai_choice in self.ai_civs:
                                    self.update_ai_relations(ai_choice, 5)
                                    if self.ai_civs[ai_choice].get('diplomacy_style') == 'trader':
                                        self.gold += 5
                                        self.log_event(f"🤝 {self.ai_civs[ai_choice]['name']} trades with you. +5 Gold")
                                    else:
                                        self.log_event(f"🤝 {self.ai_civs[ai_choice]['name']} listens to your terms.")
                                else:
                                    self.log_event("❌ Invalid AI faction selection.")
                            except ValueError:
                                self.log_event("❌ Invalid faction selection.")

                        elif dip_choice == '1' and self.food >= 50:
                            if self.ai_relations:
                                for ai_id in self.ai_relations:
                                    self.update_ai_relations(ai_id, 2)
                            self.food -= 50
                            self.peace_treaty = 10
                            self.log_event("🕊️ Signed a 10-turn Peace Treaty with the AI!")
                        elif dip_choice == '2' and self.wood >= 30:
                            self.wood -= 30
                            self.food += 20
                            for ai_id in self.ai_civs.keys():
                                self.update_ai_relations(ai_id, 2)
                            self.log_event("🤝 Traded 30 Wood for 20 Food with the AI.")
                        elif dip_choice == '3' and self.food >= 30:
                            self.food -= 30
                            self.wood += 20
                            for ai_id in self.ai_civs.keys():
                                self.update_ai_relations(ai_id, 2)
                            self.log_event("🤝 Traded 30 Food for 20 Wood with the AI.")
                        else:
                            self.log_event("❌ Not enough resources to make that deal.")
            
            self.turn += 1
            self.city_production()
            self.trigger_world_event()
            self.trigger_disasters()
            self.barbarian_turn()
            self.ai_turn()
            self.auto_move_caravans()
            self.check_quests()
            # Update achievements and optionally autosave every turn
            self.check_achievements()
            if self.autosave:
                try:
                    self.save_game()
                except Exception:
                    self.log_event("⚠️ Autosave failed.")
            self.check_victory()

# Run Game
if __name__ == "__main__":
    game = Game()
    game.play()