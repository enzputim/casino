import pygame
import pymunk
import random
import math
from Game import Game
from CONSTANTS import payout_scale

class Plinko(Game):
    name = "Plinko"
    icon = None

    def __init__(self, balance_callback, update_balance):
        super().__init__(balance_callback, update_balance)

        # Layout
        self.board_height = self.height - 50
        self.board_width = self.board_height
        self.board_offset_x = self.sidebar_width + ((self.width - self.sidebar_width) - self.board_width) / 2
        self.board_offset_y = 0
        self.slot_height = 40
        self.slots_size_multi = 0.82
        self.peg_radius = 0
        self.ball_radius = 0
        self.peg_spacing = 0
        self.slot_width = 0
        self.peg_layout_width = 0

        self.scale_factor = 1.0

        self.rows = 8
        self.risk_level = "High"
        self.balls = []
        self.slot_animations = []
        self._board_background = None
        self._board_cache_key = None
        self._board_slots = []
        self.max_balls = 300
        self.num_balls_to_drop = 1
        self.ball_fall_rate = 6

        # Ball and peg sizing
        self.ball_size_multi = 0.49
        self.peg_size_multi = 0.65

        self.space = pymunk.Space()
        self.pegs = []
        self.slots = []
        self.timer = 0

        # Game state for win box
        self.win_box_active = False
        self.win_box_timer = 0
        self.WIN_BOX_DURATION = 2500

        # Payout Multipliers
        self.multipliers = {
            8: {
                "High": [29, 4, 1.5, 0.3, 0.2, 0.3, 1.5, 4, 29],
                "Medium": [13, 3, 1.3, 0.7, 0.4, 0.7, 1.3, 3, 13],
                "Low": [5.6, 2.1, 1.1, 1, 0.5, 1, 1.1, 2.1, 5.6]
            },
            9: {
                "High": [43, 7, 2, 0.6, 0.2, 0.2, 0.6, 2, 7, 43],
                "Medium": [18, 4, 1.7, 0.9, 0.5, 0.5, 0.9, 1.7, 4, 18],
                "Low": [5.6, 2, 1.6, 1, 0.7, 0.7, 1, 1.6, 2, 5.6]
            },
            10: {
                "High": [76, 10, 3, 0.9, 0.3, 0.2, 0.3, 0.9, 3, 10, 76],
                "Medium": [22, 5, 2, 1.4, 0.6, 0.4, 0.6, 1.4, 2, 5, 22],
                "Low": [8.9, 3, 1.4, 1.1, 1, 0.5, 1, 1.1, 1.4, 3, 8.9]
            },
            11: {
                "High": [120, 14, 5.2, 1.4, 0.4, 0.2, 0.2, 0.4, 1.4, 5.2, 14, 120],
                "Medium": [24, 6, 3, 1.8, 0.7, 0.5, 0.5, 0.7, 1.8, 3, 6, 24],
                "Low": [8.4, 3, 1.9, 1.3, 1, 0.7, 0.7, 1, 1.3, 1.9, 3, 8.4]
            },
            12: {
                "High": [170, 24, 8.1, 2, 0.7, 0.2, 0.2, 0.2, 0.7, 2, 8.1, 24, 170],
                "Medium": [33, 11, 4, 2, 1.1, 0.6, 0.3, 0.6, 1.1, 2, 4, 11, 33],
                "Low": [10, 3, 1.6, 1.4, 1.1, 1, 0.5, 1, 1.1, 1.4, 1.6, 3, 10]
            },
            13: {
                "High": [260, 37, 11, 4, 1, 0.2, 0.2, 0.2, 0.2, 1, 4, 11, 37, 260],
                "Medium": [43, 13, 6, 3, 1.3, 0.7, 0.4, 0.4, 0.7, 1.3, 3, 6, 13, 43],
                "Low": [8.1, 4, 3, 1.9, 1.2, 0.9, 0.7, 0.7, 0.9, 1.2, 1.9, 3, 4, 8.1]
            },
            14: {
                "High": [420, 56, 18, 5, 1.9, 0.3, 0.2, 0.2, 0.2, 0.3, 1.9, 5, 18, 56, 420],
                "Medium": [58, 15, 7, 4, 1.9, 1, 0.5, 0.2, 0.5, 1, 1.9, 4, 7, 15, 58],
                "Low": [7.1, 4, 1.9, 1.4, 1.3, 1.1, 1, 0.5, 1, 1.1, 1.3, 1.4, 1.9, 4, 7.1]
            },
            15: {
                "High": [620, 83, 27, 8, 3, 0.5, 0.2, 0.2, 0.2, 0.2, 0.5, 3, 8, 27, 83, 620],
                "Medium": [88, 18, 11, 5, 3, 1.3, 0.5, 0.3, 0.3, 0.5, 1.3, 3, 5, 11, 18, 88],
                "Low": [15, 8, 3, 2, 1.5, 1.1, 1, 0.7, 0.7, 1, 1.1, 1.5, 2, 3, 8, 15]
            },
            16: {
                "High": [1000, 130, 26, 9, 4, 2, 0.2, 0.2, 0.2, 0.2, 0.2, 2, 4, 9, 26, 130, 1000],
                "Medium": [110, 41, 10, 5, 3, 1.5, 1, 0.5, 0.3, 0.5, 1, 1.5, 3, 5, 10, 41, 110],
                "Low": [16, 9, 2, 1.4, 1.4, 1.2, 1.1, 1, 0.5, 1, 1.1, 1.2, 1.4, 1.4, 2, 9, 16]
            }
        }

        for rows, risk_tables in self.multipliers.items():
            for risk, multipliers in risk_tables.items():
                current_return = sum(
                    math.comb(rows, slot) / (2 ** rows) * multiplier
                    for slot, multiplier in enumerate(multipliers)
                )
                scale = payout_scale(current_return)
                self.multipliers[rows][risk] = [
                    multiplier * scale for multiplier in multipliers
                ]

        self.setup_board()
        if self.icon is None:
            self.icon = self.create_icon()
        self.configure_ui()

    def configure_ui(self):
        """Configure UI components using UIManager."""
        # Bet Amount
        self.ui_manager.add_bet_amount(
            initial_value=self.current_bet,
            dynamic_max_func=self.get_balance,
            dynamic_limiting=False,
            behaviors={
            }
        )

        # Rows Value Button
        self.ui_manager.add_slider(
            key="rows",
            min_value=8,
            max_value=16,
            initial_value=self.rows,
            label="Rows",
            behaviors={
                "active_interactivity" : "disabled"
            },
            callback=self.set_rows
        )

        # Ball Count Slider
        self.ui_manager.add_slider(
            key="ball_count",
            min_value=1,
            max_value=10,
            initial_value=1,
            step=1,
            label="Ball Count",
            behaviors={
                "idle_visibility": "visible",
                "active_visibility": "visible",
                "won_visibility": "visible",
                "lost_visibility": "visible"
            },
            callback=self.set_num_balls_to_drop
        )

        # Bet Button
        self.ui_manager.add_bet_button(
            text="Bet",
            color_key="green",
            behaviors={
            },
            callback=self.drop_ball
        )

        # Risk Level Buttons
        risk_levels = [
            ("low", "Low"),
            ("medium", "Medium"),
            ("high", "High")
        ]

        for key, text in risk_levels:
            self.ui_manager.add_difficulty_button(
                key=key,
                text=text,
                color_key="green" if self.risk_level == text else "tile_dark",
                behaviors={
                    "active_visibility": "hidden"
                },
                callback=lambda x=text: self.set_risk_level(x)
            )

    def set_num_balls_to_drop(self, value):
        """Callback for slider to set the number of balls to drop."""
        self.num_balls_to_drop = int(value)

    def set_rows(self, value):
        """Callback for rows value button."""
        if not self.balls:
            self.rows = int(value)
            self.setup_board()

    def set_risk_level(self, risk):
        """Set risk level and update button colors."""
        if not self.balls:
            self.risk_level = risk
            for level in ["low", "medium", "high"]:
                color_key = "green" if level == risk.lower() else "tile_dark"
                self.ui_manager.set_button_color(f"{level}", color_key)

    def setup_board(self):
        """Set up the Plinko board by cropping the 16-row layout to the desired number of rows."""
        self._board_cache_key = None
        self.space.remove(*self.space.bodies, *self.space.shapes)
        self.pegs = []
        self.slots = []

        # Use spacing based on a 16-row board
        max_rows = 16
        self.peg_spacing = (self.board_height - self.slot_height) / (max_rows + 1)
        self.ball_radius = self.peg_spacing * 0.5 * self.ball_size_multi
        self.peg_radius = self.ball_radius * self.peg_size_multi
        peg_spacing_x = self.peg_spacing
        peg_spacing_y = self.peg_spacing

        # Calculate the physical board dimensions for the current number of rows
        physical_height = (self.rows + 1) * peg_spacing_y
        physical_width = self.board_width

        # Calculate scale factor to fit the board in the playing area
        self.scale_factor = min(
            self.board_width / physical_width,
            (self.board_height - self.slot_height) / physical_height
        )

        # Create pegs up to the desired number of rows
        for row in range(self.rows):
            if row == 0:
                num_pegs = 3
                offset_x = (physical_width - (num_pegs - 1) * peg_spacing_x) / 2
            else:
                num_pegs = row + 3
                offset_x = (physical_width - (num_pegs - 1) * peg_spacing_x) / 2

            for col in range(num_pegs):
                x = self.board_offset_x + offset_x + col * peg_spacing_x
                y = self.board_offset_y + (row + 1) * peg_spacing_y
                body = pymunk.Body(body_type=pymunk.Body.STATIC)
                body.position = (x, y)
                shape = pymunk.Circle(body, self.peg_radius)
                shape.elasticity = 1
                shape.collision_type = 1
                self.space.add(body, shape)
                self.pegs.append((x, y))

        # Determine the width of the bottom row of pegs
        bottom_row_pegs = [peg for peg in self.pegs if abs(peg[1] - (self.board_offset_y + self.rows * peg_spacing_y)) < 1e-6]
        bottom_row_pegs.sort(key=lambda p: p[0])
        leftmost_peg_x = bottom_row_pegs[0][0]
        rightmost_peg_x = bottom_row_pegs[-1][0]
        self.peg_layout_width = rightmost_peg_x - leftmost_peg_x

        # Set slot width based on the number of rows
        num_slots = self.rows + 1
        self.slot_width = self.peg_spacing * self.slots_size_multi
        offset = (self.slot_width / 2)
        boundary_buffer = offset

        # Create slot boundaries closer to bottom pegs
        for i in range(num_slots + 1):
            x = 2 + leftmost_peg_x + i * self.slot_width * (1 / self.slots_size_multi)
            y = self.board_offset_y + self.rows * peg_spacing_y + 7
            body = pymunk.Body(body_type=pymunk.Body.STATIC)
            body.position = (x, y)
            if i == 0 or i == num_slots:
                adjusted_x = x - boundary_buffer if i == 0 else x + boundary_buffer
                body.position = (adjusted_x, y)
                shape = pymunk.Segment(body, (0, -physical_height), (0, 0), 5)
            else:
                shape = pymunk.Segment(body, (0, 0), (0, self.slot_height), 2)
            shape.elasticity = 1
            shape.collision_type = 2
            self.space.add(body, shape)
            if i < num_slots:
                self.slots.append((x, y))

        # Prevent ball-ball collisions
        self.space.on_collision(
            3,
            3,
            begin=lambda _arbiter, _space, _data: False
        )

    def drop_ball(self):
        """Drop multiple balls based on slider value, respecting max ball limit."""
        bet_amount = self.ui_manager.get_value("bet_amount")
        if self.get_balance() < bet_amount:
            return

        current_ball_count = len(self.balls)
        balls_to_drop = min(self.num_balls_to_drop, self.max_balls - current_ball_count)
        if balls_to_drop <= 0:
            return

        total_bet = bet_amount * balls_to_drop
        if self.get_balance() < total_bet:
            balls_to_drop = int(self.get_balance() // bet_amount)
            total_bet = bet_amount * balls_to_drop
        if balls_to_drop <= 0:
            return

        self.update_balance(-total_bet)
        self.game_state = "active"

        top_pegs = [peg for peg in self.pegs if abs(peg[1] - (self.board_offset_y + self.peg_spacing)) < 1e-6]
        top_pegs.sort(key=lambda p: p[0])
        middle_peg = top_pegs[1]

        for _ in range(balls_to_drop):
            x = middle_peg[0] + random.uniform(-5, 5)
            y = middle_peg[1] - self.peg_radius - self.ball_radius - self.peg_spacing / 2

            directions = [random.choice((-1, 1)) for _ in range(self.rows)]
            target_slot = sum(direction == 1 for direction in directions)
            peg_contact_offset = self.peg_radius + self.ball_radius
            contact_y = self.board_offset_y + self.peg_spacing - peg_contact_offset
            route = [(
                x,
                y,
                middle_peg[0],
                contact_y,
                0,
                random.uniform(-0.04, 0.04) * self.peg_spacing,
                math.hypot(middle_peg[0] - x, contact_y - y)
            )]
            route_x = middle_peg[0]
            route_y = contact_y
            for row, direction in enumerate(directions):
                route_x += direction * self.peg_spacing / 2
                if row == self.rows - 1:
                    route_x = self.slots[0][0] + (target_slot + 0.5) * (
                        self.slot_width / self.slots_size_multi
                    )
                    next_y = (
                        self.board_offset_y + self.rows * self.peg_spacing
                        + self.peg_spacing / 2 - self.ball_radius
                    )
                else:
                    next_y = (
                        self.board_offset_y + (row + 2) * self.peg_spacing
                        - peg_contact_offset
                    )
                vertical_distance = next_y - route_y
                bounce_height = vertical_distance * random.uniform(0.55, 0.75)
                curve = direction * self.peg_spacing * random.uniform(0.03, 0.07)
                segment_length = math.hypot(route_x - x, next_y - route_y)
                route.append((
                    x,
                    route_y,
                    route_x,
                    next_y,
                    bounce_height,
                    curve,
                    segment_length
                ))
                x = route_x
                route_y = next_y
            path_length = sum(segment[6] for segment in route)

            self.balls.append({
                "position": route[0][:2],
                "route": route,
                "route_distance": 0,
                "route_length": path_length,
                "route_segment_index": 0,
                "route_segment_distance": 0,
                "fall_rate": self.ball_fall_rate * random.uniform(0.9, 1.1),
                "target_slot": target_slot,
                "landed": False,
                "bet": bet_amount,
                "multiplier": 0.0
            })

    def handle_event(self, event, mouse_pos):
        """Handle events, delegating UI events to UIManager."""
        pass

    def update(self, dt, mouse_pos):
        """Update game state and UI."""
        self.timer += dt
        update_rate = 1 / 60
        current_time = pygame.time.get_ticks()

        while self.timer >= update_rate:
            self.timer -= update_rate
            for ball in self.balls[:]:
                if not ball["landed"]:
                    step_distance = self.peg_spacing * ball["fall_rate"] * update_rate
                    ball["route_distance"] += step_distance
                    distance = ball["route_distance"]
                    route = ball["route"]

                    if distance >= ball["route_length"]:
                        ball["position"] = route[-1][2:4]
                        ball["landed"] = True
                        slot_index = ball["target_slot"]
                        ball["slot"] = slot_index
                        ball["multiplier"] = self.multipliers[self.rows][self.risk_level][slot_index]
                        winnings = ball["bet"] * ball["multiplier"]
                        self.update_balance(winnings)
                        self.slot_animations.append({
                            "slot_index": slot_index,
                            "timer": 0,
                            "scale": 1.0
                        })
                        # Show win box for significant wins
                        if ball["multiplier"] > 1:
                            self.win_box_active = True
                            self.win_box_timer = current_time
                            self.ui_manager.show_win_box(f"{ball['multiplier']:.1f}x", winnings)
                        self.balls.remove(ball)
                    else:
                        ball["route_segment_distance"] += step_distance
                        segment_index = ball["route_segment_index"]
                        while (
                            segment_index < len(route) - 1
                            and ball["route_segment_distance"] >= route[segment_index][6]
                        ):
                            ball["route_segment_distance"] -= route[segment_index][6]
                            segment_index += 1
                        ball["route_segment_index"] = segment_index
                        x1, y1, x2, y2, bounce_height, curve, segment_length = route[segment_index]
                        progress = ball["route_segment_distance"] / segment_length
                        arc = 4 * progress * (1 - progress)
                        ball["position"] = (
                            x1 + (x2 - x1) * progress + curve * math.sin(progress * math.pi),
                            y1 + (y2 - y1) * progress - bounce_height * arc
                        )

        # Handle slot animations
        for anim in self.slot_animations[:]:
            anim["timer"] += dt
            if anim["timer"] < 0.3:
                progress = anim["timer"] / 0.3
                anim["scale"] = 1.0 - 0.2 * math.sin(progress * math.pi)
            else:
                self.slot_animations.remove(anim)

        # Handle win box display
        if self.win_box_active:
            elapsed = current_time - self.win_box_timer
            if elapsed >= self.WIN_BOX_DURATION:
                self.win_box_active = False

        # Reset game state when all balls have landed
        if not self.balls and self.game_state == "active":
            self.game_state = "idle"

        self.ui_manager.update(dt, mouse_pos)

    def draw(self):
        """Render game elements and UI."""
        self.screen.fill(self.colors["dark_bg"])
        self.draw_board()
        self.ui_manager.draw(self.screen)

    def draw_board(self):
        """Draw the Plinko board, pegs, slots, and balls."""
        slot_width_multiplier = 1.2
        slot_y_offset = 10
        surface_width = int(round(
            self.peg_layout_width
            + 2 * (self.slot_width * slot_width_multiplier + self.slot_width * 0.5)
        ))
        surface_height = int(round(
            self.peg_spacing + self.rows * self.peg_spacing + self.peg_spacing / 2
            + self.slot_height + slot_y_offset + self.slot_height
        ))
        x_offset = (surface_width - self.peg_layout_width) / 2
        y_offset = self.peg_spacing
        multipliers = self.multipliers.get(self.rows, {}).get(self.risk_level, [])
        cache_key = (
            self.rows,
            self.risk_level,
            self.board_width,
            self.board_height,
            self.board_offset_x,
            self.board_offset_y,
            self.peg_spacing,
            self.peg_layout_width,
            self.slot_width,
            self.slot_height,
            self.peg_radius,
            tuple(multipliers),
        )

        if self._board_cache_key != cache_key:
            board_surface = pygame.Surface((surface_width, surface_height), pygame.SRCALPHA)

            for peg in self.pegs:
                x = peg[0] - self.board_offset_x - (self.board_width - self.peg_layout_width) / 2 + x_offset
                y = peg[1] - self.board_offset_y + y_offset
                pygame.draw.circle(board_surface, self.colors["white"], (x, y), self.peg_radius)

            self._board_slots = []
            font = pygame.font.Font(None, 18)
            for i, slot in enumerate(self.slots):
                x = slot[0] - self.board_offset_x - (self.board_width - self.peg_layout_width) / 2 + x_offset
                y = slot[1] - self.board_offset_y + y_offset + slot_y_offset
                width = self.slot_width * slot_width_multiplier
                height = self.slot_height
                try:
                    multiplier = multipliers[i]
                except IndexError:
                    multiplier = 0.0
                text_surf = font.render(f"{multiplier:.1f}x", True, self.colors["white"])

                rect = pygame.Rect(x, y, width, height)
                pygame.draw.rect(board_surface, self.colors["tile_dark"], rect, border_radius=4)
                pygame.draw.rect(board_surface, self.colors["hover"], rect, 2, border_radius=4)
                board_surface.blit(text_surf, text_surf.get_rect(center=(x + width / 2, y + height / 2)))
                self._board_slots.append((x, y, width, height, text_surf))

            self._board_background = pygame.transform.smoothscale(
                board_surface,
                (int(round(self.board_width)), int(round(self.board_height)))
            )
            self._board_cache_key = cache_key

        self.screen.blit(
            self._board_background,
            (int(round(self.board_offset_x)), int(round(self.board_offset_y)))
        )
        scale_x = self.board_width / surface_width
        scale_y = self.board_height / surface_height
        slot_scales = {}
        for anim in self.slot_animations:
            slot_scales.setdefault(anim["slot_index"], anim["scale"])

        for i, (x, y, width, height, text_surf) in enumerate(self._board_slots):
            scale = slot_scales.get(i)
            if scale is None:
                continue

            center = (
                self.board_offset_x + (x + width / 2) * scale_x,
                self.board_offset_y + (y + height / 2) * scale_y
            )
            full_rect = pygame.Rect(
                round(self.board_offset_x + x * scale_x),
                round(self.board_offset_y + y * scale_y),
                round(width * scale_x),
                round(height * scale_y)
            )
            pygame.draw.rect(self.screen, self.colors["dark_bg"], full_rect)

            scaled_width = width * scale * scale_x
            scaled_height = height * scale * scale_y
            rect = pygame.Rect(
                round(center[0] - scaled_width / 2),
                round(center[1] - scaled_height / 2),
                round(scaled_width),
                round(scaled_height)
            )
            pygame.draw.rect(
                self.screen,
                self.colors["tile_dark"],
                rect,
                border_radius=max(1, round(4 * min(scale_x, scale_y)))
            )
            pygame.draw.rect(
                self.screen,
                self.colors["hover"],
                rect,
                max(1, round(2 * min(scale_x, scale_y))),
                border_radius=max(1, round(4 * min(scale_x, scale_y)))
            )
            self.screen.blit(text_surf, text_surf.get_rect(center=(round(center[0]), round(center[1]))))

        radius = max(1, round(self.ball_radius * min(scale_x, scale_y)))
        for ball in self.balls:
            if not ball["landed"]:
                ball_pos = ball["position"]
                x = ball_pos[0] - self.board_offset_x - (self.board_width - self.peg_layout_width) / 2 + x_offset
                y = ball_pos[1] - self.board_offset_y + y_offset
                screen_pos = (
                    round(self.board_offset_x + x * scale_x),
                    round(self.board_offset_y + y * scale_y)
                )
                pygame.draw.circle(self.screen, self.colors["red"], screen_pos, radius)