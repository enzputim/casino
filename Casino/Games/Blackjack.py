import pygame
import random
import math
from Game import Game

class Blackjack(Game):
    name = "Blackjack"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.game_state = "idle"  # States: "idle", "active", "dealing", "insurance", "won", "lost"

        # Card and deck setup
        self.decks = 8
        multiplier = 1.3
        self.card_width = 120 * multiplier
        self.card_height = 180 * multiplier
        self.card_spacing = 50
        self.y_offset = 30
        self.SPLIT_OFFSET = 200
        self.DEAL_DURATION = 500
        self.FLIP_DURATION = 300
        self.FADE_DURATION = 500
        self.RESULT_DELAY = 15000

        # Game state
        self.deck = []
        self.player_hands = [[]]
        self.dealer_hand = []
        self.player_totals = [0]
        self.dealer_total = 0
        self.current_hand_index = 0
        self.current_bet = 1.0
        self.bets = [0.0]
        self.insurance_bet = 0.0
        self.split_count = [0]
        self.hand_completed = [False]
        self.hand_outcomes = []
        self.player_hand_positions = []

        # Animation and UI state
        self.card_animations = []
        self.deal_queue = []
        self.fade_out_alpha = 255
        self.fade_out_start = 0
        self.fading_out = False
        self.result_delay_start = 0
        self.dealer_draw_index = 0
        self.initial_deal_in_progress = False
        self.player_turn_complete = False
        self.buttons_disabled = False
        self.double_down_pending = False
        self.can_insure = False
        self.insurance_choice_made = False

        # Positions
        self.shoe_pos = (self.width - self.card_width / 2 + 10, self.card_height / 2 - 10)
        self.player_base_pos = (self.sidebar_width + (self.width - self.sidebar_width) // 2, self.height - 250)
        self.dealer_base_pos = (self.sidebar_width + (self.width - self.sidebar_width) // 2, 200)

        # Fonts
        self.card_font = pygame.font.SysFont('Arial', 35, bold=True)
        self.symbol_font = pygame.font.SysFont('Arial', 40, bold=True)
        self.text_font = pygame.font.SysFont('Arial', 20, bold=True)
        self.insurance_font = pygame.font.SysFont('Arial', 20, bold=True)

        self.init_deck()
        self.reset_positions()
        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def handle_event(self, *args):
        pass

    def init_deck(self):
        """Initialize an 8-deck shoe."""
        suits = ['♠', '♥', '♦', '♣']
        ranks = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']
        self.deck = [(rank, suit) for _ in range(self.decks) for suit in suits for rank in ranks]
        random.shuffle(self.deck)

    def draw_card(self):
        """Draw a card from the deck."""
        return self.deck.pop()

    def calculate_total(self, hand):
        """Calculate the total value of a hand, handling Aces."""
        total = 0
        aces = 0
        for rank, _ in hand:
            if rank in ['J', 'Q', 'K']:
                total += 10
            elif rank == 'A':
                aces += 1
            else:
                total += int(rank)
        for _ in range(aces):
            if total + 11 <= 21:
                total += 11
            else:
                total += 1
        return total

    def is_natural_blackjack(self, hand, dealer=False):
        """Check if the hand is a natural blackjack (Ace + 10-value card as initial two cards)."""
        if len(hand) != 2:
            return False
        ranks = [card[0] for card in hand]
        return ('A' in ranks and any(rank in ['10', 'J', 'Q', 'K'] for rank in ranks)) and (len(self.player_hands) <= 1 or dealer)

    def has_ten_value_upcard(self):
        """Check if the dealer's upcard is a 10-value card."""
        if not self.dealer_hand:
            return False
        return self.dealer_hand[0][0] in ['10', 'J', 'Q', 'K']

    def reset_positions(self):
        """Reset player hand positions."""
        self.player_hand_positions = [self.player_base_pos]

    def configure_ui(self):
        """Configure UI components using UIManager."""
        self.ui_manager.reset_layouts()

        # Bet amount input
        self.ui_manager.add_bet_amount(
            initial_value=self.current_bet,
            dynamic_max_func=self.get_balance,
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "dealing_visibility": "hidden",
                "insurance_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Bet button
        self.ui_manager.add_bet_button(
            text="Bet",
            callback=self.start_game,
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "hidden",
                "dealing_visibility": "hidden",
                "insurance_visibility": "hidden",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            }
        )

        # Active buttons (Hit and Stand)
        self.ui_manager.add_active_button_row(
            buttons=[
                ("hit", "Hit", "green", self.hit),
                ("stand", "Stand", "yellow", self.stand)
            ],
            button_width=158,
            behaviors={
                "idle_visibility": "hidden",
                "dealing_visibility": "hidden",
                "insurance_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Active buttons (Double and Split)
        self.ui_manager.add_active_button_row(
            buttons=[
                ("double", "Double", "blue", self.double_down),
                ("split", "Split", "purple", self.split)
            ],
            button_width=158,
            behaviors={
                "idle_visibility": "hidden",
                "dealing_visibility": "hidden",
                "insurance_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Insurance buttons
        self.ui_manager.add_active_button_row(
            buttons=[
                ("accept_insurance", "Accept", "gold", self.accept_insurance),
                ("decline_insurance", "Decline", "red", self.decline_insurance)
            ],
            button_width=158,
            y=280,
            behaviors={
                "idle_visibility": "hidden",
                "active_visibility": "hidden",
                "dealing_visibility": "hidden",
                "won_visibility": "hidden",
                "lost_visibility": "hidden",
                "insurance_visibility": "visible"
            }
        )

    def start_game(self):
        """Start a new game round."""
        if self.get_balance() < self.ui_manager.get_value('bet_amount') or self.game_state in ["active", "dealing", "insurance"]:
            return
        self.reset_game()
        self.current_bet = self.ui_manager.get_value('bet_amount')
        self.bets = [self.current_bet]
        self.update_balance(-self.current_bet)
        self.game_state = "dealing"
        self.initial_deal_in_progress = True
        self.deal_initial_cards()

    def reset_game(self):
        """Reset the game state for a new round."""
        self.init_deck()  # Reshuffle deck for new hand
        self.player_hands = [[]]
        self.current_hand_index = 0
        self.dealer_hand = []
        self.player_totals = [0]
        self.dealer_total = 0
        self.card_animations = []
        self.deal_queue = []
        self.player_hand_positions = [self.player_base_pos]
        self.bets = [0.0]
        self.hand_completed = [False]
        self.split_count = [0]
        self.initial_deal_in_progress = False
        self.insurance_bet = 0.0
        self.can_insure = False
        self.insurance_choice_made = False
        self.hand_outcomes = []
        self.fade_out_alpha = 255
        self.fading_out = False
        self.result_delay_start = 0
        self.dealer_draw_index = 0
        self.player_turn_complete = False
        self.buttons_disabled = False
        self.double_down_pending = False

    def deal_initial_cards(self):
        """Queue the initial cards for alternating dealing: player, dealer, player, dealer."""
        # Deal cards in alternating order
        self.player_hands[0].append(self.draw_card())
        self.dealer_hand.append(self.draw_card())
        self.player_hands[0].append(self.draw_card())
        self.dealer_hand.append(self.draw_card())

        current_time = pygame.time.get_ticks()
        deal_order = [
            (self.player_hands[0][0], self.player_base_pos, 0, False, 0),  # Player's first card
            (self.dealer_hand[0], self.dealer_base_pos, 0, False, -1),    # Dealer's first card
            (self.player_hands[0][1], self.player_base_pos, 1, False, 0),  # Player's second card
            (self.dealer_hand[1], self.dealer_base_pos, 1, True, -1)      # Dealer's second card (face down)
        ]

        for card, base_pos, card_index, face_down, hand_index in deal_order:
            end_pos = (base_pos[0] + card_index * self.card_spacing, base_pos[1] + card_index * self.y_offset)
            self.deal_queue.append({
                'card': card,
                'start_pos': self.shoe_pos,
                'end_pos': end_pos,
                'face_down': face_down,
                'start_time': current_time,
                'skip_initial_flip': face_down,
                'hand_index': hand_index
            })
            current_time += 300

    def hit(self):
        """Player takes another card."""
        if (self.game_state != "active" or
            self.hand_completed[self.current_hand_index] or
            self.buttons_disabled or
            self.deal_queue or
            any(anim['flip_progress'] < 1.0 for anim in self.card_animations if not anim.get('skip_initial_flip', False))):
            return
        # Prevent hitting on split Aces
        if self.split_count[self.current_hand_index] > 0 and self.player_hands[self.current_hand_index][0][0] == 'A':
            return
        self.buttons_disabled = True
        current_hand = self.player_hands[self.current_hand_index]
        card = self.draw_card()
        current_hand.append(card)
        base_pos = self.player_hand_positions[self.current_hand_index]
        end_pos = (base_pos[0] + (len(current_hand) - 1) * self.card_spacing, base_pos[1] + (len(current_hand) - 1) * self.y_offset)
        self.deal_queue.append({
            'card': card,
            'start_pos': self.shoe_pos,
            'end_pos': end_pos,
            'face_down': False,
            'start_time': pygame.time.get_ticks(),
            'skip_initial_flip': False,
            'hand_index': self.current_hand_index
        })

    def stand(self):
        """Player stands, ending their turn for the current hand."""
        if self.game_state != "active" or self.hand_completed[self.current_hand_index] or self.buttons_disabled:
            return
        self.hand_completed[self.current_hand_index] = True
        self.next_hand_or_dealer()

    def double_down(self):
        """Double the bet, take one card, and stand."""
        if (self.game_state != "active" or
            self.hand_completed[self.current_hand_index] or
            self.buttons_disabled or
            self.get_balance() < self.bets[self.current_hand_index] or
            len(self.player_hands[self.current_hand_index]) != 2):
            return
        self.update_balance(-self.bets[self.current_hand_index])
        self.bets[self.current_hand_index] *= 2
        self.hit()
        self.hand_completed[self.current_hand_index] = True
        self.double_down_pending = True  # Set flag to handle next hand transition

    def split(self):
        """Split a pair into two hands with simple side-moving animation."""
        if (self.game_state != "active" or
                self.hand_completed[self.current_hand_index] or
                self.buttons_disabled or
                len(self.player_hands[self.current_hand_index]) != 2 or
                self.player_hands[self.current_hand_index][0][0] != self.player_hands[self.current_hand_index][1][0] or
                len(self.player_hands) >= 2 or
                self.get_balance() < self.bets[self.current_hand_index] or
                self.split_count[self.current_hand_index] > 0):
            return

        self.buttons_disabled = True
        # Split the hand
        current_hand = self.player_hands[self.current_hand_index]
        new_hand = [current_hand.pop()]  # Move second card to new hand
        self.player_hands.insert(self.current_hand_index + 1, new_hand)
        self.bets.insert(self.current_hand_index + 1, self.bets[self.current_hand_index])
        self.update_balance(-self.bets[self.current_hand_index])
        self.player_totals.insert(self.current_hand_index + 1, 0)
        self.hand_completed.insert(self.current_hand_index + 1, False)
        self.split_count.insert(self.current_hand_index + 1, self.split_count[self.current_hand_index] + 1)

        # Update hand positions
        while len(self.player_hand_positions) < len(self.player_hands):
            self.player_hand_positions.append(self.player_base_pos)
        self.player_hand_positions[self.current_hand_index] = (
            self.player_base_pos[0] - self.SPLIT_OFFSET,
            self.player_base_pos[1]
        )
        self.player_hand_positions[self.current_hand_index + 1] = (
            self.player_base_pos[0] + self.SPLIT_OFFSET,
            self.player_base_pos[1]
        )

        # Update animations for existing cards
        current_time = pygame.time.get_ticks()
        new_animations = []
        for anim in self.card_animations:
            if anim.get('hand_index', -1) == self.current_hand_index:
                # First card is at base position, second card is at offset position
                is_first_card = anim['end_pos'] == (self.player_base_pos[0], self.player_base_pos[1])
                if is_first_card:
                    # First card moves to left hand
                    new_anim = anim.copy()
                    new_anim['start_pos'] = anim['current_pos'] if 'current_pos' in anim else anim['end_pos']
                    new_anim['end_pos'] = (
                        self.player_hand_positions[self.current_hand_index][0],
                        self.player_hand_positions[self.current_hand_index][1]
                    )
                    new_anim['start_time'] = current_time
                    new_anim['duration'] = self.DEAL_DURATION
                    new_anim['flip_progress'] = 1.0
                    new_anim['hand_index'] = self.current_hand_index
                    new_animations.append(new_anim)
                else:
                    # Second card moves to right hand
                    new_anim = anim.copy()
                    new_anim['start_pos'] = anim['current_pos'] if 'current_pos' in anim else anim['end_pos']
                    new_anim['end_pos'] = (
                        self.player_hand_positions[self.current_hand_index + 1][0],
                        self.player_hand_positions[self.current_hand_index + 1][1]
                    )
                    new_anim['start_time'] = current_time
                    new_anim['duration'] = self.DEAL_DURATION
                    new_anim['flip_progress'] = 1.0
                    new_anim['hand_index'] = self.current_hand_index + 1
                    new_animations.append(new_anim)
            else:
                # Preserve dealer card animations
                new_animations.append(anim)
        self.card_animations = new_animations

        # Deal one card to each hand
        is_ace_split = current_hand[0][0] == 'A'
        for hand_index, hand in enumerate(self.player_hands[self.current_hand_index:self.current_hand_index + 2]):
            card = self.draw_card()
            hand.append(card)
            base_pos = self.player_hand_positions[self.current_hand_index + hand_index]
            end_pos = (
                base_pos[0] + (len(hand) - 1) * self.card_spacing,
                base_pos[1] + (len(hand) - 1) * self.y_offset
            )
            self.deal_queue.append({
                'card': card,
                'start_pos': self.shoe_pos,
                'end_pos': end_pos,
                'face_down': False,
                'start_time': current_time + hand_index * 300,
                'skip_initial_flip': False,
                'hand_index': self.current_hand_index + hand_index
            })
            # If splitting Aces, mark hand as complete after one card
            if is_ace_split:
                self.hand_completed[self.current_hand_index + hand_index] = True
        # Force transition to next hand or dealer after animations
        if is_ace_split:
            self.next_hand_or_dealer()
        self.update_button_states()

    def accept_insurance(self):
        """Accept the insurance offer."""
        if self.game_state != "insurance" or self.insurance_choice_made or self.buttons_disabled:
            return
        self.insurance_bet = self.bets[self.current_hand_index] / 2
        if self.get_balance() < self.insurance_bet:
            return
        self.update_balance(-self.insurance_bet)
        self.insurance_choice_made = True
        self.check_dealer_blackjack()

    def decline_insurance(self):
        """Decline the insurance offer."""
        if self.game_state != "insurance" or self.insurance_choice_made or self.buttons_disabled:
            return
        self.insurance_choice_made = True
        self.check_dealer_blackjack()

    def check_dealer_blackjack(self):
        """Check if dealer has blackjack and handle outcomes."""
        self.dealer_total = self.calculate_total(self.dealer_hand)
        dealer_has_blackjack = self.is_natural_blackjack(self.dealer_hand, dealer=True)

        # Check for blackjack if upcard is Ace (after insurance) or 10-value card
        if self.dealer_hand[0][0] == 'A' or self.has_ten_value_upcard():
            if dealer_has_blackjack:
                # Reveal dealer's hole card
                for anim in self.card_animations:
                    if anim['end_pos'][1] == self.dealer_base_pos[1] + self.y_offset and anim['face_down']:
                        anim['face_down'] = False
                        anim['flip_start'] = pygame.time.get_ticks()
                        anim['skip_initial_flip'] = False
                self.dealer_draw_index = 1  # Indicate hole card revealed
                self.hand_outcomes = []
                # Handle insurance payout
                if self.insurance_bet > 0:
                    self.update_balance(self.insurance_bet * 3)  # Pay 2:1 on insurance
                # Resolve all player hands
                for hand_index, hand in enumerate(self.player_hands):
                    player_has_blackjack = self.is_natural_blackjack(hand)
                    is_split = self.split_count[hand_index] > 0
                    if player_has_blackjack and not is_split:
                        self.hand_outcomes.append("push")
                        self.update_balance(self.bets[hand_index])  # Return original bet for push
                    else:
                        self.hand_outcomes.append("lose")
                self.game_state = "lost" if any(outcome == "lose" for outcome in self.hand_outcomes) else "won"
                self.result_delay_start = pygame.time.get_ticks()
                # Mark all hands as completed to prevent further actions
                self.hand_completed = [True] * len(self.player_hands)
                self.player_turn_complete = True
            else:
                if self.insurance_bet > 0:
                    self.insurance_bet = 0  # Lose insurance bet
                # If player has blackjack and dealer doesn't, pay out immediately
                any_natural_blackjack = any(self.is_natural_blackjack(hand) for hand_index, hand in enumerate(self.player_hands))
                if any_natural_blackjack:
                    # Reveal dealer's hole card
                    for anim in self.card_animations:
                        if anim['end_pos'][1] == self.dealer_base_pos[1] + self.y_offset and anim['face_down']:
                            anim['face_down'] = False
                            anim['flip_start'] = pygame.time.get_ticks()
                            anim['skip_initial_flip'] = False
                    self.dealer_draw_index = 1
                    self.hand_outcomes = []
                    for hand_index, hand in enumerate(self.player_hands):
                        player_has_blackjack = self.is_natural_blackjack(hand)
                        is_split = self.split_count[hand_index] > 0
                        if player_has_blackjack and not is_split:
                            self.hand_outcomes.append("win")
                            self.update_balance(self.bets[hand_index] * 2.5)  # 3:2 payout for natural blackjack
                        else:
                            self.hand_outcomes.append("lose")
                    self.game_state = "won"
                    self.result_delay_start = pygame.time.get_ticks()
                    self.hand_completed = [True] * len(self.player_hands)
                    self.player_turn_complete = True
                else:
                    self.game_state = "active"
                    self.update_button_states()
        else:
            self.game_state = "active"
            self.update_button_states()

    def next_hand_or_dealer(self):
        """Move to the next hand or mark player's turn as complete."""
        self.current_hand_index += 1
        while self.current_hand_index < len(self.player_hands) and self.hand_completed[self.current_hand_index]:
            self.current_hand_index += 1

        if self.current_hand_index >= len(self.player_hands):
            self.player_turn_complete = True
            # Only end game if all hands have outcomes or are busted
            if len(self.hand_outcomes) == len(self.player_hands) or all(self.player_totals[hand_index] > 21 for hand_index in range(len(self.player_hands))):
                if all(self.player_totals[hand_index] > 21 for hand_index in range(len(self.player_hands))):
                    self.hand_outcomes = ["lose" for _ in self.player_hands]
                    self.game_state = "lost"
                    self.result_delay_start = pygame.time.get_ticks()
                elif self.hand_outcomes:
                    # Determine overall game state based on outcomes
                    if any(outcome in ["win", "push"] for outcome in self.hand_outcomes):
                        self.game_state = "won"
                    else:
                        self.game_state = "lost"
                    self.result_delay_start = pygame.time.get_ticks()
        else:
            self.update_button_states()

    def play_dealer_turn(self):
        """Dealer plays their turn, drawing cards one at a time."""
        # Skip dealer turn if all hands have outcomes
        if len(self.hand_outcomes) == len(self.player_hands):
            self.game_state = "won" if any(outcome == "win" for outcome in self.hand_outcomes) else "lost"
            self.result_delay_start = pygame.time.get_ticks()
            return

        self.game_state = "dealing"
        current_time = pygame.time.get_ticks()

        # Reveal dealer's hole card
        if self.dealer_draw_index == 0:
            for anim in self.card_animations:
                if anim['end_pos'][1] == self.dealer_base_pos[1] + self.y_offset and anim['face_down']:
                    anim['face_down'] = False
                    anim['flip_start'] = current_time
                    anim['skip_initial_flip'] = False
            self.dealer_draw_index = 1
            return

        # Dealer hits on 16 or less, stands on 17 or higher
        self.dealer_total = self.calculate_total(self.dealer_hand)
        dealer_must_hit = self.dealer_total <= 16

        if dealer_must_hit:
            card = self.draw_card()
            self.dealer_hand.append(card)
            end_pos = (self.dealer_base_pos[0] + (len(self.dealer_hand) - 1) * self.card_spacing, self.dealer_base_pos[1] + (len(self.dealer_hand) - 1) * self.y_offset)
            self.deal_queue.append({
                'card': card,
                'start_pos': self.shoe_pos,
                'end_pos': end_pos,
                'face_down': False,
                'start_time': current_time,
                'skip_initial_flip': False,
                'hand_index': -1
            })
            self.dealer_draw_index += 1
        else:
            self.determine_outcome()

    def determine_outcome(self):
        """Determine the outcome of each hand."""
        if len(self.hand_outcomes) == len(self.player_hands):
            return  # All outcomes already determined
        dealer_busts = self.dealer_total > 21
        dealer_has_blackjack = self.is_natural_blackjack(self.dealer_hand, dealer=True)
        for hand_index, hand in enumerate(self.player_hands):
            if hand_index < len(self.hand_outcomes) and self.hand_outcomes[hand_index]:
                continue  # Skip hands with pre-recorded outcomes
            total = self.player_totals[hand_index]
            player_has_blackjack = self.is_natural_blackjack(hand)
            is_split = self.split_count[hand_index] > 0
            if total > 21:
                self.hand_outcomes.append("lose")
            elif dealer_has_blackjack and not (player_has_blackjack and not is_split):
                self.hand_outcomes.append("lose")
            elif player_has_blackjack and not dealer_has_blackjack and not is_split:
                self.hand_outcomes.append("win")
                self.update_balance(self.bets[hand_index] * 2.5)  # 3:2 payout for natural blackjack
            elif dealer_busts or total > self.dealer_total:
                self.hand_outcomes.append("win")
                self.update_balance(self.bets[hand_index] * 2)  # 1:1 payout for non-blackjack wins
            elif total < self.dealer_total:
                self.hand_outcomes.append("lose")
            else:
                self.hand_outcomes.append("push")
                self.update_balance(self.bets[hand_index])  # Return original bet for push
        # Determine overall game state
        if any(outcome == "win" for outcome in self.hand_outcomes):
            self.game_state = "won"
        elif all(outcome == "push" for outcome in self.hand_outcomes):
            self.game_state = "won"
        else:
            self.game_state = "lost"
        self.result_delay_start = pygame.time.get_ticks()

    def update_button_states(self):
        """Update the visibility and interactivity of action buttons."""
        if (self.game_state != "active" or
            self.current_hand_index >= len(self.hand_completed) or
            self.hand_completed[self.current_hand_index] or
            self.buttons_disabled):
            self.ui_manager.values['hit'].disabled = True
            self.ui_manager.values['stand'].disabled = True
            self.ui_manager.values['double'].disabled = True
            self.ui_manager.values['split'].disabled = True
            return

        current_hand = self.player_hands[self.current_hand_index]
        self.ui_manager.values['hit'].disabled = False
        self.ui_manager.values['stand'].disabled = False

        can_split = (len(current_hand) == 2 and
                     current_hand[0][0] == current_hand[1][0] and
                     len(self.player_hands) < 2 and
                     self.get_balance() >= self.bets[self.current_hand_index] and
                     self.split_count[self.current_hand_index] == 0)
        self.ui_manager.values['split'].disabled = not can_split

        can_double = (len(current_hand) == 2 and
                      self.get_balance() >= self.bets[self.current_hand_index])
        self.ui_manager.values['double'].disabled = not can_double

        self.can_insure = (self.dealer_hand and
                          self.dealer_hand[0][0] == 'A' and
                          not self.insurance_choice_made and
                          len(self.dealer_hand) == 2)
        if self.can_insure and self.game_state != "insurance":
            self.game_state = "insurance"
            self.insurance_choice_made = False
            self.ui_manager.values['accept_insurance'].disabled = self.get_balance() < self.bets[self.current_hand_index] / 2
            self.ui_manager.values['decline_insurance'].disabled = False

    def update(self, dt, mouse_pos):
        """Update game state and animations."""
        current_time = pygame.time.get_ticks()

        if self.game_state == "insurance" and not self.insurance_choice_made:
            self.ui_manager.update(dt, mouse_pos)
            return

        # Handle deal queue
        if self.deal_queue:
            next_card = self.deal_queue[0]
            if not self.card_animations or (self.initial_deal_in_progress and current_time >= next_card['start_time']):
                deal_item = self.deal_queue.pop(0)
                self.card_animations.append({
                    'card': deal_item['card'],
                    'start_pos': deal_item['start_pos'],
                    'end_pos': deal_item['end_pos'],
                    'start_time': current_time,
                    'duration': self.DEAL_DURATION,
                    'face_down': deal_item['face_down'],
                    'flip_start': current_time + self.DEAL_DURATION,
                    'skip_initial_flip': deal_item['skip_initial_flip'],
                    'hand_index': deal_item.get('hand_index', -1)
                })
            elif not self.initial_deal_in_progress:
                if all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if not anim.get('skip_initial_flip', False)):
                    deal_item = self.deal_queue.pop(0)
                    self.card_animations.append({
                        'card': deal_item['card'],
                        'start_pos': deal_item['start_pos'],
                        'end_pos': deal_item['end_pos'],
                        'start_time': current_time,
                        'duration': self.DEAL_DURATION,
                        'face_down': deal_item['face_down'],
                        'flip_start': current_time + self.DEAL_DURATION,
                        'skip_initial_flip': deal_item['skip_initial_flip'],
                        'hand_index': deal_item.get('hand_index', -1)
                    })

        # Handle card animations
        for anim in self.card_animations:
            elapsed = current_time - anim['start_time']
            progress = min(elapsed / anim['duration'], 1.0)
            eased = progress * progress * (3 - 2 * progress)
            anim['current_pos'] = (
                anim['start_pos'][0] + (anim['end_pos'][0] - anim['start_pos'][0]) * eased,
                anim['start_pos'][1] + (anim['end_pos'][1] - anim['start_pos'][1]) * eased
            )
            if 'flip_progress' not in anim:
                anim['flip_progress'] = 0
            if not anim.get('skip_initial_flip', False) and current_time >= anim['flip_start']:
                flip_elapsed = current_time - anim['flip_start']
                anim['flip_progress'] = min(flip_elapsed / self.FLIP_DURATION, 1.0)
                if anim['flip_progress'] >= 1.0 and 'total_updated' not in anim:
                    for hand_index, hand in enumerate(self.player_hands):
                        if hand_index < len(self.player_totals):
                            if any(a['card'] in hand for a in self.card_animations if a['end_pos'][1] == self.player_hand_positions[hand_index][1] + (len(hand) - 1) * self.y_offset):
                                self.player_totals[hand_index] = self.calculate_total(hand)
                    if any(a['end_pos'][1] == self.dealer_base_pos[1] + (len(self.dealer_hand) - 1) * self.y_offset for a in self.card_animations):
                        self.dealer_total = self.calculate_total(self.dealer_hand)
                    anim['total_updated'] = True

        # Enable buttons after animations complete
        if self.buttons_disabled and not self.deal_queue:
            if all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if not anim.get('skip_initial_flip', False)):
                self.buttons_disabled = False
                self.update_button_states()

        # Handle double down completion
        if self.double_down_pending and not self.deal_queue:
            if all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if not anim.get('skip_initial_flip', False)):
                self.double_down_pending = False
                self.next_hand_or_dealer()

        # Synchronize lists
        while len(self.player_totals) < len(self.player_hands):
            self.player_totals.append(0)
        while len(self.bets) < len(self.player_hands):
            self.bets.append(self.current_bet)
        while len(self.hand_completed) < len(self.player_hands):
            self.hand_completed.append(False)
        while len(self.player_hand_positions) < len(self.player_hands):
            self.player_hand_positions.append(self.player_base_pos)
        while len(self.split_count) < len(self.player_hands):
            self.split_count.append(0)

        # Check initial dealing completion
        if self.game_state == "dealing" and not self.deal_queue and all('current_pos' in anim for anim in self.card_animations):
            if all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if not anim.get('skip_initial_flip', False)):
                if len(self.player_hands[0]) == 2 and len(self.dealer_hand) == 2 and self.dealer_draw_index == 0:
                    self.player_totals = [self.calculate_total(self.player_hands[0])]
                    self.hand_completed = [False]
                    self.bets = [self.current_bet]
                    self.initial_deal_in_progress = False
                    # Check for dealer blackjack if upcard is 10-value or Ace
                    if self.has_ten_value_upcard():
                        self.check_dealer_blackjack()
                    elif self.dealer_hand[0][0] == 'A':
                        self.game_state = "insurance"
                    elif self.is_natural_blackjack(self.player_hands[0]):
                        self.hand_outcomes = ["win"]
                        self.update_balance(self.bets[0] * 2.5)
                        self.game_state = "won"
                        self.result_delay_start = current_time
                    else:
                        self.game_state = "active"
                        self.update_button_states()
                elif self.dealer_draw_index > 0:
                    self.play_dealer_turn()

        # Update totals and check for auto-stand or bust
        for hand_index, hand in enumerate(self.player_hands):
            if hand_index < len(self.player_totals) and len(hand) > 0:
                if all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if anim['end_pos'][1] == self.player_hand_positions[hand_index][1] + (len(hand) - 1) * self.y_offset and not anim.get('skip_initial_flip', False)):
                    self.player_totals[hand_index] = self.calculate_total(hand)
                    if self.game_state == "active" and hand_index == self.current_hand_index and not self.hand_completed[hand_index]:
                        if self.player_totals[hand_index] >= 21:
                            self.hand_completed[hand_index] = True
                            if self.player_totals[hand_index] > 21:
                                if hand_index >= len(self.hand_outcomes):
                                    self.hand_outcomes.append("lose")
                            self.next_hand_or_dealer()

        # Start dealer turn if player's turn is complete
        if self.player_turn_complete and self.game_state == "active" and not self.deal_queue:
            if all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if not anim.get('skip_initial_flip', False)):
                self.play_dealer_turn()
                self.player_turn_complete = False

        # Handle fade-out
        if self.fading_out:
            elapsed = current_time - self.fade_out_start
            progress = min(elapsed / self.FADE_DURATION, 1.0)
            self.fade_out_alpha = 255 * (1 - progress)
            if progress >= 1.0:
                self.fading_out = False
                self.game_state = "idle"
                self.reset_game()

        # Start fade-out after result delay
        if self.game_state in ["won", "lost"] and not self.fading_out:
            if current_time - self.result_delay_start >= self.RESULT_DELAY:
                self.fading_out = True
                self.fade_out_start = current_time

        self.ui_manager.update(dt, mouse_pos)

    def start_card_animation(self, deal_item, current_time):
        """Start a card animation from a deal queue item."""
        self.card_animations.append({
            'card': deal_item['card'],
            'start_pos': deal_item['start_pos'],
            'end_pos': deal_item['end_pos'],
            'start_time': current_time,
            'duration': self.DEAL_DURATION,
            'face_down': deal_item['face_down'],
            'flip_start': current_time + self.DEAL_DURATION,
            'skip_initial_flip': deal_item['skip_initial_flip'],
            'hand_index': deal_item.get('hand_index', -1)
        })

    def update_totals(self, anim):
        """Update hand totals after card flip."""
        for i, hand in enumerate(self.player_hands):
            if i < len(self.player_totals) and any(
                    a['card'] in hand for a in self.card_animations
                    if a['end_pos'][1] == self.player_hand_positions[i][1] + (len(hand) - 1) * self.y_offset
            ):
                self.player_totals[i] = self.calculate_total(hand)
        if any(a['end_pos'][1] == self.dealer_base_pos[1] + (len(self.dealer_hand) - 1) * self.y_offset for a in
               self.card_animations):
            self.dealer_total = self.calculate_total(self.dealer_hand)

    def draw(self):
        """Draw the game screen."""
        self.screen.fill(self.colors['dark_bg'])

        # Draw shoe
        shoe_surf = pygame.Surface((self.card_width * 2, self.card_height * 2), pygame.SRCALPHA)
        for i in range(52):
            offset = i * 0.6
            pygame.draw.rect(shoe_surf, self.colors['blue'],
                             (offset / 2, -offset * 1.5, self.card_width, self.card_height), border_radius=10)
            pygame.draw.rect(shoe_surf, self.colors['white'],
                             (offset / 2, -offset * 1.5, self.card_width, self.card_height), 1 if i != 51 else 4, border_radius=10)
        self.screen.blit(shoe_surf, (self.shoe_pos[0] - self.card_width // 2, self.shoe_pos[1] - self.card_height // 2))

        # Draw payout text
        payout_text = "BLACKJACK PAYS 3 TO 2 | INSURANCE PAYS 2 TO 1"
        text_surf = self.text_font.render(payout_text, True, self.colors['white'])
        self.screen.blit(text_surf, (self.dealer_base_pos[0] - text_surf.get_width() // 2, self.height // 2))

        # Draw cards
        active_hand_rects = []
        for anim in self.card_animations:
            card = anim['card']
            pos = anim['current_pos']
            face_down = anim['face_down']
            flip_progress = anim['flip_progress']
            skip_initial_flip = anim.get('skip_initial_flip', False)
            hand_index = anim.get('hand_index', 0)

            scale = abs(math.cos(flip_progress * math.pi)) if not skip_initial_flip else 1.0
            scaled_width = int(self.card_width * scale)
            card_surf = pygame.Surface((self.card_width, self.card_height), pygame.SRCALPHA)

            # Determine outline color
            outline_color = None
            if hand_index >= 0 and hand_index < len(self.player_hands):
                hand = self.player_hands[hand_index]
                total = self.player_totals[hand_index] if hand_index < len(self.player_totals) else 0
                dealer_has_blackjack = self.is_natural_blackjack(self.dealer_hand, dealer=True)
                player_has_blackjack = self.is_natural_blackjack(hand)
                is_split = self.split_count[hand_index] > 0

                if total > 21:
                    outline_color = self.colors['red']
                elif hand_index < len(self.hand_outcomes) and self.game_state in ["won", "lost"]:
                    # Handle insurance with dealer blackjack (break even)
                    if self.insurance_bet > 0 and dealer_has_blackjack and not (player_has_blackjack and not is_split):
                        outline_color = self.colors['gray']
                    else:
                        outline_color = (
                            self.colors['green'] if self.hand_outcomes[hand_index] == "win" else
                            self.colors['red'] if self.hand_outcomes[hand_index] == "lose" else
                            self.colors['orange']
                        )
                elif player_has_blackjack and not is_split and not dealer_has_blackjack and self.dealer_draw_index > 0:
                    # Only show green for blackjack if dealer doesn't have blackjack and hole card is revealed
                    outline_color = self.colors['green']

            # Draw card
            if (skip_initial_flip and face_down) or flip_progress < 0.5:
                pygame.draw.rect(card_surf, self.colors['blue'], (0, 0, self.card_width, self.card_height),
                                 border_radius=10)
                pygame.draw.rect(card_surf, self.colors['white'], (0, 0, self.card_width, self.card_height), 4,
                                 border_radius=10)
            else:
                pygame.draw.rect(card_surf, self.colors['white'], (0, 0, self.card_width, self.card_height),
                                 border_radius=10)
                if outline_color:
                    pygame.draw.rect(card_surf, outline_color, (0, 0, self.card_width, self.card_height), 5,
                                     border_radius=10)
                rank_surf = self.card_font.render(card[0], True,
                                                  self.colors['black'] if card[1] in ['♠', '♣'] else self.colors['red'])
                suit_surf = self.symbol_font.render(card[1], True,
                                                    self.colors['black'] if card[1] in ['♠', '♣'] else self.colors[
                                                        'red'])
                card_surf.blit(rank_surf, (10, 10))
                card_surf.blit(suit_surf, (10, 40))

            scaled_surf = pygame.transform.scale(card_surf, (scaled_width, self.card_height))
            card_rect = scaled_surf.get_rect(center=pos)
            self.screen.blit(scaled_surf, card_rect)

            if self.game_state == "active" and hand_index == self.current_hand_index and anim['end_pos'][1] != self.dealer_base_pos[1]:
                active_hand_rects.append(card_rect)

        # Draw active hand outline for split hands
        if len(self.player_hands) > 1 and active_hand_rects and all(anim['flip_progress'] >= 1.0 for anim in self.card_animations if anim.get('hand_index', -1) == self.current_hand_index and not anim.get('skip_initial_flip', False)):
            min_x = min(rect.left for rect in active_hand_rects)
            min_y = min(rect.top for rect in active_hand_rects)
            max_x = max(rect.right for rect in active_hand_rects)
            max_y = max(rect.bottom for rect in active_hand_rects)
            hand_surf = pygame.Surface((max_x - min_x + 10, max_y - min_y + 10), pygame.SRCALPHA)
            for rect in active_hand_rects:
                rel_pos = (rect.centerx - min_x + 5, rect.centery - min_y + 5)
                card_surf = pygame.Surface((self.card_width, self.card_height), pygame.SRCALPHA)
                pygame.draw.rect(card_surf, self.colors['white'], (0, 0, self.card_width, self.card_height),
                                 border_radius=10)
                hand_surf.blit(card_surf, (rel_pos[0] - self.card_width // 2, rel_pos[1] - self.card_height // 2))
            mask = pygame.mask.from_surface(hand_surf)
            outline_points = mask.outline()
            if outline_points:
                adjusted_points = [(pt[0] + min_x - 5, pt[1] + min_y - 5) for pt in outline_points]
                pygame.draw.lines(self.screen, self.colors['blue'], False, adjusted_points, 7)

        # Draw player hand totals
        for i, hand in enumerate(self.player_hands):
            base_pos = self.player_hand_positions[i]
            total = self.player_totals[i] if i < len(self.player_totals) else 0
            if hand and all(
                    anim['flip_progress'] >= 1.0 for anim in self.card_animations
                    if anim['end_pos'][0] in [base_pos[0] + j * self.card_spacing for j in range(len(hand))]
                       and anim['end_pos'][1] in [base_pos[1] + j * self.y_offset for j in range(len(hand))]
                       and not anim.get('skip_initial_flip', False)
            ):
                dealer_has_blackjack = self.is_natural_blackjack(self.dealer_hand, dealer=True)
                player_has_blackjack = self.is_natural_blackjack(hand)
                is_split = self.split_count[i] > 0
                box_color = self.colors['gray']
                if total > 21:
                    box_color = self.colors['red']
                elif i < len(self.hand_outcomes) and self.game_state in ["won", "lost"]:
                    # Handle insurance with dealer blackjack (break even)
                    if self.insurance_bet > 0 and dealer_has_blackjack and not (player_has_blackjack and not is_split):
                        box_color = self.colors['gray']
                    else:
                        box_color = (
                            self.colors['green'] if self.hand_outcomes[i] == "win" else
                            self.colors['red'] if self.hand_outcomes[i] == "lose" else
                            self.colors['orange']
                        )
                elif player_has_blackjack and not is_split and not dealer_has_blackjack and self.dealer_draw_index > 0:
                    # Only show green for blackjack if dealer doesn't have blackjack and hole card is revealed
                    box_color = self.colors['green']
                total_text = self.text_font.render(str(total), True, self.colors['white'])
                box_width = total_text.get_width() + 50
                box_height = total_text.get_height() + 10
                box_surf = pygame.Surface((box_width, box_height), pygame.SRCALPHA)
                pygame.draw.rect(box_surf, box_color, (0, 0, box_width, box_height), border_radius=20)
                box_surf.blit(total_text, (25, 5))
                self.screen.blit(box_surf, (base_pos[0] + self.card_width / 1.5, base_pos[1] - self.card_height / 1.5))

        # Draw dealer total
        if self.dealer_hand:
            dealer_card_flipped = any(
                anim['flip_progress'] >= 1.0 for anim in self.card_animations
                if anim['end_pos'][0] == self.dealer_base_pos[0]
                and anim['end_pos'][1] == self.dealer_base_pos[1]
                and not anim.get('skip_initial_flip', False)
            )
            if dealer_card_flipped or self.dealer_draw_index > 0 or self.game_state in ["won", "lost"]:
                hole_card_anim = next(
                    (anim for anim in self.card_animations
                     if anim['end_pos'][0] == self.dealer_base_pos[0] + self.card_spacing
                     and anim['end_pos'][1] == self.dealer_base_pos[1] + self.y_offset),
                    None
                )
                dealer_total = self.calculate_total([self.dealer_hand[0]]) if (
                        hole_card_anim and (hole_card_anim['face_down'] or hole_card_anim['flip_progress'] < 1.0)
                ) else self.dealer_total
                total_text = self.text_font.render(str(dealer_total), True, self.colors['white'])
                box_width = total_text.get_width() + 50
                box_height = total_text.get_height() + 10
                box_surf = pygame.Surface((box_width, box_height), pygame.SRCALPHA)
                pygame.draw.rect(box_surf, self.colors['gray'], (0, 0, box_width, box_height), border_radius=20)
                box_surf.blit(total_text, (25, 5))
                self.screen.blit(box_surf, (
                self.dealer_base_pos[0] + self.card_width / 1.5, self.dealer_base_pos[1] - self.card_height / 1.5))

        # Apply fade-out
        if self.fading_out:
            overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
            overlay.fill(self.colors['dark_bg'])
            overlay.set_alpha(255 - int(self.fade_out_alpha))
            self.screen.blit(overlay, (0, 0))

        self.ui_manager.draw(self.screen)

        # Draw insurance text
        if self.game_state == "insurance" and not self.insurance_choice_made:
            insurance_text = "Insurance is being offered"
            insurance_surf = self.insurance_font.render(insurance_text, True, self.colors['white'])
            self.screen.blit(insurance_surf, (self.sidebar_width // 2 - insurance_surf.get_width() // 2, 250))
