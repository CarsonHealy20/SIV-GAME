import pytest

import main
from conftest import city


def fixed_random(monkeypatch, value, choices=None):
    monkeypatch.setattr(main.random, 'random', lambda: value)
    if choices is not None:
        picks = iter(choices)
        monkeypatch.setattr(main.random, 'choice', lambda seq: next(picks))


def test_city_production_collects_yields_from_adjacent_tiles(flat_game):
    flat_game.cities = [city(x=10, y=10)]
    flat_game.city_production()
    assert (flat_game.food, flat_game.wood, flat_game.science, flat_game.gold) == (12, 0, 1, 2)


def test_city_production_applies_tech_bonuses(flat_game):
    flat_game.cities = [city(x=10, y=10)]
    flat_game.unlocked_techs = ['Agriculture', 'Masonry', 'Mathematics']
    flat_game.city_production()
    assert (flat_game.food, flat_game.wood, flat_game.science) == (14, 2, 3)


def test_city_production_values_special_terrain(flat_game):
    flat_game.grid[10][11] = '🌲'
    flat_game.grid[10][9] = '🌊'
    flat_game.grid[9][10] = '🟦'
    flat_game.grid[11][10] = '🐴'
    flat_game.cities = [city(x=10, y=10)]
    flat_game.city_production()
    assert flat_game.wood == 4
    assert flat_game.food == 8


def test_city_production_counts_improvements_and_happiness(flat_game):
    flat_game.cities = [city(x=10, y=10)]
    flat_game.improvements = {
        (11, 10): 'Farm',
        (9, 10): 'Mine (Gold 🪙)',
        (10, 9): 'Mine (Diamond 💎)',
        (10, 11): 'Market',
    }
    flat_game.city_production()
    assert flat_game.food == 12 + 2 + 5
    assert flat_game.wood == 4
    assert flat_game.science == 6
    assert flat_game.gold == 5
    assert flat_game.happiness == 5


def test_city_production_counts_a_coal_mine(flat_game):
    flat_game.cities = [city(x=10, y=10)]
    flat_game.improvements = {(11, 10): 'Mine (Coal 🪨)'}
    flat_game.city_production()
    assert flat_game.wood == 4
    assert flat_game.happiness == 0


def test_city_production_rewards_fertile_soil_and_pastures(flat_game):
    flat_game.cities = [city(x=10, y=10)]
    flat_game.fertile_tiles = {(11, 10)}
    flat_game.improvements = {(9, 10): 'Pasture'}
    flat_game.city_production()
    assert flat_game.food == 12 + 3 + 3
    assert flat_game.wood == 2


def test_city_production_counts_city_buildings(flat_game):
    flat_game.cities = [city(x=10, y=10, lumber_yard=True, harbor=True,
                             library=True, barracks=True)]
    flat_game.city_production()
    assert flat_game.wood == 4
    assert flat_game.gold == 5
    assert flat_game.science == 3
    assert flat_game.happiness == 1


def test_city_production_doubles_yields_during_a_golden_age(flat_game):
    flat_game.cities = [city(x=10, y=10)]
    flat_game.golden_age = 3
    flat_game.city_production()
    assert (flat_game.food, flat_game.gold) == (24, 4)
    assert flat_game.golden_age == 2


def test_golden_age_ends_after_the_last_turn(flat_game):
    flat_game.golden_age = 1
    flat_game.city_production()
    assert flat_game.golden_age == 0
    assert 'Golden Age has ended' in flat_game.messages[-1]


def test_full_happiness_starts_a_golden_age(flat_game):
    flat_game.happiness = 100
    flat_game.city_production()
    assert (flat_game.golden_age, flat_game.happiness) == (10, 0)


def test_city_production_ignores_ai_cities(flat_game):
    flat_game.cities = [city(faction=1, x=10, y=10)]
    flat_game.city_production()
    assert (flat_game.food, flat_game.gold) == (0, 0)


def test_check_quests_pays_out_the_found_city_reward(flat_game):
    flat_game.cities = [city()]
    flat_game.check_quests()
    quest = next(q for q in flat_game.quests if q['id'] == 'found_city')
    assert quest['completed'] is True
    assert (flat_game.gold, flat_game.wood, flat_game.food) == (50, 10, 20)


def test_check_quests_pays_out_the_warrior_reward_once(flat_game):
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 1)]
    flat_game.check_quests()
    flat_game.check_quests()
    assert flat_game.gold == 25


