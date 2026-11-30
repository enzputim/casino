import pygame
import math

class Tile:
    def __init__(self, x, y, width, height, border_radius, colors, hover_target):
        self.rect = pygame.Rect(x, y, width, height)
        self.screen_rect = pygame.Rect(x, y, width, height)
        self.border_radius = border_radius
        self.colors = colors
        self.base_color = self.colors['tile_dark']
        self.hover_scale = 1.0
        self.hover_target = hover_target
        self.hover_speed = 20.0
        self.is_hovered = False
        self.alpha = 255
        self.base_alpha = 255

    def update(self, dt, mouse_pos, can_interact=False):
        self.is_hovered = can_interact and self.screen_rect.collidepoint(mouse_pos)
        target_scale = self.hover_target if self.is_hovered else 1.0
        blend = 1 - math.exp(-self.hover_speed * dt)
        self.hover_scale += (target_scale - self.hover_scale) * blend

    def draw(self, surface, offset_x=0, offset_y=0):
        scaled_width = int(self.rect.width * self.hover_scale)
        scaled_height = int(self.rect.height * self.hover_scale)
        offset_x_local = self.rect.x + (self.rect.width - scaled_width) // 2
        offset_y_local = self.rect.y + (self.rect.height - scaled_height) // 2
        scaled_rect = pygame.Rect(offset_x_local, offset_y_local, scaled_width, scaled_height)

        pygame.draw.rect(surface, self.base_color, scaled_rect, border_radius=self.border_radius)
        pygame.draw.rect(surface, self.colors['hover'], scaled_rect, 2, border_radius=self.border_radius)

        self.screen_rect.x = offset_x + offset_x_local
        self.screen_rect.y = offset_y + offset_y_local
        self.screen_rect.width = scaled_width
        self.screen_rect.height = scaled_height

    def set_position(self, x, y):
        self.rect.x = x
        self.rect.y = y
        self.screen_rect.x = x
        self.screen_rect.y = y

    def set_size(self, width, height):
        self.rect.width = width
        self.rect.height = height
        self.screen_rect.width = width
        self.screen_rect.height = height

    def reset_animation(self):
        self.hover_scale = 1.0
        self.is_hovered = False

class GameTile(Tile):
    def __init__(self, x, y, width, height, border_radius, colors, is_safe=True, reveal_duration=300, size_mult=0.05, hover_target=1.1):
        super().__init__(x, y, width, height, border_radius, colors, hover_target=hover_target)
        self.is_safe = is_safe
        self.is_revealed = False
        self.is_revealing = False
        self.reveal_start_time = 0
        self.reveal_duration = reveal_duration
        self.reveal_scale = 1.0
        self.reveal_start_scale = 1.0
        self.size_multi = size_mult
        self.highlighted = False

    def start_reveal(self, current_time):
        if not self.is_revealing and not self.is_revealed:
            self.is_revealing = True
            self.reveal_start_time = current_time
            self.reveal_start_scale = self.hover_scale
            self.hover_scale = 1.0
            self.is_hovered = False

    def update(self, dt, mouse_pos, current_time, can_interact=False):

        if self.is_revealing:
            elapsed = current_time - self.reveal_start_time
            progress = min(elapsed / self.reveal_duration, 1.0)
            eased_progress = progress * progress * (3 - 2 * progress)
            start_scale = self.reveal_start_scale + (1.0 - self.reveal_start_scale) * eased_progress
            self.reveal_scale = start_scale + self.size_multi * math.sin(progress * math.pi)
            if progress >= 1.0:
                self.is_revealing = False
                self.is_revealed = True
                self.reveal_scale = 1.0
                self.hover_scale = 1.0

        if self.is_revealed:
            self.base_color = self.colors['red'] if not self.is_safe else self.colors['green']
            self.base_alpha = 255
        else:
            self.base_color = self.colors['tile_light'] if self.highlighted else self.colors['tile_dark']
            self.base_alpha = 255

        if not self.is_revealing and not self.is_revealed:
            super().update(dt, mouse_pos, can_interact)

    def draw(self, surface, offset_x=0, offset_y=0):
        total_scale = self.reveal_scale if self.is_revealing else self.hover_scale
        scaled_width = int(self.rect.width * total_scale)
        scaled_height = int(self.rect.height * total_scale)
        offset_x_local = self.rect.x + (self.rect.width - scaled_width) // 2
        offset_y_local = self.rect.y + (self.rect.height - scaled_height) // 2
        scaled_rect = pygame.Rect(offset_x_local, offset_y_local, scaled_width, scaled_height)

        alpha = self.alpha
        pygame.draw.rect(surface, (*self.base_color[:3], alpha), scaled_rect, border_radius=self.border_radius)
        pygame.draw.rect(surface, (*self.colors['hover'], alpha), scaled_rect, 2, border_radius=self.border_radius)

        self.screen_rect.x = offset_x + offset_x_local
        self.screen_rect.y = offset_y + offset_y_local
        self.screen_rect.width = scaled_width
        self.screen_rect.height = scaled_height

    def reset_animation(self):
        super().reset_animation()
        self.reveal_scale = 1.0
        self.reveal_start_scale = 1.0
        self.is_revealing = False

