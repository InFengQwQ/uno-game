from collections import defaultdict, deque
from dataclasses import dataclass
from typing import cast

from uno import (
    CardColor, CardSort,
    Card, Player,
    Game
)

from .constants import InfoDict

__all__ = [
    'CardInfo', 'PlayerInfo',
    'Mirror'
]


class CardInfo(Card):
    """Card carried by messages.

    Attributes:
        color: Card color (four and "black").
        sort: Card sort (wilds, actions, or "number").
        value: Card value (score value).
    """

    def to_dict(self) -> InfoDict:
        """Convert to a info dictionary."""
        return dict(
            vars(self),
            color=CardColor(self.color),
            sort=CardSort(self.sort)
        )

    @classmethod
    def from_dict(cls, value: InfoDict) -> 'CardInfo':
        """Convert from one.

        Args:
            value: Info dictionary.
        """
        return CardInfo(**value)

class PlayerInfo(Player):
    """Player carried by messages.

    Attributes:
        uno: Whether this player called UNO.
        name: Name of the player.
        score: Score accumulated.

        size: Number of its hand.
    """
    def __init__(self, uno: bool, name: str, score: float, size: int):
        self.uno = uno
        self.name = name
        self.score = score

        self._size = size

    @property
    def size(self) -> int:  # at Mirror.update
        return self._size

    def to_dict(self) -> InfoDict:
        """Convert to a info dictionary."""
        return {
            k.lstrip('_'): v
            for k, v in vars(self).items()
        }

    @classmethod
    def from_dict(cls, value: InfoDict) -> 'PlayerInfo':
        """Convert from one.

        Args:
            value: Info dictionary.
        """
        return PlayerInfo(**value)


@dataclass
class Mirror:
    """Client-side mirror of visible game state.

    This object is UI-facing only. It does not run rules or own authoritative
    state. The host should send snapshots, and the client updates this mirror.
    """
    players: list[PlayerInfo]
    player: PlayerInfo
    hand: list[CardInfo]
    top: CardInfo
    to_draw: int    # TODO: shown in the left pile
    reverse: bool   # TODO: shown in the roaster

    is_able_to_challenge: bool
    is_able_to_catch: bool

    def update(self, other: 'Mirror'):
        for key, value in vars(other).items():
            current = getattr(self, key)
            if isinstance(current, list):
                indexes: defaultdict[object, deque[object]] = defaultdict(deque)
                for old in cast(list[object], current):
                    indexes[old].append(old)

                targets: list[object] = []
                for new in cast(list[object], value):
                    if queue := indexes.get(new):
                        old = queue.popleft()
                        old.__dict__.update(new.__dict__)
                        targets.append(old)
                    else:
                        targets.append(new)

                cast(list[object], current)[:] = targets
                continue
            if isinstance(current, Player):
                current.__dict__.update(value.__dict__)
                continue
            if isinstance(current, Card):
                current.__dict__.update(value.__dict__)
                continue

            setattr(self, key, value)

    def to_dict(self) -> InfoDict:
        return {
            'players': [
                player.to_dict()
                for player in self.players
            ],
            'player': self.player.to_dict(),
            'hand': [
                card.to_dict()
                for card in self.hand
            ],
            'top': self.top.to_dict(),
            'to_draw': self.to_draw,
            'reverse': self.reverse,
            'is_able_to_challenge': self.is_able_to_challenge,
            'is_able_to_catch': self.is_able_to_catch
        }

    @classmethod
    def from_dict(cls, value: InfoDict) -> 'Mirror':
        return Mirror(
            [
                PlayerInfo.from_dict(player)
                for player in value['players']
            ],
            PlayerInfo.from_dict(value['player']),
            [
                CardInfo.from_dict(card)
                for card in value['hand']
            ],
            CardInfo.from_dict(value['top']),
            value['to_draw'],
            value['reverse'],
            value['is_able_to_challenge'],
            value['is_able_to_catch']
        )

    @classmethod
    def of(cls, game: Game, name: str) -> 'Mirror':
        target = next(player for player in game.players if player.name == name)
        player = game.player
        return Mirror(
            [
                PlayerInfo(
                    player.uno, player.name,
                    player.score, player.size
                )
                for player in game.players
            ],
            PlayerInfo(
                player.uno, player.name,
                player.score, player.size
            ),
            [
                CardInfo(**vars(card))
                for card in target.hand
            ],
            CardInfo(**vars(game.deck.top)),
            game.to_draw,
            game.reverse,
            game.is_able_to_challenge,
            game.is_able_to_catch
        )
