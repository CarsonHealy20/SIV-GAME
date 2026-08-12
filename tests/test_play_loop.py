"""Drives the interactive `Game.play()` loop with scripted keyboard input.

The loop only terminates through `check_victory()` (which calls `sys.exit`), so
each test scripts a session that ends with the empire wiped out or victorious.
A scripted session that asks for more input than expected raises `SystemExit`
too, which keeps a broken loop from hanging the suite.

`play()` returns a `Session` recording every logged event (the game itself only
keeps the last six) plus a snapshot of the treasury taken at the end of each
player turn, before end-of-turn production and quest rewards land.
"""

import pytest

import main
from conftest import city

TRACKED = ('gold', 'wood', 'food', 'science', 'happiness', 'peace_treaty', 'turn')


class Session:
    def __init__(self):
        self.events = []
        self.snapshots = []

    def logged(self, fragment):
        return any(fragment in event for event in self.events)

    @property
    def end_of_turn(self):
        return self.snapshots[0]


@pytest.fixture
def calm(monkeypatch):
    """Remove randomness from world events, disasters and AI/barbarian moves."""
    monkeypatch.setattr(main.random, 'random', lambda: 0.99)
    monkeypatch.setattr(main.random, 'choice', lambda seq: list(seq)[0])


def script(monkeypatch, *replies):
    it = iter(replies)

    def scripted_input(*args, **kwargs):
        try:
            return next(it)
        except StopIteration:
            raise SystemExit('input exhausted')

    monkeypatch.setattr('builtins.input', scripted_input)


def play(game, monkeypatch, *replies):
    session = Session()
    log_event = game.log_event
    city_production = game.city_production

    def recording_log(message):
        session.events.append(message)
        log_event(message)

    def recording_production():
        session.snapshots.append({name: getattr(game, name) for name in TRACKED})
        city_production()

    monkeypatch.setattr(game, 'log_event', recording_log)
    monkeypatch.setattr(game, 'city_production', recording_production)
    script(monkeypatch, *replies)
    with pytest.raises(SystemExit):
        game.play()
    return session


def test_new_campaign_asks_for_a_difficulty(flat_game, monkeypatch, calm):
    play(flat_game, monkeypatch, '3')
    assert flat_game.difficulty == 'hard'
    assert flat_game.difficulty_profile['barbarian_cap'] == 7


def test_startup_can_load_an_existing_save(flat_game, monkeypatch, calm):
    flat_game.discovered = set()
    flat_game.territory = {0: set(), 1: set(), 2: set()}
    flat_game.gold = 321
    flat_game.difficulty = 'easy'
    flat_game.save_game()
    flat_game.gold = 0

    session = play(flat_game, monkeypatch, 'L')
    assert session.end_of_turn['gold'] == 321
    assert flat_game.difficulty == 'easy'


def test_startup_rejects_junk_before_starting_a_new_campaign(flat_game, monkeypatch, calm):
    flat_game.discovered = set()
    flat_game.territory = {0: set(), 1: set(), 2: set()}
    flat_game.save_game()

    play(flat_game, monkeypatch, '?', 'N', '1')
    assert flat_game.difficulty == 'easy'


def test_settler_founds_a_city_from_the_unit_menu(flat_game, monkeypatch, calm):
    flat_game.units = [flat_game.create_unit(0, 'Settler', 5, 5)]

    play(flat_game, monkeypatch, '2', 'F', 'Rome', 'E')
    assert [c['name'] for c in flat_game.cities] == ['Rome']
    assert flat_game.units == []
    assert flat_game.achievements['first_city'] is True
    assert (5, 5) in flat_game.territory[0]


def test_unit_menu_moves_rests_and_reveals_terrain(flat_game, monkeypatch, calm):
    warrior = flat_game.create_unit(0, 'Warrior', 5, 5)
    warrior['hp'] = 10
    flat_game.units = [warrior]
    flat_game.discovered = set()

    play(flat_game, monkeypatch, '2', 'D', 'Z')
    assert (warrior['x'], warrior['y']) == (6, 5)
    assert (6, 5) in flat_game.discovered
    assert warrior['hp'] == 15