def test_check_quests_ignores_enemy_warriors(flat_game):
    flat_game.units = [flat_game.create_unit(1, 'Warrior', 1, 1)]
    flat_game.check_quests()
    assert flat_game.gold == 0
    assert all(q['completed'] is False for q in flat_game.quests)


def test_check_achievements_unlocks_milestones(flat_game):
    flat_game.cities = [city()]
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 1) for _ in range(10)]
    flat_game.barbarians_defeated = 2
    flat_game.gold = 250
    flat_game.unlocked_techs = ['a', 'b', 'c', 'd', 'e']
    flat_game.check_achievements()
    assert all(flat_game.achievements.values())


def test_check_achievements_leaves_unmet_milestones_locked(flat_game):
    flat_game.gold = 199
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 1)]
    flat_game.check_achievements()
    assert flat_game.achievements == {
        'first_city': False, 'ten_units': False, 'barbarian_slayer': False,
        'rich_king': False, 'tech_master': False}


def test_update_ai_relations_clamps_trust_and_flags_war(flat_game):
    flat_game.update_ai_relations(1, -40)
    assert flat_game.ai_relations[1]['trust'] == 10
    assert flat_game.ai_relations[1]['war_ready'] is True
    flat_game.update_ai_relations(1, 500)
    assert flat_game.ai_relations[1]['trust'] == 100
    assert flat_game.ai_relations[1]['war_ready'] is False


def test_update_ai_relations_creates_missing_factions(flat_game):
    flat_game.update_ai_relations(9, 5)
    assert flat_game.ai_relations[9] == {'trust': 55, 'war_ready': False}


@pytest.mark.parametrize('event,expected', [
    ('merchants', {'gold': 10}),
    ('bad_weather', {'food': -5}),
    ('rebels', {'wood': -10}),
])
def test_trigger_world_event_effects(flat_game, monkeypatch, event, expected):
    fixed_random(monkeypatch, 0.01, [event])
    flat_game.trigger_world_event()
    for attr, delta in expected.items():
        assert getattr(flat_game, attr) == delta


def test_trigger_world_event_usually_does_nothing(flat_game, monkeypatch):
    fixed_random(monkeypatch, 0.5)
    flat_game.trigger_world_event()
    assert (flat_game.gold, flat_game.food, flat_game.wood) == (0, 0, 0)


def test_volcano_enriches_soil_and_wrecks_the_surroundings(flat_game, monkeypatch):
    flat_game.grid[10][10] = '⛰️'
    flat_game.improvements = {(9, 9): 'Farm', (11, 11): 'Ruins'}
    flat_game.roads = {(10, 11)}
    doomed = flat_game.create_unit(0, 'Warrior', 9, 10)
    doomed['hp'] = 5
    survivor = flat_game.create_unit(0, 'Warrior', 11, 10)
    flat_game.units = [doomed, survivor]
    fixed_random(monkeypatch, 0.01, ['volcano', (10, 10)])

    flat_game.trigger_disasters()

    assert flat_game.grid[10][10] == ' 🌋'
    assert (10, 10) in flat_game.fertile_tiles
    assert flat_game.improvements[(9, 9)] == 'Ruins'
    assert flat_game.roads == set()
    assert doomed not in flat_game.units
    assert survivor['hp'] == survivor['max_hp'] - 12


def test_flood_enriches_soil_and_damages_units(flat_game, monkeypatch):
    flat_game.grid[10][10] = '🌊'
    flat_game.improvements = {(9, 9): 'Farm'}
    flat_game.roads = {(10, 11)}
    survivor = flat_game.create_unit(0, 'Warrior', 11, 10)
    doomed = flat_game.create_unit(0, 'Settler', 9, 10)
    doomed['hp'] = 3
    flat_game.units = [survivor, doomed]
    fixed_random(monkeypatch, 0.01, ['flood', (10, 10)])

    flat_game.trigger_disasters()

    assert (9, 10) in flat_game.fertile_tiles
    assert flat_game.improvements[(9, 9)] == 'Ruins'
    assert flat_game.roads == set()
    assert survivor['hp'] == survivor['max_hp'] - 8
    assert doomed not in flat_game.units


def test_disasters_are_skipped_on_a_calm_turn(flat_game, monkeypatch):
    flat_game.grid[10][10] = '⛰️'
    fixed_random(monkeypatch, 0.5)
    flat_game.trigger_disasters()
    assert flat_game.grid[10][10] == '⛰️'
    assert flat_game.fertile_tiles == set()


