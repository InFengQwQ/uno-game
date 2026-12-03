from functools import wraps
from typing import Optional, Callable

import pygame

from config import (
    W, H,
    RUN_INTERVAL, ROOM_RECV_INTERVAL,
    ROOM_CAPACITY,
    INITIAL_HAND_SIZE, MAX_PLAYERS
)
from resources import ResourceManager
from ui import *
from multi import *


# Initialize resource manager
resources = ResourceManager()

# Initialize
Column.init(
    tag_font=resources.fonts['tag'],
    content_font=resources.fonts['content'],
    back_image=resources.images['column']['back'],
    face_image=resources.images['column']['face'],
    divider_image=resources.images['column']['divider']
)
Input.init(
    ink_font=resources.fonts['ink'],
    hint_font=resources.fonts['hint'],
    active_image=resources.images['input']['active'],
    normal_image=resources.images['input']['normal'],
    tap_sound=resources.sounds['tap']
)
Button.init(
    text_font=resources.fonts['text'],
    click_sound=resources.sounds['click']
)
Message.init(
    message_font=resources.fonts['message'],
    box_image=resources.images['message']['box']
)
Stage.init(
    name_font=resources.fonts['name'],
    size_font=resources.fonts['size'],
    card_images=resources.images['cards'],
    extra_images={
        'arrow_down': resources.images['icon']['arrow_down']
    }
)


