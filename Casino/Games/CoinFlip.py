import pygame
import random
import math
from Game import Game
from CONSTANTS import get_return_ratio


class CoinFlip(Game):
    name = "Coin Flip"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        # Initialize with 'idle' state to prevent initial win box display
        self.game_state = "idle"

        # Layout
        self.coin_size = 350
        self.coin_x = self.sidebar_width + ((self.width - self.sidebar_width) - self.coin_size) // 2
        self.coin_y = (self.height - self.coin_size) // 2 + 50
        self.flip_duration = 1000
        self.max_streak = 15
        self.multiplier_boxes = [
            {"multi": self.multiplier_func(i + 1), "active": False, "rect": None}
            for i in range(self.max_streak)
        ]
        self.box_spacing = 10
        self.box_width = ((self.width - self.sidebar_width) - 120 - (self.box_spacing * (self.max_streak-2)))/self.max_streak
        self.box_height = 40
        self.box_start_x = self.sidebar_width + 60

        # Game State
        self.flip_active = False
        self.flip_start_time = 0
        self.flip_result = None
        self.player_choice = None
        self.multiplier = 0
        self.streak = 0
        self.current_win_amount = 0

        # Animation States
        self.flip_progress = 0
        self.coin_color = self.colors['blue'] if random.randint(1, 2) == 2 else (255, 165, 0)
        self.final_animation = False
        self.final_animation_start = 0
        self.final_animation_duration = 400
        self.flip_limit = 10
        self.prev_flip_progress = self.flip_limit

        # New animation states for win/loss
        self.win_jump_active = False
        self.win_jump_start = 0
        self.win_jump_duration = 500
        self.win_jump_height = 50
        self.lose_shake_active = False
        self.lose_shake_start = 0
        self.lose_shake_duration = 300
        self.lose_shake_intensity = 5

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def configure_ui(self):
        # Reset layouts to ensure clean positioning
        self.ui_manager.reset_layouts()

        # Bet amount input, hidden during active state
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
            callback=self.start_game,
            behaviors={
                "active_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Heads and Tails buttons as a row in the sidebar
        self.ui_manager.add_active_button_row(
            buttons=[
                ("heads", "Heads", "blue", lambda: self.flip_coin("heads")),
                ("tails", "Tails", "orange", lambda: self.flip_coin("tails"))
            ],
            button_width=150,
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Cashout button (centered in sidebar)
        self.ui_manager.add_active_button(
            key="cashout",
            text="Cashout 0x",
            color_key="gold",
            width=320,
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            },
            callback=lambda: self.end_game(True)
        )

        # Text label for bet amount during active state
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

        # Text label for streak count
        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Flips: {self.streak}",
            font_key='small',
            color_key='white',
            behaviors={
                "idle_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Win box for displaying winnings
        self.ui_manager.add_win_box(
            behaviors={
                "idle_visibility": "hidden",
                "active_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

    def start_game(self):
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state == "active":
            return
        self.update_balance(-self.ui_manager.get_value('bet_amount'))
        self.game_state = "active"
        self.streak = 0
        self.multiplier = 0
        self.particles.clear()
        self.ui_manager.stop_win_box()
        for box in self.multiplier_boxes:
            box["active"] = False
        self.current_win_amount = 0

    def flip_coin(self, choice):
        if self.game_state != "active" or self.flip_active:
            return
        self.flip_active = True
        self.flip_start_time = pygame.time.get_ticks()
        self.player_choice = choice
        self.flip_result = random.choice(["heads", "tails"])
        coin_color = self.colors['blue'] if self.flip_result == "tails" else self.colors['orange']
        self.coin_color = coin_color
        self.flip_progress = 0
        self.final_animation = False

    def multiplier_func(self, i):
        return (2 ** i) * get_return_ratio()

    def calculate_multiplier(self):
        return self.multiplier_func(self.streak)

    def end_game(self, won=False):
        self.game_state = "won" if won else "idle"
        self.flip_active = False
        self.final_animation = False
        if won:
            winnings = self.ui_manager.get_value('bet_amount') * self.multiplier
            self.current_win_amount = winnings
            self.update_balance(winnings)
            self.ui_manager.show_win_box(f"{self.multiplier:.2f}x", self.current_win_amount)
        self.streak = 0
        for box in self.multiplier_boxes:
            box["active"] = False

    def handle_event(self, event, mouse_pos):
        # UI events are handled by UIManager, no additional event handling needed here
        pass

    def update(self, dt, mouse_pos):
        current_time = pygame.time.get_ticks()

        if self.flip_active:
            elapsed = current_time - self.flip_start_time
            progress = min(elapsed / self.flip_duration, 1.0)
            if progress:
                self.prev_flip_progress = self.flip_progress
                self.flip_progress = 1 / progress
                self.flip_progress = min(self.flip_progress, self.flip_limit)

            if progress >= 1.0:
                self.flip_active = False
                self.final_animation = True
                self.final_animation_start = current_time

        if self.final_animation:
            elapsed = current_time - self.final_animation_start
            final_progress = min(elapsed / self.final_animation_duration, 1.0)
            if final_progress >= 1.0:
                self.final_animation = False
                self.coin_color = self.colors['blue'] if self.flip_result == "heads" else self.colors['orange']
                won = self.player_choice == self.flip_result
                if won:
                    self.streak += 1
                    self.multiplier = self.calculate_multiplier()
                    self.multiplier_boxes[min(self.streak - 1, self.max_streak-1)]["active"] = True
                    # Start win jump animation
                    self.win_jump_active = True
                    self.win_jump_start = current_time
                else:
                    # Start lose shake animation
                    self.lose_shake_active = True
                    self.lose_shake_start = current_time
                    self.end_game(won=False)

        # Update win jump animation
        if self.win_jump_active:
            elapsed = current_time - self.win_jump_start
            progress = min(elapsed / self.win_jump_duration, 1.0)
            if progress >= 1.0:
                self.win_jump_active = False

        # Update lose shake animation
        if self.lose_shake_active:
            elapsed = current_time - self.lose_shake_start
            progress = min(elapsed / self.lose_shake_duration, 1.0)
            if progress >= 1.0:
                self.lose_shake_active = False

        for particle in self.particles[:]:
            particle.update()
            if particle.life <= 0:
                self.particles.remove(particle)

        # Update cashout button text
        if 'cashout' in self.ui_manager.values:
            self.ui_manager.values['cashout'].text = f"Cashout {self.multiplier:.2f}x"
            self.ui_manager.values['cashout'].disabled = self.flip_active or self.final_animation or self.streak == 0
        if 'heads' in self.ui_manager.values:
            self.ui_manager.values['heads'].disabled = self.flip_active or self.final_animation
        if 'tails' in self.ui_manager.values:
            self.ui_manager.values['tails'].disabled = self.flip_active or self.final_animation

        self.ui_manager.update(dt, mouse_pos)

    def draw(self):
        self.screen.fill(self.colors['dark_bg'])

        # Calculate shake offset for loss animation
        shake_offset = (0, 0)
        if self.lose_shake_active:
            elapsed = pygame.time.get_ticks() - self.lose_shake_start
            progress = min(elapsed / self.lose_shake_duration, 1.0)
            intensity = self.lose_shake_intensity * (1.0 - progress)
            shake_offset = (
                random.randint(-int(intensity), int(intensity)),
                random.randint(-int(intensity), int(intensity))
            )

        # Draw multiplier boxes with shake offset
        self.draw_multiplier_boxes(shake_offset)

        # Draw coin with jump and shake
        self.draw_coin(shake_offset)

        # Draw UI with shake offset
        self.ui_manager.draw(self.screen)

        for particle in self.particles:
            particle.draw(self.screen)

    def draw_multiplier_boxes(self, shake_offset=(0, 0)):
        for i, box in enumerate(self.multiplier_boxes):
            x = self.box_start_x + i * (self.box_width + self.box_spacing) + shake_offset[0]
            y = 20 + shake_offset[1]
            color = self.colors['green'] if box["active"] else self.colors['tile_dark']
            rect = pygame.Rect(x, y, self.box_width, self.box_height)
            pygame.draw.rect(self.screen, color, rect, border_radius=6)
            pygame.draw.rect(self.screen, self.colors['hover'], rect, 2, border_radius=6)
            text_surf = self.fonts['extra_small'].render(f"{box['multi']:.2f}x", True, self.colors['white'])
            self.screen.blit(text_surf, text_surf.get_rect(center=rect.center))
            box["rect"] = rect

    def draw_coin(self, shake_offset=(0, 0)):
        coin_full_surf = pygame.Surface((self.coin_size, self.coin_size), pygame.SRCALPHA)
        center = (self.coin_size // 2, self.coin_size // 2)

        if not self.flip_active and (self.final_animation or self.flip_result):
            coin_color = self.colors['blue'] if self.flip_result == "heads" else self.colors['orange']
            self.coin_color = coin_color
        else:
            coin_color = self.coin_color

        pygame.draw.circle(coin_full_surf, coin_color, center, self.coin_size // 2)

        if self.flip_active or self.final_animation:
            phase = self.flip_progress
            angle = phase * 180
            flip_scale = math.sin(math.radians(angle))

            base_width = coin_full_surf.get_width()
            base_height = coin_full_surf.get_height()

            if self.final_animation:
                elapsed = pygame.time.get_ticks() - self.final_animation_start
                final_progress = min(elapsed / self.final_animation_duration, 1.0)
                new_width = round(base_width * final_progress)
                new_height = base_height
            else:
                new_width = abs(round(base_width * abs(flip_scale)))
                new_height = base_height

            if math.ceil(self.flip_progress) < math.ceil(self.prev_flip_progress):
                if (math.ceil(self.prev_flip_progress) - math.ceil(self.flip_progress)) % 2 == 1:
                    self.coin_color = self.colors['blue'] if self.coin_color == self.colors['orange'] else self.colors[
                        'orange']

            rot_coin = coin_full_surf if flip_scale >= 0 else pygame.transform.flip(coin_full_surf, True, False)
            rot_coin = pygame.transform.scale(rot_coin, (new_width, new_height))
            coin_surf = rot_coin
        else:
            coin_surf = coin_full_surf

        # Calculate coin position with jump animation
        coin_y_offset = 0
        if self.win_jump_active:
            elapsed = pygame.time.get_ticks() - self.win_jump_start
            progress = min(elapsed / self.win_jump_duration, 1.0)
            # Parabolic jump effect
            coin_y_offset = -self.win_jump_height * (4 * progress * (1 - progress))

        final_x = self.coin_x + (self.coin_size - coin_surf.get_width()) // 2 + shake_offset[0]
        final_y = self.coin_y + (self.coin_size - coin_surf.get_height()) // 2 + coin_y_offset + shake_offset[1]
        self.screen.blit(coin_surf, (final_x, final_y))