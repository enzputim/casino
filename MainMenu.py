import pygame
import importlib
from pathlib import Path
from Buttons import Button
from Game import Game
import math
from CONSTANTS import colors
from analytics.tracker import track_balance_change, track_session_start, track_session_end, set_game_context, clear_game_context, get_or_create_tracker
import uuid

class MainMenu:
    def __init__(self):
        pygame.init()
        self.screen_info = pygame.display.Info()
        self.width = self.screen_info.current_w
        self.height = self.screen_info.current_h
        self.screen = pygame.display.set_mode((self.width, self.height), pygame.FULLSCREEN)
        pygame.display.set_caption("PyStake - Casino Simulator")

        # State
        self.balance = 0.00
        self.current_view = "initial_deposit"
        self.current_game = None
        self.games = []
        self.player_id = f"player_{str(uuid.uuid4())[:8]}"
        self._tracker = get_or_create_tracker(self.player_id)
        self.load_games()

        # Scroll State
        self.scroll_y = 0
        self.max_scroll = 0
        self.scroll_speed = 50

        # UI Setup
        self.fonts = {
            'small': pygame.font.SysFont('Montserrat, Arial', 20, bold=True),
            'medium': pygame.font.SysFont('Montserrat, Arial', 32, bold=True),
            'large': pygame.font.SysFont('Montserrat, Arial', 48, bold=True),
            'title': pygame.font.SysFont('Montserrat, Arial', 56, bold=True)
        }
        self.colors = colors
        self.background_color = self.colors['dark_bg']

        # Input State
        self.input_active = True
        self.input_text = ""
        self.input_cursor = True
        self.cursor_timer = 0
        self.pulse_timer = 0
        self.buttons = {}
        self.animation_timer = 0
        self.create_buttons()

    def load_games(self):
        games_dir = Path(__file__).parent / "Games"
        if not games_dir.exists():
            print(f"Warning: Games directory not found at {games_dir}")
            return

        for file in games_dir.glob("*.py"):
            if file.name.startswith("_"):
                continue
            module_name = file.stem
            module = importlib.import_module(f"Games.{module_name}")
            game_class = getattr(module, module_name)
            if issubclass(game_class, Game) and game_class != Game:
                game = game_class(self.get_balance, self.update_balance)
                self.games.append(game)

    def get_balance(self):
        return self.balance

    def update_balance(self, amount):
        # Track business events
        track_balance_change(amount, self.player_id)
        
        self.balance = max(0, round(self.balance + amount, 2))
        if 'balance' in self.buttons:
            self.buttons['balance'].text = f"${self.balance:.2f}"

    def create_buttons(self):
        self.buttons = {}
        if self.current_view == "menu":
            cols = 5 if self.width >= 1500 else 4
            icon_size = 180
            margin = 46
            start_x = (self.width - (cols * icon_size + (cols - 1) * margin)) // 2
            start_y = 210

            rows = (len(self.games) + cols - 1) // cols
            content_height = rows * (icon_size + margin + 40)
            self.max_scroll = max(0, content_height - (self.height - start_y - 100))

            for i, game in enumerate(self.games):
                row = i // cols
                col = i % cols
                x = start_x + col * (icon_size + margin)
                y = start_y + row * (icon_size + margin + 40)
                self.buttons[f'game_{i}'] = Button(
                    x, y, icon_size, icon_size, "",
                    color_key='tile_dark', game=self,
                    callback=lambda idx=i: self.start_game(idx)
                )

            self.buttons['balance'] = Button(
                self.width - 220, 30, 200, 50, f"${self.balance:.2f}",
                color_key='sidebar', game=self,
                callback=lambda: self.set_view("deposit"), text_color_key="white"
            )

        elif self.current_view == "deposit":
            self.buttons['deposit'] = Button(
                self.width // 2 - 110, self.height // 2 + 120, 220, 60, "Deposit",
                color_key='dark_green', game=self,  # Green for Deposit
                callback=self.process_deposit
            )
            self.buttons['cancel'] = Button(
                self.width // 2 - 110, self.height // 2 + 190, 220, 60, "Cancel",
                color_key='red', game=self,  # Red for Cancel
                callback=lambda: self.set_view("menu")
            )
        elif self.current_view == "initial_deposit":
            self.buttons['deposit'] = Button(
                self.width // 2 - 110, self.height // 2 + 120, 220, 60, "Start Playing",
                color_key='dark_green', game=self,  # Green for Start Playing
                callback=self.process_deposit
            )

    def set_view(self, view):
        self.current_view = view
        self.input_active = (view in ["deposit", "initial_deposit"])
        self.input_text = ""
        self.create_buttons()

    def start_game(self, game_idx):
        self.current_game = self.games[game_idx]
        self.current_game.set_initial_delay()
        self.current_view = "game"
        
        # Track session start and game context
        if not self._tracker.session_started:
            track_session_start(self.balance, self.player_id)
        set_game_context(self.current_game.name)
        
        self.create_buttons()

    def handle_events(self, events, mouse_pos):
        for event in events:
            if event.type == pygame.QUIT:
                track_session_end(self.player_id)
                return False
            elif event.type == pygame.KEYDOWN and self.current_view == "menu":
                if event.key == pygame.K_ESCAPE:
                    track_session_end(self.player_id)
                    return False
            elif event.type == pygame.KEYDOWN and self.input_active:
                self.handle_input(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_click(event, mouse_pos)
            elif event.type == pygame.MOUSEWHEEL and self.current_view == "menu":
                self.scroll_y += event.y * self.scroll_speed
                self.scroll_y = min(0, max(-self.max_scroll, self.scroll_y))
        return True

    def handle_input(self, event):
        if event.key == pygame.K_RETURN:
            self.process_deposit()
        elif event.key == pygame.K_ESCAPE and self.current_view == "deposit":
            self.input_active = False
            self.input_text = ""
            self.set_view("menu")
        elif event.key == pygame.K_BACKSPACE:
            self.input_text = self.input_text[:-1]
        elif event.unicode.isdigit() or event.unicode == '.':
            if event.unicode != '.' or '.' not in self.input_text:
                if len(self.input_text) < 10:
                    self.input_text += event.unicode

    def handle_click(self, event, mouse_pos):
        if self.current_view == "menu":
            for btn_key, btn in self.buttons.items():
                original_rect = btn.rect
                if btn_key.startswith('game_'):
                    btn.rect = original_rect.move(0, self.scroll_y)
                if btn.handle_event(event, mouse_pos):
                    btn.rect = original_rect
                    break
                btn.rect = original_rect
        elif self.current_view in ["deposit", "initial_deposit"]:
            for btn in self.buttons.values():
                if btn.handle_event(event, mouse_pos):
                    break
            input_rect = pygame.Rect(self.width // 2 - 150, self.height // 2 - 20, 300, 60)
            if input_rect.collidepoint(mouse_pos):
                self.input_active = True

    def process_deposit(self):
        try:
            amount = float(self.input_text) if self.input_text else 0
            if amount > 0:
                self.update_balance(amount)
                self.set_view("menu")
            else:
                self.input_text = ""
        except ValueError:
            self.input_text = ""
        self.input_active = (self.current_view == "initial_deposit")

    def update(self, dt, mouse_pos):
        self.pulse_timer += dt
        self.animation_timer += dt

        if self.input_active:
            if pygame.time.get_ticks() - self.cursor_timer > 400:
                self.cursor_timer = pygame.time.get_ticks()
                self.input_cursor = not self.input_cursor

        for key, btn in self.buttons.items():
            previous_scale = btn.scale
            if self.current_view == "menu" and btn.text != f"${self.balance:.2f}":
                original_rect = btn.rect
                btn.rect = original_rect.move(0, self.scroll_y)
                btn.update(dt, mouse_pos)
                btn.rect = original_rect
            else:
                btn.update(dt, mouse_pos)

            if key.startswith("game_"):
                target_scale = 1.15 if btn.is_hovered else 1.0
                scale_step = 3 * dt
                if previous_scale < target_scale:
                    btn.scale = min(previous_scale + scale_step, target_scale)
                else:
                    btn.scale = max(previous_scale - scale_step, target_scale)

    def draw(self):
        self.screen.fill(self.background_color)

        if self.current_view == "menu":
            self.draw_menu()
        elif self.current_view in ["deposit", "initial_deposit"]:
            self.draw_deposit()
        pygame.display.flip()

    def draw_menu(self):
        pygame.draw.rect(self.screen, self.colors['sidebar'], (0, 0, self.width, 150))
        pygame.draw.line(self.screen, self.colors['tile_light'], (0, 149), (self.width, 149), 2)

        title = self.fonts['title'].render("PyStake", True, self.colors['white'])
        self.screen.blit(title, (60, 44))

        scroll_area = pygame.Rect(0, 150, self.width, self.height - 150)
        self.screen.set_clip(scroll_area)

        for i, game in enumerate(self.games):
            if f'game_{i}' in self.buttons:
                btn = self.buttons[f'game_{i}']
                original_rect = btn.rect
                btn.rect = original_rect.move(0, self.scroll_y)
                if btn.rect.colliderect(scroll_area):
                    if btn.is_hovered:
                        glow = pygame.Surface((btn.rect.width + 30, btn.rect.height + 30), pygame.SRCALPHA)
                        pygame.draw.rect(glow, (*self.colors['gray'], 100),
                                       (0, 0, btn.rect.width + 30, btn.rect.height + 30),
                                       border_radius=15)
                        self.screen.blit(glow, (btn.rect.x - 15, btn.rect.y - 15))
                        pygame.draw.rect(self.screen, self.colors['gray'],
                                       (btn.rect.x - 2, btn.rect.y - 2, btn.rect.width + 4, btn.rect.height + 4),
                                       2, border_radius=12)
                    btn.draw(self.screen)
                    icon_rect = game.icon.get_rect(center=btn.rect.center)
                    self.screen.blit(game.icon, icon_rect)
                    name = self.fonts['small'].render(game.name, True, self.colors['white'])  # Game names in white
                    name_rect = name.get_rect(center=(btn.rect.centerx, btn.rect.bottom + 25))
                    self.screen.blit(name, name_rect)
                btn.rect = original_rect

        self.screen.set_clip(None)
        self.buttons['balance'].draw(self.screen)

    def draw_deposit(self):
        overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        box_rect = pygame.Rect((self.width - 450) // 2, (self.height - 400) // 2, 450, 480)
        box_surf = pygame.Surface((box_rect.width, box_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(box_surf, (*self.colors['sidebar'], 230), (0, 0, box_rect.width, box_rect.height), border_radius=15)
        pygame.draw.rect(box_surf, (*self.colors['very_dark_gray'], 80), (0, 0, box_rect.width, box_rect.height), 2, border_radius=15)
        self.screen.blit(box_surf, box_rect.topleft)

        title_text = "Initial Deposit" if self.current_view == "initial_deposit" else "Deposit Amount"
        title = self.fonts['medium'].render(title_text, True, self.colors['white'])
        self.screen.blit(title, (self.width // 2 - title.get_width() // 2, box_rect.y + 30))

        input_rect = pygame.Rect(self.width // 2 - 150, box_rect.y + 100, 300, 60)
        input_surf = pygame.Surface((input_rect.width, input_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(input_surf, (*self.colors['sidebar'], 230), (0, 0, input_rect.width, input_rect.height), border_radius=10)
        pygame.draw.rect(input_surf, (*self.colors['very_dark_gray'], 100), (0, 0, input_rect.width, input_rect.height), 2, border_radius=10)
        self.screen.blit(input_surf, input_rect.topleft)

        text = self.input_text if (self.input_text or self.input_active) else "0.00"
        text_surf = self.fonts['medium'].render(f"${text}", True, self.colors['white'])  # Input text in white
        text_rect = text_surf.get_rect(midleft=(input_rect.x + 15, input_rect.centery))
        self.screen.blit(text_surf, text_rect)

        if self.input_active and self.input_cursor:
            cursor_x = text_rect.right + 2
            pygame.draw.rect(self.screen, self.colors['white'],
                           (cursor_x, text_rect.y + 5, 2, text_rect.height - 10))

        for btn in self.buttons.values():
            btn.draw(self.screen)

    def run(self):
        clock = pygame.time.Clock()
        running = True

        while running:
            dt = clock.tick(60) / 1000.0
            mouse_pos = pygame.mouse.get_pos()
            events = pygame.event.get()

            running = self.handle_events(events, mouse_pos)
            if self.current_view == "game" and self.current_game:
                if not self.current_game.run_frame(events, dt, mouse_pos):
                    self.current_view = "menu"
                    # Track game end
                    clear_game_context()
                    self.current_game = None
                    self.create_buttons()
                pygame.display.flip()       
            else:
                self.update(dt, mouse_pos)
                self.draw()

        pygame.quit()

if __name__ == "__main__":
    MainMenu().run()