class KenoTile(Tile):
    def __init__(self, x, y, width, height, border_radius, colors, number, is_selected=False, is_drawn=False, reveal_duration=200, shrink_mult=0.05, hover_target=1.07):
        super().__init__(x, y, width, height, border_radius, colors, hover_target=hover_target)
        self.number = number
        self.is_selected = is_selected
        self.is_drawn = is_drawn
        self.is_revealed = False
        self.is_revealing = False
        self.reveal_start_time = 0
        self.reveal_duration = reveal_duration
        self.reveal_scale = 1.0
        self.reveal_start_scale = 1.0
        self.shrink_mult = shrink_mult
        self.base_alpha = 255
        self.transition_alpha = 0
        self.fade_alpha = 255  # For fading drawn tiles post-game
        self.drawn_scale = 1.0  # Scale when drawn during gameplay
        self.drawn_alpha = 255  # Opacity when drawn during gameplay
        self.font = pygame.font.SysFont('Arial', int(min(width, height) // 5), bold=True)
        self.drawn_font = pygame.font.SysFont('Arial', int(min(width, height) // 5.5), bold=True)  # Smaller font for drawn tiles
        self.good_tile = False

    def start_reveal(self, current_time):
        if not self.is_revealing and not self.is_revealed:
            self.is_revealing = True
            self.reveal_start_time = current_time
            self.reveal_start_scale = self.hover_scale
            self.hover_scale = 1.0
            self.is_hovered = False
            if self.is_drawn:
                self.drawn_scale = 1.0 - self.shrink_mult
                self.drawn_alpha = 255 if self.is_selected else 60

    def update(self, dt, mouse_pos, current_time, can_interact=False):

        if self.is_revealing:
            elapsed = current_time - self.reveal_start_time
            progress = min(elapsed / self.reveal_duration, 1.0)
            target_scale = self.drawn_scale if self.is_drawn else 1.0
            eased_progress = progress * progress * (3 - 2 * progress)
            self.reveal_scale = self.reveal_start_scale + (target_scale - self.reveal_start_scale) * eased_progress
            if progress >= 1.0:
                self.is_revealing = False
                self.is_revealed = True
                self.reveal_scale = target_scale

        if self.is_revealed and self.is_drawn:
            self.base_color = self.colors['green'] if self.is_selected else self.colors['red']
            self.base_alpha = self.drawn_alpha
        elif self.is_selected:
            self.base_color = self.colors['purple']
            self.base_alpha = 255
        else:
            self.base_color = self.colors['tile_dark']
            self.base_alpha = 255 if can_interact else 140

        super().update(dt, mouse_pos, can_interact)

    def draw(self, surface, offset_x=0, offset_y=0):
        if self.is_revealing:
            total_scale = self.reveal_scale
        elif self.is_drawn:
            total_scale = self.drawn_scale
        else:
            total_scale = self.hover_scale
        scaled_width = int(self.rect.width * total_scale)
        scaled_height = int(self.rect.height * total_scale)
        offset_x_local = self.rect.x + (self.rect.width - scaled_width) // 2
        offset_y_local = self.rect.y + (self.rect.height - scaled_height) // 2
        scaled_rect = pygame.Rect(offset_x_local, offset_y_local, scaled_width, scaled_height)

        alpha = self.base_alpha
        pygame.draw.rect(surface, (*self.base_color[:3], alpha), scaled_rect, border_radius=self.border_radius)
        pygame.draw.rect(surface, (*self.colors['hover'], alpha), scaled_rect, 2, border_radius=self.border_radius)

        self.screen_rect.x = offset_x + offset_x_local
        self.screen_rect.y = offset_y + offset_y_local
        self.screen_rect.width = scaled_width
        self.screen_rect.height = scaled_height

    def reset_animation(self):
        super().reset_animation()
        self.reveal_scale = 1.0
        self.reveal_start_scale = 1.0
        self.is_revealing = False
        self.drawn_scale = 1.0
        self.drawn_alpha = 255