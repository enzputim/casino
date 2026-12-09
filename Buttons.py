import pygame
import math
from UIComponents import UIComponent

class Button(UIComponent):
    def __init__(self, x, y, width, height, text, color_key, game, behaviors=None, callback=None, centered = False, text_color_key="white"):
        super().__init__(game, behaviors)
        x = (x - width/2) if centered else x
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.color_key = color_key
        self.color = game.colors[color_key]
        self.is_hovered = False
        self.text_color = game.colors[text_color_key]
        self.scale = 1.0
        self.clicked = False
        self.disabled = False
        self.font = pygame.font.SysFont('Arial', 20, bold=True)
        self.callback = callback

    def set_position(self, x, y):
        self.rect.x = x
        self.rect.y = y

    def draw(self, surface):
        if not self.is_visible:
            return
        base_color = self.game.colors['disabled'] if self.disabled or not self.is_interactive else self.color
        color = tuple(min(c + 30, 255) for c in base_color) if self.is_hovered and not self.disabled and self.is_interactive else base_color
        scaled_rect = self._get_scaled_rect()
        if self.is_hovered and not self.disabled and self.is_interactive:
            shadow_rect = scaled_rect.move(0, 4)
            shadow = pygame.Surface(shadow_rect.size, pygame.SRCALPHA)
            pygame.draw.rect(shadow, (*self.game.colors['very_dark_gray'], 100),
                             shadow.get_rect(), border_radius=10)
            surface.blit(shadow, shadow_rect.topleft)
        pygame.draw.rect(surface, color, scaled_rect, border_radius=10)
        border_color = tuple(min(c + 24, 255) for c in color)
        pygame.draw.rect(surface, border_color, scaled_rect, 1, border_radius=10)

        text_color = (100, 100, 110) if self.disabled or not self.is_interactive else self.text_color
        text_surf = self.font.render(self.text, True, text_color)
        surface.blit(text_surf, text_surf.get_rect(center=scaled_rect.center))

    def _get_scaled_rect(self):
        scaled_width = int(self.rect.width * self.scale)
        scaled_height = int(self.rect.height * self.scale)
        return pygame.Rect(
            self.rect.centerx - scaled_width // 2,
            self.rect.centery - scaled_height // 2,
            scaled_width,
            scaled_height
        )

    def update(self, dt, mouse_pos):
        if not self.is_visible or not self.is_interactive:
            self.scale = 1
            self.is_hovered = False
            return
        self.is_hovered = self.rect.collidepoint(mouse_pos) and not self.disabled
        if self.clicked:
            self.scale = min(self.scale + 5 * dt, 1.0)
            if self.scale >= 1.0:
                self.clicked = False
        self.scale = min(self.scale + 2 * dt, 1.05) if self.is_hovered else max(self.scale - 2 * dt, 1.0)

    def handle_event(self, event, mouse_pos):
        if not self.is_visible or not self.is_interactive or self.disabled or event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return False
        if self.rect.collidepoint(mouse_pos):
            self.clicked = True
            self.scale = 0.9
            if self.callback:
                self.callback()
            return True
        return False

