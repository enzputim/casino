import pygame
import random
import math
from Game import Game

class Dice(Game):
    name = "Dice"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.game_state = "lost"  # Initial state to show buttons

        # Layout
        self.slider_width = self.width - self.sidebar_width - 150
        self.slider_x = self.sidebar_width + 50
        self.slider_y = self.height // 2
        self.slider_height = 10
        self.die_size = 100
        self.die_x = self.slider_x + (self.slider_width - self.die_size) // 2
        self.die_y = self.slider_y - self.die_size - 15

        # Game State
        self.target = 50.00
        self.roll_over = True
        self.current_roll = 0.00
        self.previous_roll = 0.00
        self.roll_pending = False
        self.roll_start_time = 0
        self.dice_moving = False
        self.dice_move_start = 0
        self.dice_start_x = 0
        self.dice_target_x = 0
        self.dragging_slider = False
        self.grow_animating = False
        self.grow_start = 0
        self.grow_scale = 1.0
        self.shrink_animating = False
        self.shrink_scale = 1.0
        self.dice_opacity = 255
        self.toggling = False  # Flag to track toggle state

        # Animation timings
        self.ROLL_DURATION = 300
        self.SHRINK_DURATION = 100
        self.GROW_DURATION = 200
        self.MOVE_DURATION = 300

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def configure_ui(self):
        """Configure UI components using UIManager."""
        # Reset layouts to ensure clean positioning
        self.ui_manager.reset_layouts()

        # Bet amount input
        self.ui_manager.add_bet_amount(
            initial_value=self.current_bet,
            dynamic_max_func=self.get_balance,
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Bet button
        self.ui_manager.add_bet_button(
            text="Bet",
            callback=self.start_roll,
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Toggle button for roll direction
        self.ui_manager.add_custom_button(
            key="toggle",
            x=self.slider_x + self.slider_width + 30,
            y=self.slider_y - 20,
            width=40,
            height=40,
            text="↕",
            color_key="dark_gray",
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            },
            callback=self.toggle_roll_direction
        )

        # Value buttons for multiplier, roll value, and win chance
        slider_center_x = self.slider_x + self.slider_width / 2

        self.ui_manager.add_value_button(
            key="multiplier",
            x=slider_center_x - 300,
            y=self.slider_y + 280,
            initial_value=self.calculate_multiplier(),
            limits=(1.00, 9700.00),
            integrals=False,
            has_multiplier=False,
            label="Multiplier",
            sign=("x", "after"),
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            },
            callback=self.update_from_multiplier,
            centered=True
        )

        self.ui_manager.add_value_button(
            key="roll_value",
            x=slider_center_x,
            y=self.slider_y + 280,
            initial_value=self.target,
            limits=(0.01, 99.99),
            integrals=False,
            has_multiplier=False,
            label="Roll Over" if self.roll_over else "Roll Under",
            sign=("", ""),
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            },
            callback=self.update_from_roll_value,
            centered=True
        )

        self.ui_manager.add_value_button(
            key="win_chance",
            x=slider_center_x + 300,
            y=self.slider_y + 280,
            initial_value=50.00 if self.roll_over else 50.00,
            limits=(0.01, 99.99),
            integrals=False,
            has_multiplier=False,
            label="Win Chance",
            sign=("%", "after"),
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            },
            callback=self.update_from_win_chance,
            centered=True
        )

        # Bet amount label during active state
        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Bet: ${self.ui_manager.get_value('bet_amount'):.2f}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "active_visibility": "visible",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

    def calculate_multiplier(self):
        win_chance = (100.00 - self.target) / 100.00 if self.roll_over else self.target / 100.00
        win_chance = min(99.99, max(0.0001, win_chance))
        return round((1 / win_chance) * 0.97, 2)

    def update_from_multiplier(self, value):
        if value <= 0:
            return
        win_chance = (0.97 / value) * 100
        self.target = 100.00 - win_chance if self.roll_over else win_chance
        self.target = max(0.01, min(99.99, round(self.target, 2)))
        if 'win_chance' in self.ui_manager.values:
            self.ui_manager.values['win_chance'].current_value = 100.00 - self.target if self.roll_over else self.target
        if 'roll_value' in self.ui_manager.values:
            self.ui_manager.values['roll_value'].current_value = self.target
            # Only update label if not toggling
            if not self.toggling:
                self.ui_manager.values['roll_value'].label = "Roll Over" if self.roll_over else "Roll Under"

    def update_from_win_chance(self, value):
        self.target = 100.00 - value if self.roll_over else value
        self.target = max(0.01, min(99.99, round(self.target, 2)))
        if 'multiplier' in self.ui_manager.values:
            self.ui_manager.values['multiplier'].current_value = self.calculate_multiplier()
        if 'roll_value' in self.ui_manager.values:
            self.ui_manager.values['roll_value'].current_value = self.target
            if not self.toggling:
                self.ui_manager.values['roll_value'].label = "Roll Over" if self.roll_over else "Roll Under"

    def update_from_roll_value(self, value):
        self.target = max(0.01, min(99.99, round(value, 2)))
        if 'win_chance' in self.ui_manager.values:
            self.ui_manager.values['win_chance'].current_value = 100.00 - self.target if self.roll_over else self.target
        if 'multiplier' in self.ui_manager.values:
            self.ui_manager.values['multiplier'].current_value = self.calculate_multiplier()
        if 'roll_value' in self.ui_manager.values and not self.toggling:
            self.ui_manager.values['roll_value'].label = "Roll Over" if self.roll_over else "Roll Under"

    def toggle_roll_direction(self):
        self.toggling = True
        self.roll_over = not self.roll_over
        if 'roll_value' in self.ui_manager.values:
            self.ui_manager.values['roll_value'].label = "Roll Over" if self.roll_over else "Roll Under"
            self.ui_manager.values['roll_value'].current_value = self.target
        if 'win_chance' in self.ui_manager.values:
            self.ui_manager.values['win_chance'].current_value = 100.00 - self.target if self.roll_over else self.target
        if 'multiplier' in self.ui_manager.values:
            self.ui_manager.values['multiplier'].current_value = self.calculate_multiplier()
        self.toggling = False

    def start_roll(self):
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state == "active":
            return
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.game_state = "active"
        self.roll_pending = True
        self.roll_start_time = pygame.time.get_ticks()
        self.previous_roll = self.current_roll
        self.current_roll = round(random.uniform(0, 100), 2)
        self.dice_moving = True
        self.dice_move_start = pygame.time.get_ticks()
        self.dice_start_x = self.die_x
        self.dice_target_x = self.slider_x + (self.current_roll / 100.00) * self.slider_width - self.die_size // 2
        self.shrink_animating = True
        self.shrink_start = pygame.time.get_ticks()

    def handle_event(self, event, mouse_pos):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            slider_rect = pygame.Rect(
                self.slider_x - self.slider_height * 1.5 - self.slider_height * 2,
                self.slider_y - self.slider_height * 1.5 - self.slider_height * 2,
                self.slider_width + (self.slider_height * 1.5 + self.slider_height * 2) * 2,
                self.slider_height + (self.slider_height * 1.5 + self.slider_height * 2) * 2
            )
            if slider_rect.collidepoint(mouse_pos) and self.game_state != "active":
                self.dragging_slider = True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging_slider = False

    def update(self, dt, mouse_pos):
        if self.dragging_slider and self.game_state != "active" and not self.toggling:
            slider_pos = max(self.slider_x, min(mouse_pos[0], self.slider_x + self.slider_width))
            self.target = round(((slider_pos - self.slider_x) / self.slider_width) * 100, 2)
            if 'multiplier' in self.ui_manager.values:
                self.ui_manager.values['multiplier'].current_value = self.calculate_multiplier()
            if 'win_chance' in self.ui_manager.values:
                self.ui_manager.values['win_chance'].current_value = 100.00 - self.target if self.roll_over else self.target
            if 'roll_value' in self.ui_manager.values:
                self.ui_manager.values['roll_value'].current_value = self.target
                self.ui_manager.values['roll_value'].label = "Roll Over" if self.roll_over else "Roll Under"

        if self.shrink_animating:
            elapsed = pygame.time.get_ticks() - self.shrink_start
            progress = min(elapsed / self.SHRINK_DURATION, 1.0)
            self.shrink_scale = 1.0 - 0.2 * progress
            if progress >= 1.0:
                self.shrink_animating = False

        if self.roll_pending:
            elapsed = pygame.time.get_ticks() - self.roll_start_time
            if elapsed >= self.ROLL_DURATION:
                self.roll_pending = False
                won = (self.current_roll > self.target) if self.roll_over else (self.current_roll < self.target)
                self.grow_animating = True
                self.grow_start = pygame.time.get_ticks()
                self.grow_scale = self.shrink_scale
                if won:
                    self.update_balance(self.ui_manager.get_value('bet_amount') * self.calculate_multiplier())

        if self.dice_moving:
            elapsed = pygame.time.get_ticks() - self.dice_move_start
            progress = min(elapsed / self.MOVE_DURATION, 1.0)
            eased = progress * progress * (3 - 2 * progress)
            self.die_x = self.dice_start_x + (self.dice_target_x - self.dice_start_x) * eased
            if progress >= 1.0:
                self.dice_moving = False

        if self.grow_animating:
            elapsed = pygame.time.get_ticks() - self.grow_start
            progress = min(elapsed / self.GROW_DURATION, 1.0)
            if progress < 0.6:
                self.grow_scale = 0.8 + 0.4 * (progress / 0.6)
            else:
                self.grow_scale = 1.2 - 0.2 * ((progress - 0.6) / 0.4)
            if progress >= 1.0:
                self.grow_animating = False
                self.game_state = "won" if (self.current_roll > self.target) == self.roll_over else "lost"
                self.grow_scale = 1.0

        self.ui_manager.update(dt, mouse_pos)

    def draw(self):
        self.screen.fill(self.colors['dark_bg'])
        self.draw_slider()
        self.draw_dice()
        self.ui_manager.draw(self.screen)

    def draw_slider(self):
        dark_gray_border_width = int(self.slider_height * 3.0)
        pygame.draw.rect(
            self.screen, self.colors['dark_gray'],
            (self.slider_x - dark_gray_border_width, self.slider_y - dark_gray_border_width,
             self.slider_width + dark_gray_border_width * 2, self.slider_height + dark_gray_border_width * 2),
            border_radius=int((self.slider_height + dark_gray_border_width * 2) // 2)
        )

        bg_border_width = int(self.slider_height * 1.2)
        pygame.draw.rect(
            self.screen, self.colors['dark_bg'],
            (self.slider_x - bg_border_width, self.slider_y - bg_border_width,
             self.slider_width + bg_border_width * 2, self.slider_height + bg_border_width * 2),
            border_radius=int((self.slider_height + bg_border_width * 2) // 2)
        )

        pygame.draw.rect(
            self.screen, (40, 42, 50),
            (self.slider_x, self.slider_y, self.slider_width, self.slider_height),
            border_radius=int(self.slider_height // 2)
        )

        if self.roll_over:
            pygame.draw.rect(
                self.screen, (200, 50, 50),
                (self.slider_x, self.slider_y, int((self.target / 100) * self.slider_width), self.slider_height),
                border_radius=int(self.slider_height // 2)
            )
            pygame.draw.rect(
                self.screen, (50, 200, 50),
                (self.slider_x + int((self.target / 100) * self.slider_width), self.slider_y,
                 int(self.slider_width - (self.target / 100) * self.slider_width), self.slider_height),
                border_radius=int(self.slider_height // 2)
            )
        else:
            pygame.draw.rect(
                self.screen, (50, 200, 50),
                (self.slider_x, self.slider_y, int((self.target / 100) * self.slider_width), self.slider_height),
                border_radius=int(self.slider_height // 2)
            )
            pygame.draw.rect(
                self.screen, (200, 50, 50),
                (self.slider_x + int((self.target / 100) * self.slider_width), self.slider_y,
                 int(self.slider_width - (self.target / 100) * self.slider_width), self.slider_height),
                border_radius=int(self.slider_height // 2)
            )

        for mark in [0, 25, 50, 75, 100]:
            x = self.slider_x + (mark / 100) * self.slider_width
            if mark not in [0, 100]:
                pygame.draw.line(
                    self.screen, self.colors['dark_gray'],
                    (x, self.slider_y - bg_border_width - dark_gray_border_width + 5),
                    (x, self.slider_y - bg_border_width - 5), 2
                )
            self.draw_text(str(mark), 'small', self.colors['white'], x,
                           self.slider_y - bg_border_width - dark_gray_border_width - 10, True)

        handle_x = self.slider_x + (self.target / 100) * self.slider_width - bg_border_width
        pygame.draw.rect(
            self.screen, (80, 85, 95),
            (handle_x, self.slider_y - bg_border_width, bg_border_width * 2, self.slider_height + bg_border_width * 2),
            border_radius=5
        )
        pygame.draw.rect(
            self.screen, (120, 125, 135),
            (handle_x + 2, self.slider_y - bg_border_width + 2, bg_border_width * 2 - 4, self.slider_height + bg_border_width * 2 - 4),
            border_radius=3
        )

    def draw_dice(self):
        current_scale = self.shrink_scale if self.shrink_animating or (
            self.roll_pending and not self.grow_animating) else self.grow_scale if self.grow_animating else 1.0
        scaled_size = int(self.die_size * current_scale)

        dice_surf = pygame.Surface((scaled_size, scaled_size), pygame.SRCALPHA)
        center = (scaled_size // 2, scaled_size // 2)

        points = [(center[0] + (scaled_size // 2) * math.cos(math.radians(60 * i + 30)),
                   center[1] + (scaled_size // 2) * math.sin(math.radians(60 * i + 30))) for i in range(6)]

        pygame.draw.polygon(dice_surf, (255, 255, 255, 255), points)
        pygame.draw.polygon(dice_surf, (255, 255, 255, 255), [center, points[0], points[1], points[5]])
        pygame.draw.polygon(dice_surf, (235, 235, 235, 255), [center, points[1], points[2], points[3]])
        pygame.draw.polygon(dice_surf, (215, 215, 215, 255), [center, points[3], points[4], points[5]])
        pygame.draw.polygon(dice_surf, (180, 180, 180, 255), points, 2)

        roll_text = (
            f"{self.previous_roll + (self.current_roll - self.previous_roll) * min((pygame.time.get_ticks() - self.roll_start_time) / self.ROLL_DURATION, 1.0):.2f}"
            if self.roll_pending else f"{self.current_roll:.2f}")

        text_color = (100, 100, 100) if self.roll_pending or self.dice_moving else (
            self.colors['green'] if (
                (self.current_roll > self.target) if self.roll_over else (self.current_roll < self.target))
            else self.colors['red'])

        font_size = max(16, int(24 * current_scale))
        font = pygame.font.SysFont('Arial', font_size, bold=True)
        roll_surf = font.render(roll_text, True, text_color)
        roll_rect = roll_surf.get_rect(center=center)
        dice_surf.blit(roll_surf, roll_rect)

        self.screen.blit(dice_surf, (self.die_x + (self.die_size - scaled_size) // 2,
                                     self.die_y + (self.die_size - scaled_size) // 2))