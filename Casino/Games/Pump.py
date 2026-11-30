import pygame
import random
import math
from Game import Game
from Particles import Particle
from CONSTANTS import get_return_ratio

class Pump(Game):
    name = "Pump"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        # Layout constants
        self.multipliers =  {
            "Easy": [1.02, 1.07, 1.11, 1.17, 1.23, 1.29, 1.36, 1.44, 1.53, 1.63, 1.75, 1.88, 2.04, 2.23, 2.45, 2.72,
                     3.06, 3.50, 4.08, 4.90, 6.13, 8.17, 12.25, 24.50],
            "Medium": [1.11, 1.27, 1.46, 1.69, 1.98, 2.33, 2.76, 3.31, 4.03, 4.95, 6.19, 7.88, 10.25, 13.66, 18.78,
                       26.83, 40.25, 64.40, 112.70, 225.40, 563.50, 2254],
            "Hard": [1.23, 1.55, 1.98, 2.56, 3.36, 4.48, 6.08, 8.41, 11.92, 17.34, 26.01, 40.46, 65.74, 112.70, 206.62,
                     413.23, 929.77, 2479.40, 8677.90, 52067.40],
            "Expert": [1.63, 2.80, 4.95, 9.08, 17.34, 34.68, 73.21, 164.72, 400.02, 1066.73, 3200.18, 11200.65,
                       48536.13, 291216.80, 3203384.80]
        }

        self.balloon_base_size = 140
        self.balloon_max_size = 680
        self.pump_duration_ms = 500
        self.box_width = 150
        self.box_height = 40
        self.box_spacing = 10
        self.box_start_y = 20
        self.pump_platform_height = 70
        self.pump_tube_offset = 200
        self.difficulty_dot_radius = 7
        self.difficulty_dot_spacing_factor = 10
        self.max_clicks = {"Easy": 24, "Medium": 22, "Hard": 20, "Expert": 15}

        # Game state
        self.difficulty = "Easy"
        self.balloon_size = self.balloon_base_size
        self.balloon_center_x = (self.width + self.sidebar_width) // 2
        self.pump_base_y = self.height
        self.balloon_center_y = self.pump_base_y - self.balloon_base_size // 2 - self.pump_tube_offset
        self.growth_per_click = self._calculate_growth_per_click()
        self.multiplier_boxes = self._initialize_multiplierBoxes()
        self.balloon_colors = {
            "Easy": self.colors['green'],
            "Medium": self.colors['blue'],
            "Hard": self.colors['red'],
            "Expert": self.colors['purple']
        }
        # Shake animation states for balloon pop
        self.shake_active = False
        self.shake_start = 0
        self.shake_duration = 300
        self.shake_intensity = 5
        self._reset_game_state()

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def configure_ui(self):
        """Configure UI components using UIManager."""
        # Bet amount input
        self.ui_manager.add_bet_amount(
            initial_value=1.0,
            dynamic_max_func=self.get_balance,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        self.ui_manager.add_bet_button(
            text="Bet",
            callback=self.start_game,
            behaviors={
                "active_visibility": "hidden",
            }
        )

        # Pump button
        self.ui_manager.add_active_button(
            key="bet_pump",
            text="Pump",
            color_key="green",
            width=340,
            callback=lambda: self.start_game() if self.game_state == "idle" else self.pump_balloon(),
            behaviors={
                "active_text": "Pump",
                "idle_visibility": "hidden",
                "active_visibility": "visible",
                "won_visibility": "hidden",
                "lost_visibility": "hidden",
                "active_interactivity": "enabled" if not self.is_pumping else "disabled"
            }
        )

        # Cashout button
        self.ui_manager.add_active_button(
            key="cashout",
            text="Cashout 1.00x",
            color_key="gold",
            width=340,
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            },
            callback=self.cashout
        )

        # Difficulty buttons
        difficulties = ["easy", "medium", "hard", "expert"]
        for i, key in enumerate(difficulties):
            text = key.capitalize()
            self.ui_manager.add_difficulty_button(
                key=key,
                text=text,
                color_key="green" if key == self.difficulty.lower() else "tile_dark",
                behaviors={
                    "active_visibility": "hidden",
                    "won_visibility": "visible",
                    "lost_visibility": "visible"
                },
                callback=lambda d=text: self._set_difficulty(d)
            )

        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Bet: ${self.ui_manager.get_value('bet_amount'):.2f}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Pumps: {self.current_pumps}/{self.max_clicks[self.difficulty]}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Win box
        self.ui_manager.add_win_box(
            behaviors={
                "idle_visibility": "hidden",
                "active_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

    def _initialize_multiplierBoxes(self):
        return [
            {"multiplier": self._calculate_multiplier(i + 1), "is_active": False, "rect": None}
            for i in range(self.max_clicks[self.difficulty])
        ]

    def _reset_game_state(self):
        self.current_bet = 1.0
        self.current_pumps = 0
        self.death_pump_index = -1
        self.multiplier = 1.0
        self.game_state = "idle"
        self.is_pumping = False
        self.is_game_ended = False
        self.ui_manager.stop_win_box()
        self.pump_start_time = 0
        self.pump_progress = 0
        self.is_balloon_popped = False
        self.balloon_growth = 0
        self.balloon_color = self.balloon_colors[self.difficulty]
        self.pump_handle_offset = 0
        self.particles = []
        self.current_win_amount = 0
        self.balloon_size = self.balloon_base_size
        self.balloon_center_y = self.pump_base_y - self.balloon_base_size // 2 - self.pump_tube_offset
        self.box_scroll_x = self.sidebar_width + 60
        self.box_target_scroll_x = self.box_scroll_x
        self.end = False
        self.multiplier_boxes = self._initialize_multiplierBoxes()
        self.particles.clear()
        # Reset shake animation
        self.shake_active = False
        self.shake_start = 0

    def _calculate_multiplier(self, pumps):
        capped_pumps = min(pumps, self.max_clicks[self.difficulty])
        if capped_pumps == 0:
            return 1.0
        return self.multipliers[self.difficulty][capped_pumps - 1] * get_return_ratio()

    def _calculate_growth_per_click(self):
        return (self.balloon_max_size - self.balloon_base_size) / self.max_clicks[self.difficulty]

    def _set_death_pumps(self):
        chance = random.random()
        pumps = 0
        for i, mult in enumerate(self.multipliers[self.difficulty]):
            if (1 / mult) > chance:
                pumps += 1
            else:
                break
        death_pumps = min(pumps + 1, self.max_clicks[self.difficulty] + 1)
        self.death_pump_index = death_pumps - 1

    def start_game(self):
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state == "active":
            return
        self._reset_game_state()
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.current_bet = self.ui_manager.get_value('bet_amount')
        self.game_state = "active"
        self._set_death_pumps()

    def pump_balloon(self):
        if self.game_state != "active" or self.is_pumping or self.end:
            return
        self.is_pumping = True
        self.pump_start_time = pygame.time.get_ticks()
        self.current_pumps += 1
        self.multiplier = self._calculate_multiplier(self.current_pumps)
        if self.current_pumps >= self.death_pump_index + 1:
            self.end = True

    def cashout(self):
        if self.is_pumping or self.end:
            return
        winnings = self.current_bet * self.multiplier
        self.current_win_amount = winnings
        self.update_balance(winnings)
        self._end_game(won=True)

    def _end_game(self, won=False):
        self.game_state = "won" if won else "lost"
        self.is_pumping = False
        self.result_box_start_time = pygame.time.get_ticks() if won else 0
        self.is_game_ended = True
        if won:
            self.ui_manager.show_win_box(f"{self.multiplier:.2f}x", self.current_win_amount)
        if not won:
            # Start shake animation
            self.shake_active = True
            self.shake_start = pygame.time.get_ticks()
            particles = [
                Particle(
                    self.balloon_center_x, self.balloon_center_y, self.balloon_color,
                    size=random.randint(4, 8), speed=random.uniform(3, 5),
                    angle=random.uniform(0, math.pi * 2), lifetime=random.uniform(40, 80), gravity=0.1
                ) for _ in range(12)
            ]
            self.particles.extend(particles)
        for i, box in enumerate(self.multiplier_boxes):
            box["is_active"] = (i == self.current_pumps - 1)

    def handle_event(self, event, mouse_pos):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 4 and self.game_state != "active":  # Scroll up
            self.box_scroll_x += 100
            self.box_target_scroll_x = self.box_scroll_x
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 5 and self.game_state != "active":  # Scroll down
            self.box_scroll_x -= 100
            self.box_target_scroll_x = self.box_scroll_x

    def _set_difficulty(self, new_difficulty):
        self.difficulty = new_difficulty
        self.growth_per_click = self._calculate_growth_per_click()
        for btn_key in ["easy", "medium", "hard", "expert"]:
            self.ui_manager.set_button_color(btn_key, "green" if btn_key == new_difficulty.lower() else "tile_dark")
        self._reset_game_state()
        self.multiplier_boxes = self._initialize_multiplierBoxes()
        self.box_scroll_x = self.sidebar_width + 60
        self.box_target_scroll_x = self.box_scroll_x

    def update(self, dt, mouse_pos):
        current_time = pygame.time.get_ticks()

        if self.is_pumping:
            elapsed = current_time - self.pump_start_time
            self.pump_progress = min(elapsed / self.pump_duration_ms, 1.0)
            easement = self._ease_out_back(self.pump_progress)
            self.balloon_growth = easement * self.growth_per_click
            self.pump_handle_offset = -10 * math.sin(easement * math.pi)
            if self.pump_progress >= 1.0:
                self.is_pumping = False
                self.balloon_size += self.growth_per_click
                self.balloon_growth = 0
                self.pump_handle_offset = 0
                idx = min(self.current_pumps - 1, len(self.multiplier_boxes) - 1)
                for i, box in enumerate(self.multiplier_boxes):
                    box["is_active"] = (i == idx)
                if self.game_state == "active":
                    self.box_target_scroll_x = self.sidebar_width + 60 - idx * (self.box_width + self.box_spacing)
                if self.current_pumps == self.max_clicks[self.difficulty]:
                    self.cashout()
            elif self.pump_progress >= 0.2 and self.end:
                self._end_game(won=False)
                self.is_balloon_popped = True

        # Update shake animation
        if self.shake_active:
            elapsed = current_time - self.shake_start
            progress = min(elapsed / self.shake_duration, 1.0)
            if progress >= 1.0:
                self.shake_active = False

        self.box_scroll_x += (self.box_target_scroll_x - self.box_scroll_x) * dt * 10

        for particle in self.particles[:]:
            particle.update()
            if particle.life <= 0:
                self.particles.remove(particle)

        # Update button states
        if 'bet_pump' in self.ui_manager.values:
            self.ui_manager.values['bet_pump'].disabled = self.is_pumping
        if 'cashout' in self.ui_manager.values:
            self.ui_manager.values['cashout'].text = f"Cashout {self.multiplier:.2f}x"
            self.ui_manager.values['cashout'].disabled = self.is_pumping or self.current_pumps == 0

        self.ui_manager.update(dt, mouse_pos)

    def _ease_out_back(self, x, s=1.90158):
        x -= 1
        return (x * x * ((s + 1) * x + s) + 1)

    def draw(self):
        self.screen.fill(self.colors["dark_bg"])

        # Calculate shake offset for balloon pop
        shake_offset = (0, 0)
        if self.shake_active:
            elapsed = pygame.time.get_ticks() - self.shake_start
            progress = min(elapsed / self.shake_duration, 1.0)
            intensity = self.shake_intensity * (1.0 - progress)
            shake_offset = (
                random.randint(-int(intensity), int(intensity)),
                random.randint(-int(intensity), int(intensity))
            )

        self._draw_pump(shake_offset)
        self._draw_balloon(shake_offset)
        self._draw_multiplier_boxes(shake_offset)
        self.ui_manager.draw(self.screen)

        for particle in self.particles:
            particle.draw(self.screen)

    def _draw_multiplier_boxes(self, shake_offset=(0, 0)):
        max_boxes_visible = (self.width - self.sidebar_width) / (self.box_width + self.box_spacing)
        scroll_limit = self.sidebar_width + 60 - (self.box_width + self.box_spacing) * (self.max_clicks[self.difficulty] - max_boxes_visible) - 120
        self.box_scroll_x = min(self.sidebar_width + 60, max(scroll_limit, self.box_scroll_x))
        for i, box in enumerate(self.multiplier_boxes):
            x = self.box_scroll_x + i * (self.box_width + self.box_spacing) + shake_offset[0]
            y = self.box_start_y + shake_offset[1]
            color = self.colors["tile_dark"]
            if i == self.death_pump_index and self.is_game_ended:
                color = self.colors["red"]
            elif box["is_active"]:
                color = self.colors["green"] if i < self.death_pump_index or self.game_state == "won" else self.colors["red"]
            rect = pygame.Rect(x, y, self.box_width, self.box_height)
            pygame.draw.rect(self.screen, color, rect, border_radius=6)
            pygame.draw.rect(self.screen, self.colors["hover"], rect, 2, border_radius=6)
            text_surf = self.fonts["small"].render(f"{box['multiplier']:.2f}x", True, self.colors["white"])
            self.screen.blit(text_surf, text_surf.get_rect(center=rect.center))
            box["rect"] = rect

    def _draw_pump(self, shake_offset=(0, 0)):
        center_x = (self.width + self.sidebar_width) // 2 + shake_offset[0]
        platform_x = self.sidebar_width + 20 + shake_offset[0]
        platform_y = self.pump_base_y - self.pump_platform_height / 2 + shake_offset[1]
        platform_width = self.width - self.sidebar_width - 40
        pygame.draw.rect(self.screen, self.colors["sidebar"],
                         (platform_x, platform_y, platform_width, self.pump_platform_height), border_radius=20)

        left_rect_width = 380
        left_rect_height = 280
        left_rect_x = platform_x
        left_rect_y = platform_y - left_rect_height / 2.5
        pygame.draw.rect(self.screen, self.colors["sidebar"],
                         (left_rect_x, left_rect_y, left_rect_width, left_rect_height), border_radius=100)

        center_rect_width = 160
        center_rect_height = 280
        center_rect_x = center_x - center_rect_width / 2
        center_rect_y = platform_y - center_rect_height / 2.5
        center_rect = pygame.Rect(center_rect_x, center_rect_y, center_rect_width, center_rect_height)
        pygame.draw.rect(self.screen, self.colors["sidebar"], center_rect, border_radius=40)

        extra = 100
        connecting_rect_width = center_rect_x - (left_rect_x + left_rect_width) + extra
        connecting_rect_height = 110
        connecting_rect_x = left_rect_x + left_rect_width - extra / 2
        connecting_rect_y = platform_y - connecting_rect_height / 2.5
        pygame.draw.rect(self.screen, self.colors["sidebar"],
                         (connecting_rect_x, connecting_rect_y, connecting_rect_width, connecting_rect_height), border_radius=40)

        difficulty_order = ["Easy", "Medium", "Hard", "Expert"]
        dot_spacing = left_rect_width // self.difficulty_dot_spacing_factor
        for i, diff in enumerate(difficulty_order):
            dot_x = (left_rect_x + left_rect_width / 2 - dot_spacing * 2 - self.difficulty_dot_radius * 2) + dot_spacing * (i + 1)
            dot_y = left_rect_y + left_rect_height / 4.5
            dot_color = self.balloon_color if diff == self.difficulty else self.colors["dark_bg"]
            pygame.draw.circle(self.screen, dot_color, (dot_x, dot_y), self.difficulty_dot_radius)

        pygame.draw.line(self.screen, self.colors["sidebar"], center_rect.midtop,
                         (center_rect.centerx, center_rect.top - 50 + shake_offset[1]), 30)

    def _draw_balloon(self, shake_offset=(0, 0)):
        size = self.balloon_size + self.balloon_growth
        balloon_width = int(size * 0.9)
        balloon_height = int(size * 1.0)
        balloon_top_y = self.pump_base_y - balloon_height - self.pump_tube_offset + shake_offset[1]
        self.balloon_center_y = balloon_top_y + balloon_height // 2

        knot_size = 20
        knot_color = tuple(max(0, c - 50) for c in self.balloon_color)
        knot_rect = pygame.Rect(self.balloon_center_x - knot_size + shake_offset[0],
                                self.pump_base_y - knot_size - self.pump_tube_offset + 10 + shake_offset[1],
                                knot_size * 2, knot_size)
        pygame.draw.ellipse(self.screen, knot_color, knot_rect)

        if not self.is_balloon_popped:
            balloon_rect = pygame.Rect(self.balloon_center_x - balloon_width // 2 + shake_offset[0],
                                      balloon_top_y, balloon_width, balloon_height)
            pygame.draw.ellipse(self.screen, self.balloon_color, balloon_rect)

        if self.current_pumps > 0 and (self.game_state == "active" or ((self.game_state != "active") and self.is_balloon_popped)):
            color = (255, 255, 255) if self.game_state == "active" else self.colors["red"]
            text_surf = self.fonts["large"].render(f"{self.multiplier:.2f}X", True, color)
            text_rect = text_surf.get_rect(center=(self.balloon_center_x + shake_offset[0], self.balloon_center_y))
            self.screen.blit(text_surf, text_rect)