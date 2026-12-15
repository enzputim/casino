colors = {
            'dark_bg': (20, 22, 25),
            'tile_dark': (35, 38, 45),
            'tile_light': (50, 55, 65),
            'green': (40, 180, 120),
            'dark_green': (0, 150, 108),
            'red': (200, 50, 60),
            'blue': (60, 120, 200),
            'gold': (220, 180, 80),
            'black': (10, 10, 10),
            'white': (230, 230, 235),
            'gray': (120, 125, 130),
            'dark_gray': (60, 65, 75),
            'very_dark_gray': (20, 20, 20),
            'disabled': (70, 75, 85),
            'hover': (80, 85, 95),
            'purple': (119, 52, 186),
            'yellow': (191, 171, 38),
            "orange": (255, 165, 0),
            'sidebar': (30, 32, 35),
            'neon_green': (100, 255, 200),
            'gradient_start': (20, 25, 35),
            'gradient_end': (40, 50, 70),
            'pink' : (255,192,203)
        }

# Target return-to-player percentage (RTP); `return` itself is a reserved keyword.
# 96.0 => 4% house edge, the long-run share of wagers the house keeps.
RETURN = 96.0


def get_return_ratio():
    if not 0.0 <= RETURN <= 100.0:
        raise ValueError("RETURN must be between 0 and 100")
    return RETURN / 100.0


def payout_scale(current_return):
    if current_return <= 0.0:
        raise ValueError("Current return must be greater than zero")
    return get_return_ratio() / current_return