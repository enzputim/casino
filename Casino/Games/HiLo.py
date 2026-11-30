import pygame
import random
import math
from Game import Game
from CONSTANTS import get_return_ratio


class HiLo(Game):
    name = "Hi-Lo"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        # Game State
        self.game_state = "idle"  # States: idle, active, won, lost
        self.current_bet = 0.0
        self.streak = 0
        self.multiplier = 1.0
        self.probability_product = 1.0
        self.current_card = None
        self.card_deck = []
        self.card_history = []
        self.current_win_amount = 0.0
        self.is_animating = False

        # Card Layout
        self.card_width = 180 * 1.3
        self.card_height = 270 * 1.3
        self.small_card_width = 180 * 0.7
        self.small_card_height = 270 * 0.7
        self.card_x = self.sidebar_width + ((self.width - self.sidebar_width) - self.card_width) // 2
        self.card_y = (self.height - self.card_height) // 2 - 100
        self.ace_x = self.card_x - 250 - self.small_card_width // 2
        self.king_x = self.card_x + self.card_width + 250 + self.small_card_width // 2
        self.profit_strip_y = self.height - 280
        self.history_y = self.height - 280 + self.small_card_height / 2 - 25
        self.scroll_offset = 0
        self.target_scroll_offset = 0
        self.SCROLL_INTERPOLATION_SPEED = 0.05

        # Animation States
        self.ANIMATION_DURATION = 500
        self.FLIP_DURATION = 300
        self.lose_shake_active = False
        self.lose_shake_start = 0
        self.LOSE_SHAKE_DURATION = 300
        self.LOSE_SHAKE_INTENSITY = 20  # Subtle shake
        self.animations = []

        # Fonts
        self.card_font = pygame.font.SysFont('Arial', 35, bold=True)
        self.symbol_font = pygame.font.SysFont('Arial', 50, bold=True)
        self.label_font = pygame.font.SysFont('Arial', 20, bold=True)

        # Initialize Deck and Card
        self.reset_deck()
        self.current_card = self.draw_card_from_deck()

        # Initial Animation with green outline, starting face down
        self.animations.append({
            'type': 'slide_in',
            'card': self.current_card,
            'start_pos': (self.card_x, -self.card_height),
            'end_pos': (self.card_x, self.card_y),
            'start_time': pygame.time.get_ticks(),
            'alpha': 255,
            'card_shake': False,
            'outline': 'green',
            'face_down': True,
            'flip_start': pygame.time.get_ticks() + self.ANIMATION_DURATION,
            'flip_progress': 0.0
        })
        self.is_animating = True

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()
        self.wrong_pick = False

    def reset_deck(self):
        """Reset the card deck with all 52 cards."""
        self.card_deck = []
        for suit in ['hearts', 'diamonds', 'clubs', 'spades']:
            for value in range(1, 14):
                self.card_deck.append((value, suit))
        random.shuffle(self.card_deck)

    def draw_card_from_deck(self):
        """Draw a random card from the deck without removing it."""
        self.reset_deck()
        return random.choice(self.card_deck)

    def calculate_odds(self):
        """Calculate probabilities for higher (or same for non-Ace) and lower (or same for non-King)."""
        if not self.current_card:
            return 0.0, 0.0
        value = self.current_card[0]
        remaining_cards = len(self.card_deck)
        if remaining_cards == 0:
            return 0.0, 0.0

        # For Ace (value=1), "Higher" excludes same; for King (value=13), "Lower" excludes same
        if value == 1:  # Ace
            higher = sum(1 for card in self.card_deck if card[0] > value)  # Strictly higher
            lower_or_same = sum(1 for card in self.card_deck if card[0] <= value)  # Includes same
        elif value == 13:  # King
            higher_or_same = sum(1 for card in self.card_deck if card[0] >= value)  # Includes same
            lower = sum(1 for card in self.card_deck if card[0] < value)  # Strictly lower
        else:
            higher_or_same = sum(1 for card in self.card_deck if card[0] >= value)  # Includes same
            lower_or_same = sum(1 for card in self.card_deck if card[0] <= value)  # Includes same

        # Calculate probabilities
        prob_higher = (higher_or_same if value != 1 else higher) / remaining_cards * 100
        prob_lower = (lower_or_same if value != 13 else lower) / remaining_cards * 100
        return prob_higher, prob_lower

    def calculate_multiplier(self, probability):
        """Calculate multiplier with house edge."""
        if probability <= 0:
            return 0.0
        prob = probability / 100
        return get_return_ratio() / prob

    def configure_ui(self):
        """Configure UI elements with button arrangement, adjusting labels for Ace/King."""
        self.ui_manager.reset_layouts()

        default_behaviors = {
            "idle_visibility": "visible",
            "active_visibility": "hidden",
            "won_visibility": "visible",
            "lost_visibility": "visible"
        }
        lower_higher = {
            "idle_interactivity": "disabled",
            "won_interactivity": "disabled",
            "lost_interactivity": "disabled"
        }
        active_behaviors = {
            "idle_visibility": "hidden",
            "active_visibility": "visible",
            "won_visibility": "hidden",
            "lost_visibility": "hidden"
        }

        self.ui_manager.add_bet_amount(
            initial_value=1.0,
            dynamic_max_func=self.get_balance,
            behaviors=default_behaviors
        )

        prob_higher, prob_lower = self.calculate_odds()
        higher_label = "Same" if self.current_card and self.current_card[0] == 13 else "Higher" if self.current_card and \
                                                                                                   self.current_card[
                                                                                                       0] == 1 else "Higher or Same"
        lower_label = "Same" if self.current_card and self.current_card[0] == 1 else "Lower" if self.current_card and \
                                                                                                self.current_card[
                                                                                                    0] == 13 else "Lower or Same"

        self.ui_manager.add_idle_button_row(
            y=250,
            buttons=[("higher_or_same", f"{higher_label} ({prob_higher:.1f}%)", "tile_dark",
                      lambda: self.make_guess("higher"))],
            button_width=320,
            button_height=48,
            behaviors=lower_higher
        )

        self.ui_manager.add_idle_button_row(
            buttons=[("lower_or_same", f"{lower_label} ({prob_lower:.1f}%)", "tile_dark",
                      lambda: self.make_guess("lower"))],
            y=305,
            button_width=320,
            button_height=48,
            behaviors=lower_higher
        )

        self.ui_manager.add_idle_button_row(
            buttons=[("skip_card", "Skip Card", "tile_dark", self.skip_card)],
            y=360,
            button_width=320,
            button_height=48
        )

        self.ui_manager.add_bet_button(
            y=430,
            key="bet",
            text="Bet",
            color_key="green",
            callback=self.start_game,
            behaviors=default_behaviors
        )

        self.ui_manager.add_active_button(
            y=430,
            key="cashout",
            text="Cashout 1.00x",
            color_key="gold",
            width=320,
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
            behaviors=active_behaviors
        )
        self.ui_manager.add_active_text_label(
            text_callback=lambda: f"Guesses: {self.streak}",
            font_key='small',
            color_key='white',
            behaviors=active_behaviors
        )

        self.ui_manager.add_win_box(behaviors={
            "idle_visibility": "hidden",
            "active_visibility": "hidden",
            "won_visibility": "visible",
            "lost_visibility": "hidden"
        })

    def start_game(self):
        """Start a new game round."""
        bet_amount = self.ui_manager.get_value('bet_amount')
        if self.get_balance() < bet_amount or self.game_state not in ["idle", "lost",
                                                                      "won"] or bet_amount <= 0 or self.is_animating:
            return

        self.scroll_offset = 0
        self.target_scroll_offset = 0
        self.ui_manager.stop_win_box()
        current_time = pygame.time.get_ticks()
        self.animations.clear()  # Clear any existing animations
        if self.game_state == "lost":
            self.reset_deck()
            self.current_card = self.draw_card_from_deck()
            self.card_history.clear()
            self.card_history.append({
                'card': self.current_card,
                'outcome': "correct",
                'multiplier': None,
                'start_pos': (self.width, self.history_y),
                'end_pos': (self.sidebar_width + 20 + self.target_scroll_offset, self.history_y),
                'start_time': current_time,
                'face_down': True,
                'flip_start': current_time + self.ANIMATION_DURATION,
                'flip_progress': 0.0
            })
            self.animations.append({
                'type': 'slide_in',
                'card': self.current_card,
                'start_pos': (self.card_x, self.card_y),
                'end_pos': (self.card_x, self.card_y),
                'start_time': current_time,
                'alpha': 255,
                'card_shake': False,
                'outline': 'green',
                'face_down': True,
                'flip_start': current_time + self.ANIMATION_DURATION,
                'flip_progress': 0.0,
                'duration': self.ANIMATION_DURATION
            })
            self.is_animating = True
        else:
            # Ensure the current card is in history with green outline
            self.card_history.clear()
            self.card_history.append({
                'card': self.current_card,
                'outcome': "correct",
                'multiplier': None,
                'start_pos': (self.width + 20 - self.scroll_offset, self.history_y),
                'end_pos': (self.sidebar_width + 20 + self.target_scroll_offset, self.history_y),
                'start_time': current_time,
                'face_down': True,
                'flip_start': current_time + self.ANIMATION_DURATION,
                'flip_progress': 0.0
            })
            self.animations.append({
                'type': 'slide_in',
                'card': self.current_card,
                'start_pos': (self.card_x,self.card_y),
                'end_pos': (self.card_x, self.card_y),
                'start_time': current_time,
                'alpha': 255,
                'card_shake': False,
                'outline': 'green',
                'face_down': True,
                'flip_start': current_time + self.ANIMATION_DURATION,
                'flip_progress': 0.0,
                'duration': self.ANIMATION_DURATION
            })
            self.is_animating = True
        self.current_bet = bet_amount
        self.update_balance(-self.current_bet)
        self.game_state = "active"
        self.streak = 0
        self.multiplier = 1.0
        self.probability_product = 1.0
        self.scroll_offset = 0
        self.target_scroll_offset = 0
        self.update_odds()
        self.wrong_pick = False

    def skip_card(self):
        """Skip the current card and draw a new one."""
        if self.game_state not in ["idle", "active", "won", "lost"] or self.is_animating:
            return

        self.ui_manager.stop_win_box()
        if self.game_state == "lost":
            self.game_state = "idle"
            self.current_bet = 0.0
            self.streak = 0
            self.multiplier = 1.0
            self.probability_product = 1.0
            self.card_history.clear()
            self.scroll_offset = 0
            self.target_scroll_offset = 0

        current_time = pygame.time.get_ticks()
        old_card = self.current_card
        self.current_card = self.draw_card_from_deck()
        outcome = "skipped" if self.game_state == "active" else "correct"

        self.animations.append({
            'type': 'slide_out',
            'card': old_card,
            'start_pos': (self.card_x, self.card_y),
            'end_pos': (self.card_x, self.height),
            'start_time': current_time,
            'alpha': 255,
            'outcome': outcome,
            'direction': "down",
            'outline': None,
            'duration': self.ANIMATION_DURATION
        })

        self.animations.append({
            'type': 'slide_in',
            'card': self.current_card,
            'start_pos': (self.card_x, self.card_y),
            'end_pos': (self.card_x, self.card_y),
            'start_time': current_time,
            'alpha': 255,
            'card_shake': False,
            'outline': 'green' if self.game_state != "active" else None,
            'face_down': True,
            'flip_start': current_time + self.ANIMATION_DURATION,
            'flip_progress': 0.0,
            'duration': self.ANIMATION_DURATION
        })

        if self.game_state == "active" and outcome == "skipped":
            self.card_history.append({
                'card': self.current_card,  # History shows the new card drawn after skip
                'outcome': outcome,
                'multiplier': None,
                'start_pos': (self.width + 20 - self.scroll_offset, self.history_y),
                'end_pos': (self.sidebar_width + 20 + len(self.card_history) * (self.small_card_width + 10), self.history_y),
                'start_time': current_time,
                'face_down': True,
                'flip_start': current_time + self.ANIMATION_DURATION,
                'flip_progress': 0.0
            })

        self.is_animating = True
        self.update_odds()

    def make_guess(self, choice):
        """Process a player's guess (higher or lower)."""
        if self.game_state != "active" or self.is_animating:
            return
        prob_higher, prob_lower = self.calculate_odds()
        prob = prob_higher if choice == "higher" else prob_lower
        guess_multiplier = self.calculate_multiplier(prob)
        old_card = self.current_card
        new_card = self.draw_card_from_deck()
        old_value = old_card[0]
        new_value = new_card[0]

        # Adjust win condition for Ace and King
        if old_value == 1 and choice == "higher":  # Ace, "Higher" button
            correct = new_value > old_value  # Strictly higher
        elif old_value == 1 and choice == "lower":  # Ace, "Same" button
            correct = new_value == old_value  # Only same
        elif old_value == 13 and choice == "higher":  # King, "Same" button
            correct = new_value == old_value  # Only same
        elif old_value == 13 and choice == "lower":  # King, "Lower" button
            correct = new_value < old_value  # Strictly lower
        else:
            correct = (new_value >= old_value) if choice == "higher" else (new_value <= old_value)

        current_time = pygame.time.get_ticks()
        end_x = self.card_x + self.card_width + 50 if choice == "higher" else self.card_x - self.card_width - 50

        self.card_history.append({
            'card': new_card,  # Use the card from the slide_in animation
            'outcome': "correct" if correct else "incorrect",
            'multiplier': guess_multiplier if correct else None,
            'start_pos': (self.width + 20 - self.scroll_offset, self.history_y),
            'end_pos': (
            self.sidebar_width + 20 + len(self.card_history) * (self.small_card_width + 10), self.history_y),
            'start_time': current_time,  # Start animation now
            'face_down': True,
            'flip_start': current_time + self.ANIMATION_DURATION,
            'flip_progress': 0.0
        })
        self.animations.append({
            'type': 'slide_out',
            'card': old_card,
            'start_pos': (self.card_x, self.card_y),
            'end_pos': (end_x, self.card_y),
            'start_time': current_time,
            'alpha': 255,
            'direction': "right" if choice == "higher" else "left",
            'outcome': None,
            'multiplier': None,
            'outline': None,  # No outline on old card
            'duration': self.ANIMATION_DURATION
        })
        self.animations.append({
            'type': 'slide_in',
            'card': new_card,
            'start_pos': (self.card_x, self.card_y),
            'end_pos': (self.card_x, self.card_y),
            'start_time': current_time,
            'alpha': 255,
            'card_shake': False,
            'outline': 'green' if correct else 'red',  # Outline set but only shown after flip
            'face_down': True,
            'flip_start': current_time + self.ANIMATION_DURATION,
            'flip_progress': 0.0,
            'duration': self.ANIMATION_DURATION
        })

        self.current_card = new_card
        self.is_animating = True

        if correct:
            self.probability_product *= prob / 100
            self.multiplier = get_return_ratio() / self.probability_product
            self.streak += 1
        else:
            self.wrong_pick = True

        self.update_odds()

    def update_odds(self):
        """Update button texts with current odds and labels for Ace/King."""
        prob_higher, prob_lower = self.calculate_odds()
        higher_label = "Same" if self.current_card and self.current_card[0] == 13 else "Higher" if self.current_card and \
                                                                                                   self.current_card[
                                                                                                       0] == 1 else "Higher or Same"
        lower_label = "Same" if self.current_card and self.current_card[0] == 1 else "Lower" if self.current_card and \
                                                                                                self.current_card[
                                                                                                    0] == 13 else "Lower or Same"
        self.ui_manager.update_button("higher_or_same", text=f"{higher_label} ({prob_higher:.1f}%)")
        self.ui_manager.update_button("lower_or_same", text=f"{lower_label} ({prob_lower:.1f}%)")

    def end_game(self, won=False):
        """End the game, either by cashing out or losing."""
        self.game_state = "won" if won else "lost"
        if won:
            winnings = self.current_bet * self.multiplier
            self.current_win_amount = winnings
            self.update_balance(winnings)
            self.ui_manager.show_win_box(f"{self.multiplier:.2f}x", self.current_win_amount)

        self.streak = 0
        self.multiplier = 1.0
        self.probability_product = 1.0
        self.current_bet = 0.0
        self.reset_deck()
        self.current_card = self.draw_card_from_deck()
        self.card_history.clear()
        self.scroll_offset = 0
        self.target_scroll_offset = 0
        self.animations.clear()
        self.lose_shake_active = False
        current_time = pygame.time.get_ticks()

        self.animations.append({
            'type': 'slide_in',
            'card': self.current_card,
            'start_pos': (self.card_x, self.card_y),
            'end_pos': (self.card_x, self.card_y),
            'start_time': current_time,
            'alpha': 255,
            'card_shake': False,
            'outline': 'green',
            'face_down': True,
            'flip_start': current_time + self.ANIMATION_DURATION,
            'flip_progress': 0.0,
            'duration': self.ANIMATION_DURATION
        })
        self.is_animating = True
        self.update_odds()

    def handle_event(self, event, mouse_pos):
        """Handle mouse scroll events for card history."""
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 4:  # Scroll up
                self.target_scroll_offset += 60
            elif event.button == 5:  # Scroll down
                self.target_scroll_offset -= 60

    def update(self, dt, mouse_pos):
        """Update game state, animations, and UI. Screen shake only on loss."""
        current_time = pygame.time.get_ticks()

        # Update screen shake for loss animation
        if self.lose_shake_active:
            elapsed = current_time - self.lose_shake_start
            progress = min(elapsed / self.LOSE_SHAKE_DURATION, 1.0)
            if progress >= 1.0:
                self.lose_shake_active = False

        # Update animations
        self.is_animating = any(anim['type'] in ['slide_in', 'slide_out'] for anim in self.animations)
        for anim in self.animations[:]:
            duration = anim.get('duration', self.ANIMATION_DURATION)
            elapsed = current_time - anim['start_time']
            progress = min(elapsed / duration, 1.0)
            eased = progress * progress * (3 - 2 * progress)  # Ease-in-out
            if anim['type'] == 'slide_in':
                anim['current_x'] = anim['start_pos'][0] + (anim['end_pos'][0] - anim['start_pos'][0]) * eased
                anim['current_y'] = anim['start_pos'][1] + (anim['end_pos'][1] - anim['start_pos'][1]) * eased
                anim['alpha'] = 255
                anim['shake_offset_x'] = 0
                anim['shake_offset_y'] = 0
                # Update flip progress
                if 'flip_start' in anim and current_time >= anim['flip_start']:
                    flip_elapsed = current_time - anim['flip_start']
                    anim['flip_progress'] = min(flip_elapsed / self.FLIP_DURATION, 1.0)
                    if anim['flip_progress'] >= 1.0:
                        anim['face_down'] = False
                if progress >= 1.0 and anim['flip_progress'] >= 1.0:
                    self.animations.remove(anim)
                    if self.wrong_pick:
                        self.game_state = 'lost'
                        self.lose_shake_active = True
                        self.lose_shake_start = current_time
                        self.wrong_pick = False
            elif anim['type'] == 'slide_out':
                anim['current_x'] = anim['start_pos'][0] + (anim['end_pos'][0] - anim['start_pos'][0]) * eased
                anim['current_y'] = anim['start_pos'][1] + (anim['end_pos'][1] - anim['start_pos'][1]) * eased
                anim['alpha'] = 255 * (1 - progress)
                if progress >= 1.0:
                    self.animations.remove(anim)

        # Update history card animations
        for hist_card in self.card_history:
            elapsed = current_time - hist_card['start_time']
            progress = min(elapsed / self.ANIMATION_DURATION, 1.0)
            eased = progress * progress * (3 - 2 * progress)
            hist_card['current_x'] = hist_card['start_pos'][0] + (hist_card['end_pos'][0] - hist_card['start_pos'][0]) * eased
            hist_card['current_y'] = hist_card['start_pos'][1] + (hist_card['end_pos'][1] - hist_card['start_pos'][1]) * eased
            if 'flip_start' in hist_card and current_time >= hist_card['flip_start']:
                flip_elapsed = current_time - hist_card['flip_start']
                hist_card['flip_progress'] = min(flip_elapsed / self.FLIP_DURATION, 1.0)
                if hist_card['flip_progress'] >= 1.0:
                    hist_card['face_down'] = False

        # Update history scroll
        total_width = len(self.card_history) * (self.small_card_width + 10) - 10
        offset = 350
        max_scroll = max(0, total_width - ((self.width-offset) - self.sidebar_width - 20))
        self.target_scroll_offset = max(-max_scroll, min(0, self.target_scroll_offset))
        if self.card_history and self.is_animating:
            latest_card_x = self.sidebar_width + 20 + (len(self.card_history) - 1) * (self.small_card_width + 10) + self.scroll_offset
            if latest_card_x + self.small_card_width > self.width - offset:
                self.target_scroll_offset -= (latest_card_x + self.small_card_width - (self.width - offset))
        self.scroll_offset += (self.target_scroll_offset - self.scroll_offset) * self.SCROLL_INTERPOLATION_SPEED

        # Update cashout button
        if 'cashout' in self.ui_manager.values:
            self.ui_manager.values['cashout'].text = f"Cashout {self.multiplier:.2f}x"
            self.ui_manager.values['cashout'].disabled = not (
                    self.game_state == "active" and not self.is_animating and self.streak > 0)

    def draw(self):
        """Render game elements with screen shake for loss animation."""
        self.screen.fill(self.colors['dark_bg'])
        self.draw_shoe()
        shake_surface = pygame.Surface((self.width, self.height), pygame.SRCALPHA)

        # Calculate screen shake offset
        shake_offset = (0, 0)
        if self.lose_shake_active:
            elapsed = pygame.time.get_ticks() - self.lose_shake_start
            progress = min(elapsed / self.LOSE_SHAKE_DURATION, 1.0)
            intensity = self.LOSE_SHAKE_INTENSITY * (1.0 - progress)
            shake_offset = (
                random.randint(-int(intensity), int(intensity)),
                random.randint(-int(intensity), int(intensity))
            )

        # Draw game elements on shake_surface
        self.draw_profit_strip(shake_surface)
        self.draw_card_history(shake_surface)
        self.draw_card_outline(self.ace_x, self.card_y + 20, (1, 'spades'), "Ace Being the Lowest", False,
                               shake_surface)
        self.draw_card_outline(self.king_x, self.card_y + 20, (13, 'spades'), "King Being the Highest", True,
                               shake_surface)

        # Draw current card
        if not any(anim['type'] in ['slide_in', 'slide_out'] for anim in self.animations) and self.current_card:
            card_surf = self.draw_card(self.current_card, self.card_width, self.card_height)
            # Apply outline based on history outcome, default to green if no outcome
            if self.card_history and self.card_history[-1]['card'] == self.current_card and self.game_state not in ['idle', 'won']:
                outcome = self.card_history[-1]['outcome']
                outline_color = (
                    self.colors['green'] if outcome in ["correct", None] else self.colors['red'] if outcome in [
                        "incorrect", None] else self.colors['gray'])
                if self.card_history[-1].get('flip_progress', 1.0) >= 1.0:
                    pygame.draw.rect(card_surf, outline_color, (0, 0, self.card_width, self.card_height), 5,
                                     border_radius=10)
            shake_surface.blit(card_surf, (self.card_x, self.card_y))

        ordered_animations = []
        for anim in self.animations:
            if anim['type'] != "slide_out":
                ordered_animations.append(anim)
        for anim in self.animations:
            if anim['type'] == "slide_out":
                ordered_animations.append(anim)

        for anim in ordered_animations:
            if 'current_x' not in anim or 'current_y' not in anim:
                continue
            card_surf = self.draw_card(anim['card'], self.card_width, self.card_height, anim.get('face_down', False), anim.get('flip_progress', 1.0))
            card_surf.set_alpha(int(anim['alpha']))
            shake_offset_x = anim.get('shake_offset_x', 0)
            shake_offset_y = anim.get('shake_offset_y', 0)
            if anim.get('flip_progress', 1.0) >= 1.0 and anim.get('outline'):
                outline_color = self.colors[anim['outline']]
                pygame.draw.rect(card_surf, outline_color, (0, 0, self.card_width, self.card_height), 5, border_radius=10)
            shake_surface.blit(card_surf, (anim['current_x'] + shake_offset_x, anim['current_y'] + shake_offset_y))

        # Blit shake_surface with offset for playing area
        playing_area = shake_surface.subsurface((self.sidebar_width, 0, self.width - self.sidebar_width, self.height))
        self.screen.blit(playing_area, (self.sidebar_width + shake_offset[0], shake_offset[1]))

        # Blit sidebar without shake
        sidebar_area = shake_surface.subsurface((0, 0, self.sidebar_width, self.height))
        self.screen.blit(sidebar_area, (0, 0))

        # Draw UI
        self.ui_manager.draw(self.screen)

    def draw_card(self, card, width, height, face_down=False, flip_progress=1.0):
        """Draw a card with value and suit, handling face-down and flip animation."""
        value, suit = card
        surf = pygame.Surface((width, height), pygame.SRCALPHA)
        scale = abs(math.cos(flip_progress * math.pi))
        scaled_width = int(width * scale)
        card_surf = pygame.Surface((width, height), pygame.SRCALPHA)

        if flip_progress < 0.5:
            # Draw back of card
            pygame.draw.rect(card_surf, self.colors['blue'], (0, 0, width, height), border_radius=10)
            pygame.draw.rect(card_surf, self.colors['white'], (0, 0, width, height), 4, border_radius=10)
        else:
            # Draw front of card
            pygame.draw.rect(card_surf, self.colors['white'], (0, 0, width, height), border_radius=10)
            value_text = {1: 'A', 11: 'J', 12: 'Q', 13: 'K'}.get(value, str(value))
            suit_symbols = {'hearts': '♥', 'diamonds': '♦', 'clubs': '♣', 'spades': '♠'}
            suit_color = self.colors['red'] if suit in ['hearts', 'diamonds'] else self.colors['black']
            font = self.card_font if width > 150 else pygame.font.SysFont('Arial', 25, bold=True)
            symbol_font = self.symbol_font if width > 150 else pygame.font.SysFont('Arial', 30, bold=True)
            rank_surf = font.render(value_text, True, suit_color)
            suit_surf = symbol_font.render(suit_symbols[suit], True, suit_color)
            card_surf.blit(rank_surf, (10, 10))
            card_surf.blit(suit_surf, (10, 40))

        scaled_surf = pygame.transform.scale(card_surf, (scaled_width, height))
        surf.blit(scaled_surf, ((width - scaled_width) // 2, 0))
        return surf

    def draw_shoe(self):
        shoe_surf = pygame.Surface((self.card_width * 4, self.card_height * 4), pygame.SRCALPHA)
        num_of_cards = 52
        offset_y = 0.9
        offset_x = 0.9 / 4
        for i in range(num_of_cards):
            pygame.draw.rect(shoe_surf, self.colors['blue'],
                             (i * offset_x, num_of_cards * offset_y - i * offset_y, self.card_width, self.card_height), border_radius=10)
            pygame.draw.rect(shoe_surf, self.colors['white'],
                             (i * offset_x, num_of_cards * offset_y - i * offset_y, self.card_width, self.card_height), 1 if i < 50 else 4, border_radius=10)
        self.screen.blit(shoe_surf, (self.card_x - num_of_cards * offset_x, self.card_y))

    def draw_card_outline(self, x, y, card, text, arrow_up, surface):
        """Draw card outline with centered arrow, tip line, and directional line."""
        value, _ = card
        color = "dark_gray"
        width, height = self.card_width * 0.7, self.card_height * 0.7
        outline_surf = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(outline_surf, self.colors[color], (0, 0, width, height), 2,
                         border_radius=20)

        # Draw card value
        value_text = {1: 'A', 11: 'J', 12: 'Q', 13: 'K'}.get(value, str(value))
        font = pygame.font.SysFont('Arial', 25, bold=True)
        rank_surf = font.render(value_text, True, self.colors[color])
        outline_surf.blit(rank_surf, (10, 10))

        # Draw centered arrow and tip line
        arrow_center_x = width // 2
        arrow_center_y = height // 2
        arrow_color = self.colors[color]
        if arrow_up:
            # Upward arrow for King
            pygame.draw.polygon(outline_surf, arrow_color, [
                (arrow_center_x, arrow_center_y - 20),
                (arrow_center_x - 20, arrow_center_y + 20),
                (arrow_center_x + 20, arrow_center_y + 20)
            ])
            # Line at arrow tip
            pygame.draw.line(outline_surf, arrow_color, (60, arrow_center_y - 25),
                             (width - 60, arrow_center_y - 25), 2)
        else:
            # Downward arrow for Ace
            pygame.draw.polygon(outline_surf, arrow_color, [
                (arrow_center_x, arrow_center_y + 20),
                (arrow_center_x - 20, arrow_center_y - 20),
                (arrow_center_x + 20, arrow_center_y - 20)
            ])
            # Line at arrow tip
            pygame.draw.line(outline_surf, arrow_color, (60, arrow_center_y + 25),
                             (width - 60, arrow_center_y + 25), 2)

        surface.blit(outline_surf, (x - width // 2, y))

        # Draw label text with shadow
        text_render = self.fonts['very_small'].render(text, True, self.colors["white"])
        text_width = text_render.get_width() + 10
        text_surf = pygame.Surface((text_width, 40), pygame.SRCALPHA)
        shadow_surf = self.fonts['very_small'].render(text, True, self.colors['dark_bg'])
        text_rect = text_render.get_rect(center=(text_width // 2, 20))
        text_surf.blit(shadow_surf, text_rect.move(1, 1))
        text_surf.blit(text_render, text_rect)
        surface.blit(text_surf, (x - text_width // 2, y + height + 10))

    def draw_profit_strip(self, surface):
        """Draw profit strip with odds and multiplier."""
        strip_width = self.width - self.sidebar_width - 40
        strip_rect = pygame.Rect(self.sidebar_width + 20, self.profit_strip_y, strip_width, 50)
        pygame.draw.rect(surface, self.colors['tile_light'], strip_rect, border_radius=6)
        pygame.draw.rect(surface, self.colors['hover'], strip_rect, 2, border_radius=6)
        prob_higher, prob_lower = self.calculate_odds()
        mult_higher = self.calculate_multiplier(prob_higher)
        mult_lower = self.calculate_multiplier(prob_lower)
        total_multiplier = 1.0
        for hist_card in self.card_history:
            if hist_card['outcome'] == "correct" and hist_card['multiplier'] is not None:
                total_multiplier *= hist_card['multiplier']
        text_y = strip_rect.centery - self.label_font.get_height() // 2
        higher_label = "Same" if self.current_card and self.current_card[0] == 13 else "Higher" if self.current_card and \
                                                                                                   self.current_card[
                                                                                                       0] == 1 else "Higher or Same"
        lower_label = "Same" if self.current_card and self.current_card[0] == 1 else "Lower" if self.current_card and \
                                                                                                self.current_card[
                                                                                                    0] == 13 else "Lower or Same"
        higher_text = f"{higher_label}: {mult_higher:.2f}x"
        higher_surf = self.fonts['very_small'].render(higher_text, True, self.colors['white'])
        shadow_higher = self.fonts['very_small'].render(higher_text, True, self.colors['dark_bg'])
        surface.blit(shadow_higher, (strip_rect.left + 10 + 1, text_y + 1))
        surface.blit(higher_surf, (strip_rect.left + 10, text_y))
        lower_text = f"{lower_label}: {mult_lower:.2f}x"
        lower_surf = self.fonts['very_small'].render(lower_text, True, self.colors['white'])
        shadow_lower = self.fonts['very_small'].render(lower_text, True, self.colors['dark_bg'])
        surface.blit(shadow_lower, (strip_rect.centerx - lower_surf.get_width() // 2 + 1, text_y + 1))
        surface.blit(lower_surf, (strip_rect.centerx - lower_surf.get_width() // 2, text_y))
        total_multiplier_text = f"Total Multiplier: {total_multiplier:.2f}x"
        total_multiplier_surf = self.fonts['very_small'].render(total_multiplier_text, True, self.colors['white'])
        shadow_total = self.fonts['very_small'].render(total_multiplier_text, True, self.colors['dark_bg'])
        surface.blit(shadow_total, (strip_rect.right - total_multiplier_surf.get_width() - 10 + 1, text_y + 1))
        surface.blit(total_multiplier_surf, (strip_rect.right - total_multiplier_surf.get_width() - 10, text_y))

    def draw_card_history(self, surface):
        """Draw card history with sliding animation and synchronized flip."""
        for i, hist_card in enumerate(self.card_history):
            # Use animated position during slide and flip, static position afterward
            slide_progress = min((pygame.time.get_ticks() - hist_card['start_time']) / self.ANIMATION_DURATION, 1.0)
            base_x = hist_card['current_x'] if slide_progress < 1.0 else hist_card['end_pos'][0]
            x = base_x + self.scroll_offset
            y = hist_card['current_y'] if slide_progress < 1.0 else self.history_y
            if x + self.small_card_width < self.sidebar_width + 20 or x > self.width - 20:
                continue
            card_surf = self.draw_card(hist_card['card'], self.small_card_width, self.small_card_height, hist_card.get('face_down', False), hist_card.get('flip_progress', 1.0))
            surface.blit(card_surf, (x, y))
            if self.game_state not in ['idle', 'won'] and hist_card.get('flip_progress', 1.0) >= 1.0:
                outline_color = self.colors['green'] if hist_card['outcome'] == "correct" else self.colors[
                    'red'] if hist_card['outcome'] == "incorrect" else self.colors['gray']
                outline_thickness = 7 if self.game_state == "lost" and hist_card['outcome'] == "incorrect" and i == len(
                    self.card_history) - 1 else 5
                pygame.draw.rect(surface, outline_color,
                                 (x, y, self.small_card_width, self.small_card_height),
                                 outline_thickness, border_radius=10)