def test_barbarian_turn_spawns_from_camps_up_to_the_cap(flat_game, monkeypatch):
    flat_game.camps = [{'x': 10, 'y': 10}, {'x': 20, 'y': 20}]
    flat_game.difficulty_profile = dict(flat_game.difficulty_profile,
                                        barbarian_spawn_chance=1.0, barbarian_cap=1)
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    flat_game.barbarian_turn()
    assert len(flat_game.barbarians) == 1
    assert flat_game.barbarians[0]['x'] == 11


def test_barbarian_turn_does_not_spawn_when_capped(flat_game):
    flat_game.camps = [{'x': 10, 'y': 10}]
    flat_game.difficulty_profile = dict(flat_game.difficulty_profile, barbarian_cap=0)
    flat_game.barbarian_turn()
    assert flat_game.barbarians == []


def test_ai_turn_counts_down_the_peace_treaty(flat_game):
    flat_game.ai_civs = {}
    flat_game.peace_treaty = 1
    flat_game.ai_turn()
    assert flat_game.peace_treaty == 0
    assert 'Peace Treaty has expired' in flat_game.messages[-1]


def test_ai_turn_grows_stockpiles_and_trains_a_warrior(flat_game, monkeypatch):
    flat_game.ai_civs = {1: flat_game.ai_civs[1]}
    flat_game.cities = [city(faction=1, x=10, y=10, name='Emberhold')]
    flat_game.ai_stats[1] = {'food': 0, 'wood': 25}
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.99)
    flat_game.ai_turn()
    assert flat_game.ai_stats[1] == {'food': 5, 'wood': 0}
    assert [u['type'] for u in flat_game.units] == ['Warrior']


def test_ai_turn_trains_a_settler_when_food_is_plentiful(flat_game, monkeypatch):
    flat_game.ai_civs = {1: flat_game.ai_civs[1]}
    flat_game.cities = [city(faction=1, x=10, y=10)]
    flat_game.ai_stats[1] = {'food': 55, 'wood': 0}
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.99)
    flat_game.ai_turn()
    assert flat_game.ai_stats[1]['food'] == 0
    assert [u['type'] for u in flat_game.units] == ['Settler']


def test_war_ready_ai_trains_cheaper_warriors(flat_game, monkeypatch):
    flat_game.ai_civs = {1: flat_game.ai_civs[1]}
    flat_game.cities = [city(faction=1, x=10, y=10)]
    flat_game.ai_stats[1] = {'food': 100, 'wood': 20}
    flat_game.ai_relations[1]['war_ready'] = True
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.99)
    flat_game.ai_turn()
    assert flat_game.ai_stats[1]['wood'] == 0
    assert [u['type'] for u in flat_game.units] == ['Warrior']


def test_trader_ai_pays_the_player_a_tariff(flat_game, monkeypatch):
    flat_game.ai_civs = {2: flat_game.ai_civs[2]}
    flat_game.cities = [city(faction=2, x=10, y=10)]
    flat_game.ai_stats[2] = {'food': 0, 'wood': 0}
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.99)
    flat_game.ai_turn()
    assert flat_game.gold == 1
    assert flat_game.ai_stats[2] == {'food': 5, 'wood': 8}


def test_ai_settler_founds_a_city_with_difficulty_scaled_hp(flat_game, monkeypatch):
    flat_game.ai_civs = {1: flat_game.ai_civs[1]}
    flat_game.difficulty_profile = flat_game.get_difficulty_profile('hard')
    flat_game.units = [flat_game.create_unit(1, 'Settler', 12, 12)]
    fixed_random(monkeypatch, 0.01)
    flat_game.ai_turn()
    assert len(flat_game.cities) == 1
    founded = flat_game.cities[0]
    assert (founded['x'], founded['y'], founded['faction']) == (12, 12, 1)
    assert founded['hp'] == int(round(20 * flat_game.difficulty_profile['enemy_city_hp']))
    assert flat_game.units == []


def test_raider_ai_hoards_extra_wood(flat_game, monkeypatch):
    flat_game.ai_civs = {3: flat_game.ai_civs[3]}
    flat_game.cities = [city(faction=3, x=10, y=10)]
    flat_game.ai_stats[3] = {'food': 0, 'wood': 0}
    flat_game.units = [flat_game.create_unit(3, 'Warrior', 12, 12)]
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.1)
    flat_game.ai_turn()
    assert flat_game.ai_stats[3] == {'food': 5, 'wood': 7}
    assert (flat_game.units[0]['x'], flat_game.units[0]['y']) == (13, 12)


