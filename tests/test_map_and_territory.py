import pytest

import main
from conftest import city


def test_generate_map_fills_the_whole_grid(game):
    assert len(game.grid) == game.map_height
    assert all(len(row) == game.map_width for row in game.grid)


def test_generate_map_places_camps_away_from_spawns(game):
    assert len(game.camps) <= 5
    spawns = [(5, 5)] + list(game.ai_spawn_locations.values())
    for camp in game.camps:
        for sx, sy in spawns:
            assert max(abs(camp['x'] - sx), abs(camp['y'] - sy)) >= 5


def test_generate_map_keeps_spawn_tiles_settleable(game):
    for sx, sy in [(5, 5)] + list(game.ai_spawn_locations.values()):
        assert game.grid[sy][sx] == '🌾'


def test_generate_map_is_reproducible_for_a_seed(tmp_path, monkeypatch):
    import main
    monkeypatch.chdir(tmp_path)
    first = main.Game(seed=99)
    second = main.Game(seed=99)
    assert first.grid == second.grid
    assert first.camps == second.camps


def test_seed_can_come_from_the_environment(tmp_path, monkeypatch):
    import main
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PY_CIV_SEED', '7')
    from_env = main.Game()
    explicit = main.Game(seed=7)
    assert from_env.seed == '7'
    assert from_env.grid == explicit.grid


def test_non_numeric_seed_is_hashed(tmp_path, monkeypatch):
    import main
    monkeypatch.chdir(tmp_path)
    assert main.Game(seed='atlantis').seed == 'atlantis'


def test_reveal_surroundings_reveals_a_square_radius(flat_game):
    flat_game.discovered = set()
    flat_game.reveal_surroundings(10, 10, radius=1)
    assert flat_game.discovered == {(x, y) for x in range(9, 12) for y in range(9, 12)}


def test_reveal_surroundings_clips_at_map_edges(flat_game):
    flat_game.discovered = set()
    flat_game.reveal_surroundings(0, 0, radius=2)
    assert all(0 <= x < flat_game.map_width and 0 <= y < flat_game.map_height
               for x, y in flat_game.discovered)
    assert (0, 0) in flat_game.discovered


def test_update_territory_claims_the_ring_around_each_city(flat_game):
    flat_game.cities = [city(faction=0, x=10, y=10), city(faction=1, x=20, y=20)]
    flat_game.update_territory()
    assert flat_game.territory[0] == {(x, y) for x in range(9, 12) for y in range(9, 12)}
    assert (20, 20) in flat_game.territory[1]
    assert flat_game.territory[2] == set()


def test_update_territory_includes_bought_land(flat_game):
    flat_game.bought_lands = {(1, 1)}
    flat_game.update_territory()
    assert (1, 1) in flat_game.territory[0]


def test_update_territory_clips_cities_on_the_border(flat_game):
    flat_game.cities = [city(faction=0, x=0, y=0)]
    flat_game.update_territory()
    assert flat_game.territory[0] == {(0, 0), (1, 0), (0, 1), (1, 1)}


def test_buy_land_next_to_city_costs_fifteen_gold(flat_game):
    flat_game.gold = 20
    assert flat_game.buy_land_next_to_city(city(x=5, y=5), 6, 5) is True
    assert flat_game.gold == 5
    assert (6, 5) in flat_game.bought_lands
    assert (6, 5) in flat_game.territory[0]


def test_buy_land_rejects_out_of_bounds(flat_game):
    flat_game.gold = 50
    assert flat_game.buy_land_next_to_city(city(x=0, y=0), -1, 0) is False
    assert 'out of bounds' in flat_game.messages[-1]


def test_buy_land_rejects_the_city_tile(flat_game):
    flat_game.gold = 50
    assert flat_game.buy_land_next_to_city(city(x=5, y=5), 5, 5) is False
    assert 'city tile' in flat_game.messages[-1]


@pytest.mark.parametrize('target', [(7, 5), (6, 6)])
def test_buy_land_rejects_non_adjacent_tiles(flat_game, target):
    flat_game.gold = 50
    assert flat_game.buy_land_next_to_city(city(x=5, y=5), *target) is False
    assert 'next to a city' in flat_game.messages[-1]


def test_buy_land_rejects_land_already_owned(flat_game):
    flat_game.gold = 50
    flat_game.cities = [city(x=5, y=5)]
    flat_game.update_territory()
    assert flat_game.buy_land_next_to_city(flat_game.cities[0], 6, 5) is False
    assert 'already controlled' in flat_game.messages[-1]


