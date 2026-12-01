import pygame
import math
from Particles import ParticleSystem

class UIComponent:
    def __init__(self, game, behaviors=None):
        self.game = game
        self.behaviors = behaviors or {}
        self.is_visible = True
        self.is_interactive = True

    def update_behavior(self, game_state):
        visibility = self.behaviors.get(f"{game_state}_visibility", "visible")
        interactivity = self.behaviors.get(f"{game_state}_interactivity", "enabled")
        # Use dynamic_visibility if set, otherwise fall back to behavior-based visibility
        self.is_visible = self.dynamic_visibility if hasattr(self, 'dynamic_visibility') else (
                    visibility == "visible")
        self.is_interactive = interactivity == "enabled"

    def draw(self, surface):
        pass

    def update(self, dt, mouse_pos):
        pass

    def handle_event(self, event, mouse_pos):
        return False

class TextLabel(UIComponent):
    def __init__(self, x, y, game, text_callback, font_key='small', color_key='white', centered=True, behaviors=None):
        super().__init__(game, behaviors)
        self.x = x
        self.y = y
        self.text_callback = text_callback
        self.font_key = font_key
        self.color_key = color_key
        self.centered = centered

    def set_position(self, x, y):
        self.x = x
        self.y = y

    def draw(self, surface):
        if not self.is_visible:
            return
        text = self.text_callback()
        self.game.draw_text(text, self.font_key, self.game.colors[self.color_key], self.x, self.y, self.centered)


