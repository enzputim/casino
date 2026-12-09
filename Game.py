import pygame
from abc import ABC, abstractmethod
from UIManager import UIManager
from CONSTANTS import colors

class Game(ABC):
    icon = None
    name = "Unnamed Game"

    def __init__(self, balance_callback, update_balance):
        self.screen = pygame.display.get_surface()
        self.get_balance = balance_callback
        self.update_balance = update_balance
        self.width = self.screen.get_width()
        self.height = self.screen.get_height()
        self.sidebar_width = 400
        self.current_view = "game"

        # Game state
        self.current_bet = 1.0
        self.game_state = "idle"  # Possible states: idle, active, won, lost
        self.game_active = False  # Kept for backward compatibility
        self.game_over = False    # Kept for backward compatibility

        # UI Setup
        self.fonts = {
            'extra_small' : pygame.font.SysFont('Arial', 12, bold=True),
            'very_small': pygame.font.SysFont('Arial', 15, bold=True),
            'small': pygame.font.SysFont('Arial', 24, bold=True),
            'medium': pygame.font.SysFont('Arial', 36, bold=True),
            'large': pygame.font.SysFont('Arial', 48, bold=True),
            'extra_large': pygame.font.SysFont('Arial', 200, bold=True)
        }

        # Color Palette
        self.colors = colors

        # Particle System
        self.particles = []

        # UI Manager
        self.ui_manager = UIManager(self)
        self.initial_delay_timer = 0
        self.initial_delay_time = 0.05

        self.initial_delay = False

    def configure_ui(self):
        """Override in child classes to define UI components and behaviors."""
        pass

    def set_initial_delay(self):
        self.ui_manager.sync_balance_display()
        self.initial_delay = True

    def run_frame(self, events, dt, mouse_pos):
        """Process one frame of the game, returns False to exit to menu"""
        if not self.initial_delay:
            for event in events:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    return False
                self.ui_manager.handle_event(event, mouse_pos)
                self.handle_event(event, mouse_pos)
        else:
            self.initial_delay = False

        self.update(dt, mouse_pos)
        self.ui_manager.update(dt, mouse_pos)
        self.draw()
        return True

    @abstractmethod
    def handle_event(self, event, mouse_pos):
        """Handle individual events"""
        pass

    @abstractmethod
    def update(self, dt, mouse_pos):
        """Update game state"""
        pass

    @abstractmethod
    def draw(self):
        """Render game elements"""
        pass

    def draw_text(self, text, font_key, color, x, y, centered=False):
        """Utility method for drawing text"""
        surf = self.fonts[font_key].render(text, True, color)
        rect = surf.get_rect(center=(x, y)) if centered else surf.get_rect(topleft=(x, y))
        shadow = self.fonts[font_key].render(text, True, self.colors['dark_bg'])
        self.screen.blit(shadow, rect.move(1, 1))
        self.screen.blit(surf, rect)

    def create_icon(self, size=200):
        """Generate default game icon"""
        icon = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.rect(icon, self.colors["sidebar"], (0, 0, size, size), border_radius=15)
        pygame.draw.rect(icon, self.colors["very_dark_gray"], (0, 0, size, size), 3, border_radius=15)

        font = pygame.font.SysFont('Arial', size // 2, bold=True)
        text = font.render(self.name[0], True, self.colors["gray"])
        icon.blit(text, text.get_rect(center=(size // 2, size // 2)))
        return icon