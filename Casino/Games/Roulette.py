import pygame
import random
import math
from Game import Game
import pygame.gfxdraw


class Roulette(Game):
    name = "Roulette"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)
        self.fps = 60
        self.wheel_radius = 200
        self.ball_radius = 8
        self.spin_duration = 5000
        self.bounce_duration = 80
        self.base_bounce_amplitude = 9
        self.bounce_amplitude =self.base_bounce_amplitude
        self.number_tile_size = 60
        self.betting_area_height = 60
        self.chip_radius = 22

        # Game state
        self.game_state = "idle"
        self.wheel_center = (self.sidebar_width + (self.width-self.sidebar_width)/2, self.height//2 - self.wheel_radius)

        # Wheel and ball state
        self.wheel_angle = 0
        self.wheel_speed = 0
        self.base_wheel_speed = 7
        self.wheel_acceleration = -4
        self.ball_angle = 0
        self.ball_speed = 0
        self.base_ball_speed = 8
        self.ball_distance = self.wheel_radius * 0.95
        self.base_ball_acceleration = -2
        self.ball_acceleration = self.base_ball_acceleration
        self.min_ball_speed = 1
        self.spinning = False
        self.wheel_spinning = False
        self.spin_start_time = 0
        self.bounce_timer = 0
        self.bounce_offset = 0
        self.result_number = None
        self.result_color = None
        self.ball_stopped_position = None
        self.target_slot = None
        self.center_angle = 0
        self.center_spin_speed = 0

        # Betting state
        self.bets = {key: 0 for key in ["red", "black", "odd", "even", "1to18", "19to36", "1st12", "2nd12", "3rd12", "column1", "column2", "column3"]}
        self.number_bets = {i: 0 for i in range(37)}
        self.pending_bets = self.bets.copy()
        self.pending_number_bets = self.number_bets.copy()
        self.bet_history = []  # List to track bet order: [(bet_type, amount), ...]
        self.total_bet = 0
        self.current_win_amount = 0
        self.chip_value = 1.0

        # Board layout
        grid_width = (12 * (self.number_tile_size + 5))
        grid_height = self.number_tile_size * 5
        self.board_x = self.sidebar_width + ((self.width - self.sidebar_width) // 2 - grid_width/2)
        self.board_y = self.wheel_center[1] + self.wheel_radius + 50
        self.grid_bottom = self.board_y + grid_height

        # Roulette data
        self.numbers = [0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5,
                        24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26]
        self.red_numbers = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
        self.black_numbers = set(range(1, 37)) - self.red_numbers
        self.number_colors = {n: "red" if n in self.red_numbers else "black" if n else "green" for n in range(37)}
        self.column_numbers = {
            "column1": {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36},  # First column (leftmost)
            "column2": {2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32, 35},  # Second column
            "column3": {1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34}   # Third column
        }

        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

        self.set_draw_ball = False
        self.timer = 0

    def configure_ui(self):
        """Configure UI components to match Stakes.com layout."""
        self.ui_manager.reset_layouts()

        self.ui_manager.add_value_button(
            "chip_value", initial_value=1.0, label="Chip Value",
            dynamic_max_func=self.get_balance,
            sign=("$", "before"), integrals=False,
            behaviors={"active_visibility": "hidden", "won_visibility": "visible", "lost_visibility": "visible"}
        )

        self.ui_manager.add_text_label(
            x = self.wheel_center[0], y = self.grid_bottom + 45,
            text_callback=lambda: f"Total Bet: ${self.total_bet:.2f}",
            font_key='small', color_key='white',
            centered=True,
            behaviors={"lost_visibility": "hidden", "won_visibility": "hidden"},
        )

        self.ui_manager.add_text_label(
            x=self.wheel_center[0], y=self.grid_bottom + 45,
            text_callback=lambda: f"Total Profit: {"-" if self.current_win_amount -self.total_bet < 0 else ""}${abs(self.current_win_amount - self.total_bet):.2f}",
            font_key='small', color_key='white',
            behaviors={"idle_visibility": "hidden", "active_visibility": "hidden"},
            centered=True
        )

        self.ui_manager.add_bet_button(
            text="Bet", color_key='green',
            callback=self.start_spin,
            behaviors={"active_visibility": "hidden", "won_visibility": "visible", "lost_visibility": "visible"}
        )

        # Win box
        self.ui_manager.add_win_box(
            behaviors={
                "idle_visibility": "hidden",
                "active_visibility": "hidden",
                "lost_visibility": "hidden"
            }
        )

        # Position buttons below the grid and outside bets, one on each side
        grid_width = 12 * (self.number_tile_size + 5) - 5
        button_h = 50
        button_y = self.board_y + 3 * (self.number_tile_size + 5) + 5
        self.ui_manager.add_idle_button_row(
            [
                ("undo", "Undo", "tile_dark", self.undo_bet)
            ],
            button_width=self.number_tile_size, button_height=button_h,
            x=self.board_x - self.number_tile_size - 8, y=button_y,
            behaviors={'won_interactivity': "enabled", "lost_interactivity": "enabled",
                       "active_visibility": "hidden"}
        )
        self.ui_manager.add_idle_button_row(
            [
                ("clear", "Clear", "tile_dark", self.clear_bets)
            ],
            button_width=self.number_tile_size, button_height=button_h,
            x=self.board_x + grid_width + 8, y=button_y,
            behaviors={'won_interactivity': "enabled", "lost_interactivity": "enabled",
                       "active_visibility": "hidden"}
        )
        button_y += button_h + 15
        self.ui_manager.add_idle_button_row(
            [
                ("half", "½×", "tile_dark", self.half_bets)
            ],
            button_width=self.number_tile_size, button_height=button_h,
            x=self.board_x - self.number_tile_size - 8, y=button_y,
            behaviors={'won_interactivity': "enabled", "lost_interactivity": "enabled", "active_visibility": "hidden"}

        )
        self.ui_manager.add_idle_button_row(
            [
                ("double", "2×", "tile_dark", self.double_bets)
            ],
            button_width=self.number_tile_size, button_height=button_h,
            x=self.board_x + grid_width + 8, y=button_y,
            behaviors={'won_interactivity': "enabled", "lost_interactivity": "enabled",
                       "active_visibility": "hidden"}
        )

    def double_bets(self):
        self.reset_game()
        multiplier = 2
        if self.total_bet * multiplier > self.get_balance():
            multiplier = self.get_balance()/self.total_bet

        if multiplier <= 1:
            return

        self.total_bet *= multiplier
        for bet_type in self.pending_bets:
            self.pending_bets[bet_type] *= multiplier
        for num in self.pending_number_bets:
            self.pending_number_bets[num] *= multiplier

    def half_bets(self):
        self.reset_game()
        if self.total_bet * 0.5 > 0.25:
            self.total_bet *= 0.5
            for bet_type in self.pending_bets:
                self.pending_bets[bet_type] *= 0.5
            for num in self.pending_number_bets:
                self.pending_number_bets[num] *= 0.5

    def place_bet(self, bet_type, subtract=False):
        """Stage a bet, allowing subtraction to zero even if chip value exceeds current bet."""
        if self.game_state not in ["idle", "won", "lost"]:
            return
        if self.game_state in ["won", "lost"]:
            self.reset_game()

        bet_amount = self.chip_value if not subtract else -self.chip_value
        current_total = self.total_bet + bet_amount
        if not subtract and current_total > self.get_balance():
            return

        if isinstance(bet_type, int):
            current_bet = self.pending_number_bets[bet_type]
            if subtract and current_bet == 0:
                return
            new_bet = max(0, current_bet + bet_amount)
            bet_change = new_bet - current_bet
            if bet_change < 0 and self.total_bet + bet_change < 0:
                return
            self.pending_number_bets[bet_type] = new_bet
            self.total_bet += bet_change
            if not subtract:  # Only record additions to bet history
                self.bet_history.append((bet_type, bet_amount))
        elif bet_type in self.pending_bets:
            current_bet = self.pending_bets[bet_type]
            if subtract and current_bet == 0:
                return
            new_bet = max(0, current_bet + bet_amount)
            bet_change = new_bet - current_bet
            if bet_change < 0 and self.total_bet + bet_change < 0:
                return
            self.pending_bets[bet_type] = new_bet
            self.total_bet += bet_change
            if not subtract:  # Only record additions to bet history
                self.bet_history.append((bet_type, bet_amount))

    def undo_bet(self):
        """Undo the last staged bet."""
        if self.total_bet == 0 or not self.bet_history:
            return
        self.reset_game()
        # Pop the last bet from history
        bet_type, amount = self.bet_history.pop()
        # Undo the bet
        if isinstance(bet_type, int):
            self.pending_number_bets[bet_type] -= amount
            self.total_bet -= amount
        else:
            self.pending_bets[bet_type] -= amount
            self.total_bet -= amount

    def clear_bets(self):
        """Clear all staged bets."""
        self.reset_game()
        for bet_type in self.pending_bets:
            self.pending_bets[bet_type] = 0
        for num in self.pending_number_bets:
            self.pending_number_bets[num] = 0
        self.total_bet = 0
        self.bet_history = []  # Clear the bet history

    def start_spin(self):
        """Start the wheel spin and deduct balance."""
        if self.wheel_spinning or self.total_bet == 0 or self.total_bet > self.get_balance():
            return
        self.reset_game()
        self.set_draw_ball = True
        self.game_state = "active"
        self.spinning = True
        self.wheel_spinning = True
        self.spin_start_time = pygame.time.get_ticks()
        self.center_spin_speed = -self.base_wheel_speed
        self.ball_speed = self.base_ball_speed
        self.wheel_speed = self.base_wheel_speed
        self.ball_angle = random.uniform(0, 2 * math.pi)
        self.result_number = random.randint(0, 36)
        self.result_color = self.number_colors[self.result_number]
        self.target_slot = self.numbers.index(self.result_number)
        self.current_win_amount = 0
        self.ball_stopped_position = None
        self.ball_acceleration = self.base_ball_acceleration
        self.bounce_amplitude = self.base_bounce_amplitude

        self.update_balance(-self.total_bet)
        self.bets = self.pending_bets.copy()
        self.number_bets = self.pending_number_bets.copy()

    def reset_game(self):
        """Reset game state for next round, preserving bets."""
        self.game_state = "idle"
        self.winning_bets = []
        self.result_number = None
        self.result_color = None
        self.ui_manager.stop_win_box()

    def calculate_payout(self):
        """Calculate total payout based on result, including column bets."""
        total_payout = 0
        winning_bets = []

        if self.number_bets[self.result_number] > 0:
            total_payout += self.number_bets[self.result_number] * 36
            winning_bets.append(self.result_number)

        if self.result_color == "red" and self.bets["red"] > 0:
            total_payout += self.bets["red"] * 2
            winning_bets.append("red")
        elif self.result_color == "black" and self.bets["black"] > 0:
            total_payout += self.bets["black"] * 2
            winning_bets.append("black")

        if self.result_number != 0:
            if self.result_number % 2 == 1 and self.bets["odd"] > 0:
                total_payout += self.bets["odd"] * 2
                winning_bets.append("odd")
            elif self.result_number % 2 == 0 and self.bets["even"] > 0:
                total_payout += self.bets["even"] * 2
                winning_bets.append("even")
            if 1 <= self.result_number <= 18 and self.bets["1to18"] > 0:
                total_payout += self.bets["1to18"] * 2
                winning_bets.append("1to18")
            elif 19 <= self.result_number <= 36 and self.bets["19to36"] > 0:
                total_payout += self.bets["19to36"] * 2
                winning_bets.append("19to36")

            # Updated dozen sets based on vertical grid layout
            first_12 = set(range(1, 13))  # Bottom row: 1 to 12
            second_12 = set(range(13, 25))  # Middle row: 13 to 24
            third_12 = set(range(25, 37))  # Top row: 25 to 36

            if self.result_number in first_12 and self.bets["1st12"] > 0:
                total_payout += self.bets["1st12"] * 3
                winning_bets.append("1st12")
            elif self.result_number in second_12 and self.bets["2nd12"] > 0:
                total_payout += self.bets["2nd12"] * 3
                winning_bets.append("2nd12")
            elif self.result_number in third_12 and self.bets["3rd12"] > 0:
                total_payout += self.bets["3rd12"] * 3
                winning_bets.append("3rd12")

            if self.result_number in self.column_numbers["column1"] and self.bets["column1"] > 0:
                total_payout += self.bets["column1"] * 3
                winning_bets.append("column1")
            elif self.result_number in self.column_numbers["column2"] and self.bets["column2"] > 0:
                total_payout += self.bets["column2"] * 3
                winning_bets.append("column2")
            elif self.result_number in self.column_numbers["column3"] and self.bets["column3"] > 0:
                total_payout += self.bets["column3"] * 3
                winning_bets.append("column3")

        return total_payout, winning_bets

    def handle_event(self, event, mouse_pos):
        """Handle mouse clicks for betting and UI interaction."""
        if event.type == pygame.MOUSEBUTTONDOWN:
            subtract = (event.button == 3)
            for col in range(12):
                for row in range(3):
                    x = self.board_x + col * (self.number_tile_size + 5)
                    y = self.board_y + row * (self.number_tile_size + 5)
                    rect = pygame.Rect(x, y, self.number_tile_size, self.number_tile_size)
                    if rect.collidepoint(mouse_pos):
                        # Map (row, col) to the correct number
                        number = (col * 3) + (2 - row) + 1  # 2-row because row 0 is top (3), row 1 is middle (2), row 2 is bottom (1)
                        self.place_bet(number, subtract)
                        return
            zero_rect = pygame.Rect(
                self.board_x - 70, self.board_y,
                60, self.number_tile_size * 3 + 5 * 2
            )
            if zero_rect.collidepoint(mouse_pos):
                self.place_bet(0, subtract)
                return
            for bet_type, rect in self.get_betting_rects().items():
                if rect.collidepoint(mouse_pos):
                    self.place_bet(bet_type, subtract)
                    return

    def get_betting_rects(self):
        """Return rectangles for betting areas, with column bets on the right side."""
        betting_rects = {}
        # Column bets (2:1) on the right, aligned with each row
        grid_width = 12 * (self.number_tile_size + 5) - 5  # Width of the 3x12 grid
        for i, bet_type in enumerate(["column1", "column2", "column3"]):  # Matches row order: top (column1), middle (column2), bottom (column3)
            x = self.board_x + grid_width + 5  # Right of the grid, with 5px gap
            y = self.board_y + i * (self.number_tile_size + 5)
            betting_rects[bet_type] = pygame.Rect(x, y, 60, self.number_tile_size)  # Width 60 to match zero tile
        # Dozen bets (below the grid)
        for i, bet_type in enumerate(["1st12", "2nd12", "3rd12"]):
            x = self.board_x + i * (4 * (self.number_tile_size + 5))
            y = self.board_y + 3 * (self.number_tile_size + 5)
            betting_rects[bet_type] = pygame.Rect(x, y, 4 * (self.number_tile_size + 5) - 5, self.betting_area_height)
        # Other outside bets (below dozen bets)
        bet_types = ["1to18", "even", "red", "black", "odd", "19to36"]
        for i, bet_type in enumerate(bet_types):
            x = self.board_x + i * (2 * (self.number_tile_size + 5))
            y = self.board_y + 4 * (self.number_tile_size + 5)
            betting_rects[bet_type] = pygame.Rect(x, y, 2 * (self.number_tile_size + 5) - 5, self.betting_area_height)
        return betting_rects

    def update_wheel(self, dt):
        """Update wheel rotation."""
        if self.wheel_spinning:
            if self.ball_stopped_position:
                self.wheel_speed += self.wheel_acceleration * dt
            if self.wheel_speed <= 0:
                self.wheel_speed = 0
                self.wheel_spinning = False
                if not self.spinning and self.ball_stopped_position:
                    self.end_game()
            self.wheel_angle += self.wheel_speed * dt
            self.center_angle = self.wheel_angle

    def update_ball(self, dt, current_time):
        """Update ball movement and bouncing."""
        if not self.spinning:
            return
        elapsed = current_time - self.spin_start_time
        progress = min(elapsed / self.spin_duration, 1.0)
        self.ball_speed += self.ball_acceleration * dt
        self.ball_speed = max(self.ball_speed, self.min_ball_speed)
        self.ball_angle -= self.ball_speed * dt
        inner_radius = self.wheel_radius - 45
        self.ball_distance = max(inner_radius - 23, self.wheel_radius * (0.95 - 0.65 * progress))

        if self.ball_distance <= inner_radius - 5:
            self.ball_acceleration = self.base_ball_acceleration * 4
            slot_angle = 2 * math.pi / 37
            rel_angle = (self.ball_angle - self.wheel_angle) % (2 * math.pi)
            current_slot = int(rel_angle / slot_angle) % 37
            if current_time - self.bounce_timer >= self.bounce_duration:
                self.bounce_amplitude = max(3, self.bounce_amplitude * 0.965)
                self.bounce_timer = current_time
                self.bounce_offset = self.bounce_amplitude if self.bounce_offset <= 0 else -self.bounce_amplitude
            bounce_progress = min((current_time - self.bounce_timer) / self.bounce_duration, 1.0)
            self.ball_distance += self.bounce_offset * (1 - bounce_progress)

            if current_slot == self.target_slot and self.ball_speed <= self.min_ball_speed:
                self.spinning = False
                self.ball_speed = 0
                self.bounce_offset = 0
                self.ball_angle = self.wheel_angle + self.target_slot * slot_angle
                ball_x = self.wheel_center[0] + self.ball_distance * math.cos(self.ball_angle)
                ball_y = self.wheel_center[1] + self.ball_distance * math.sin(self.ball_angle)
                self.ball_stopped_position = (ball_x, ball_y)

    def update_stopped_ball(self, dt):
        """Update ball position when stopped."""
        if self.ball_stopped_position:
            self.ball_angle += self.wheel_speed * dt
            ball_x = self.wheel_center[0] + self.ball_distance * math.cos(self.ball_angle)
            ball_y = self.wheel_center[1] + self.ball_distance * math.sin(self.ball_angle)
            self.ball_stopped_position = (ball_x, ball_y)

    def fixed_update(self, dt):
        """Perform game updates with delta time."""
        current_time = pygame.time.get_ticks()
        self.update_wheel(dt)
        self.update_ball(dt, current_time)
        self.update_stopped_ball(dt)

    def update(self, dt, mouse_pos):
        """Update game state and ensure UI is responsive."""
        self.timer += dt
        fixed_step = 1 / 60
        while self.timer >= fixed_step:
            self.fixed_update(fixed_step)
            self.chip_value = self.ui_manager.get_value("chip_value") or 1.0
            self.timer -= fixed_step
        self.mouse_pos = mouse_pos

    def end_game(self):
        """End the spin, determine win/loss, and reset for next round."""
        self.current_win_amount, self.winning_bets = self.calculate_payout()

        self.game_state = "won" if self.current_win_amount -self.total_bet > 0 else "lost"
        self.result_timer = pygame.time.get_ticks()
        self.update_balance(self.current_win_amount)
        if self.game_state == 'won':
            self.ui_manager.show_win_box("Profit!", self.current_win_amount -self.total_bet)


    def draw(self):
        """Render game elements."""
        self.screen.fill(self.colors['dark_bg'])
        self.draw_wheel()
        self.draw_board()
        self.ui_manager.draw(self.screen)

    def to_rgba(self, color):
        """Convert color to RGBA, assuming RGB if len=3."""
        if len(color) == 3:
            return (*color, 255)
        return color

    def draw_rounded_rect_gfxdraw(self, surface, center, width, height, angle_deg, color, border_radius=3):
            """Draw a rotated rounded rectangle using only gfxdraw."""

            w, h = width, height
            cx, cy = center
            angle_rad = math.radians(angle_deg)

            # Points of rectangle without rotation
            points = [
                (w / 2 - border_radius, -h / 2),
                (w / 2, -h / 2 + border_radius),
                (w / 2, h / 2 - border_radius),
                (w / 2 - border_radius, h / 2),
                (-w / 2 + border_radius, h / 2),
                (-w / 2, h / 2 - border_radius),
                (-w / 2, -h / 2 + border_radius),
                (-w / 2 + border_radius, -h / 2)
            ]

            # Rotate and move points
            rotated_points = []
            cos_a = math.cos(angle_rad)
            sin_a = math.sin(angle_rad)
            for x, y in points:
                rx = cx + (x * cos_a - y * sin_a)
                ry = cy + (x * sin_a + y * cos_a)
                rotated_points.append((int(rx), int(ry)))

            # Draw polygon part
            pygame.gfxdraw.filled_polygon(surface, rotated_points, color)
            pygame.gfxdraw.aapolygon(surface, rotated_points, color)

            # Draw corner circles
            corner_offsets = [
                (w / 2 - border_radius, -h / 2 + border_radius),
                (w / 2 - border_radius, h / 2 - border_radius),
                (-w / 2 + border_radius, h / 2 - border_radius),
                (-w / 2 + border_radius, -h / 2 + border_radius)
            ]
            for ox, oy in corner_offsets:
                cx_corner = cx + (ox * cos_a - oy * sin_a)
                cy_corner = cy + (ox * sin_a + oy * cos_a)
                pygame.gfxdraw.filled_circle(surface, int(cx_corner), int(cy_corner), border_radius, color)
                pygame.gfxdraw.aacircle(surface, int(cx_corner), int(cy_corner), border_radius, color)

    def draw_wheel_slots(self):
        """Draw the slots on the roulette wheel with perfect quality rounded rectangles."""

        num_slots = 37
        inner_radius = self.wheel_radius - 35
        strip_inner_radius = self.wheel_radius - 90
        angle_per_slot = 2 * math.pi / num_slots

        for i in range(num_slots):
            angle = self.wheel_angle + i * angle_per_slot
            number = self.numbers[i]

            base_color = self.to_rgba(self.colors[self.number_colors[number]])
            fill_color = (base_color[0], base_color[1], base_color[2], 150)
            lighter_color = (base_color[0], base_color[1], base_color[2], 255)

            mid_angle = angle + angle_per_slot / 2

            # Slot shape (polygon)
            points = [
                (
                    int(self.wheel_center[0] + inner_radius * math.cos(angle)),
                    int(self.wheel_center[1] + inner_radius * math.sin(angle))
                ),
                (
                    int(self.wheel_center[0] + inner_radius * math.cos(angle + angle_per_slot)),
                    int(self.wheel_center[1] + inner_radius * math.sin(angle + angle_per_slot))
                ),
                (
                    int(self.wheel_center[0] + strip_inner_radius * math.cos(angle + angle_per_slot)),
                    int(self.wheel_center[1] + strip_inner_radius * math.sin(angle + angle_per_slot))
                ),
                (
                    int(self.wheel_center[0] + strip_inner_radius * math.cos(angle)),
                    int(self.wheel_center[1] + strip_inner_radius * math.sin(angle))
                )
            ]

            pygame.gfxdraw.filled_polygon(self.screen, points, fill_color)
            pygame.gfxdraw.aapolygon(self.screen, points, fill_color)

            # Draw rounded rectangle
            slot_width = inner_radius * angle_per_slot
            rect_width = slot_width * 0.95
            rect_height = 25
            rect_radius = inner_radius - rect_height / 2

            rect_center = (
                self.wheel_center[0] + rect_radius * math.cos(mid_angle),
                self.wheel_center[1] + rect_radius * math.sin(mid_angle)
            )

            self.draw_rounded_rect_gfxdraw(
                self.screen,
                rect_center,
                rect_width,
                rect_height,
                math.degrees(mid_angle) - 90,
                lighter_color,
                border_radius=3
            )

            # Draw number
            number_pos = (
                self.wheel_center[0] + (inner_radius - 12) * math.cos(mid_angle),
                self.wheel_center[1] + (inner_radius - 12) * math.sin(mid_angle)
            )
            text_surf = self.fonts['very_small'].render(str(number), True, self.colors['white'])
            rotated_surf = pygame.transform.rotate(text_surf, -math.degrees(mid_angle) + 90)
            rotated_rect = rotated_surf.get_rect(center=(int(number_pos[0]), int(number_pos[1])))
            self.screen.blit(rotated_surf, rotated_rect)

    def draw_wheel_center(self):
        """Draw the wheel center exactly like the reference image with smooth gfxdraw, slightly smaller."""

        gold = self.to_rgba(self.colors['gold'])
        center = tuple(int(num) for num in self.wheel_center)

        # Smaller hollow center circle
        outer_radius = 16  # was 20
        inner_radius = 8  # was 10

        # Draw filled gold circle
        pygame.gfxdraw.filled_circle(self.screen, center[0], center[1], outer_radius, gold)
        pygame.gfxdraw.aacircle(self.screen, center[0], center[1], outer_radius, gold)

        # Punch out hollow center
        pygame.gfxdraw.filled_circle(self.screen, center[0], center[1], inner_radius, (0, 0, 0, 255))
        pygame.gfxdraw.aacircle(self.screen, center[0], center[1], inner_radius, (0, 0, 0, 255))

        for i in range(4):
            angle = self.center_angle + i * (math.pi / 2)

            inner_point = (
                center[0] + outer_radius * math.cos(angle),
                center[1] + outer_radius * math.sin(angle)
            )
            outer_point = (
                center[0] + 65 * math.cos(angle),  # was 75
                center[1] + 65 * math.sin(angle)
            )

            # Tapered arm width
            arm_width_start = 12  # was 14
            arm_width_end = 4  # was 5

            dx = math.cos(angle + math.pi / 2)
            dy = math.sin(angle + math.pi / 2)

            points = [
                (inner_point[0] + dx * arm_width_start / 2, inner_point[1] + dy * arm_width_start / 2),
                (inner_point[0] - dx * arm_width_start / 2, inner_point[1] - dy * arm_width_start / 2),
                (outer_point[0] - dx * arm_width_end / 2, outer_point[1] - dy * arm_width_end / 2),
                (outer_point[0] + dx * arm_width_end / 2, outer_point[1] + dy * arm_width_end / 2),
            ]

            pygame.gfxdraw.filled_polygon(self.screen, [(int(x), int(y)) for (x, y) in points], gold)
            pygame.gfxdraw.aapolygon(self.screen, [(int(x), int(y)) for (x, y) in points], gold)

            # Smaller end circles
            pygame.gfxdraw.filled_circle(self.screen, int(outer_point[0]), int(outer_point[1]), 5, gold)  # was 7
            pygame.gfxdraw.aacircle(self.screen, int(outer_point[0]), int(outer_point[1]), 5, gold)

    def draw_ball(self):
        """Draw the ball on the wheel."""
        if self.set_draw_ball:
            ball_x = self.wheel_center[0] + self.ball_distance * math.cos(self.ball_angle)
            ball_y = self.wheel_center[1] + self.ball_distance * math.sin(self.ball_angle)
            pygame.draw.circle(self.screen, self.to_rgba(self.colors['gray']), (int(ball_x), int(ball_y)),
                               self.ball_radius)
            pygame.draw.circle(self.screen, self.to_rgba(self.colors['white']), (int(ball_x), int(ball_y)),
                               self.ball_radius - 2)

    def draw_wheel(self):
        """Draw the roulette wheel and ball."""
        pygame.draw.circle(self.screen, self.to_rgba(self.colors['dark_gray']), self.wheel_center,
                           self.wheel_radius + 5)
        pygame.draw.circle(self.screen, self.to_rgba(self.colors['dark_gray']), self.wheel_center,
                           self.wheel_radius + 2)
        pygame.draw.circle(self.screen, self.to_rgba(self.colors['very_dark_gray']), self.wheel_center,
                           self.wheel_radius)
        pygame.draw.circle(self.screen, self.to_rgba(self.colors['very_dark_gray']), self.wheel_center,
                           self.wheel_radius - 5)
        self.draw_wheel_slots()
        self.draw_wheel_center()
        self.draw_ball()

    def draw_chip(self, center, amount):
        """Draw an elaborate larger chip with dark gray base, white ring, and smaller text."""
        chip_surface = pygame.Surface((self.chip_radius * 2, self.chip_radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(chip_surface, (0, 0, 0, 50), (self.chip_radius + 2, self.chip_radius + 2), self.chip_radius)
        pygame.draw.circle(chip_surface, self.to_rgba(self.colors['very_dark_gray']), (self.chip_radius, self.chip_radius),
                           self.chip_radius)
        pygame.draw.circle(chip_surface, self.colors['dark_gray'], (self.chip_radius, self.chip_radius),
                           self.chip_radius - 2, 2)
        pygame.draw.circle(chip_surface, (0, 0, 0, 100), (self.chip_radius, self.chip_radius), self.chip_radius - 1, 2)
        text_surf = self.fonts["extra_small"].render(f"{amount:.2f}", True, self.to_rgba(self.colors['white']))
        text_rect = text_surf.get_rect(center=(self.chip_radius, self.chip_radius))
        chip_surface.blit(text_surf, text_rect)
        self.screen.blit(chip_surface, (center[0] - self.chip_radius, center[1] - self.chip_radius))

    def get_highlighted_numbers(self, bet_type):
        """Return set of numbers associated with a betting area for highlighting."""
        if bet_type == "red":
            return self.red_numbers
        elif bet_type == "black":
            return self.black_numbers
        elif bet_type == "odd":
            return {n for n in range(1, 37) if n % 2 == 1}
        elif bet_type == "even":
            return {n for n in range(1, 37) if n % 2 == 0}
        elif bet_type == "1to18":
            return set(range(1, 19))
        elif bet_type == "19to36":
            return set(range(19, 37))
        elif bet_type == "1st12":
            return set(range(1, 13))  # Bottom row: 1 to 12
        elif bet_type == "2nd12":
            return set(range(13, 25))  # Middle row: 13 to 24
        elif bet_type == "3rd12":
            return set(range(25, 37))  # Top row: 25 to 36
        elif bet_type in ["column1", "column2", "column3"]:
            return self.column_numbers[bet_type]
        return set()

    def draw_board(self):
        """Draw the betting board with chips, green outline for landed number, and hover highlighting with white overlay."""
        # Determine hovered elements
        hovered_bet_type = None
        highlighted_numbers = set()
        mouse_pos = getattr(self, 'mouse_pos', (0, 0))

        # Check for hovered number tiles (1-36)
        for col in range(12):
            for row in range(3):
                x = self.board_x + col * (self.number_tile_size + 5)
                y = self.board_y + row * (self.number_tile_size + 5)
                rect = pygame.Rect(x, y, self.number_tile_size, self.number_tile_size)
                if rect.collidepoint(mouse_pos):
                    number = (col * 3) + (2 - row) + 1  # 2-row because row 0 is top (3), row 1 is middle (2), row 2 is bottom (1)
                    highlighted_numbers.add(number)
                    break

        # Check for hovered zero tile
        zero_rect = pygame.Rect(
            self.board_x - 70, self.board_y,
            60, self.number_tile_size * 3 + 5 * 2
        )
        if zero_rect.collidepoint(mouse_pos):
            highlighted_numbers.add(0)

        # Check for hovered betting areas
        betting_rects = self.get_betting_rects()
        for bet_type, rect in betting_rects.items():
            if rect.collidepoint(mouse_pos):
                hovered_bet_type = bet_type
                highlighted_numbers.update(self.get_highlighted_numbers(bet_type))
                break

        # Number tiles (1-36)
        for col in range(12):
            for row in range(3):
                x = self.board_x + col * (self.number_tile_size + 5)
                y = self.board_y + row * (self.number_tile_size + 5)
                number = (col * 3) + (2 - row) + 1  # 2-row to invert rows: top row starts with 3, bottom with 1
                color_key = 'red' if number in self.red_numbers else 'black'
                bet_amount = self.pending_number_bets[number] if self.game_state == "idle" else self.number_bets[number]

                tile_surface = pygame.Surface((self.number_tile_size, self.number_tile_size), pygame.SRCALPHA)
                tile_color = self.to_rgba(self.colors[color_key])
                pygame.draw.rect(tile_surface, tile_color, (0, 0, self.number_tile_size, self.number_tile_size),
                                 border_radius=5)

                # Apply white overlay if hovered or part of hovered betting area
                if number in highlighted_numbers:
                    overlay = pygame.Surface((self.number_tile_size, self.number_tile_size), pygame.SRCALPHA)
                    pygame.draw.rect(overlay, (255, 255, 255, 51), (0, 0, self.number_tile_size, self.number_tile_size),
                                     border_radius=5)  # 20% opacity (51/255)
                    tile_surface.blit(overlay, (0, 0))

                # Draw outline: green if landed, gray otherwise
                outline_color = 'green' if self.result_number == number and self.game_state in ["won", "lost"] else 'hover'
                pygame.draw.rect(tile_surface, self.to_rgba(self.colors[outline_color]),
                                 (0, 0, self.number_tile_size, self.number_tile_size), 2, border_radius=5)

                # Draw number if no bet
                if bet_amount == 0:
                    text_surf = self.fonts['small'].render(str(number), True, self.to_rgba(self.colors['white']))
                    text_rect = text_surf.get_rect(center=(self.number_tile_size // 2, self.number_tile_size // 2))
                    tile_surface.blit(text_surf, text_rect)

                self.screen.blit(tile_surface, (x, y))

                # Draw chip if there's a bet
                if bet_amount > 0:
                    chip_center = (x + self.number_tile_size // 2, y + self.number_tile_size // 2)
                    self.draw_chip(chip_center, bet_amount)

        # Zero tile
        bet_amount = self.pending_number_bets[0] if self.game_state == "idle" else self.number_bets[0]
        zero_surface = pygame.Surface((60, self.number_tile_size * 3 + 5 * 2), pygame.SRCALPHA)
        zero_color = self.to_rgba(self.colors['green'])
        pygame.draw.rect(zero_surface, zero_color, (0, 0, 60, self.number_tile_size * 3 + 5 * 2), border_radius=5)

        if 0 in highlighted_numbers:
            overlay = pygame.Surface((60, self.number_tile_size * 3 + 5 * 2), pygame.SRCALPHA)
            pygame.draw.rect(overlay, (255, 255, 255, 51), (0, 0, 60, self.number_tile_size * 3 + 5 * 2),
                             border_radius=5)
            zero_surface.blit(overlay, (0, 0))

        outline_color = 'green' if self.result_number == 0 and self.game_state in ["won", "lost"] else 'hover'
        pygame.draw.rect(zero_surface, self.to_rgba(self.colors[outline_color]),
                         (0, 0, 60, self.number_tile_size * 3 + 5 * 2), 2, border_radius=5)

        if bet_amount == 0:
            text_surf = self.fonts['small'].render("0", True, self.to_rgba(self.colors['white']))
            text_rect = text_surf.get_rect(center=(30, (self.number_tile_size * 3 + 5 * 2) // 2))
            zero_surface.blit(text_surf, text_rect)

        self.screen.blit(zero_surface, (zero_rect.x, zero_rect.y))

        if bet_amount > 0:
            chip_center = (zero_rect.centerx, zero_rect.centery)
            self.draw_chip(chip_center, bet_amount)

        # Other betting areas
        bet_types = ["column1", "column2", "column3", "1st12", "2nd12", "3rd12", "1to18", "even", "red", "black", "odd", "19to36"]
        labels = ["2:1", "2:1", "2:1", "1 to 12", "13 to 24", "25 to 36", "1 to 18", "Even", "", "", "Odd", "19 to 36"]
        for bet_type, label, i in zip(bet_types, labels, range(len(bet_types))):
            rect = betting_rects[bet_type]
            color_key = bet_type if bet_type in ["red", "black"] else "dark_bg"
            bet_amount = self.pending_bets[bet_type] if self.game_state == "idle" else self.bets[bet_type]

            betting_surface = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            area_color = self.to_rgba(self.colors[color_key])
            pygame.draw.rect(betting_surface, area_color, (0, 0, rect.width, rect.height), border_radius=5)

            if bet_type == hovered_bet_type:
                overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                pygame.draw.rect(overlay, (255, 255, 255, 51), (0, 0, rect.width, rect.height), border_radius=5)
                betting_surface.blit(overlay, (0, 0))

            pygame.draw.rect(betting_surface, self.to_rgba(self.colors['hover']), (0, 0, rect.width, rect.height), 2,
                             border_radius=5)

            if label and bet_amount == 0:
                text_surf = self.fonts['small'].render(label, True, self.to_rgba(self.colors['white']))
                text_rect = text_surf.get_rect(center=(rect.width // 2, rect.height // 2))
                betting_surface.blit(text_surf, text_rect)

            self.screen.blit(betting_surface, (rect.x, rect.y))

            if bet_amount > 0:
                chip_center = (rect.centerx, rect.centery)
                self.draw_chip(chip_center, bet_amount)