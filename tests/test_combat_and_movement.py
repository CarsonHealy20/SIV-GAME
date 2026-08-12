import pytest

from conftest import city


def test_resolve_combat_ignores_unarmed_attackers(flat_game):
    settler = flat_game.create_unit(0, 'Settler', 1, 1)
    flat_game.barbarians = [flat_game.create_unit(-1, 'Barbarian', 2, 1)]
    assert flat_game.resolve_combat(settler, 2, 1) is False
    assert flat_game.barbarians[0]['hp'] == flat_game.barbarians[0]['max_hp']


def test_resolve_combat_returns_false_on_empty_tile(flat_game):
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    assert flat_game.resolve_combat(warrior, 2, 1) is False


def test_attacking_a_city_damages_it_and_takes_return_fire(flat_game):
    target = city(faction=1, x=2, y=1, hp=30)
    flat_game.cities = [target]
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    assert flat_game.resolve_combat(warrior, 2, 1) is True
    assert target['hp'] == 20
    assert warrior['hp'] == 15
    assert flat_game.ai_relations[1]['trust'] == 40


def test_destroying_a_city_leaves_ruins(flat_game):
    flat_game.cities = [city(faction=1, x=2, y=1, hp=5)]
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    flat_game.resolve_combat(warrior, 2, 1)
    assert flat_game.cities == []
    assert flat_game.improvements[(2, 1)] == 'Ruins'
    assert warrior['hp'] == warrior['max_hp']


def test_peace_treaty_blocks_attacks_on_ai_cities(flat_game):
    target = city(faction=1, x=2, y=1, hp=30)
    flat_game.cities = [target]
    flat_game.peace_treaty = 4
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    assert flat_game.resolve_combat(warrior, 2, 1) is True
    assert target['hp'] == 30
    assert 'Peace Treaty' in flat_game.messages[-1]


def test_ai_attacking_the_player_city_loses_trust(flat_game):
    flat_game.cities = [city(faction=0, x=2, y=1, hp=40)]
    raider = flat_game.create_unit(1, 'Warrior', 1, 1)
    flat_game.resolve_combat(raider, 2, 1)
    assert flat_game.ai_relations[1]['trust'] == 45


def test_barbarians_raid_cities(flat_game):
    target = city(faction=0, x=2, y=1, hp=40)
    flat_game.cities = [target]
    barb = flat_game.create_unit(-1, 'Barbarian', 1, 1)
    assert flat_game.resolve_combat(barb, 2, 1) is True
    assert target['hp'] == 40 - barb['atk']
    assert any('Barbarian attacked Testopolis' in m for m in flat_game.messages)


def test_fort_halves_damage_dealt_to_a_unit(flat_game):
    defender = flat_game.create_unit(1, 'Warrior', 2, 1)
    attacker = flat_game.create_unit(0, 'Warrior', 1, 1)
    flat_game.units = [defender, attacker]
    flat_game.improvements[(2, 1)] = 'Fort'
    flat_game.resolve_combat(attacker, 2, 1)
    assert defender['hp'] == defender['max_hp'] - 5
    assert any('halved the incoming damage' in m for m in flat_game.messages)


def test_killing_a_barbarian_awards_xp_and_progresses_the_quest(flat_game):
    flat_game.barbarians = [flat_game.create_unit(-1, 'Barbarian', 2, 1)]
    flat_game.barbarians[0]['hp'] = 5
    knight = flat_game.create_unit(0, 'Knight', 1, 1)
    assert flat_game.resolve_combat(knight, 2, 1) is True
    assert flat_game.barbarians == []
    assert flat_game.barbarians_defeated == 1
    assert knight['xp'] == 15
    slayer = next(q for q in flat_game.quests if q['id'] == 'barbarian_slayer')
    assert slayer['completed'] is True


def test_surviving_barbarian_retaliates(flat_game):
    barb = flat_game.create_unit(-1, 'Barbarian', 2, 1)
    flat_game.barbarians = [barb]
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    flat_game.resolve_combat(warrior, 2, 1)
    assert barb['hp'] == barb['max_hp'] - warrior['atk']
    assert warrior['hp'] == 20 - barb['atk']


def test_fort_halves_damage_dealt_to_a_barbarian(flat_game):
    barb = flat_game.create_unit(-1, 'Barbarian', 2, 1)
    flat_game.barbarians = [barb]
    flat_game.improvements[(2, 1)] = 'Fort'
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    flat_game.resolve_combat(warrior, 2, 1)
    assert barb['hp'] == barb['max_hp'] - 5


def test_barbarians_cannot_attack_other_barbarians(flat_game):
    flat_game.barbarians = [flat_game.create_unit(-1, 'Barbarian', 2, 1)]
    attacker = flat_game.create_unit(-1, 'Barbarian', 1, 1)
    assert flat_game.resolve_combat(attacker, 2, 1) is False


def test_plundering_a_camp_yields_resources(flat_game):
    flat_game.camps = [{'x': 2, 'y': 1}]
    warrior = flat_game.create_unit(0, 'Warrior', 1, 1)
    assert flat_game.resolve_combat(warrior, 2, 1) is True
    assert flat_game.camps == []
    assert (flat_game.wood, flat_game.food) == (50, 50)


def test_ai_plundering_a_camp_does_not_feed_the_player(flat_game):
    flat_game.camps = [{'x': 2, 'y': 1}]
    flat_game.resolve_combat(flat_game.create_unit(1, 'Warrior', 1, 1), 2, 1)
    assert (flat_game.wood, flat_game.food) == (0, 0)


def test_barbarians_cannot_plunder_camps(flat_game):
    flat_game.camps = [{'x': 2, 'y': 1}]
    assert flat_game.resolve_combat(flat_game.create_unit(-1, 'Barbarian', 1, 1), 2, 1) is False
    assert len(flat_game.camps) == 1