class WinBox(UIComponent):
    def __init__(self, game, behaviors=None):
        super().__init__(game, behaviors)
        self.pulse_timer = 0
        self.win_box_scale = 0
        self.win_box_alpha = 0
        self.text_scale = 0  # Initialize text scale
        self.game_over_timer = 0
        self.reset_delay = 0
        self.current_message = ""
        self.current_amount = 0
        self.center_x = game.sidebar_width + (game.width - game.sidebar_width) // 2
        self.center_y = game.height // 2
        self.out = 100
        self.ending = False
        self.elapsed = 0  # Initialize elapsed

    def stop(self):
        if self.win_box_alpha > 0 and self.win_box_scale > 0:
            current_time = pygame.time.get_ticks()
            elapsed = current_time - self.game_over_timer
            if elapsed < self.reset_delay:
                self.game_over_timer -= self.reset_delay - elapsed

    def show(self, message, amount, delay=2500):
        self.current_message = message
        self.current_amount = amount
        self.game_over_timer = pygame.time.get_ticks()
        self.win_box_scale = 0  # Start from 0 for scale-up
        self.win_box_alpha = 0
        self.text_scale = 0  # Reset text scale
        self.reset_delay = delay - self.out
        self.ending = False
        self.elapsed = 0
        center_x = self.center_x
        center_y = self.center_y
        #self.game.particles.extend(ParticleSystem.create_smoke(center_x, center_y,25, self.game.colors["green"], (5, 6), life = (10, 60), size=(10, 12)))

    def update(self, dt, mouse_pos):
        self.pulse_timer += dt
        current_time = pygame.time.get_ticks()
        self.elapsed = current_time - self.game_over_timer

        if self.elapsed < 300:  # Box growth phase (300ms)
            progress = min(self.elapsed / 300, 1)
            # Ease-out-back with pronounced overshoot (~1.3x)
            c1 = 2.594
            c3 = c1 + 1
            eased_progress = 1 + c3 * (progress - 1) ** 3 + c1 * (progress - 1) ** 2
            self.win_box_scale = eased_progress
            self.win_box_alpha = min(progress * 255, 255)
        elif self.reset_delay + self.out > self.elapsed > self.reset_delay:  # Scale-down phase
            self.ending = True
            progress = (self.elapsed - self.reset_delay) / self.out
            # Ease-in quadratic for smoother fade-out
            eased_progress = progress ** 2
            self.win_box_scale = 1 - eased_progress
            self.win_box_alpha = 255 - 255 * eased_progress
            self.text_scale = 1 - eased_progress  # Text scales down with box
        elif self.elapsed > self.reset_delay + self.out:  # Reset
            self.win_box_scale = 0
            self.win_box_alpha = 0
            self.text_scale = 0
            self.ending = False

        # Text growth phase (starts at 300ms, lasts 200ms)
        if 300 <= self.elapsed < 500:
            text_progress = min((self.elapsed - 300) / 200, 1)
            # Ease-out-back for text overshoot (~1.2x)
            c1 = 1.70158  # Standard back ease for slightly less overshoot than box
            c3 = c1 + 1
            eased_text_progress = 1 + c3 * (text_progress - 1) ** 3 + c1 * (text_progress - 1) ** 2
            self.text_scale = eased_text_progress

    def draw(self, surface):
        if self.win_box_alpha > 0 and self.win_box_scale > 0:
            box_width, box_height = 340, 190
            scaled_width = int(box_width * self.win_box_scale)
            scaled_height = int(box_height * self.win_box_scale)
            box_surface = pygame.Surface((box_width, box_height), pygame.SRCALPHA)
            pygame.draw.rect(box_surface, (*self.game.colors['tile_dark'], int(self.win_box_alpha)),
                           (0, 0, box_width, box_height), border_radius=18)
            border_color = tuple(min(255, c + 25) for c in self.game.colors['green'])
            pygame.draw.rect(box_surface, (*border_color, int(self.win_box_alpha)),
                           (0, 0, box_width, box_height), 2, border_radius=18)
            pygame.draw.rect(box_surface, (*self.game.colors['green'], int(self.win_box_alpha)),
                           (24, 0, box_width - 48, 4), border_radius=2)
            line_y = 112
            padding_x = 28
            pygame.draw.line(box_surface, (*self.game.colors["tile_light"], int(self.win_box_alpha)),
                           (padding_x, line_y), (box_width - padding_x, line_y), 1)
            scaled_surface = pygame.transform.scale(box_surface, (scaled_width, scaled_height))
            surface.blit(scaled_surface, (self.center_x - scaled_surface.get_width() // 2,
                                       self.center_y - scaled_surface.get_height() // 2))
            if not self.ending or self.elapsed > self.reset_delay:
                if self.text_scale > 0:
                    header = self.game.fonts['very_small'].render(
                        "ROUND RESULT", True, self.game.colors['gray']
                    )
                    header.set_alpha(int(self.win_box_alpha))
                    surface.blit(header, header.get_rect(center=(self.center_x, self.center_y - 72)))

                    pulse_color = tuple(
                        int(min(255, max(0, c + 10 * math.sin(self.pulse_timer * 2))))
                        for c in self.game.colors['green']
                    )
                    message_surface = self.game.fonts['medium'].render(self.current_message, True, pulse_color)
                    scaled_message = pygame.transform.scale(
                        message_surface,
                        (max(1, int(message_surface.get_width() * self.text_scale)),
                         max(1, int(message_surface.get_height() * self.text_scale)))
                    )
                    scaled_message.set_alpha(int(self.win_box_alpha))
                    surface.blit(scaled_message,
                                 scaled_message.get_rect(center=(self.center_x, self.center_y - 25)))

                    amount_surface = self.game.fonts['small'].render(
                        f"+${self.current_amount:,.2f}", True, self.game.colors['white']
                    )
                    scaled_amount = pygame.transform.scale(
                        amount_surface,
                        (max(1, int(amount_surface.get_width() * self.text_scale)),
                         max(1, int(amount_surface.get_height() * self.text_scale)))
                    )
                    scaled_amount.set_alpha(int(self.win_box_alpha))
                    surface.blit(scaled_amount,
                                 scaled_amount.get_rect(center=(self.center_x, self.center_y + 52)))