def test_mariner_ai_can_launch_a_warship(flat_game, monkeypatch):
    flat_game.ai_civs = {4: flat_game.ai_civs[4]}
    flat_game.cities = [city(faction=4, x=10, y=10)]
    flat_game.ai_stats[4] = {'food': 0, 'wood': 25}
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.1)
    flat_game.ai_turn()
    assert [u['type'] for u in flat_game.units] == ['Warship']
    assert flat_game.ai_stats[4] == {'food': 7, 'wood': 2}


def test_trader_ai_patrols_the_border(flat_game, monkeypatch):
    flat_game.ai_civs = {2: flat_game.ai_civs[2]}
    flat_game.units = [flat_game.create_unit(2, 'Warrior', 12, 12)]
    monkeypatch.setattr(main.random, 'choice', lambda seq: (1, 0))
    fixed_random(monkeypatch, 0.1)
    flat_game.ai_turn()
    assert any('trade patrol' in m for m in flat_game.messages)
    assert (flat_game.units[0]['x'], flat_game.units[0]['y']) == (13, 12)


def test_auto_move_caravans_skips_exhausted_caravans(flat_game):
    flat_game.cities = [city(faction=1, x=9, y=5, name='Emberhold')]
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    caravan['moves'] = 0.0
    flat_game.units = [caravan]
    flat_game.auto_move_caravans()
    assert (caravan['x'], caravan['y']) == (5, 5)


def test_auto_move_caravans_never_banks_negative_moves(flat_game):
    flat_game.grid[5][6] = '🌲'
    flat_game.cities = [city(faction=1, x=9, y=5, name='Emberhold')]
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    caravan['moves'] = 1.0
    flat_game.units = [caravan]
    flat_game.auto_move_caravans()
    assert caravan['moves'] == 0.0
    assert (caravan['x'], caravan['y']) == (5, 5)


def test_auto_move_caravans_needs_an_ai_city(flat_game):
    flat_game.units = [flat_game.create_unit(0, 'Caravan', 5, 5)]
    flat_game.auto_move_caravans()
    assert 'No cities for AI faction 1' in flat_game.messages[-1]


def test_auto_move_caravans_walks_toward_the_target_city(flat_game):
    flat_game.cities = [city(faction=1, x=9, y=5, name='Emberhold')]
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    flat_game.units = [caravan]
    flat_game.auto_move_caravans()
    assert (caravan['x'], caravan['y']) == (7, 5)
    assert caravan['moves'] == 0.0


def test_auto_move_caravans_trades_on_arrival(flat_game):
    flat_game.cities = [city(faction=1, x=6, y=5, name='Emberhold')]
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    flat_game.units = [caravan]
    flat_game.auto_move_caravans()
    assert flat_game.gold == 15
    assert (caravan['x'], caravan['y']) == (6, 5)


def test_auto_move_caravans_stops_when_blocked(flat_game):
    flat_game.cities = [city(faction=1, x=5, y=9, name='Emberhold')]
    flat_game.grid[6][5] = '🟦'
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    flat_game.units = [caravan]
    flat_game.auto_move_caravans()
    assert (caravan['x'], caravan['y']) == (5, 5)
    assert caravan['moves'] == 0.0
    assert 'cannot route' in flat_game.messages[-1]


def test_check_victory_is_quiet_while_both_sides_live(flat_game):
    flat_game.cities = [city(faction=0)]
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 1),
                       flat_game.create_unit(1, 'Settler', 20, 20)]
    flat_game.check_victory()


def test_check_victory_defeat_without_units(flat_game):
    flat_game.cities = [city(faction=0)]
    with pytest.raises(SystemExit):
        flat_game.check_victory()


def test_check_victory_wins_when_no_ai_remains(flat_game):
    flat_game.cities = [city(faction=0)]
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 1)]
    with pytest.raises(SystemExit):
        flat_game.check_victory()


def test_check_victory_defeat_without_cities_or_settlers(flat_game):
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 1),
                       flat_game.create_unit(1, 'Settler', 20, 20)]
    with pytest.raises(SystemExit):
        flat_game.check_victory()
