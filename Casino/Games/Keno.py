import pygame
import random
import math
from Game import Game
from Tiles import KenoTile
from CONSTANTS import payout_scale

class Keno(Game):
    name = "Keno"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.game_state = "idle"

        # Grid Layout
        self.grid_rows = 5
        self.grid_cols = 8
        self.tile_spacing = 7
        self.tiles = [[None for _ in range(self.grid_cols)] for _ in range(self.grid_rows)]
        self.update_grid_size()

        # Game State
        self.risk_level = "Classic"
        self.selected_tiles = set()
        self.drawn_tiles = set()
        self.matches = set()
        self.pending_reveals = []
        self.reveal_index = 0
        self.reveal_timer = 0
        self.REVEAL_DELAY = 100  # 100ms delay between reveals
        self.reveal_complete = False
        self.post_reveal_timer = 0
        self.POST_REVEAL_DELAY = 300
        self.reset_timer = 0
        self.RESET_DELAY = 2500  # 2500ms delay for auto-reset on win
        self.current_win_amount = 0
        self.multiplier = 0.0

        # Multiplier Boxes
        self.box_width = 100
        self.box_height = 60
        self.box_spacing = 10
        self.box_start_y = self.height - self.box_height - 60
        self.box_padding = 70
        self.box_start_x = self.sidebar_width + self.box_padding - 20
        self.multiplier_boxes = []

        # Animation States
        self.grid_shake_offset = (0, 0)
        self.shake_intensity = 0
        self.shake_timer = 0
        self.result_box_scale = 0
        self.pulse_timer = 0

        # Particle System
        self.particles = []

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

        self.payout_tables = {
            "Classic": {
                1: {0: 0, 1: 3.96},
                2: {0: 0, 1: 1.9, 2: 4.5},
                3: {0: 0, 1: 1, 2: 3.1, 3: 10.4},
                4: {0: 0, 1: 0.8, 2: 1.8, 3: 5, 4: 22.5},
                5: {0: 0, 1: 0.25, 2: 1.4, 3: 4.1, 4: 16.5, 5: 36},
                6: {0: 0, 1: 0, 2: 1, 3: 3.68, 4: 7, 5: 16.5, 6: 40},
                7: {0: 0, 1: 0, 2: 0.47, 3: 3, 4: 4.5, 5: 14, 6: 31, 7: 60},
                8: {0: 0, 1: 0, 2: 0, 3: 2.2, 4: 4, 5: 13, 6: 22, 7: 55, 8: 70},
                9: {0: 0, 1: 0, 2: 0, 3: 1.55, 4: 3, 5: 8, 6: 15, 7: 44, 8: 60, 9: 85},
                10: {0: 0, 1: 0, 2: 0, 3: 1.4, 4: 2.25, 5: 4.5, 6: 8, 7: 17, 8: 50, 9: 80, 10: 100}
            },
            "Low": {
                1: {0: 0.7, 1: 1.85},
                2: {0: 0, 1: 2, 2: 3.8},
                3: {0: 0, 1: 1.1, 2: 1.38, 3: 26},
                4: {0: 0, 1: 0, 2: 2.2, 3: 7.9, 4: 90},
                5: {0: 0, 1: 0, 2: 1.5, 3: 3, 4: 23, 5: 300},
                6: {0: 0, 1: 0, 2: 1.1, 3: 2, 4: 5, 5: 105, 6: 1000},
                7: {0: 0, 1: 0, 2: 1.1, 3: 1.6, 4: 3, 5: 15, 6: 250, 7: 3000},
                8: {0: 0, 1: 0, 2: 1.1, 3: 1.5, 4: 2, 5: 4.5, 6: 32, 7: 500, 8: 5000},
                9: {0: 0, 1: 0, 2: 1.1, 3: 1.3, 4: 1.7, 5: 2.5, 6: 7.5, 7: 40, 8: 500, 9: 5000},
                10: {0: 0, 1: 0, 2: 1.1, 3: 1.2, 4: 1.3, 5: 1.8, 6: 3.5, 7: 12.5, 8: 50, 9: 500, 10: 5000}
            },
            "Medium": {
                1: {0: 0.4, 1: 2.75},
                2: {0: 0, 1: 1.8, 2: 5.1},
                3: {0: 0, 1: 0, 2: 2.8, 3: 50},
                4: {0: 0, 1: 0, 2: 1.7, 3: 10, 4: 100},
                5: {0: 0, 1: 0, 2: 1.3, 3: 4, 4: 20, 5: 310},
                6: {0: 0, 1: 0, 2: 0, 3: 2.5, 4: 8, 5: 189, 6: 2000},
                7: {0: 0, 1: 0, 2: 0, 3: 2, 4: 6, 5: 27, 6: 500, 7: 5000},
                8: {0: 0, 1: 0, 2: 0, 3: 2, 4: 4, 5: 9, 6: 55, 7: 1000, 8: 10000},
                9: {0: 0, 1: 0, 2: 0, 3: 2, 4: 2.5, 5: 5, 6: 15, 7: 80, 8: 1000, 9: 10000},
                10: {0: 0, 1: 0, 2: 0, 3: 1.6, 4: 2, 5: 4, 6: 7, 7: 25, 8: 100, 9: 1000, 10: 10000}
            },
            "High": {
                1: {0: 0, 1: 3.95},
                2: {0: 0, 1: 0, 2: 17},
                3: {0: 0, 1: 0, 2: 0, 3: 81.5},
                4: {0: 0, 1: 0, 2: 0, 3: 10, 4: 259},
                5: {0: 0, 1: 0, 2: 0, 3: 4, 4: 30, 5: 1000},
                6: {0: 0, 1: 0, 2: 0, 3: 0, 4: 10, 5: 270, 6: 4000},
                7: {0: 0, 1: 0, 2: 0, 3: 0, 4: 7, 5: 60, 6: 500, 7: 23000},
                8: {0: 0, 1: 0, 2: 0, 3: 0, 4: 5, 5: 20, 6: 100, 7: 4300, 8: 45000},
                9: {0: 0, 1: 0, 2: 0, 3: 0, 4: 4, 5: 10, 6: 45, 7: 700, 8: 4500, 9: 50000},
                10: {0: 0, 1: 0, 2: 0, 3: 0, 4: 3.5, 5: 8, 6: 13, 7: 45, 8: 700, 9: 10000, 10: 100000}
            }
        }
        self.calibrate_payout_tables()

    def calibrate_payout_tables(self):
        total_numbers = self.grid_rows * self.grid_cols
        draw_count = 10
        total_outcomes = math.comb(total_numbers, draw_count)
        for risk_tables in self.payout_tables.values():
            for selected, payouts in risk_tables.items():
                current_return = sum(
                    math.comb(selected, matches)
                    * math.comb(total_numbers - selected, draw_count - matches)
                    / total_outcomes
                    * payouts.get(matches, 0.0)
                    for matches in range(max(0, selected - (total_numbers - draw_count)),
                                         min(selected, draw_count) + 1)
                )
                scale = payout_scale(current_return)
                risk_tables[selected] = {
                    matches: multiplier * scale
                    for matches, multiplier in payouts.items()
                }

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

        # Bet button to start the game
        self.ui_manager.add_bet_button(
            text="Bet",
            callback=lambda: (self.reset_drawn_tiles(), self.start_game()),
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Risk level buttons
        for risk in ['classic', 'low', 'medium', 'high']:
            self.ui_manager.add_difficulty_button(
                key=risk,
                text=risk.capitalize(),
                color_key="green" if risk == self.risk_level.lower() else "tile_dark",
                behaviors={
                    "idle_interactivity": "enabled",
                    "active_visibility": "hidden",
                    "won_visibility": "visible",
                    "lost_visibility": "visible"
                },
                callback=lambda r=risk: self.set_risk_level(r)
            )

        # Text labels for game info during active state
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
            text_callback=lambda: f"Selected: {len(self.selected_tiles)}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Matches: {len(self.matches)}",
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

    def update_grid_size(self):
        scale_factor = 0.8
        available_width = self.width - self.sidebar_width - 40
        available_height = self.height - 50
        total_spacing = (self.grid_cols - 1) * self.tile_spacing
        self.tile_width = min(
            (available_width - total_spacing) // self.grid_cols,
            ((available_height - (self.grid_rows - 1) * self.tile_spacing) // self.grid_rows)
        ) * scale_factor
        self.tile_height = self.tile_width
        grid_width = self.grid_cols * (self.tile_width + self.tile_spacing) - self.tile_spacing
        grid_height = self.grid_rows * (self.tile_height + self.tile_spacing) - self.tile_spacing
        self.grid_offset_x = self.sidebar_width + ((self.width - self.sidebar_width) - grid_width) // 2 - 15
        self.grid_offset_y = (self.height - grid_height) // 2 - 100 - 15
        self.tiles = [[None for _ in range(self.grid_cols)] for _ in range(self.grid_rows)]
        self.init_tiles()

    def init_tiles(self):
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                x = col * (self.tile_width + self.tile_spacing)
                y = row * (self.tile_height + self.tile_spacing)
                tile_number = row * self.grid_cols + col + 1
                self.tiles[row][col] = KenoTile(
                    x, y, self.tile_width, self.tile_height, 12, self.colors,
                    number=tile_number, is_selected=False, is_drawn=False
                )
                self.tiles[row][col].screen_rect = pygame.Rect(
                    self.grid_offset_x + x,
                    self.grid_offset_y + y,
                    self.tile_width,
                    self.tile_height
                )

    def _initialize_multiplier_boxes(self):
        if self.selected_tiles:
            num_selected = len(self.selected_tiles)
            boxes = []
            for i in range(0, num_selected + 1):
                multiplier = self.payout_tables[self.risk_level][num_selected][i]
                boxes.append({"multiplier": multiplier, "is_active": False, "rect": None})
            return boxes
        return []

    def set_risk_level(self, risk):
        self.reset_drawn_tiles()
        self.risk_level = risk.capitalize()
        for btn in ['classic', 'low', 'medium', 'high']:
            self.ui_manager.set_button_color(btn, "green" if btn == risk else "tile_dark")
        self.multiplier_boxes = self._initialize_multiplier_boxes()

    def calculate_payout(self, matches=None, simulate=False):
        if matches is None:
            matches = len(self.matches)
        selected = len(self.selected_tiles)
        table = self.payout_tables[self.risk_level]
        if selected in table and matches in table[selected]:
            self.multiplier = table[selected][matches]
            return self.multiplier * (self.ui_manager.get_value('bet_amount') if not simulate else 1)
        self.multiplier = 0.0
        return 0.0

    def start_game(self):
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state == "active" or len(self.selected_tiles) < 1:
            return
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.game_state = "active"
        self.drawn_tiles.clear()
        self.matches.clear()
        self.pending_reveals.clear()
        self.particles.clear()
        self.current_win_amount = 0
        self.multiplier = 0.0
        self.reveal_index = 0
        self.reveal_timer = pygame.time.get_ticks()
        self.ui_manager.stop_win_box()
        self.reveal_complete = False
        self.post_reveal_timer = 0
        self.reset_timer = 0
        self.drawn_tiles = set(random.sample(range(1, 41), 10))
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                tile_number = row * self.grid_cols + col + 1
                self.tiles[row][col].is_drawn = tile_number in self.drawn_tiles
                self.tiles[row][col].is_revealed = False
                self.tiles[row][col].is_revealing = False
                self.tiles[row][col].drawn_scale = 1.0
                self.tiles[row][col].drawn_alpha = 255
                if self.tiles[row][col].is_drawn:
                    self.pending_reveals.append((row, col))
        random.shuffle(self.pending_reveals)
        self.multiplier_boxes = self._initialize_multiplier_boxes()

    def reset_drawn_tiles(self):
        self.drawn_tiles.clear()
        self.matches.clear()
        self.game_state = "idle"
        self.particles.clear()
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                self.tiles[row][col].is_drawn = False
                self.tiles[row][col].is_revealed = False
                self.tiles[row][col].reset_animation()

    def handle_event(self, event, mouse_pos):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.game_state == "idle":
                for row in range(self.grid_rows):
                    for col in range(self.grid_cols):
                        if self.tiles[row][col].screen_rect.collidepoint(mouse_pos):
                            self.handle_tile_click(row, col)
                            break
            elif self.game_state in ["won", "lost"]:
                for row in range(self.grid_rows):
                    for col in range(self.grid_cols):
                        if self.tiles[row][col].screen_rect.collidepoint(mouse_pos):
                            self.reset_drawn_tiles()
                            break

    def handle_tile_click(self, row, col):
        tile_number = row * self.grid_cols + col + 1
        if tile_number in self.selected_tiles:
            self.selected_tiles.remove(tile_number)
            self.tiles[row][col].is_selected = False
        elif len(self.selected_tiles) < 10:
            self.selected_tiles.add(tile_number)
            self.tiles[row][col].is_selected = True
        self.multiplier_boxes = self._initialize_multiplier_boxes()

    def update(self, dt, mouse_pos):
        current_time = pygame.time.get_ticks()
        self.pulse_timer += dt

        # Process tile reveals
        if self.game_state == "active" and self.reveal_index < len(self.pending_reveals):
            if current_time - self.reveal_timer >= self.REVEAL_DELAY:
                row, col = self.pending_reveals[self.reveal_index]
                self.tiles[row][col].start_reveal(current_time)
                self.reveal_index += 1
                self.reveal_timer = current_time
                tile_number = row * self.grid_cols + col + 1
                if tile_number in self.selected_tiles and tile_number in self.drawn_tiles:
                    self.matches.add(tile_number)

        # Check if all reveals are complete
        if self.game_state == "active" and self.reveal_index == len(self.pending_reveals) and not self.reveal_complete:
            all_revealed = all(self.tiles[row][col].is_revealed for row, col in self.pending_reveals)
            if all_revealed:
                self.reveal_complete = True
                self.post_reveal_timer = current_time

        # Trigger end_game after delay
        if self.reveal_complete and current_time - self.post_reveal_timer >= self.POST_REVEAL_DELAY:
            self.end_game()

        # Handle shake animation
        if self.shake_intensity > 0:
            elapsed = current_time - self.shake_timer
            if elapsed < 400:
                intensity = self.shake_intensity * (1 - (elapsed / 400) ** 2)
                self.grid_shake_offset = (random.uniform(-intensity, intensity), random.uniform(-intensity, intensity))
            else:
                self.shake_intensity = 0
                self.grid_shake_offset = (0, 0)

        # Handle result display and auto-reset
        if self.game_state in ["won", "lost"]:
            elapsed = current_time - self.reset_timer
            if self.game_state == "won" and elapsed < 400:
                progress = elapsed / 400
                self.result_box_scale = 1.0 + 0.1 * math.sin(progress * math.pi)
                self.result_box_alpha = min(progress * 200, 200)
            elif elapsed > (self.RESET_DELAY if self.game_state == "won" and self.multiplier > 1 else 0):
                self.reset_drawn_tiles()

        # Update multiplier boxes
        for i, box in enumerate(self.multiplier_boxes):
            box["is_active"] = (i == len(self.matches))

        # Update tiles
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                can_interact = self.game_state == "idle"
                self.tiles[row][col].update(dt, mouse_pos, current_time, can_interact)

        # Update particles
        for particle in self.particles[:]:
            particle.update()
            if particle.life <= 0:
                self.particles.remove(particle)

        # Update play button state
        if 'bet' in self.ui_manager.values:
            self.ui_manager.values['bet'].disabled = len(self.selected_tiles) < 1

        self.ui_manager.update(dt, mouse_pos)

    def end_game(self):
        self.current_win_amount = self.calculate_payout()
        self.game_state = "won" if self.current_win_amount > 0 and self.multiplier > 1 else "lost"
        self.reset_timer = pygame.time.get_ticks()
        if self.game_state == "won":
            self.update_balance(self.current_win_amount)
            center_x = self.grid_offset_x + (self.grid_cols * (self.tile_width + self.tile_spacing) - self.tile_spacing) // 2
            center_y = self.grid_offset_y + (self.grid_rows * (self.tile_height + self.tile_spacing) - self.tile_spacing) // 2
            self.ui_manager.show_win_box(f"{self.multiplier:.2f}x", self.current_win_amount)
        else:
            self.reset_drawn_tiles()
            self.shake_intensity = 6
            self.shake_timer = pygame.time.get_ticks()
        self.reveal_complete = False
        self.post_reveal_timer = 0

    def draw(self):
        self.screen.fill(self.colors['dark_bg'])
        self.draw_grid()
        self._draw_multiplier_boxes()
        self.ui_manager.draw(self.screen)
        for particle in self.particles:
            particle.draw(self.screen)

    def draw_grid(self):
        shake_x, shake_y = self.grid_shake_offset
        grid_width = self.grid_cols * (self.tile_width + self.tile_spacing) + self.tile_spacing * 4
        grid_height = self.grid_rows * (self.tile_height + self.tile_spacing) + self.tile_spacing * 4
        grid_surface = pygame.Surface((grid_width, grid_height), pygame.SRCALPHA)

        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                tile = self.tiles[row][col]
                tile_x = col * (self.tile_width + self.tile_spacing) + self.tile_spacing * 2
                tile_y = row * (self.tile_height + self.tile_spacing) + self.tile_spacing * 2
                tile.set_position(tile_x, tile_y)
                tile.draw(grid_surface, self.grid_offset_x + shake_x, self.grid_offset_y + shake_y)

        # Apply reduced opacity when showing win box
        if self.game_state == "won" and self.multiplier > 1:
            alpha_surface = pygame.Surface(grid_surface.get_size(), pygame.SRCALPHA)
            alpha_surface.fill((255, 255, 255, 100))
            grid_surface.blit(alpha_surface, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        self.screen.blit(grid_surface, (self.grid_offset_x + shake_x, self.grid_offset_y + shake_y))

    def _draw_multiplier_boxes(self):
        num_of_boxes = len(self.multiplier_boxes)
        if num_of_boxes > 0:
            self.box_width = (self.width - self.sidebar_width - self.box_padding - self.box_spacing * num_of_boxes) / num_of_boxes
        for i, box in enumerate(self.multiplier_boxes):
            x = self.box_start_x + i * (self.box_width + self.box_spacing)
            color = self.colors["green" if box["is_active"] and self.game_state == "active" else "tile_dark"]
            rect = pygame.Rect(x, self.box_start_y, self.box_width, self.box_height)
            pygame.draw.rect(self.screen, color, rect, border_radius=6)
            pygame.draw.rect(self.screen, self.colors["hover"], rect, 2, border_radius=6)
            text = f"{box['multiplier']:.2f}x"
            text_surf = self.fonts["very_small"].render(text, True, self.colors["white"])
            self.screen.blit(text_surf, text_surf.get_rect(center=rect.center))
            box["rect"] = rect