def test_unit_menu_reports_blocked_and_expensive_moves(flat_game, monkeypatch, calm):
    flat_game.roads = {(6, 5)}
    flat_game.grid[5][7] = '🟦'
    flat_game.grid[4][6] = '⛰️'
    warrior = flat_game.create_unit(0, 'Warrior', 5, 5)
    flat_game.units = [warrior]

    session = play(flat_game, monkeypatch, '2', 'D', 'D', 'W', 'Z')
    assert (warrior['x'], warrior['y']) == (6, 5)
    assert session.logged('Blocked by terrain')
    assert session.logged('Not enough movement points')


def test_worker_chops_forest_and_builds_a_road(flat_game, monkeypatch, calm):
    flat_game.grid[5][5] = '🌲'
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'C', 'R')
    assert session.end_of_turn['wood'] == 20
    assert flat_game.grid[5][5] == '🌾'
    assert (5, 5) in flat_game.roads


def test_worker_cannot_chop_grassland_or_pave_twice(flat_game, monkeypatch, calm):
    flat_game.roads = {(5, 5)}
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'C', 'R', 'Z')
    assert session.end_of_turn['wood'] == 0
    assert session.logged('Not a forest tile')
    assert session.logged('road already exists')


@pytest.mark.parametrize('terrain,key,improvement', [
    ('🌾', 'B', 'Farm'),
    ('🐴', 'P', 'Pasture'),
    ('🌾', 'M', 'Market'),
    ('🌾', 'X', 'Fort'),
])
def test_worker_builds_improvements(flat_game, monkeypatch, calm, terrain, key, improvement):
    flat_game.grid[5][5] = terrain
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    play(flat_game, monkeypatch, '2', key)
    assert flat_game.improvements[(5, 5)] == improvement


def test_worker_mines_mountains(flat_game, monkeypatch, calm):
    flat_game.grid[5][5] = '⛰️'
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    play(flat_game, monkeypatch, '2', 'B')
    assert flat_game.improvements[(5, 5)].startswith('Mine (')


def test_worker_refuses_to_double_up_improvements(flat_game, monkeypatch, calm):
    flat_game.improvements = {(5, 5): 'Farm'}
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'M', 'Z')
    assert flat_game.improvements == {(5, 5): 'Farm'}
    assert session.logged('already an improvement')


def test_worker_rejects_improvements_on_the_wrong_terrain(flat_game, monkeypatch, calm):
    flat_game.grid[5][5] = '🌊'
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'B', 'P', 'M', 'Z')
    assert flat_game.improvements == {}
    assert session.logged('Cannot build on this terrain')
    assert session.logged('Cannot build a Pasture here')
    assert session.logged('Cannot build a Market here')


def test_worker_clears_ruins(flat_game, monkeypatch, calm):
    flat_game.improvements = {(5, 5): 'Ruins'}
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    play(flat_game, monkeypatch, '2', 'E', 'Z')
    assert flat_game.improvements == {}


def test_worker_reports_when_there_are_no_ruins(flat_game, monkeypatch, calm):
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'E', 'Z')
    assert session.logged('No ruins to clean up')


def test_transport_loads_a_passenger(flat_game, monkeypatch, calm):
    transport = flat_game.create_unit(0, 'Transport', 5, 5)
    passenger = flat_game.create_unit(0, 'Warrior', 5, 5)
    flat_game.units = [transport, passenger]

    play(flat_game, monkeypatch, '2', 'L')
    assert transport['cargo'] is passenger
    assert passenger not in flat_game.units


