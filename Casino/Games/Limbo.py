import pygame
import random
import math
from Game import Game

class Limbo(Game):
    name = "Limbo"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.game_state = "idle"
        self.stats_bar_height = 110

        # Game State
        self.target_multiplier = 2.00
        self.current_multiplier = 1.00
        self.final_multiplier = 1.00
        self.is_multiplier_growing = False
        self.multiplier_start_time = 0
        self.win_animation = False
        self.grow_start_time = 0
        self.current_grow_scale = 1.0
        self.current_win_amount = 0
        self.start_delay = 300  # Delay before animation starts
        self.animation_duration = 400  # Duration of number growth animation
        self.RESET_DELAY = 2500  # Delay for auto-reset after win/loss

        # Animation States
        self.shake_offset = (0, 0)
        self.shake_intensity = 0
        self.shake_timer = 0
        self.multiplier_grow_scale = 1.0
        self.particles = []
        self.current_color = self.colors['white']

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def configure_ui(self):
        """Configure UI components using UIManager."""
        # Reset layouts to ensure clean positioning
        self.ui_manager.reset_layouts()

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

        # Target multiplier input
        self.ui_manager.add_value_button(
            key="target_multiplier",
            label="Target Multiplier",
            initial_value=self.target_multiplier,
            sign=("x", "after"),
            limits=(1.01, 8192),
            has_multiplier=True,
            integrals=False,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Play button
        self.ui_manager.add_bet_button(
            text="Bet",
            callback=self.start_game,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Bet amount label during active state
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

        # Stats bar labels
        self.ui_manager.add_text_label(
            x=self.sidebar_width + 20, y=self.height - 90,
            text_callback=lambda: "Target Multiplier",
            font_key='small',
            color_key='gray',
            centered=False,
            behaviors={}
        )

        self.ui_manager.add_text_label(
            x=self.sidebar_width + 100, y=self.height - 35,
            text_callback=lambda: f"{self.target_multiplier:.2f}x",
            font_key='medium',
            color_key='white',
            centered=True,
            behaviors={}
        )

        self.ui_manager.add_text_label(
            x=self.width - 200, y=self.height - 90,
            text_callback=lambda: "Win Chance",
            font_key='small',
            color_key='gray',
            centered=False,
            behaviors={}
        )

        self.ui_manager.add_text_label(
            x=self.width - 130, y=self.height - 35,
            text_callback=lambda: f"{self.calculate_win_chance():.2f}%",
            font_key='medium',
            color_key='white',
            centered=True,
            behaviors={}
        )

    def calculate_win_chance(self):
        house_edge = 0.01
        return round((1 - house_edge) / self.target_multiplier * 100, 2)

    def generate_multiplier(self):
        house_edge = 0.01
        rand = random.uniform(0, 1)
        value = (1 - house_edge) / rand
        return round(max(1, value), 2)

    def start_game(self):
        if (self.get_balance() < self.ui_manager.get_value('bet_amount') or
                self.game_state == "active" or self.win_animation):
            return
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.game_state = "active"
        self.is_multiplier_growing = True
        self.multiplier_start_time = pygame.time.get_ticks()
        self.current_color = self.colors["white"]
        self.current_multiplier = 1.00
        self.final_multiplier = self.generate_multiplier()
        self.current_win_amount = 0
        self.particles.clear()

    def handle_event(self, event, mouse_pos):
        # UI events are handled by UIManager, only handle custom events if needed
        pass

    def update(self, dt, mouse_pos):
        current_time = pygame.time.get_ticks()
        self.target_multiplier = self.ui_manager.get_value('target_multiplier')

        # Handle multiplier growth
        if self.is_multiplier_growing:
            elapsed_since_start = current_time - self.multiplier_start_time
            if elapsed_since_start >= self.start_delay + self.animation_duration:
                self.is_multiplier_growing = False
                self.current_multiplier = self.final_multiplier
                won = self.current_multiplier >= self.target_multiplier
                self.current_color = self.colors['green'] if won else self.colors['red']
                self.game_state = "won" if won else "lost"
                self.reset_timer = current_time

                if not won:
                    self.shake_intensity = 10
                    self.shake_timer = current_time
                else:
                    self.win_animation = True
                    self.grow_start_time = current_time
                    self.current_win_amount = self.ui_manager.get_value('bet_amount') * self.target_multiplier
                    self.update_balance(self.current_win_amount)

        # Handle screen shake for loss
        if self.shake_intensity > 0:
            elapsed = current_time - self.shake_timer
            if elapsed < 400:
                intensity = self.shake_intensity * (1 - (elapsed / 400) ** 2)
                self.shake_offset = (random.uniform(-intensity, intensity), random.uniform(-intensity, intensity))
            else:
                self.shake_intensity = 0
                self.shake_offset = (0, 0)

        # Handle grow animation for win
        if self.win_animation:
            elapsed = current_time - self.grow_start_time
            progress = min(elapsed / 300, 1.0)
            self.current_grow_scale = 1.0 + 0.2 * math.sin(progress * math.pi)
            if progress >= 1.0:
                self.win_animation = False
                self.current_grow_scale = 1.0

        # Auto-reset after win/loss
        if self.game_state in ["won", "lost"]:
            elapsed = current_time - self.reset_timer
            if elapsed > self.RESET_DELAY:
                self.game_state = "idle"

        # Update particles (empty in original, kept for consistency)
        for particle in self.particles[:]:
            particle.update()
            if particle.life <= 0:
                self.particles.remove(particle)

        # Update play button state
        if 'bet' in self.ui_manager.values:
            self.ui_manager.values['bet'].disabled = self.win_animation

        self.ui_manager.update(dt, mouse_pos)

    def draw(self):
        self.screen.fill(self.colors['dark_bg'])
        self.draw_multiplier()
        self.draw_stats_bar()
        self.ui_manager.draw(self.screen)
        for particle in self.particles:
            particle.draw(self.screen)

    def draw_multiplier(self):
        shake_x, shake_y = self.shake_offset
        max_size = 1000
        multiplier_surface = pygame.Surface((max_size, max_size), pygame.SRCALPHA)
        center_x, center_y = max_size // 2, max_size // 2

        current_time = pygame.time.get_ticks()
        elapsed_since_start = current_time - self.multiplier_start_time

        # During initial delay, show 1.00x
        if elapsed_since_start < self.start_delay:
            display_multiplier = 1.00
        # During animation phase, interpolate from 1.00 to final multiplier
        elif self.is_multiplier_growing:
            animation_progress = min((elapsed_since_start - self.start_delay) / self.animation_duration, 1.0)
            display_multiplier = 1.00 + (self.final_multiplier - 1.00) * animation_progress
        # After animation, show final value
        else:
            display_multiplier = self.current_multiplier

        text = f"{display_multiplier:.2f}x"
        surf = self.fonts['extra_large'].render(text, True, self.current_color)

        # Apply grow animation for wins
        if self.game_state == "won" and self.win_animation:
            scaled_surf = pygame.transform.scale(surf,
                                                 (int(surf.get_width() * self.current_grow_scale),
                                                  int(surf.get_height() * self.current_grow_scale)))
            multiplier_surface.blit(scaled_surf, scaled_surf.get_rect(center=(center_x, center_y)))
        else:
            multiplier_surface.blit(surf, surf.get_rect(center=(center_x, center_y)))

        draw_x = self.sidebar_width + (self.width - self.sidebar_width - max_size) // 2 + shake_x
        draw_y = (self.height - self.stats_bar_height - max_size) // 2 + shake_y
        self.screen.blit(multiplier_surface, (draw_x, draw_y))

    def draw_stats_bar(self):
        pygame.draw.rect(self.screen, self.colors['tile_dark'],
                         (self.sidebar_width, self.height - self.stats_bar_height,
                          self.width - self.sidebar_width, self.stats_bar_height))
