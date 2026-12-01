import pygame
import random
import math
from Game import Game
from CONSTANTS import get_return_ratio
from Particles import ParticleSystem
from Tiles import GameTile

class Mines(Game):
    name = "Mines"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.grid_size = 5
        self.tile_spacing = 10
        self.mines_count = 3
        self.revealed_tiles = set()
        self.clicked_tiles = set()
        self.mines_positions = set()
        self.cashout_multiplier = 1.0
        self.show_game_over = False
        self.pending_reveals = {}
        self.hit_mine = False
        self.grid_shake_offset = (0, 0)
        self.shake_intensity = 0
        self.shake_timer = 0
        self.current_win_amount = 0
        self.reset_timer = 0
        self.pending_reset = False
        self.RESET_DELAY = 2500
        self.update_grid_size()
        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def configure_ui(self):
        """Configure UI components using UIManager."""
        self.ui_manager.add_bet_amount(
            initial_value=1.0,
            dynamic_max_func=self.get_balance,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        self.ui_manager.add_slider(
            key="mines_count",
            min_value=1,
            max_value=self.grid_size * self.grid_size - 1,
            initial_value=3,
            step=1,
            label="Mines Count",
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            },
            callback=lambda value: setattr(self, "mines_count", value)
        )

        self.ui_manager.add_bet_button(
            text="Bet",
            callback=self.start_game,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        self.ui_manager.add_active_button(
            key="cashout",
            text="Cashout 1.0x",
            color_key="gold",
            width=340,
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            },
            callback=lambda: self.end_game(True)
        )

        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Bet: ${self.ui_manager.get_value('bet_amount'):.2f}",
            font_key='small',
            color_key='white',
            behaviors={"idle_visibility": "hidden"}
        )

        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Mines: {self.mines_count}",
            font_key='small',
            color_key='white',
            behaviors={"idle_visibility": "hidden"}
        )

        self.ui_manager.add_win_box(
            behaviors={"idle_visibility": "hidden", "active_visibility": "hidden"}
        )

    def update_grid_size(self):
        scale_factor = 0.85
        available_width = self.width - self.sidebar_width - 40
        available_height = self.height - 50
        total_spacing = (self.grid_size - 1) * self.tile_spacing
        self.tile_size = min(
            (available_width - total_spacing) // self.grid_size,
            (available_height - total_spacing) // self.grid_size
        ) * scale_factor
        grid_width = self.grid_size * (self.tile_size + self.tile_spacing) - self.tile_spacing
        grid_height = self.grid_size * (self.tile_size + self.tile_spacing) - self.tile_spacing
        self.grid_offset_x = self.sidebar_width + ((self.width - self.sidebar_width) - grid_width) // 2 - 15
        self.grid_offset_y = (self.height - grid_height) // 2 - 20
        self.tiles = [[None for _ in range(self.grid_size)] for _ in range(self.grid_size)]
        self.init_tiles()

    def init_tiles(self):
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                x = col * (self.tile_size + self.tile_spacing)
                y = row * (self.tile_size + self.tile_spacing)
                self.tiles[row][col] = GameTile(
                    x, y, self.tile_size, self.tile_size, 16, self.colors,
                    is_safe=True, reveal_duration=200, size_mult=0.05, hover_target=1.07
                )
                self.tiles[row][col].screen_rect = pygame.Rect(
                    self.grid_offset_x + x,
                    self.grid_offset_y + y,
                    self.tile_size,
                    self.tile_size
                )

    def reset_game(self):
        self.revealed_tiles.clear()
        self.update_grid_size()
        self.clicked_tiles.clear()
        self.mines_positions.clear()
        self.cashout_multiplier = 1.0
        self.ui_manager.values['cashout'].text = f"Cashout {self.cashout_multiplier:.2f}x"
        self.show_game_over = False
        self.pending_reveals.clear()
        self.hit_mine = False
        self.ui_manager.stop_win_box()
        self.particles.clear()
        self.current_win_amount = 0
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                self.tiles[row][col].is_safe = True
                self.tiles[row][col].is_revealed = False
                self.tiles[row][col].is_revealing = False
                self.tiles[row][col].reset_animation()
        self.pending_reset = False
        self.ui_manager.values['cashout'].disabled = True  # Disable cashout at start

    def start_game(self):
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state == "active" or self.mines_count >= self.grid_size * self.grid_size:
            return
        self.reset_game()
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.game_state = "active"
        self.game_active = True
        self.mines_positions = set(random.sample([(r, c) for r in range(self.grid_size) for c in range(self.grid_size)], self.mines_count))
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                self.tiles[row][col].is_safe = (row, col) not in self.mines_positions
                self.tiles[row][col].is_revealed = False
                self.tiles[row][col].is_revealing = False

    def calculate_multiplier(self):
        safe_tiles = len(self.revealed_tiles - self.mines_positions)
        total = self.grid_size * self.grid_size
        remaining = total - safe_tiles
        prob = (math.factorial(total - self.mines_count) * math.factorial(remaining)) / (
                math.factorial(total) * math.factorial(remaining - self.mines_count))
        return get_return_ratio() / prob if prob else self.cashout_multiplier

    def handle_event(self, event, mouse_pos):
        if self.game_state == "active" and not self.show_game_over:
            for row in range(self.grid_size):
                for col in range(self.grid_size):
                    if self.tiles[row][col].screen_rect.collidepoint(mouse_pos) and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.handle_tile_click(row, col)

    def handle_tile_click(self, row, col):
        pos = (row, col)
        if self.game_state != "active" or pos in self.revealed_tiles or pos in self.pending_reveals or self.hit_mine:
            return
        self.pending_reveals[pos] = {'start_time': pygame.time.get_ticks()}
        self.tiles[row][col].start_reveal(pygame.time.get_ticks())

    def update(self, dt, mouse_pos):
        current_time = pygame.time.get_ticks()

        for pos in list(self.pending_reveals.keys()):
            if current_time - self.pending_reveals[pos]['start_time'] >= self.tiles[pos[0]][pos[1]].reveal_duration:
                self.revealed_tiles.add(pos)
                self.clicked_tiles.add(pos)
                if pos in self.mines_positions:
                    if self.game_state == "active":
                        self.hit_mine = True
                        self.shake_intensity = 12
                        self.shake_timer = current_time
                        tile_x = self.grid_offset_x + pos[1] * (self.tile_size + self.tile_spacing) + self.tile_size // 2
                        tile_y = self.grid_offset_y + pos[0] * (self.tile_size + self.tile_spacing) + self.tile_size // 2
                        self.particles.extend(ParticleSystem.create_smoke(tile_x, tile_y))
                        self.end_game(False)
                else:
                    self.cashout_multiplier = self.calculate_multiplier()
                    self.ui_manager.values['cashout'].text = f"Cashout {self.cashout_multiplier:.2f}x"
                    self.ui_manager.values['cashout'].disabled = len(self.revealed_tiles) == 0 or self.pending_reveals
                    if len(self.revealed_tiles - self.mines_positions) == self.grid_size * self.grid_size - self.mines_count:
                        tile = self.tiles[pos[0]][pos[1]]
                        tile.is_revealed = True
                        self.end_game(True)
                del self.pending_reveals[pos]

        # Handle shake animation
        if self.shake_intensity > 0:
            elapsed = current_time - self.shake_timer
            if elapsed < 300:
                intensity = self.shake_intensity * (1 - (elapsed / 300) ** 2)
                self.grid_shake_offset = (random.uniform(-intensity, intensity), random.uniform(-intensity, intensity))
            else:
                self.shake_intensity = 0
                self.grid_shake_offset = (0, 0)

        # Reset game after delay
        if self.pending_reset and current_time - self.reset_timer >= self.RESET_DELAY:
            self.reset_game()

        # Update tiles
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                can_interact = self.game_state == "active" and not self.tiles[row][
                    col].is_revealed and not self.hit_mine
                self.tiles[row][col].update(dt, mouse_pos, current_time, can_interact)

        # Update particles
        for particle in self.particles[:]:
            particle.update()
            if particle.life <= 0:
                self.particles.remove(particle)

    def end_game(self, won=False):
        self.show_game_over = True
        self.game_active = False
        self.reset_timer = pygame.time.get_ticks()
        self.pending_reset = True
        if won:
            self.current_win_amount = self.ui_manager.get_value('bet_amount') * self.cashout_multiplier
            self.update_balance(self.current_win_amount)
            self.ui_manager.show_win_box(f"{self.cashout_multiplier:.2f}x", self.current_win_amount)
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                self.tiles[row][col].reset_animation()
        for pos in self.mines_positions:
            self.tiles[pos[0]][pos[1]].is_revealed = True
            self.tiles[pos[0]][pos[1]].is_safe = False
        self.game_state = "idle"  # Show UI buttons immediately

    def draw(self):
        self.screen.fill(self.colors['dark_bg'])
        self.draw_grid()
        self.ui_manager.draw(self.screen)
        for particle in self.particles:
            particle.draw(self.screen)

    def draw_grid(self):
        shake_x, shake_y = self.grid_shake_offset
        grid_width = self.grid_size * (self.tile_size + self.tile_spacing) + self.tile_spacing * 4
        grid_height = self.grid_size * (self.tile_size + self.tile_spacing) + self.tile_spacing * 4
        grid_surface = pygame.Surface((grid_width, grid_height), pygame.SRCALPHA)

        for row in range(self.grid_size):
            for col in range(self.grid_size):
                tile = self.tiles[row][col]
                tile_x = col * (self.tile_size + self.tile_spacing) + self.tile_spacing * 2
                tile_y = row * (self.tile_size + self.tile_spacing) + self.tile_spacing * 2
                tile.set_position(tile_x, tile_y)
                tile.draw(grid_surface, self.grid_offset_x + shake_x, self.grid_offset_y + shake_y)

        if self.show_game_over:
            alpha_surface = pygame.Surface(grid_surface.get_size(), pygame.SRCALPHA)
            alpha_surface.fill((255, 255, 255, 100))
            grid_surface.blit(alpha_surface, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        self.screen.blit(grid_surface, (self.grid_offset_x + shake_x, self.grid_offset_y + shake_y))
