import secrets
import socket
from typing import Any, Optional

from config import (
    HOST_PORT_RANGE,
    BUFFER_SIZE,
    ROOM_CAPACITY
)
from uno import Game, Rule

from .constants import *
from .utils import (
    to_bytes, from_stream,
    SocketClosedMessage,
    HandShownMessage
)
from .room import Room
from .mirror import *

__all__ = ['Host']


class Host:
    """Host of a room.

    Attributes:
        name: Name of the player.

        game: Game of the room.
        room: Room of the host.

        mirror: Game info mirror.
    """
    def __init__(self, name: str, room_name: str, password: str):
        if not 0 < len(name) <= 7:
            raise ValueError("Name is empty or too long")
        if not 0 < len(room_name) <= 7:
            raise ValueError("Room name is empty or too long")
        if not (0 < len(password) <= 7 and password.isdecimal()):
            raise ValueError("Password is empty, too long or invalid")

        self.name = name

        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        for port in HOST_PORT_RANGE:
            try:
                self._sock.bind(('0.0.0.0', port))
            except OSError: ...
            else:
                self._sock.listen(ROOM_CAPACITY)
                self._sock.setblocking(False)
                break
        else:
            raise Exception("No available port for host")
        self._connections: dict[str, dict[str, socket.socket]] = {
            'unverified': {}, 'verified': {}
        }
        self._messages: JsonMessage = {self.name: InfoDict()}

        self.game: Optional[Game] = None

        self.room = Room(port, room_name, int(password))
        self.room.players.append(self.name)

        self.mirror: Optional[Mirror] = None

        self._tokens: dict[str, str] = {}

    def close(self, reason: Exception = Exception()):
        for conn in (
            self._connections['unverified'] |
            self._connections['verified']
        ).values():
            conn.close()

        self._sock.close()
        raise SocketClosedMessage(reason)

    def accept(self):
        """Accept new connections and update connections."""
        while True:
            try:
                conn, addr = self._sock.accept()
            except BlockingIOError:
                break
            else:
                conn.setsockopt(
                    socket.IPPROTO_TCP,
                    socket.TCP_NODELAY,
                    1
                )
                conn.setblocking(False)

                unverified = self._connections['unverified']
                if len(unverified) == ROOM_CAPACITY:
                    initial = next(iter(unverified))
                    unverified.pop(initial).close()
                unverified[addr] = conn

    def verify(self):
        """Receive data from connections and verify them."""
        for addr, conn in self._connections['unverified'].copy().items():
            try:
                if not (peeked := conn.recv(BUFFER_SIZE, socket.MSG_PEEK)): raise OSError
            except BlockingIOError: ...
            except OSError:
                del self._connections['unverified'][addr]
                conn.close()
            else:
                messages, end = from_stream(peeked)
                if not end: continue
                conn.recv(end)
                try:
                    request = messages[0].get('request') if messages else None
                except AttributeError:
                    request = None
                if not (
                    (
                        isinstance(request, dict) and
                        isinstance(request.get('name'), str) and
                        isinstance(request.get('password'), str)
                    ) and (
                        request['password'].isdecimal()
                    )
                ):
                    continue

                del self._connections['unverified'][addr]
                if len(self.room.players) == ROOM_CAPACITY:
                    self.send(conn, msg={
                        'response': {
                            'status': False,
                            'message': "Room is full"
                        }
                    })
                    conn.close()
                elif request['name'] in self.room.players:
                    self.send(conn, msg={
                        'response': {
                            'status': False,
                            'message': "Name is already taken"
                        }
                    })
                    conn.close()
                elif int(request['password']) != self.room.password:
                    self.send(conn, msg={
                        'response': {
                            'status': False,
                            'message': "Password is incorrect"
                        }
                    })
                    conn.close()
                else:
                    token = secrets.token_hex(16)
                    self._tokens[request['name']] = token
                    self.send(conn, msg={
                        'response': {
                            'status': True,
                            'room': {
                                'name': self.room.name,
                                'password': self.room.password,
                                'port': self.room.port
                            },
                            'token': token
                        }
                    })
                    self.room.players.append(request['name'])
                    self._connections['verified'][request['name']] = conn

    def resume(self):
        """Resume game.

        Handle reconnection requests with verified tokens.
        """
        for addr, conn in self._connections['unverified'].copy().items():
            try:
                if not (peeked := conn.recv(BUFFER_SIZE, socket.MSG_PEEK)): raise OSError
            except BlockingIOError: ...
            except OSError:
                del self._connections['unverified'][addr]
                conn.close()
            else:
                messages, end = from_stream(peeked)
                if not end: continue
                conn.recv(end)
                try:
                    request = messages[0].get('request') if messages else None
                except AttributeError:
                    request = None
                if not (
                    (
                        isinstance(request, dict) and
                        isinstance(request.get('name'), str) and
                        isinstance(request.get('token'), str)
                    ) and (
                        request['name'] not in self._connections['verified'] and
                        request['name'] in self.room.players and
                        (token := self._tokens.get(request['name']))
                    ) and secrets.compare_digest(
                        request['token'], token
                    )
                ):
                    continue

                del self._connections['unverified'][addr]
                self._connections['verified'][request['name']] = conn
                self.send(conn, msg={
                    'response': {
                        'status': True,
                        'room': {
                            'name': self.room.name,
                            'password': self.room.password,
                            'port': self.room.port
                        },
                        'token': token
                    }
                })

    def send(self, conn: socket.socket, msg: JsonMessage):
        try:
            if conn.send(data := to_bytes(msg)) != len(data): raise OSError
        except OSError:
            conn.close()

    def recv(self):
        def drop(name: str):
            connections = self._connections['verified']
            room = self.room
            connections.pop(name).close()
            if room.status == RoomStatus.WAITING:
                room.players.remove(name)
                self._tokens.pop(name, None)

        for name in self._messages.copy():
            self._messages.pop(name) if name != self.name else None
        for name, conn in self._connections['verified'].copy().items():
            try:
                if not (peeked := conn.recv(BUFFER_SIZE, socket.MSG_PEEK)): raise OSError
            except BlockingIOError: ...
            except OSError:
                drop(name)
            else:
                messages, end = from_stream(peeked)
                if not end: continue
                conn.recv(end)

                for jm in messages:
                    self._messages[name] = (jm)

    def sync(self):
        if game := self.game:
            snapshot = Mirror.of(game, self.name)
            if mirror := self.mirror:
                mirror.update(snapshot)
            else:
                self.mirror = snapshot

            for name, conn in self._connections['verified'].items():
                self.send(conn, msg={
                    'game': Mirror.of(game, name).to_dict()
                })
        else:
            room = self.room
            info = {
                k: v for k, v in vars(room).items()
                if k not in ('port', 'name',
                    'password'
                )
            }

            for conn in self._connections['verified'].values():
                self.send(conn, msg={
                    'room': info
                })

    def start(self):
        """Start game."""
        self.game = Game(self.room.players)
        self.mirror = Mirror.of(self.game, self.name)
        self.room.status = RoomStatus.ONGOING

    def action(self, type: ActionType, **kwargs: Any):
        """Perform action.

        Args:
            type: One of the action types.
            kwargs: Other arguments.
        """
        if type in (ActionType.DRAW, ActionType.CHALLENGE, ActionType.CATCH):
            assert not kwargs
        if type in (ActionType.PLAY):
            assert 'card' in kwargs and 'uno' in kwargs

        self._messages[self.name] = {
            'action': {
                'type': type.value, **kwargs
            }
        }

    def result(self):
        """Archive action.

        Raises:
            OSError: If the action is invalid.
        """
        def hint(reply: InfoDict):
            hand = [
                CardInfo.from_dict(card)
                for card in reply['hand']
            ]
            raise HandShownMessage(hand)
        if reply := self._messages[self.name].pop('reply', InfoDict()):
            if reply['status']:
                hint(reply) if 'hand' in reply else None
            else:
                raise OSError(
                    reply['message']
                )

    def handle(self):
        """Handle turn actions."""
        assert (game := self.game)

        messages = self._messages.copy()
        for name, msg in messages.items():
            reply: InfoDict = {
                'status': False
            }
            try:
                action: InfoDict = msg['action']
                action_type = ActionType(action['type'])
            except (KeyError, ValueError, TypeError):
                continue

            if action_type == ActionType.CATCH:
                if game.is_able_to_catch:
                    game.catch(name)
                    reply['status'] = True
                else:
                    reply['message'] = "Cannot catch"
            elif name == game.player.name:
                match action_type:
                    case ActionType.PLAY:
                        try:
                            card = CardInfo.from_dict(action['card'])
                        except (KeyError, ValueError, TypeError): continue

                        if card in Rule.validplays(game):
                            uno = action.get('uno')
                            if not isinstance(uno, bool): continue
                            game.player.uno = uno

                            game.play(card)
                            reply['status'] = True
                        else:
                            reply['message'] = "Invalid play"
                    case ActionType.DRAW:
                        game.draw()
                        reply['status'] = True                        
                    case ActionType.CHALLENGE:
                        if game.is_able_to_challenge:
                            assert game.target_player

                            reply['hand'] = [
                                CardInfo(**card.__dict__).to_dict()
                                for card in game.target_player.hand
                            ]

                            game.challenge()
                            reply['status'] = True
                        else:
                            reply['message'] = "Cannot challenge"
                    case _:
                        continue
            else:
                reply['message'] = "Not your turn"

            if name == self.name:
                self._messages[self.name] = {
                    'reply': reply
                }
            if conn := self._connections['verified'].get(name):
                self.send(conn, msg={
                    'reply': reply
                })

    def run(self):
        self.recv()

        self.accept()
        if self.room.status == RoomStatus.WAITING:
            self.room.broadcast()
            self.verify()
        if self.room.status == RoomStatus.ONGOING:
            self.resume()
            self.handle()
            self.result()

        self.sync()
