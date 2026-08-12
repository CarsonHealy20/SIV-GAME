import pytest

import main
from conftest import answers, city


def test_pad_emoji_inserts_single_leading_space():
    assert main.pad_emoji('Gold:💰') == 'Gold: 💰'
    assert main.pad_emoji('Gold: 💰') == 'Gold: 💰'
    assert main.pad_emoji('plain text') == 'plain text'


def test_pad_emoji_passes_through_non_strings():
    assert main.pad_emoji(42) == 42
    assert main.pad_emoji(None) is None


@pytest.mark.parametrize('difficulty,barbarian_cap', [
    ('easy', 3), ('normal', 5), ('hard', 7)])
def test_get_difficulty_profile_known_levels(game, difficulty, barbarian_cap):
    profile = game.get_difficulty_profile(difficulty)
    assert profile['barbarian_cap'] == barbarian_cap


def test_get_difficulty_profile_falls_back_to_normal(game):
    assert game.get_difficulty_profile('impossible') == game.get_difficulty_profile('normal')


@pytest.mark.parametrize('reply,expected', [
    ('1', 'easy'), ('2', 'normal'), ('3', 'hard'),
    ('easy', 'easy'), ('E', 'easy'),
    ('medium', 'normal'), ('n', 'normal'),
    ('hard', 'hard'), ('h', 'hard'),
])
def test_choose_difficulty_accepts_numbers_and_words(game, monkeypatch, reply, expected):
    answers(monkeypatch, reply)
    assert game.choose_difficulty() == expected


def test_choose_difficulty_reprompts_after_bad_input(game, monkeypatch):
    answers(monkeypatch, 'banana', '3')
    assert game.choose_difficulty() == 'hard'


def test_log_event_keeps_only_last_six_messages(game):
    for i in range(9):
        game.log_event(f'event {i}')
    assert game.messages == [f'event {i}' for i in range(3, 9)]


def test_create_unit_uses_type_stats_for_the_player(game):
    unit = game.create_unit(0, 'Warrior', 3, 4)
    assert (unit['hp'], unit['max_hp'], unit['atk'], unit['moves']) == (20, 20, 10, 2.0)
    assert (unit['x'], unit['y'], unit['faction']) == (3, 4, 0)
    assert (unit['xp'], unit['level'], unit['cargo']) == (0, 1, None)


def test_create_unit_uses_default_stats_for_unknown_type(game):
    unit = game.create_unit(0, 'Balloonist', 0, 0)
    assert (unit['hp'], unit['atk'], unit['moves']) == (10, 1, 1.0)


def test_create_unit_scales_ai_units_with_difficulty(game):
    game.difficulty_profile = game.get_difficulty_profile('hard')
    unit = game.create_unit(1, 'Warrior', 0, 0)
    profile = game.difficulty_profile
    assert unit['hp'] == int(round(20 * profile['enemy_hp']))
    assert unit['max_hp'] == unit['hp']
    assert unit['atk'] == int(round(10 * profile['enemy_attack']))


def test_create_unit_scales_barbarians_by_barbarian_modifier(game):
    game.difficulty_profile = game.get_difficulty_profile('hard')
    profile = game.difficulty_profile
    barb = game.create_unit(-1, 'Barbarian', 0, 0)
    assert barb['hp'] == int(round(20 * profile['enemy_hp'] * profile['barbarian_attack']))
    assert barb['atk'] == int(round(8 * profile['enemy_attack'] * profile['barbarian_attack']))


def test_create_unit_leaves_neutral_factions_unscaled(game):
    game.difficulty_profile = game.get_difficulty_profile('hard')
    unit = game.create_unit(3, 'Warrior', 0, 0)
    assert (unit['hp'], unit['atk']) == (20, 10)


def test_award_xp_levels_up_and_carries_remainder(game):
    unit = game.create_unit(0, 'Warrior', 0, 0)
    game.award_xp(unit, amount=25)
    assert unit['level'] == 2
    assert unit['xp'] == 5
    assert unit['atk'] == 12
    assert unit['max_hp'] == 25
    assert unit['hp'] == 25


def test_award_xp_below_threshold_only_accumulates(game):
    unit = game.create_unit(0, 'Warrior', 0, 0)
    game.award_xp(unit, amount=5)
    assert (unit['level'], unit['xp'], unit['atk']) == (1, 5, 10)


def test_award_xp_ignores_missing_unit(game):
    game.award_xp(None, amount=10)


@pytest.mark.parametrize('unit_type,cost', [
    ('Settler', 20), ('Worker', 12), ('Warrior', 15), ('Knight', 45),
    ('Warship', 60), ('Barbarian', 0), ('Mystery', 10)])
def test_get_unit_cost(game, unit_type, cost):
    assert game.get_unit_cost(unit_type) == cost


@pytest.mark.parametrize('unit_type,value', [
    ('Knight', 22), ('Worker', 6), ('Barbarian', 5), ('Warrior', 7)])
def test_get_unit_sell_value_has_a_floor_of_five(game, unit_type, value):
    assert game.get_unit_sell_value({'type': unit_type}) == value


def test_buy_unit_spends_gold_and_spawns_in_city(flat_game):
    flat_game.gold = 30
    home = city()
    assert flat_game.buy_unit(home, 'Warrior') is True
    assert flat_game.gold == 15
    assert [(u['type'], u['x'], u['y']) for u in flat_game.units] == [('Warrior', 5, 5)]


def test_buy_unit_rejected_without_enough_gold(flat_game):
    flat_game.gold = 5
    assert flat_game.buy_unit(city(), 'Warrior') is False
    assert flat_game.units == []
    assert 'Not enough Gold' in flat_game.messages[-1]


def test_sell_unit_refunds_half_the_cost(flat_game):
    unit = flat_game.create_unit(0, 'Knight', 1, 1)
    flat_game.units.append(unit)
    assert flat_game.sell_unit(unit) is True
    assert flat_game.gold == 22
    assert unit not in flat_game.units


def test_sell_unit_rejects_unit_that_left_the_roster(flat_game):
    assert flat_game.sell_unit(flat_game.create_unit(0, 'Knight', 1, 1)) is False
    assert flat_game.gold == 0


def test_enforce_negative_gold_sells_units_until_solvent(flat_game, monkeypatch):
    flat_game.units = [flat_game.create_unit(0, 'Knight', 1, 1),
                       flat_game.create_unit(0, 'Knight', 2, 2)]
    flat_game.gold = -30
    answers(monkeypatch, '1', '1')
    flat_game.enforce_negative_gold()
    assert flat_game.gold == 14
    assert flat_game.units == []


def test_enforce_negative_gold_retries_after_invalid_choice(flat_game, monkeypatch):
    flat_game.units = [flat_game.create_unit(0, 'Knight', 1, 1)]
    flat_game.gold = -10
    answers(monkeypatch, 'nope', '1')
    flat_game.enforce_negative_gold()
    assert flat_game.gold == 12
    assert any('Invalid unit sale choice' in m for m in flat_game.messages)


def test_enforce_negative_gold_bankrupts_empire_without_units(flat_game):
    flat_game.gold = -5
    with pytest.raises(SystemExit):
        flat_game.enforce_negative_gold()
    assert any('bankruptcy' in m for m in flat_game.messages)
