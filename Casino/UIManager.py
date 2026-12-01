import math
import pygame
from Buttons import Button, ValueButton, MultiplierButton, Slider
from UIComponents import TextLabel, WinBox
from UILayout import UILayout

class UIManager:
    def __init__(self, game):
        self.game = game
        self.layout = UILayout(game)
        self.components = {
            'bet_amount': [],
            'value': [],
            'sliders': [],
            'bet': [],
            'difficulty': [],
            'text_labels': [],
            'custom': [],
            'active_buttons': [],
            'active_labels': [],
            'win_box': None
        }
        self.values = {}
        self.sidebar_layout = self.layout.get_sidebar_layout()
        self.active_sidebar_layout = self.layout.get_active_sidebar_layout()
        self.centered_button_layout = self.layout.get_centered_button_layout(self.game.sidebar_width)
        self.pending_difficulty_buttons = []
        self.displayed_balance = self.game.get_balance()
        self.last_balance = self.displayed_balance
        self.balance_animation_from = self.displayed_balance
        self.balance_animation_target = self.displayed_balance
        self.balance_animation_elapsed = 0.0
        self.balance_animation_duration = 0.55
        self.balance_animating = False
        self.balance_pop_pending = False
        self.balance_pop_timer = 0.0
        self.balance_flash_timer = 0.0

    def add_bet_amount(self, initial_value=1.0, dynamic_max_func=None, behaviors=None, callback=None, dynamic_limiting=True):
        component = ValueButton(
            x=0, y=0, width=self.sidebar_layout['width'], height=48, game=self.game,
            initial_value=initial_value, dynamic_max_func=dynamic_max_func,
            label="Bet Amount", behaviors=behaviors, callback=callback, dynamic_limiting=dynamic_limiting
        )
        x, y = self.layout.next_position(self.sidebar_layout, 100)
        component.set_position(x, y)
        self.components['bet_amount'].append(component)
        self.values['bet_amount'] = component

    def add_value_button(self, key, x=0, y=0, initial_value=1.0, dynamic_max_func=None, limits=(1, float("inf")), label="", sign=("$", "before"), behaviors=None, callback=None, integrals=True, has_multiplier=True, centered=False):
        component = ValueButton(
            x=x, y=y, width=self.sidebar_layout['width'], height=48, game=self.game,
            initial_value=initial_value, limits=limits, label=label, sign=sign,
            behaviors=behaviors, callback=callback, integrals=integrals, has_multiplier=has_multiplier, centered=centered, dynamic_max_func=dynamic_max_func
        )
        new_x, new_y = self.layout.next_position(self.sidebar_layout, 100)
        if x == 0 and y == 0:
            component.set_position(new_x, new_y)
        self.components['value'].append(component)
        self.values[key] = component

    def add_slider(self, key, min_value, max_value, initial_value, step=1, label="", behaviors=None, callback=None, integrals=True, centered=False):
        component = Slider(
            x=0, y=0, width=self.sidebar_layout['width'], height=20, game=self.game,
            min_value=min_value, max_value=max_value, initial_value=initial_value,
            step=step, label=label, behaviors=behaviors, callback=callback, integrals=integrals, centered=centered
        )
        x, y = self.layout.next_position(self.sidebar_layout, 100)
        component.set_position(x, y)
        self.components['sliders'].append(component)
        self.values[key] = component

    def add_bet_button(self, text="Bet", color_key='green', behaviors=None, callback=None, key=None, y=0):
        component = Button(
            x=0, y=y, width=self.sidebar_layout['width'], height=48, text=text,
            color_key=color_key, game=self.game, behaviors=behaviors, callback=callback
        )
        new_x, new_y = self.layout.next_position(self.sidebar_layout, 60)
        component.set_position(new_x, new_y if y == 0 else y)
        self.components['bet'].append(component)
        if key:
            self.values[key] = component
        else:
            self.values['bet'] = component

    def add_difficulty_button(self, key, text, color_key='tile_dark', behaviors=None, callback=None):
        self.pending_difficulty_buttons.append({
            'key': key,
            'text': text,
            'color_key': color_key,
            'behaviors': behaviors,
            'callback': callback
        })

    def add_active_button(self, key, text, color_key='green', width=340, behaviors=None, callback=None,x = 0, y =0):
        component = Button(
            x=x, y=y, width=width, height=48, text=text,
            color_key=color_key, game=self.game, behaviors=behaviors, callback=callback
        )
        new_x, new_y = self.layout.next_position(self.centered_button_layout, 70)
        component.set_position(new_x if x == 0 else x, new_y if y ==0 else y)
        self.components['active_buttons'].append(component)
        self.values[key] = component

    def add_active_button_row(self, buttons, button_width=170, button_height=48, behaviors=None, x=None, y=None):
        layout = self.layout.get_button_row_layout(num_buttons=len(buttons), button_width=button_width, x=x, y=y)
        positions = self.layout.get_button_row_positions(layout, button_height)
        for i, (key, text, color_key, callback) in enumerate(buttons):
            component = Button(
                x=positions[i][0], y=positions[i][1], width=button_width, height=button_height, text=text,
                color_key=color_key, game=self.game, behaviors=behaviors, callback=callback
            )
            self.components['active_buttons'].append(component)
            self.values[key] = component

    def add_idle_button_row(self, buttons, button_width=170, button_height=48, behaviors=None, x=None, y=None):
        layout = self.layout.get_idle_button_row_layout(num_buttons=len(buttons), button_width=button_width, x=x, y=y)
        positions = self.layout.get_button_row_positions(layout, button_height)
        for i, (key, text, color_key, callback) in enumerate(buttons):
            component = Button(
                x=positions[i][0], y=positions[i][1], width=button_width, height=button_height, text=text,
                color_key=color_key, game=self.game, behaviors=behaviors, callback=callback
            )
            self.components['bet'].append(component)  # Add to 'bet' category for idle stage
            self.values[key] = component

    def add_active_text_label(self, text_callback, font_key='small', color_key='white', behaviors=None):
        component = TextLabel(
            x=0, y=0, game=self.game, text_callback=text_callback,
            font_key=font_key, color_key=color_key, centered=False, behaviors=behaviors
        )
        x, y = self.layout.next_position(self.active_sidebar_layout, 30)
        component.set_position(x, y)
        self.components['active_labels'].append(component)

    def add_text_label(self, x, y, text_callback, font_key='small', color_key='white', centered=False, behaviors=None):
        component = TextLabel(
            x=x, y=y, game=self.game, text_callback=text_callback,
            font_key=font_key, color_key=color_key, centered=centered, behaviors=behaviors
        )
        self.components['text_labels'].append(component)

    def add_custom_button(self, key, x, y, width, height, text, color_key, behaviors=None, callback=None, centered=False):
        component = Button(
            x=x, y=y, width=width, height=height, text=text,
            color_key=color_key, game=self.game, behaviors=behaviors, callback=callback, centered=centered
        )
        self.components['custom'].append(component)
        self.values[key] = component

    def add_win_box(self, behaviors=None):
        self.components['win_box'] = WinBox(self.game, behaviors)

    def sync_balance_display(self):
        balance = self.game.get_balance()
        self.displayed_balance = balance
        self.last_balance = balance
        self.balance_animation_from = balance
        self.balance_animation_target = balance
        self.balance_animation_elapsed = 0.0
        self.balance_animating = False
        self.balance_pop_pending = False
        self.balance_pop_timer = 0.0
        self.balance_flash_timer = 0.0

    def show_balance_reward(self):
        target_balance = self.game.get_balance()
        self.last_balance = target_balance
        if target_balance <= self.displayed_balance:
            return
        if not self.balance_animating:
            self.balance_animation_from = self.displayed_balance
            self.balance_animation_elapsed = 0.0
            self.balance_pop_pending = True
        self.balance_animation_target = target_balance
        self.balance_animating = True

    def stop_win_box(self):
        if self.components['win_box']:
            self.components['win_box'].stop()

    def get_value(self, key):
        component = self.values.get(key)
        if isinstance(component, (ValueButton, Slider)):
            return component.current_value
        return None

    def set_button_color(self, key, color_key):
        component = self.values.get(key)
        if isinstance(component, (Button, MultiplierButton)):
            component.color_key = color_key
            component.color = self.game.colors[color_key]

    def set_button_enabled(self, key, is_enabled):
        """Enable or disable a button, changing its color to indicate the state."""
        component = self.values.get(key)
        if isinstance(component, Button):
            # Assume Button has an is_enabled property
            component.is_enabled = is_enabled
            # Change color to gray if disabled, restore original color if enabled
            if is_enabled:
                # Restore the original color (stored during button creation)
                original_color_key = getattr(component, 'original_color_key', 'tile_dark')
                component.color_key = original_color_key
                component.color = self.game.colors[original_color_key]
            else:
                component.color_key = 'gray'
                component.color = self.game.colors['gray']

    def set_difficulty_buttons(self):
        if not self.pending_difficulty_buttons:
            return
        total_buttons = len(self.pending_difficulty_buttons)
        gap = 5
        total_width = self.sidebar_layout['width']
        button_height = 48
        vertical_spacing = 5

        if total_buttons <= 3:
            buttons_per_row = [total_buttons]
        elif total_buttons == 4:
            buttons_per_row = [2, 2]
        else:
            buttons_per_row = [3, 2]

        old_keys = [btn['key'] for btn in self.pending_difficulty_buttons]
        self.components['difficulty'] = []
        self.values = {k: v for k, v in self.values.items() if k not in old_keys}

        bet_button = self.values.get('bet')
        current_y = bet_button.rect.y + button_height + 30 if bet_button else self.sidebar_layout['y_offset']
        button_index = 0
        for row, buttons_in_row in enumerate(buttons_per_row):
            button_width = (total_width - (buttons_in_row - 1) * gap) // buttons_in_row
            total_row_width = buttons_in_row * button_width + (buttons_in_row - 1) * gap
            start_x = (self.game.sidebar_width - total_row_width) // 2

            for i in range(buttons_in_row):
                if button_index >= total_buttons:
                    break
                btn_info = self.pending_difficulty_buttons[button_index]
                x = start_x + i * (button_width + gap)
                component = Button(
                    x=x, y=current_y, width=button_width, height=button_height,
                    text=btn_info['text'], color_key=btn_info['color_key'],
                    game=self.game, behaviors=btn_info['behaviors'], callback=btn_info['callback']
                )
                # Store the original color key for later restoration
                component.original_color_key = btn_info['color_key']
                self.components['difficulty'].append(component)
                self.values[btn_info['key']] = component
                button_index += 1

            current_y += button_height + vertical_spacing

        self.sidebar_layout['y_offset'] = current_y + vertical_spacing
        self.pending_difficulty_buttons = []

    def reset_layouts(self):
        self.layout.reset_layout(self.sidebar_layout)
        self.layout.reset_layout(self.active_sidebar_layout)
        self.layout.reset_layout(self.centered_button_layout)
        self.pending_difficulty_buttons = []

    def set_button_visibility(self, key, is_visible):
        component = self.values.get(key)
        if isinstance(component, Button):
            component.dynamic_visibility = is_visible

    def update(self, dt, mouse_pos):
        self.set_difficulty_buttons()
        current_balance = self.game.get_balance()
        if current_balance != self.last_balance:
            if current_balance > self.last_balance:
                self.show_balance_reward()
            else:
                self.displayed_balance = current_balance
                self.balance_animation_from = current_balance
                self.balance_animation_target = current_balance
                self.balance_animation_elapsed = 0.0
                self.balance_animating = False
                self.balance_pop_pending = False
            self.last_balance = current_balance

        if self.balance_animating:
            self.balance_animation_elapsed = min(
                self.balance_animation_elapsed + dt, self.balance_animation_duration
            )
            progress = self.balance_animation_elapsed / self.balance_animation_duration
            eased_progress = (1 - 2 ** (-10 * progress)) / (1 - 2 ** -10)
            self.displayed_balance = self.balance_animation_from + (
                self.balance_animation_target - self.balance_animation_from
            ) * eased_progress
            if progress >= 1:
                self.displayed_balance = self.balance_animation_target
                self.balance_animating = False
                if self.balance_pop_pending:
                    self.balance_pop_timer = 0.3
                    self.balance_flash_timer = 0.6
                    self.balance_pop_pending = False
        else:
            self.displayed_balance = current_balance

        self.balance_pop_timer = max(0.0, self.balance_pop_timer - dt)
        self.balance_flash_timer = max(0.0, self.balance_flash_timer - dt)

        # Check if balance is sufficient for total bet
        bet_button = self.values.get('bet')
        if bet_button and hasattr(self.game, 'get_balance'):
            if (hasattr(self.game, 'ui_manager.get_value') and (self.game.ui_manager.get_value("bet_amount") > self.game.get_balance() or self.game.ui_manager.get_value("bet_amount") == 0)) or (hasattr(self.game, 'total_bet') and (self.game.total_bet > self.game.get_balance() or self.game.total_bet == 0)):
                self.set_button_color('bet', 'gray')  # Gray out if insufficient balance or no bet
            else:
                self.set_button_color('bet', 'green')  # Restore to green if sufficient balance
        for category in ['bet_amount', 'value', 'sliders', 'bet', 'difficulty', 'custom', 'active_buttons',
                         'active_labels', 'text_labels']:
            for component in self.components[category]:
                component.update_behavior(self.game.game_state)
                if hasattr(component, 'dynamic_visibility'):
                    component.is_visible = component.dynamic_visibility
                component.update(dt, mouse_pos)

    def draw(self, surface):
        sidebar = pygame.Rect(0, 0, self.game.sidebar_width, self.game.height)
        pygame.draw.rect(surface, self.game.colors['sidebar'], sidebar)
        pygame.draw.line(surface, self.game.colors['tile_light'],
                         (self.game.sidebar_width - 1, 0),
                         (self.game.sidebar_width - 1, self.game.height), 2)

        balance_rect = pygame.Rect(30, 58, self.game.sidebar_width - 60, 72)
        pygame.draw.rect(surface, self.game.colors['tile_dark'], balance_rect, border_radius=12)
        reward_active = self.balance_animating or self.balance_flash_timer > 0
        if reward_active:
            tint = pygame.Surface(balance_rect.size, pygame.SRCALPHA)
            tint_alpha = 65 if self.balance_animating else int(65 * self.balance_flash_timer / 0.6)
            pygame.draw.rect(
                tint, (*self.game.colors['green'], tint_alpha), tint.get_rect(), border_radius=12
            )
            surface.blit(tint, balance_rect.topleft)
        border_color = self.game.colors['green'] if reward_active else self.game.colors['tile_light']
        pygame.draw.rect(surface, border_color, balance_rect, 2 if reward_active else 1, border_radius=12)

        balance_label = pygame.font.SysFont('Arial', 13, bold=True).render("AVAILABLE BALANCE", True, self.game.colors['gray'])
        value_color = self.game.colors['neon_green'] if reward_active else self.game.colors['white']
        balance_value = pygame.font.SysFont('Arial', 28, bold=True).render(
            f"${self.displayed_balance:,.2f}", True, value_color
        )
        if self.balance_pop_timer > 0:
            pop_progress = 1 - self.balance_pop_timer / 0.3
            pop_scale = 1 + 0.12 * math.sin(math.pi * pop_progress)
            balance_value = pygame.transform.scale(
                balance_value,
                (int(balance_value.get_width() * pop_scale),
                 int(balance_value.get_height() * pop_scale))
            )
        surface.blit(balance_label, (balance_rect.x + 16, balance_rect.y + 11))
        value_rect = balance_value.get_rect(midleft=(balance_rect.x + 16, balance_rect.y + 50))
        surface.blit(balance_value, value_rect)

        pygame.draw.line(surface, self.game.colors['tile_light'],
                         (30, 145), (self.game.sidebar_width - 30, 145), 1)

        for category in ['bet_amount', 'value', 'sliders', 'bet', 'difficulty', 'custom', 'active_buttons', 'active_labels', 'text_labels']:
            for component in self.components[category]:
                component.draw(surface)

    def handle_event(self, event, mouse_pos):
        handled = False
        for category in ['bet_amount', 'value', 'sliders', 'bet', 'difficulty', 'custom', 'active_buttons']:
            for component in self.components[category]:
                if hasattr(component, 'disabled') and component.disabled:
                    continue
                if component.handle_event(event, mouse_pos):
                    handled = True
        return handled

    def update_button(self, key, text=None, color_key=None, callback=None):
        component = self.values.get(key)
        if isinstance(component, Button):
            if text is not None:
                if callable(text):
                    component.text = text()
                else:
                    component.text = text
            if color_key is not None:
                component.color_key = color_key
                component.color = self.game.colors[color_key]
            if callback is not None:
                component.callback = callback