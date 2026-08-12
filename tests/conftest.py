import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main


@pytest.fixture
def game(tmp_path, monkeypatch):
    """A Game instance whose save files live in an isolated temp directory."""
    monkeypatch.chdir(tmp_path)
    g = main.Game(seed=1234)
    monkeypatch.setattr(g, 'display_ui', lambda: None)
    g.messages = []
    return g


@pytest.fixture
def flat_game(game):
    """A Game on a uniform grassland map with no units, cities or camps."""
    game.grid = [['🌾' for _ in range(game.map_width)] for _ in range(game.map_height)]
    game.units = []
    game.cities = []
    game.camps = []
    game.barbarians = []
    game.improvements = {}
    game.roads = set()
    game.fertile_tiles = set()
    game.update_territory()
    return game


def answers(monkeypatch, *replies):
    """Feed a scripted sequence of answers to input()."""
    it = iter(replies)
    monkeypatch.setattr('builtins.input', lambda *a, **k: next(it))


def city(faction=0, name='Testopolis', x=5, y=5, hp=20, **extra):
    data = {'faction': faction, 'name': name, 'x': x, 'y': y, 'hp': hp,
            'max_hp': hp, 'walls': False}
    data.update(extra)
    return data