def test_unit_versus_unit_exchange_damage(flat_game):
    defender = flat_game.create_unit(1, 'Warrior', 2, 1)
    attacker = flat_game.create_unit(0, 'Warrior', 1, 1)
    flat_game.units = [defender, attacker]
    assert flat_game.resolve_combat(attacker, 2, 1) is True
    assert defender['hp'] == 10
    assert attacker['hp'] == 10


def test_killing_an_enemy_unit_awards_xp(flat_game):
    defender = flat_game.create_unit(1, 'Settler', 2, 1)
    attacker = flat_game.create_unit(0, 'Knight', 1, 1)
    flat_game.units = [defender, attacker]
    flat_game.resolve_combat(attacker, 2, 1)
    assert defender not in flat_game.units
    assert attacker['xp'] == 10
    assert attacker['hp'] == attacker['max_hp']


def test_peace_treaty_blocks_attacks_on_ai_units(flat_game):
    defender = flat_game.create_unit(1, 'Warrior', 2, 1)
    attacker = flat_game.create_unit(0, 'Warrior', 1, 1)
    flat_game.units = [defender, attacker]
    flat_game.peace_treaty = 2
    assert flat_game.resolve_combat(attacker, 2, 1) is True
    assert defender['hp'] == defender['max_hp']


def test_barbarians_ignore_peace_treaties(flat_game):
    defender = flat_game.create_unit(0, 'Warrior', 2, 1)
    flat_game.units = [defender]
    barb = flat_game.create_unit(-1, 'Barbarian', 1, 1)
    flat_game.peace_treaty = 5
    assert flat_game.resolve_combat(barb, 2, 1) is True
    assert defender['hp'] == 20 - barb['atk']


def test_move_entity_costs_one_on_grassland(flat_game):
    unit = flat_game.create_unit(0, 'Warrior', 5, 5)
    flat_game.units = [unit]
    assert flat_game.move_entity(unit, 1, 0) == 1.0
    assert (unit['x'], unit['y']) == (6, 5)


@pytest.mark.parametrize('terrain', ['⛰️', '🌲', '🌋', '🌊', '🐴'])
def test_move_entity_costs_two_on_rough_terrain(flat_game, terrain):
    flat_game.grid[5][6] = terrain
    unit = flat_game.create_unit(0, 'Warrior', 5, 5)
    unit['moves'] = 4.0
    flat_game.units = [unit]
    assert flat_game.move_entity(unit, 1, 0) == 2.0


def test_move_entity_costs_half_on_roads(flat_game):
    flat_game.roads = {(6, 5)}
    unit = flat_game.create_unit(0, 'Warrior', 5, 5)
    flat_game.units = [unit]
    assert flat_game.move_entity(unit, 1, 0) == 0.5


def test_move_entity_refuses_to_leave_the_map(flat_game):
    unit = flat_game.create_unit(0, 'Warrior', 0, 0)
    assert flat_game.move_entity(unit, -1, 0) == 0
    assert (unit['x'], unit['y']) == (0, 0)


def test_move_entity_reports_insufficient_movement(flat_game):
    flat_game.grid[5][6] = '⛰️'
    unit = flat_game.create_unit(0, 'Warrior', 5, 5)
    unit['moves'] = 1.0
    assert flat_game.move_entity(unit, 1, 0) == -1
    assert (unit['x'], unit['y']) == (5, 5)


def test_land_units_cannot_walk_into_the_ocean(flat_game):
    flat_game.grid[5][6] = '🟦'
    unit = flat_game.create_unit(0, 'Warrior', 5, 5)
    assert flat_game.move_entity(unit, 1, 0) == 0


def test_ships_cannot_sail_onto_land(flat_game):
    ship = flat_game.create_unit(0, 'Warship', 5, 5)
    assert flat_game.move_entity(ship, 1, 0) == 0


def test_ships_may_enter_a_coastal_city(flat_game):
    flat_game.cities = [city(faction=1, x=6, y=5)]
    ship = flat_game.create_unit(0, 'Warship', 5, 5)
    ship['atk'] = 0
    assert flat_game.move_entity(ship, 1, 0) == 1.0
    assert (ship['x'], ship['y']) == (6, 5)


def test_units_cannot_enter_their_own_city(flat_game):
    flat_game.cities = [city(faction=0, x=6, y=5)]
    unit = flat_game.create_unit(0, 'Warrior', 5, 5)
    assert flat_game.move_entity(unit, 1, 0) == 0


def test_caravan_entering_an_ai_city_earns_gold(flat_game):
    flat_game.cities = [city(faction=1, x=6, y=5, name='Emberhold')]
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    flat_game.units = [caravan]
    flat_game.move_entity(caravan, 1, 0)
    assert flat_game.gold == 15


def test_barbarian_movement_pillages_improvements(flat_game):
    flat_game.improvements[(6, 5)] = 'Farm'
    barb = flat_game.create_unit(-1, 'Barbarian', 5, 5)
    flat_game.barbarians = [barb]
    flat_game.move_entity(barb, 1, 0)
    assert flat_game.improvements[(6, 5)] == 'Ruins'


def test_moving_into_combat_removes_a_dead_player_unit(flat_game):
    defender = flat_game.create_unit(1, 'Knight', 6, 5)
    attacker = flat_game.create_unit(0, 'Warrior', 5, 5)
    attacker['hp'] = 1
    flat_game.units = [defender, attacker]
    assert flat_game.move_entity(attacker, 1, 0) == 1.0
    assert attacker not in flat_game.units
    assert (attacker['x'], attacker['y']) == (5, 5)
