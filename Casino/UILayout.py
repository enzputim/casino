import pygame

class UILayout:
    def __init__(self, game):
        self.game = game
        self.sidebar_width = game.sidebar_width
        self.screen_width = game.width
        self.screen_height = game.height
        self.spacing = 48
        self.default_y_offset = 160
        self.active_y_offset = 110
        self.button_row_y_offset = 230  # Persistent y-offset for active button rows
        self.idle_button_row_y_offset = 160  # Persistent y-offset for idle button rows

    def get_sidebar_layout(self):
        return {
            'region': 'sidebar',
            'x': 40,
            'width': self.sidebar_width - 80,
            'y_offset': self.default_y_offset,
            'spacing': self.spacing
        }

    def get_active_sidebar_layout(self):
        return {
            'region': 'active_sidebar',
            'x': 35,
            'width': self.sidebar_width - 100,
            'y_offset': self.active_y_offset,
            'spacing': 10
        }

    def get_button_row_layout(self, num_buttons=2, button_width=170, x=None, y=None):
        total_width = num_buttons * button_width + (num_buttons - 1) * 20
        start_x = x if x is not None else 40
        start_y = y if y is not None else self.button_row_y_offset
        return {
            'region': 'button_row',
            'x': start_x,
            'width': button_width,
            'y_offset': start_y,
            'spacing': 10,
            'num_buttons': num_buttons
        }

    def get_idle_button_row_layout(self, num_buttons=2, button_width=170, x=None, y=None):
        total_width = num_buttons * button_width + (num_buttons - 1) * 20
        start_x = x if x is not None else 40
        start_y = y if y is not None else self.idle_button_row_y_offset
        return {
            'region': 'idle_button_row',
            'x': start_x,
            'width': button_width,
            'y_offset': start_y,
            'spacing': 10,
            'num_buttons': num_buttons
        }

    def get_centered_button_layout(self, width=340):
        return {
            'region': 'centered_button',
            'x': 35,
            'width': width,
            'y_offset': 290,
            'spacing': 0
        }

    def next_position(self, layout, height):
        x = layout['x']
        y = layout['y_offset']
        layout['y_offset'] += height + layout['spacing']
        return x, y

    def get_button_row_positions(self, layout, height):
        positions = []
        for i in range(layout['num_buttons']):
            x = layout['x'] + i * (layout['width'] + layout['spacing'])
            y = layout['y_offset']
            positions.append((x, y))
        # Update the persistent y_offset only if y was not specified
        if 'idle_button_row' in layout['region']:
            self.idle_button_row_y_offset = layout['y_offset'] + height + layout['spacing']
        else:
            self.button_row_y_offset = layout['y_offset'] + height + layout['spacing']
        return positions

    def reset_layout(self, layout):
        if layout['region'] == 'sidebar':
            layout['y_offset'] = self.default_y_offset
        elif layout['region'] == 'active_sidebar':
            layout['y_offset'] = self.active_y_offset
        elif layout['region'] == 'button_row':
            self.button_row_y_offset = 230
        elif layout['region'] == 'idle_button_row':
            self.idle_button_row_y_offset = 160
        elif layout['region'] == 'centered_button':
            layout['y_offset'] = 290