def test_transport_unloads_onto_land(flat_game, monkeypatch, calm):
    transport = flat_game.create_unit(0, 'Transport', 5, 5)
    passenger = flat_game.create_unit(0, 'Warrior', 5, 5)
    transport['cargo'] = passenger
    flat_game.units = [transport]

    play(flat_game, monkeypatch, '2', 'U', 'D', 'Z')
    assert transport['cargo'] is None
    assert (passenger['x'], passenger['y']) == (6, 5)
    assert passenger in flat_game.units


def test_transport_refuses_to_unload_onto_water_or_off_map(flat_game, monkeypatch, calm):
    transport = flat_game.create_unit(0, 'Transport', 0, 0)
    transport['cargo'] = flat_game.create_unit(0, 'Warrior', 0, 0)
    flat_game.grid[0][1] = '🟦'
    flat_game.units = [transport]

    session = play(flat_game, monkeypatch, '2', 'U', 'D', 'U', 'A', 'Z')
    assert transport['cargo'] is not None
    assert session.logged('Must unload onto a land tile')
    assert session.logged('Invalid location')


def test_transport_reports_when_there_is_nobody_to_load(flat_game, monkeypatch, calm):
    flat_game.units = [flat_game.create_unit(0, 'Transport', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'L', 'Z')
    assert session.logged('No friendly land unit to load')


def test_caravans_skip_the_manual_order_menu(flat_game, monkeypatch, calm):
    caravan = flat_game.create_unit(0, 'Caravan', 5, 5)
    flat_game.units = [caravan]
    flat_game.cities = [city(faction=1, x=7, y=5, name='Emberhold')]

    session = play(flat_game, monkeypatch, '2')
    assert (caravan['x'], caravan['y']) == (7, 5)
    assert session.logged('Caravan traded with Emberhold')


def test_empire_menu_trains_a_unit_once_per_city(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.gold = 20

    session = play(flat_game, monkeypatch, '2', 'T', '2', 'T', '2', 'E')
    assert [u['type'] for u in flat_game.units] == ['Warrior']
    assert session.end_of_turn['gold'] == 5
    assert session.logged('already trained a unit this turn')


def test_empire_menu_training_needs_gold(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.gold = 1

    session = play(flat_game, monkeypatch, '2', 'T', '6', 'T', 'nope', 'E')
    assert flat_game.units == []
    assert session.logged('Not enough Gold for Warship')
    assert session.logged('Invalid choice')


def test_empire_menu_picks_between_several_cities(flat_game, monkeypatch, calm):
    flat_game.cities = [city(name='Rome', x=5, y=5), city(name='Ostia', x=8, y=8),
                        city(name='Neapolis', x=11, y=11)]
    flat_game.gold = 20

    session = play(flat_game, monkeypatch, '2', 'T', 'x', 'T', '2', '2', 'E')
    assert [(u['x'], u['y']) for u in flat_game.units] == [(8, 8)]
    assert session.logged('Invalid city selection')


def test_empire_menu_buys_and_sells_land(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.gold = 20

    session = play(flat_game, monkeypatch, '2', 'L', '6 5', 'V', '6 5', 'E')
    assert flat_game.bought_lands == set()
    assert session.end_of_turn['gold'] == 15


def test_empire_menu_validates_land_coordinates(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.gold = 50

    session = play(flat_game, monkeypatch, '2', 'L', '6', 'L', 'a b', 'V', 'E')
    assert flat_game.bought_lands == set()
    assert session.logged('Use two numbers')
    assert session.logged('Invalid coordinates')
    assert session.logged('no bought land to sell')


def test_empire_menu_sells_units(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.units = [flat_game.create_unit(0, 'Knight', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'Z', 'S', '1', 'S', 'E')
    assert session.end_of_turn['gold'] == 22
    assert flat_game.units == []
    assert session.logged('no units to sell')


def test_empire_menu_builds_every_structure(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.wood = 200
    flat_game.science = 200
    flat_game.gold = 200

    session = play(flat_game, monkeypatch, '2',
                   'B', '1', 'B', '2', 'B', '3', 'B', '4', 'B', '5', 'B', '9', 'E')
    built = flat_game.cities[0]
    assert built['walls'] and built['library'] and built['lumber_yard']
    assert built['barracks'] and built['harbor']
    assert built['max_hp'] == 70
    assert session.logged('Invalid building choice')


def test_empire_menu_refuses_duplicate_or_unaffordable_buildings(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5, walls=True)]

    session = play(flat_game, monkeypatch, '2',
                   'B', '1', 'B', '2', 'B', '3', 'B', '4', 'B', '5', 'E')
    assert session.logged('Walls already built')
    assert session.logged('Not enough Science for a Library')
    assert session.logged('Not enough Wood for a Lumber Yard')
    assert session.logged('Not enough Gold for Barracks')
    assert session.logged('Not enough resources for a Harbor')


def test_empire_menu_builds_in_a_chosen_city(flat_game, monkeypatch, calm):
    flat_game.cities = [city(name='Rome', x=5, y=5), city(name='Ostia', x=8, y=8)]
    flat_game.wood = 50

    session = play(flat_game, monkeypatch, '2', 'B', 'x', 'B', '2', '1', 'E')
    assert flat_game.cities[1]['walls'] is True
    assert flat_game.cities[0]['walls'] is False
    assert session.logged('Invalid city selection')


def test_empire_menu_walls_need_wood(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'B', '1', 'E')
    assert flat_game.cities[0]['walls'] is False
    assert session.logged('Not enough Wood for City Walls')


def test_empire_menu_buys_land_beside_a_chosen_city(flat_game, monkeypatch, calm):
    flat_game.cities = [city(name='Rome', x=5, y=5), city(name='Ostia', x=8, y=8)]
    flat_game.gold = 20

    session = play(flat_game, monkeypatch, '2', 'L', 'x', 'L', '2', '9 8', 'E')
    assert flat_game.bought_lands == {(9, 8)}
    assert session.logged('Invalid city selection')


def test_empire_menu_lists_bought_land_before_selling(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.bought_lands = {(6, 5)}

    session = play(flat_game, monkeypatch, '2', 'V', '6', 'V', 'a b', 'V', '6 5', 'E')
    assert flat_game.bought_lands == set()
    assert session.logged('Use two numbers')
    assert session.logged('Invalid coordinates')


def test_empire_menu_rejects_an_invalid_unit_sale(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.units = [flat_game.create_unit(0, 'Knight', 5, 5)]

    session = play(flat_game, monkeypatch, '2', 'Z', 'S', '9', 'E')
    assert len(flat_game.units) == 1
    assert session.logged('Invalid unit sale choice')


@pytest.mark.parametrize('key', ['B', 'P', 'X'])
def test_worker_menu_reports_existing_improvements(flat_game, monkeypatch, calm, key):
    flat_game.grid[5][5] = '🐴'
    flat_game.improvements = {(5, 5): 'Farm'}
    flat_game.units = [flat_game.create_unit(0, 'Worker', 5, 5)]

    session = play(flat_game, monkeypatch, '2', key, 'Z')
    assert flat_game.improvements == {(5, 5): 'Farm'}
    assert session.logged('already an improvement')


def test_diplomacy_visit_rejects_non_numeric_input(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'D', '4', 'X', '', 'nope', 'E')
    assert session.logged('Invalid faction selection')


def test_empire_menu_refuses_to_build_the_same_structure_twice(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5, library=True, lumber_yard=True,
                             barracks=True, harbor=True)]

    session = play(flat_game, monkeypatch, '2', 'B', '2', 'B', '3', 'B', '4', 'B', '5', 'E')
    assert session.logged('Library already built')
    assert session.logged('Lumber Yard already built')
    assert session.logged('Barracks already built')
    assert session.logged('Harbor already built')


def test_diplomacy_visit_to_a_warmonger_only_buys_goodwill(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'D', '4', 'X', '', '1', 'E')
    assert flat_game.ai_relations[1]['trust'] == 55
    assert session.end_of_turn['gold'] == 0
    assert session.logged('listens to your terms')


def test_empire_menu_researches_technology(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.science = 100

    session = play(flat_game, monkeypatch, '2', 'R', '1', 'R', '7', 'E')
    assert flat_game.unlocked_techs == ['Exploration']
    assert session.logged('Not enough Science or already unlocked')


def test_empire_menu_selects_the_caravan_trade_partner(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'G', '3', 'G', '9', 'G', 'x', 'E')
    assert flat_game.caravan_target_ai == 3
    assert session.logged('Invalid AI selection')


def test_empire_menu_shows_quests_stats_and_toggles_autosave(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.discovered = set()
    flat_game.territory = {0: set(), 1: set(), 2: set()}

    session = play(flat_game, monkeypatch, '2', 'Q', 'I', 'A', 'E')
    assert flat_game.autosave is True
    assert session.logged('Autosave enabled')


def test_empire_menu_saves_loads_and_quick_saves(flat_game, monkeypatch, calm, tmp_path):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.discovered = set()
    flat_game.territory = {0: set(), 1: set(), 2: set()}
    flat_game.gold = 90

    session = play(flat_game, monkeypatch, '2', 'Y', 'K', 'J', 'O', 'E')
    assert (tmp_path / 'savegame.json').exists()
    assert (tmp_path / 'savegame_quick.json').exists()
    assert session.end_of_turn['gold'] == 90


def test_map_export_menu_also_applies_the_pending_diplomacy_choice(flat_game, monkeypatch, calm, tmp_path):
    """Diplomacy deals are only resolved by the [X] export branch (known bug)."""
    flat_game.cities = [city(x=5, y=5)]
    flat_game.food = 50

    session = play(flat_game, monkeypatch, '2', 'D', '1', 'X', 'world.txt', 'E')
    assert (tmp_path / 'world.txt').exists()
    assert session.end_of_turn['food'] == 0
    assert session.end_of_turn['peace_treaty'] == 10


@pytest.mark.parametrize('deal,expected', [
    ('2', {'wood': 0, 'food': 50}),
    ('3', {'wood': 50, 'food': 0}),
])
def test_diplomacy_resource_trades(flat_game, monkeypatch, calm, deal, expected):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.wood = 30
    flat_game.food = 30

    session = play(flat_game, monkeypatch, '2', 'D', deal, 'X', '', 'E')
    for name, value in expected.items():
        assert session.end_of_turn[name] == value
    assert flat_game.ai_relations[1]['trust'] == 52


def test_diplomacy_visit_boosts_trust_and_trader_gold(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'D', '4', 'X', '', '2', 'E')
    assert flat_game.ai_relations[2]['trust'] == 55
    assert session.end_of_turn['gold'] == 5


def test_diplomacy_visit_rejects_unknown_factions(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'D', '4', 'X', '', '99', 'E')
    assert session.logged('Invalid AI faction selection')


def test_diplomacy_rejects_deals_without_resources(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]

    session = play(flat_game, monkeypatch, '2', 'D', '1', 'X', '', 'E')
    assert session.end_of_turn['peace_treaty'] == 0
    assert session.logged('Not enough resources to make that deal')


def test_end_of_turn_runs_the_world_and_autosaves(flat_game, monkeypatch, calm, tmp_path):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.discovered = set()
    flat_game.territory = {0: set(), 1: set(), 2: set()}
    flat_game.autosave = True

    play(flat_game, monkeypatch, '2', 'E')
    assert flat_game.turn == 2
    assert flat_game.food > 0
    assert (tmp_path / 'savegame.json').exists()


def test_autosave_failure_is_reported(flat_game, monkeypatch, calm):
    flat_game.cities = [city(x=5, y=5)]
    flat_game.autosave = True
    flat_game.improvements = {(1, 1): 'Farm'}

    session = play(flat_game, monkeypatch, '2', 'E')
    assert session.logged('Autosave failed')