class UnoGame:
    role: Optional[Host | Client] = None

    @classmethod
    def display_menu(cls):
        """Display the main menu screen."""
        clear()

        scene.blit(pygame.transform.scale(
            resources.images['info']['cards_text'],
            (64, 64)
        ), (10, 10))
        scene.blit(pygame.transform.scale(
            resources.images['info']['players_2_10'],
            (64, 64)
        ), (84, 10))

        Column.elements.extend([
            Column(
                pygame.Rect(W * 3/8, H * 1/4, W * 1/4, H * 1/2),
                "Menu"
            )
        ])

        Button.elements.extend([
            Button(
                pygame.Rect(W * 13/32, H * 3/8, W * 3/16, H * 1/12),
                resources.images['button']['square_color'],
                cls.display_create, text=lambda: "Create"
            ),
            Button(
                pygame.Rect(W * 13/32, H * 1/2, W * 3/16, H * 1/12),
                resources.images['button']['square_basic'],
                cls.display_join, text=lambda: "Join"
            ),
            Button(
                pygame.Rect(W * 13/32, H * 5/8, W * 3/16, H * 1/12),
                resources.images['button']['square_basic'],
                lambda: None, text=lambda: "Options"
            )
        ])

    @classmethod
    def display_join(cls, page: int = 1):
        """Display the room join screen.

        Args:
            page: Page number for room listing.
        """
        if rooms := Room.rooms:
            page = min(page, len(rooms))
            ip, port = addr = sorted(rooms)[page-1]
            info = rooms[addr]

            clear()

            Column.elements.extend([
                Column(
                    pygame.Rect(W * 5/16, H * 3/16, W * 3/8, H * 5/8),
                    f"Search({page}/{len(rooms)})",
                    contents=[
                        f"{info.name}({len(info.players)}/{ROOM_CAPACITY})",
                        f"{ip}:{port}",
                        ''
                    ]
                )
            ])

            Input.elements.extend([
                name := Input(
                    pygame.Rect(W * 11/32, H * 7/16, W * 1/8, H * 1/12),
                    hint="Name"
                ),
                password := Input(
                    pygame.Rect(W * 1/2, H * 7/16, W * 5/32, H * 1/12),
                    hint="Password"
                )
            ])

            @Message.catch
            def join():
                client = Client(name.text)
                client.join(addr, password.text)
                cls.role = client
                cls.display_room()
            Button.elements.extend([
                Button(
                    pygame.Rect(W * 11/32, H * 9/16, W * 1/8, H * 1/12),
                    resources.images['button']['square_color'],
                    join, text=lambda: "OK"
                ),
                Button(
                    pygame.Rect(W * 11/32, H * 11/16, W * 1/8, H * 1/12),
                    resources.images['button']['square_line'],
                    cls.display_menu, text=lambda: "Back"
                ),
                Button(
                    pygame.Rect(W * 1/2, H * 11/16, W * 5/32, H * 1/12),
                    resources.images['button']['square_basic'],
                    cls.display_join, text=lambda: "Refresh"
                )
            ])
            if page < len(rooms):
                def next_page():
                    cls.display_join(page + 1)
                Button.elements.append(Button(
                    pygame.Rect(W * 19/32, H * 29/48 - 16, 32, 32),
                    resources.images['button']['arrow_right'],
                    next_page, slice=False
                ))
            if page > 1:
                def prev_page():
                    cls.display_join(page - 1)
                Button.elements.append(Button(
                    pygame.Rect(W * 9/16 - 32, H * 29/48 - 16, 32, 32),
                    resources.images['button']['arrow_left'],
                    prev_page, slice=False
                ))
        else:
            clear()

            Column.elements.extend([
                Column(
                    pygame.Rect(W * 5/16, H * 3/16, W * 3/8, H * 5/8),
                    "Search",
                    contents=[
                        "Empty"
                    ]
                )
            ])

            Button.elements.extend([
                Button(
                    pygame.Rect(W * 11/32, H * 11/16, W * 1/8, H * 1/12),
                    resources.images['button']['square_line'],
                    cls.display_menu, text=lambda: "Back"
                ),
                Button(
                    pygame.Rect(W * 1/2, H * 11/16, W * 5/32, H * 1/12),
                    resources.images['button']['square_basic'],
                    cls.display_join, text=lambda: "Refresh"
                )
            ])

    @classmethod
    def display_create(cls):
        """Display the room creation screen."""
        clear()

        Column.elements.extend([
            Column(
                pygame.Rect(W * 5/16, H * 1/4, W * 3/8, H * 1/2),
                "Create",
                contents=[
                    "Create a room with name",
                    "and your player name.",
                    ''
                ]
            )
        ])

        Input.elements.extend([
            name := Input(
                pygame.Rect(W * 29/64, H * 1/2, W * 3/32, H * 1/12),
                hint="Name"
            ),
            room_name := Input(
                pygame.Rect(W * 9/16, H * 1/2, W * 3/32, H * 1/12),
                hint="Room"
            ),
            password := Input(
                pygame.Rect(W * 11/32, H * 5/8, W * 5/32, H * 1/12),
                hint="Password"
            )
        ])

        @Message.catch
        def create():
            cls.role = Host(name.text, room_name.text, password.text)
            cls.display_room()
        Button.elements.extend([
            Button(
                pygame.Rect(W * 11/32, H * 1/2, W * 3/32, H * 1/12),
                resources.images['button']['square_line'],
                cls.display_menu, text=lambda: 'Back'
            ),
            Button(
                pygame.Rect(W * 17/32, H * 5/8, W * 1/8, H * 1/12),
                resources.images['button']['square_color'],
                create, text=lambda: "OK"
            )
        ])

    @classmethod
    def display_room(cls):
        """Display the room waiting screen."""
        assert (role := cls.role)
        assert (room := cls.role.room)

        clear()

        Column.elements.extend([
            Column(
                pygame.Rect(W * 5/16, H * 1/8, W * 3/8, H * 3/4),
                f'"{room.name}"',
                contents=room.players
            )
        ])

        def back():
            try:
                role.close(Exception("Go to menu"))
            except SocketClosedMessage:
                cls.role = None
                cls.display_menu()
        Button.elements.extend([
            Button(
                pygame.Rect(W * 11/32, H * 3/4, W * 1/8, H * 1/12),
                resources.images['button']['square_line'],
                back, text=lambda: "Back"
            )
        ])

        if isinstance(role, Host):
            def start():
                role.start()
                cls.display_game()
            Button.elements.extend([
                Button(
                    pygame.Rect(W * 17/32, H * 3/4, W * 1/8, H * 1/12),
                    resources.images['button']['square_color'],
                    start, text=lambda: "Start"
                )
            ])

    @classmethod
    def display_game(cls, pick: int = 1, reveal: list[CardInfo] = list[CardInfo]()):
        """Display the game screen."""
        assert (role := cls.role)
        # assert (room := cls.role.room)

        assert (mirror := role.mirror)

        def clamped_exec(func: Callable[..., None]) -> Callable[..., None]:
            @wraps(func)
            def wrapper():
                nonlocal pick
                pick = max(min(pick, len(reveal or mirror.hand)), 1)
                return func()

            return wrapper

        clear()

        name_font = resources.fonts['name']
        name_surface = name_font.render(
            f"You: {role.name}", True,
            pygame.Color('black')
        )
        name_rect = name_surface.get_rect(bottomleft=
           (10, H - 10)
        )
        scene.blit(name_surface, name_rect)
        if mirror.player.name == role.name:
            hint_font = resources.fonts['name']
            hint_surface = hint_font.render(
                "Your Turn!", True,
                pygame.Color('red')
            )
            hint_rect = hint_surface.get_rect(bottomleft=
            (10, name_rect.y - 10)
            )
            scene.blit(hint_surface, hint_rect)

        hand = mirror.hand if not reveal else []
        Stage.elements.append(Stage(
            mirror.players,
            mirror.player,
            hand,
            mirror.top,
            pick-1,
        ))

        @Message.catch
        @clamped_exec
        def draw():
            role.action(ActionType.DRAW)

            cls.display_game(pick)
        @Message.catch
        @clamped_exec
        def play():
            card = mirror.hand[pick-1]
            @Message.catch
            def send_action(color: Optional[str] = None):
                card_info = card.to_dict()|(
                    {
                        'color': color
                    } if color else {}
                )
                role.action(ActionType.PLAY,
                    card=card_info,
                    uno=False   # TODO
                )

                cls.display_game(pick)  # Selector.action() re-builds UI, clearing itself
            if card.is_pending:
                cls.display_game(pick)  # also clear remaining cards Selector

                Stage.Selector(
                    pygame.Rect(W * 2/9, H * 3/8, W * 5/9, H * 1/4),
                    send_action,
                )
            else:
                send_action()
        def idle(): ...
        Button.elements.extend([
            Button(
                pygame.Rect(W * 21/64, H * 7/8, W * 5/32, H * 1/12),
                resources.images['button']['square_basic'],
                draw if not reveal else idle, text=(
                    lambda: "Pass"
                    if mirror.to_draw < 0 and mirror.player.name == role.name
                    else "Draw"
                )
            ),
            Button(
                pygame.Rect(W * 33/64, H * 7/8, W * 5/32, H * 1/12),
                resources.images['button']['square_color'],
                play if not reveal else idle, text=lambda: "Play"
            )
        ])

        @clamped_exec
        def next_card():
            cls.display_game(pick + 1, reveal)
        Button.elements.append(Button(
            pygame.Rect(W * 23/32, H * 11/12 - 16, 32, 32),
            resources.images['button']['arrow_right'],
            next_card, slice=False
        ))
        @clamped_exec
        def prev_card():
            cls.display_game(pick - 1, reveal)
        Button.elements.append(Button(
            pygame.Rect(W * 9/32 - 32, H * 11/12 - 16, 32, 32),
            resources.images['button']['arrow_left'],
            prev_card, slice=False
        ))

        d = W / (MAX_PLAYERS + 1)
        w = W / INITIAL_HAND_SIZE - 32
        def challenge():
            role.action(ActionType.CHALLENGE)
        Button.elements.append(Button(
            pygame.Rect(d - w // 2, H * 1/24, d + w, H * 1/12),
            resources.images['button']['square_line'],
            challenge, text=(
                lambda: "Challenge"
                if mirror.is_able_to_challenge and mirror.player.name == role.name
                else ""
            )
        ))
        if reveal:
            Stage.Revealer(
                pygame.Rect(W * 1/24, H * 3/8, W * 11/12, H * 11/24),
                resources.images['button']['square_color'],
                lambda: cls.display_game(1, []),
                reveal,
                pick-1,
            )

    @classmethod
    def run(cls):
        """Run the main loop."""
        cls.display_menu()

        @Message.catch
        def network():
            assert (role := cls.role)

            try:
                role.run()
            except SocketClosedMessage as e:
                cls.role = None

                Message.elements.append(Message(e))
                cls.display_menu()
            except GameBeginMessage:
                cls.display_game()
            except GameEndedMessage:
                cls.display_room()
            except HandShownMessage as e:
                cls.display_game(1, e.hand)

        elapsed = 0
        i = j = 0
        while elapsed := update(elapsed):
            if elapsed / RUN_INTERVAL > i and cls.role:
                i += 1
                network()
            if elapsed / ROOM_RECV_INTERVAL > j:
                j += 1
                Room.recv()


if __name__ == '__main__':
    UnoGame.run()
