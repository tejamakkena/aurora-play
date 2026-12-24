"""What every game class offers."""

from abc import ABC, abstractmethod


class BaseGame(ABC):
    @abstractmethod
    def initialize_game(self):
        """Set up a new game."""

    @abstractmethod
    def make_move(self, player, move):
        """Play one move."""

    @abstractmethod
    def check_game_over(self):
        """Whether the game has ended."""

    @abstractmethod
    def get_game_state(self):
        """The game as the page shows it."""