def test_buy_land_rejects_water(flat_game):
    flat_game.gold = 50
    flat_game.grid[5][6] = '🟦'
    assert flat_game.buy_land_next_to_city(city(x=5, y=5), 6, 5) is False
    assert 'cannot buy water' in flat_game.messages[-1]


def test_buy_land_rejected_without_enough_gold(flat_game):
    flat_game.gold = 14
    assert flat_game.buy_land_next_to_city(city(x=5, y=5), 6, 5) is False
    assert flat_game.bought_lands == set()


def test_sell_land_refunds_ten_gold_and_drops_the_claim(flat_game):
    flat_game.bought_lands = {(6, 5)}
    flat_game.update_territory()
    assert flat_game.sell_land(6, 5) is True
    assert flat_game.gold == 10
    assert flat_game.bought_lands == set()
    assert (6, 5) not in flat_game.territory[0]


def test_sell_land_rejects_unowned_tile(flat_game):
    assert flat_game.sell_land(6, 5) is False
    assert 'not bought land' in flat_game.messages[-1]


def test_sell_land_rejects_out_of_bounds(flat_game):
    assert flat_game.sell_land(flat_game.map_width, 0) is False
    assert 'out of bounds' in flat_game.messages[-1]


@pytest.mark.parametrize('entity,icon', [
    ({'type': 'City'}, '🏙️'),
    ({'type': 'Camp'}, '⛺'),
    ({'type': 'Barbarian'}, '👹'),
    ({'type': 'Settler'}, ' 🧍'),
    ({'type': 'Warship'}, ' ⛵'),
    ({'type': 'Balloonist'}, '❓'),
])
def test_get_icon(game, entity, icon):
    assert game.get_icon(entity) == icon


def test_export_map_writes_grid_cities_and_units(flat_game, tmp_path):
    flat_game.cities = [city(name='Rome', x=2, y=2)]
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 3, 3)]
    target = tmp_path / 'export.txt'
    flat_game.export_map(str(target))
    text = target.read_text(encoding='utf-8')
    assert 'PYTHON CIV MAP EXPORT' in text
    assert 'Rome' in text and 'Warrior' in text
    assert text.count('🌾') == flat_game.map_width * flat_game.map_height


def test_export_map_auto_names_the_file(flat_game, tmp_path):
    flat_game.export_map()
    assert any(p.name.startswith('map_export_') for p in tmp_path.iterdir())


def test_export_map_reports_failures(flat_game, tmp_path):
    assert flat_game.export_map(str(tmp_path / 'missing_dir' / 'x.txt')) is None
    assert 'Map export failed' in flat_game.messages[-1]


def test_display_helpers_render_without_error(flat_game):
    flat_game.cities = [city(name='Rome')]
    flat_game.unlocked_techs = ['Masonry']
    flat_game.peace_treaty = 3
    flat_game.golden_age = 2
    flat_game.improvements = {(1, 1): 'Farm', (2, 1): 'Fort', (3, 1): 'Mine (Gold 🪙)'}
    flat_game.discovered = {(x, y) for x in range(6) for y in range(6)}
    flat_game.update_territory()
    main.Game.display_ui(flat_game)
    flat_game.display_quests()
    flat_game.display_stats()
    assert 'AI 1' in flat_game.diplomacy_status()


def test_display_ui_renders_every_kind_of_tile(flat_game):
    flat_game.cities = [city(name='Rome', x=1, y=1), city(faction=1, x=3, y=1),
                        city(faction=2, x=5, y=1)]
    flat_game.units = [flat_game.create_unit(0, 'Warrior', 1, 2)]
    flat_game.barbarians = [flat_game.create_unit(-1, 'Barbarian', 2, 2)]
    flat_game.camps = [{'x': 3, 'y': 2}]
    flat_game.roads = {(4, 4)}
    flat_game.improvements = {
        (0, 3): 'Pasture', (1, 3): 'Mine (Coal 🪨)', (2, 3): 'Market',
        (3, 3): 'Harbor', (4, 3): 'Lumber Yard', (5, 3): 'Library',
        (6, 3): 'Barracks', (7, 3): 'Ruins', (8, 3): 'Farm', (9, 3): 'Fort'}
    flat_game.discovered = {(x, y) for x in range(12) for y in range(6)}
    flat_game.update_territory()
    main.Game.display_ui(flat_game)


def test_display_quests_handles_empty_board(flat_game):
    flat_game.quests = []
    flat_game.display_quests()
