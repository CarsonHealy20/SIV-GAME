import json
import os

import pytest

from conftest import city


@pytest.fixture
def savable_game(flat_game):
    """Game state that contains no tuple-keyed or tuple-valued collections."""
    flat_game.discovered = set()
    flat_game.roads = set()
    flat_game.bought_lands = set()
    flat_game.fertile_tiles = set()
    flat_game.territory = {0: set(), 1: set(), 2: set()}
    return flat_game


def test_save_game_writes_the_state_and_removes_the_temp_file(savable_game, tmp_path):
    savable_game.gold = 77
    savable_game.cities = [city(name='Rome')]
    savable_game.save_game()

    payload = json.loads((tmp_path / 'savegame.json').read_text())
    assert payload['gold'] == 77
    assert payload['cities'][0]['name'] == 'Rome'
    assert payload['seed'] == 1234
    assert not (tmp_path / 'savegame.json.tmp').exists()


def test_save_game_cleans_up_temp_file_when_serialization_fails(savable_game, tmp_path):
    savable_game.improvements = {(1, 1): 'Farm'}
    with pytest.raises(TypeError):
        savable_game.save_game()
    assert not (tmp_path / 'savegame.json.tmp').exists()


def test_load_game_restores_a_saved_empire(savable_game):
    savable_game.gold = 123
    savable_game.turn = 9
    savable_game.unlocked_techs = ['Masonry']
    savable_game.units = [savable_game.create_unit(0, 'Knight', 4, 4)]
    savable_game.cities = [city(name='Rome')]
    savable_game.barbarians_defeated = 3
    savable_game.autosave = True
    savable_game.save_game()

    savable_game.gold = 0
    savable_game.turn = 1
    savable_game.unlocked_techs = []
    savable_game.units = []
    savable_game.cities = []
    savable_game.barbarians_defeated = 0
    savable_game.autosave = False

    assert savable_game.load_game() is True
    assert savable_game.gold == 123
    assert savable_game.turn == 9
    assert savable_game.unlocked_techs == ['Masonry']
    assert savable_game.cities[0]['name'] == 'Rome'
    assert savable_game.units[0]['type'] == 'Knight'
    assert savable_game.barbarians_defeated == 3
    assert savable_game.autosave is True


def test_load_game_applies_the_saved_difficulty_profile(savable_game):
    savable_game.difficulty = 'hard'
    savable_game.difficulty_profile = savable_game.get_difficulty_profile('hard')
    savable_game.save_game()
    savable_game.difficulty = 'easy'
    savable_game.difficulty_profile = savable_game.get_difficulty_profile('easy')

    savable_game.load_game()
    assert savable_game.difficulty == 'hard'
    assert savable_game.difficulty_profile['barbarian_cap'] == 7


def test_load_game_without_a_save_file(savable_game):
    assert savable_game.load_game() is False
    assert 'No save file found' in savable_game.messages[-1]


def test_load_game_backs_up_and_replaces_a_corrupt_save(savable_game, tmp_path):
    (tmp_path / 'savegame.json').write_text('{not json at all')

    assert savable_game.load_game() is False
    assert any(p.name.startswith('savegame_corrupt_') for p in tmp_path.iterdir())
    assert json.loads((tmp_path / 'savegame.json').read_text())['turn'] == savable_game.turn
    assert any('malformed' in m for m in savable_game.messages)


def test_backup_of_a_corrupt_save_is_skipped_when_there_is_no_file(savable_game, tmp_path):
    savable_game._backup_corrupt_save(ValueError('boom'))
    assert not any(p.name.startswith('savegame_corrupt_') for p in tmp_path.iterdir())


def test_backup_failure_is_logged(savable_game, tmp_path, monkeypatch):
    (tmp_path / 'savegame.json').write_text('{}')

    def explode(*args, **kwargs):
        raise OSError('disk full')

    monkeypatch.setattr('main.shutil.copy2', explode)
    savable_game._backup_corrupt_save(ValueError('boom'))
    assert 'Could not preserve corrupt save' in savable_game.messages[-1]


def test_load_game_recovers_from_an_unreadable_save(savable_game, tmp_path):
    unreadable = tmp_path / 'savegame.json'
    unreadable.write_text('{}')
    unreadable.chmod(0o000)
    assert savable_game.load_game() is False
    assert any('Could not read save file' in m for m in savable_game.messages)


def test_quick_save_writes_both_files(savable_game, tmp_path):
    savable_game.turn = 4
    savable_game.quick_save()
    quick = json.loads((tmp_path / 'savegame_quick.json').read_text())
    assert quick['turn'] == 4
    assert (tmp_path / 'savegame.json').exists()
    assert 'Quick-saved' in savable_game.messages[-1]


def test_quick_save_logs_failures(savable_game):
    savable_game.quick_save_path = os.path.join('missing_dir', 'quick.json')
    savable_game.quick_save()
    assert 'Quick-save failed' in savable_game.messages[-1]


def test_quick_load_without_a_quick_save(savable_game):
    assert savable_game.quick_load() is False
    assert 'No quick-save found' in savable_game.messages[-1]


def test_quick_load_reads_the_main_save(savable_game):
    savable_game.gold = 55
    savable_game.quick_save()
    savable_game.gold = 0
    assert savable_game.quick_load() is True
    assert savable_game.gold == 55
    assert 'Quick-load completed' in savable_game.messages[-1]
