import pygame
import random
import math
from Game import Game
from Particles import ParticleSystem
from Tiles import GameTile
from CONSTANTS import get_return_ratio

class DragonTower(Game):
    name = "Dragon Tower"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.rows = 9
        self.difficulty = "Easy"
        self.tiles_per_row = self.get_tiles_per_row()
        self.tile_spacing = 8
        self.current_row = 0
        self.tile_width = 0
        self.tile_height = 0
        self.grid_offset_x = 0
        self.grid_offset_y = 0

        # Game State
        self.dragon_positions = []
        self.selected_tiles = []
        self.cashout_multiplier = 1.0
        self.show_game_over = False
        self.pending_reveals = {}
        self.hit_dragon = False
        self.current_win_amount = 0
        self.pending_reset = False
        self.RESET_DELAY = 2500

        # Animation States
        self.grid_shake_offset = (0, 0)
        self.shake_intensity = 0
        self.shake_timer = 0

        self.update_grid_size()
        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def get_tiles_per_row(self):
        return {"Easy": 4, "Medium": 3, "Hard": 2}.get(self.difficulty, 4)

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
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Bet button to start the game
        self.ui_manager.add_bet_button(
            text="Bet",
            callback=self.start_game,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Cashout button
        self.ui_manager.add_active_button(
            key="cashout",
            text="Cashout 1.0x",
            color_key="gold",
            width=320,
            callback=lambda: self.end_game(True),
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden",
                "active_visibility": "visible"
            }
        )

        # Difficulty buttons
        difficulties = [
            ("easy", "Easy"),
            ("medium", "Medium"),
            ("hard", "Hard")
        ]

        for key, text in difficulties:
            self.ui_manager.add_difficulty_button(
                key=key,
                text=text,
                color_key="green" if self.difficulty == text else "tile_dark",
                behaviors={
                    "active_visibility": "hidden",
                    "won_visibility": "hidden",
                    "lost_visibility": "hidden"
                },
                callback=lambda x=text: self.set_difficulty(x)
            )

        # Text labels for game info during active state
        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Bet: ${self.ui_manager.get_value('bet_amount'):.2f}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden",
                "active_visibility": "visible"
            }
        )

        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Row: {self.current_row + 1}/{self.rows}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden",
                "active_visibility": "visible"
            }
        )

        # Win box
        self.ui_manager.add_win_box(
            behaviors={
                "idle_visibility": "hidden",
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "hidden"
            }
        )

    def set_difficulty(self, difficulty):
        self.difficulty = difficulty
        self.reset_game()
        self.game_state = "idle"
        for key in ["easy", "medium", "hard"]:
            color_key = "green" if key == difficulty.lower() else "tile_dark"
            self.ui_manager.set_button_color(key, color_key)

    def update_grid_size(self):
        scale_factor = 0.6
        self.tiles_per_row = self.get_tiles_per_row()
        available_width = self.width - self.sidebar_width - 40
        available_height = self.height - 50
        self.tile_width = (available_width - (self.tiles_per_row - 1) * self.tile_spacing) // self.tiles_per_row - 10
        self.tile_height = self.tile_width // 2
        grid_height = self.tile_height * self.rows + (self.rows - 1) * self.tile_spacing
        if grid_height > available_height:
            scale_factor = min(scale_factor, available_height / grid_height * 0.95)
        self.tile_width = int(self.tile_width * scale_factor)
        self.tile_height = int(self.tile_height * scale_factor)
        grid_width = self.tiles_per_row * (self.tile_width + self.tile_spacing) - self.tile_spacing
        grid_height = self.rows * (self.tile_height + self.tile_spacing) - self.tile_spacing
        self.grid_offset_x = self.sidebar_width + ((self.width - self.sidebar_width) - grid_width) // 2 - 15
        self.grid_offset_y = (self.height - grid_height) // 2 - 20
        self.tiles = [[None for _ in range(self.tiles_per_row)] for _ in range(self.rows)]
        self.init_tiles()

    def init_tiles(self):
        for row in range(self.rows):
            for col in range(self.tiles_per_row):
                x = col * (self.tile_width + self.tile_spacing)
                y = (self.rows - 1 - row) * (self.tile_height + self.tile_spacing)
                self.tiles[row][col] = GameTile(
                    x, y, self.tile_width, self.tile_height, 12, self.colors,
                    is_safe=True, size_mult=0.05, reveal_duration=200, hover_target=1.07
                )
                self.tiles[row][col].screen_rect = pygame.Rect(
                    self.grid_offset_x + x,
                    self.grid_offset_y + y,
                    self.tile_width,
                    self.tile_height
                )
                self.tiles[row][col].highlighted = (row == self.current_row and self.game_state == "active")

    def reset_game(self):
        self.show_game_over = False
        self.game_state = "idle"
        self.update_grid_size()
        self.current_row = 0
        self.selected_tiles.clear()
        self.dragon_positions.clear()
        self.cashout_multiplier = 1.0
        self.ui_manager.values['cashout'].text = f"Cashout {self.cashout_multiplier:.2f}x"
        self.particles.clear()
        self.pending_reveals.clear()
        self.hit_dragon = False
        self.current_win_amount = 0
        self.pending_reset = False
        self.ui_manager.values['cashout'].disabled = True
        self.ui_manager.stop_win_box()
        for row in range(self.rows):
            for col in range(self.tiles_per_row):
                self.tiles[row][col].is_revealed = False
                self.tiles[row][col].is_safe = True
                self.tiles[row][col].highlighted = False
                self.tiles[row][col].reset_animation()

    def start_game(self):
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state == "active":
            return
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.reset_game()
        self.game_state = "active"
        self.game_active = True
        self.dragon_positions = [random.randint(0, self.tiles_per_row - 1) for _ in range(self.rows)]
        for row in range(self.rows):
            for col in range(self.tiles_per_row):
                self.tiles[row][col].is_safe = col != self.dragon_positions[row]
                self.tiles[row][col].is_revealed = False
                self.tiles[row][col].is_revealing = False
                self.tiles[row][col].highlighted = (row == self.current_row)

    def calculate_multiplier(self):
        if self.current_row == 0:
            return 1.0
        win_prob = ((self.tiles_per_row - 1) / self.tiles_per_row) ** self.current_row
        return get_return_ratio() / win_prob

    def handle_event(self, event, mouse_pos):
        if self.game_state == "active" and not self.show_game_over:
            for row in range(self.rows):
                for col in range(self.tiles_per_row):
                    if self.tiles[row][col].screen_rect.collidepoint(mouse_pos) and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.handle_tile_click(row, col)

    def handle_tile_click(self, row, col):
        if self.game_state != "active" or row != self.current_row or (row, col) in self.selected_tiles or self.pending_reveals:
            return
        self.pending_reveals[(row, col)] = {'start_time': pygame.time.get_ticks()}
        self.tiles[row][col].start_reveal(pygame.time.get_ticks())

    def update(self, dt, mouse_pos):
        current_time = pygame.time.get_ticks()

        # Process pending reveals
        for pos in list(self.pending_reveals.keys()):
            if current_time - self.pending_reveals[pos]['start_time'] >= self.tiles[pos[0]][pos[1]].reveal_duration:
                row, col = pos
                self.selected_tiles.append(pos)
                if not self.tiles[row][col].is_safe:
                    self.hit_dragon = True
                    self.end_game(False)
                else:
                    self.current_row += 1
                    self.cashout_multiplier = self.calculate_multiplier()
                    self.ui_manager.values['cashout'].text = f"Cashout {self.cashout_multiplier:.2f}x"
                    self.ui_manager.values['cashout'].disabled = len(self.selected_tiles) == 0
                    for r in range(self.rows):
                        for c in range(self.tiles_per_row):
                            self.tiles[r][c].highlighted = (r == self.current_row)
                    if self.current_row >= self.rows:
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
        for row in range(self.rows):
            for col in range(self.tiles_per_row):
                can_interact = self.game_state == "active" and not self.show_game_over and row == self.current_row and not self.tiles[row][col].is_revealed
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
            center_x = self.grid_offset_x + (self.tiles_per_row * (self.tile_width + self.tile_spacing) - self.tile_spacing) // 2
            center_y = self.grid_offset_y + (self.rows * (self.tile_height + self.tile_spacing) - self.tile_spacing) // 2
        else:
            if self.selected_tiles:
                last_tile = self.selected_tiles[-1]
                tile_x = self.grid_offset_x + last_tile[1] * (self.tile_width + self.tile_spacing) + self.tile_width // 2
                tile_y = self.grid_offset_y + (self.rows - 1 - last_tile[0]) * (self.tile_height + self.tile_spacing) + self.tile_height // 2
                self.shake_intensity = 12
                self.shake_timer = pygame.time.get_ticks()
                self.particles.extend(ParticleSystem.create_smoke(tile_x, tile_y, 20, (100, 100, 100)))
            for row in range(self.rows):
                for col in range(self.tiles_per_row):
                    self.tiles[row][col].reset_animation()
        for row in range(self.rows):
            col = self.dragon_positions[row]
            self.tiles[row][col].is_revealed = True
            self.tiles[row][col].is_safe = False
            for c in range(self.tiles_per_row):
                self.tiles[row][c].highlighted = False
        self.game_state = "idle"

    def draw(self):
        self.screen.fill(self.colors['dark_bg'])
        self.draw_grid()
        self.ui_manager.draw(self.screen)
        for particle in self.particles:
            particle.draw(self.screen)

    def draw_grid(self):
        shake_x, shake_y = self.grid_shake_offset
        grid_width = self.tiles_per_row * (self.tile_width + self.tile_spacing) + self.tile_spacing * 4
        grid_height = self.rows * (self.tile_height + self.tile_spacing) + self.tile_spacing * 4
        grid_surface = pygame.Surface((grid_width, grid_height), pygame.SRCALPHA)

        for row in range(self.rows):
            for col in range(self.tiles_per_row):
                tile = self.tiles[row][col]
                tile_x = col * (self.tile_width + self.tile_spacing) + self.tile_spacing * 2
                tile_y = (self.rows - 1 - row) * (self.tile_height + self.tile_spacing) + self.tile_spacing * 2
                tile.set_position(tile_x, tile_y)
                tile.draw(grid_surface, self.grid_offset_x + shake_x, self.grid_offset_y + shake_y)

        if self.show_game_over:
            alpha_surface = pygame.Surface(grid_surface.get_size(), pygame.SRCALPHA)
            alpha_surface.fill((255, 255, 255, 100))
            grid_surface.blit(alpha_surface, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        self.screen.blit(grid_surface, (self.grid_offset_x + shake_x, self.grid_offset_y + shake_y))