class ValueButton(UIComponent):
    def __init__(self, x, y, width, height, game, initial_value=1.0, dynamic_max_func=None, limits=(0.01, float("inf")), label="", sign=("$", "before"), behaviors=None, callback=None, integrals=False, has_multiplier=True, centered = False, dynamic_limiting = True):
        super().__init__(game, behaviors)
        if centered:
            x -= width /2
        self.rect = pygame.Rect(x, y, width, height)
        self.current_value = initial_value
        self.input_active = False
        self.input_text = ""
        self.input_cursor_visible = True
        self.cursor_timer = 0
        self.sign = sign
        self.label = label
        self.callback = callback
        self.limits = limits
        self.dynamic_max_func = dynamic_max_func
        self.integrals = integrals
        self.has_multiplier = has_multiplier
        self.font = pygame.font.SysFont('Arial', 20, bold=True)
        self.dynamic_limiting = dynamic_limiting

        btn_width = 48
        btn_height = height
        if self.has_multiplier:
            self.btn_double = Button(
                x + width - btn_width, y, btn_width, btn_height, "2×",
                'tile_dark', game, behaviors, lambda: self.update_value(min(self.current_value * 2, self.get_max_value()))
            )
            self.btn_half = Button(
                x, y, btn_width, btn_height, "½×",
                'tile_dark', game, behaviors, lambda: self.update_value(max(self.current_value / 2, self.limits[0]))
            )
        self.input_rect = pygame.Rect(x + btn_width, y, width - 2 * btn_width, height)



    def set_position(self, x, y):
        self.rect.x = x
        self.rect.y = y
        if self.has_multiplier:
            self.btn_double.set_position(x + self.rect.width - 48, y)
            self.btn_half.set_position(x, y)
        self.input_rect.x = x + 48
        self.input_rect.y = y

    def get_max_value(self):
        return self.limits[-1] if not self.dynamic_max_func else min(self.limits[-1], self.dynamic_max_func())

    def update_value(self, new_value):
        self.current_value = max(self.limits[0], min(new_value, self.get_max_value()))
        self.input_text = f"{self.current_value:.2f}"
        if self.callback:
            self.callback(self.current_value)

    def draw(self, surface):
        if not self.is_visible:
            return
        if self.has_multiplier:
            self.btn_double.draw(surface)
            self.btn_half.draw(surface)
        pygame.draw.rect(surface, self.game.colors['tile_dark'], self.input_rect, border_radius=10)
        pygame.draw.rect(surface, self.game.colors['hover'], self.input_rect, 2, border_radius=10)

        text = self.input_text if self.input_active else (f"{int(self.current_value)}" if self.integrals else f"{self.current_value:.2f}")
        if not self.input_active:
            if self.sign[0]:
                text = (text + self.sign[0]) if self.sign[1] == "after" else (self.sign[0] + text)
            if self.has_multiplier:
                text = text
        font_size = 20
        while font_size > 12:
            font = pygame.font.SysFont('Arial', font_size, bold=True)
            text_surf = font.render(text, True, self.game.colors['white'])
            if text_surf.get_width() <= self.input_rect.width - 20:
                break
            font_size -= 2
        text_rect = text_surf.get_rect(center=self.input_rect.center)
        surface.blit(text_surf, text_rect)

        if self.input_active and self.input_cursor_visible and self.is_interactive:
            cursor_x = text_rect.right + 2
            pygame.draw.rect(surface, self.game.colors['white'], (cursor_x, text_rect.y + 5, 2, text_rect.height - 10))

        if self.label:
            label_surf = self.font.render(self.label, True, self.game.colors['gray'])
            label_rect = label_surf.get_rect(center=(self.rect.centerx, self.rect.y - 30))
            surface.blit(label_surf, label_rect)

    def update(self, dt, mouse_pos):
        if not self.is_visible:
            return
        if self.has_multiplier:
            self.btn_double.update(dt, mouse_pos)
            self.btn_half.update(dt, mouse_pos)
        if self.input_active and pygame.time.get_ticks() - self.cursor_timer > 400:
            self.cursor_timer = pygame.time.get_ticks()
            self.input_cursor_visible = not self.input_cursor_visible

        if self.dynamic_limiting:
            self.current_value = max(self.limits[0], min(self.current_value, self.get_max_value()))

    def handle_event(self, event, mouse_pos):
        if not self.is_visible or not self.is_interactive:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.input_rect.collidepoint(mouse_pos):
                self.input_active = True
                self.input_text = ""
                self.cursor_timer = pygame.time.get_ticks()
                return True
            elif self.has_multiplier and (self.btn_double.handle_event(event, mouse_pos) or self.btn_half.handle_event(event, mouse_pos)):
                return True
            else:
                self.finalize_input()
                return False
        elif self.input_active and event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN:
                self.finalize_input()
                return True
            elif event.key == pygame.K_ESCAPE:
                self.input_active = False
                self.input_text = ""
                return False
            elif event.unicode.isdigit() or event.unicode == '.':
                if event.unicode != '.' or '.' not in self.input_text:
                    if len(self.input_text) < 10:
                        self.input_text += event.unicode
                return False
            elif event.key == pygame.K_BACKSPACE:
                self.input_text = self.input_text[:-1]
                return False
        return False

    def finalize_input(self):
        if self.input_active:
            try:
                new_value = float(self.input_text) if self.input_text else 0.0
                self.update_value(new_value)
            except ValueError:
                self.input_text = f"{self.current_value:.2f}"
            self.input_active = False

class MultiplierButton(Button):
    def __init__(self, x, y, width, height, text, multiplier, color_key, game, behaviors=None, callback=None):
        super().__init__(x, y, width, height, text, color_key, game, behaviors, callback)
        self.multiplier = multiplier

    def draw(self, surface):
        super().draw(surface)
        if self.is_visible:
            multiplier_text = f"{self.multiplier:.2f}x"
            text_surf = self.font.render(multiplier_text, True, self.text_color)
            text_rect = text_surf.get_rect(center=(self.rect.centerx, self.rect.centery + 15))
            surface.blit(text_surf, text_rect)

class Slider(UIComponent):
    def __init__(self, x, y, width, height, game, min_value, max_value, initial_value, step=1, label="", behaviors=None, callback=None, integrals=False, centered = False):
        super().__init__(game, behaviors)
        x = (x - width/2) if centered else x
        self.rect = pygame.Rect(x, y, width, height)
        self.min_value = min_value
        self.max_value = max_value
        self.step = step
        self.current_value = max(min_value, min(initial_value, max_value))
        self.callback = callback
        self.label = label
        self.is_dragging = False
        self.handle_radius = height // 2
        self.handle_pos = self._value_to_pos(self.current_value)
        self.font = pygame.font.SysFont('Arial', 20, bold=True)
        self.integrals = integrals
        self.colors = {
            'track': (60, 65, 75),
            'handle': (100, 105, 115),
            'handle_hover': (120, 125, 135),
            'text': game.colors['white']
        }

    def set_position(self, x, y):
        self.rect.x = x
        self.rect.y = y
        self.handle_pos = self._value_to_pos(self.current_value)

    def _value_to_pos(self, value):
        proportion = (value - self.min_value) / (self.max_value - self.min_value)
        track_width = self.rect.width - 2 * self.handle_radius
        return self.rect.x + self.handle_radius + proportion * track_width

    def _pos_to_value(self, pos):
        track_width = self.rect.width - 2 * self.handle_radius
        proportion = (pos - (self.rect.x + self.handle_radius)) / track_width
        raw_value = self.min_value + proportion * (self.max_value - self.min_value)
        steps = round((raw_value - self.min_value) / self.step) if self.integrals else (raw_value - self.min_value) / self.step
        return max(self.min_value, min(self.min_value + steps * self.step, self.max_value))

    def draw(self, surface):
        if not self.is_visible:
            return
        track_rect = pygame.Rect(self.rect.x + self.handle_radius, self.rect.centery - 2, self.rect.width - 2 * self.handle_radius, 4)
        pygame.draw.rect(surface, self.colors['track'], track_rect, border_radius=2)
        handle_color = self.colors['handle_hover'] if (self.is_dragging or self.rect.collidepoint(pygame.mouse.get_pos())) and self.is_interactive else self.colors['handle']
        pygame.draw.circle(surface, handle_color, (int(self.handle_pos), self.rect.centery), self.handle_radius)
        pygame.draw.circle(surface, self.game.colors['hover'], (int(self.handle_pos), self.rect.centery), self.handle_radius, 2)
        if self.label:
            label_surf = self.font.render(self.label, True, self.game.colors['gray'])
            label_rect = label_surf.get_rect(center=(self.rect.centerx, self.rect.y - 30))
            surface.blit(label_surf, label_rect)
        value_surf = self.font.render(str(int(self.current_value)), True, self.colors['text'])
        value_rect = value_surf.get_rect(center=(self.handle_pos, self.rect.y + self.rect.height + 15))
        surface.blit(value_surf, value_rect)

    def update(self, dt, mouse_pos):
        if not self.is_visible or not self.is_interactive:
            return
        if self.is_dragging:
            self.handle_pos = max(self.rect.x + self.handle_radius, min(mouse_pos[0], self.rect.x + self.rect.width - self.handle_radius))
            new_value = self._pos_to_value(self.handle_pos)
            if new_value != self.current_value:
                self.current_value = new_value
                if self.callback:
                    self.callback(self.current_value)

    def handle_event(self, event, mouse_pos):
        if not self.is_visible or not self.is_interactive:
            return False
        handle_rect = pygame.Rect(self.handle_pos - self.handle_radius, self.rect.centery - self.handle_radius, self.handle_radius * 2, self.handle_radius * 2)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if handle_rect.collidepoint(mouse_pos):
                self.is_dragging = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.is_dragging = False
            return False
        elif event.type == pygame.MOUSEMOTION and self.is_dragging:
            self.handle_pos = max(self.rect.x + self.handle_radius, min(mouse_pos[0], self.rect.x + self.rect.width - self.handle_radius))
            new_value = self._pos_to_value(self.handle_pos)
            if new_value != self.current_value:
                self.current_value = new_value
                if self.callback:
                    self.callback(self.current_value)
            return True
        return False


