# PyStake — AI Agent Instructions

## Project Overview
**PyStake** is a fullscreen casino simulator built with Python, `pygame-ce`, and `pymunk`. It includes 11 games: Blackjack, Coin Flip, Dice, Dragon Tower, Hi-Lo, Keno, Limbo, Mines, Plinko, Pump, and Roulette.

**Business Goal**: Transform into an iGaming business intelligence showcase — instrumenting games to emit behavioral events, calculating unit economics (hold %, ARPU, LTV), segmenting players (RFM, Pareto), and generating a static dashboard deployed to GitHub Pages.

---

## Architecture

```
casino/
├── MainMenu.py              # Entry point, game loader, session management
├── Game.py                  # Abstract base class for all games
├── UIManager.py             # UI component management, layouts, events
├── UIComponents.py          # Buttons, inputs, value displays, labels
├── UILayout.py              # Layout engine (grid, flow, anchor)
├── Buttons.py               # Button widget with animations
├── CONSTANTS.py             # Color palette, RETURN ratio (96%), payout math
├── Tiles.py                 # Tile rendering utilities
├── Particles.py             # Particle effects
├── Games/                   # 11 game implementations (all inherit Game)
│   ├── Blackjack.py
│   ├── CoinFlip.py
│   ├── Dice.py
│   ├── DragonTower.py
│   ├── HiLo.py
│   ├── Keno.py
│   ├── Limbo.py
│   ├── Mines.py
│   ├── Plinko.py
│   ├── Pump.py
│   └── Roulette.py
├── analytics/               # Business intelligence layer
│   ├── events.py            # Event dataclasses (SessionStart, Bet, Win, Loss, SessionEnd)
│   ├── storage.py           # SQLite repos (events, sessions, players)
│   ├── tracker.py           # @track_business_events decorator
│   ├── metrics.py           # metric functions (hold%, ARPU, LTV, etc.)
│   ├── monte_carlo.py       # independent Monte Carlo RTP validation
│   ├── segmentation.py      # RFM, Pareto, cohorts, churn risk
│   └── reports/
│       ├── generator.py     # Jinja2 → static HTML (Chart.js CDN)
│       └── templates/       # 6 business dashboard pages
├── scripts/
│   ├── generate_reports.py  # CLI: builds docs/ from SQLite
│   ├── run_simulation.py    # CLI: standalone Monte Carlo RTP check
│   └── seed_data.py         # Simulates realistic sessions for demo
├── tests/                   # pytest suite
├── docs/                    # GitHub Pages site (auto-deployed)
└── .github/workflows/       # CI + auto-deploy
```

---

## Key Conventions

| Area | Convention |
|------|------------|
| **Game classes** | Inherit `Game`, implement `handle_event`, `update`, `draw`, `configure_ui` |
| **UI** | Use `UIManager` — `add_bet_amount`, `add_bet_button`, `add_active_button_row`, `add_value_button`, `add_custom_button` |
| **Colors** | Import from `CONSTANTS.colors` — never hardcode |
| **Events** | Decorate game methods with `@track_business_events` (see `analytics/tracker.py`) |
| **Database** | Use `EventRepo`, `SessionRepo`, `PlayerRepo` from `analytics.storage` |
| **Metrics** | Call functions in `analytics.metrics` — return pandas DataFrames |
| **Tests** | `tests/test_*.py` — pytest, target 80% coverage on analytics |

---

## Development Commands

```bash
# Setup
python -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt

# Run game
.venv/bin/python MainMenu.py

# Run analytics simulation (seeds DB)
.venv/bin/python -m scripts.seed_data

# Generate business dashboard
.venv/bin/python -m scripts.generate_reports --output docs

# Test
.venv/bin/pytest -v --cov=analytics --cov=Games

# Lint
.venv/bin/ruff check .

# Type check
.venv/bin/mypy analytics/ scripts/
```

---

## Business Analytics — How It Works

1. **Instrumentation**: `@track_business_events` wraps `place_bet`, `payout`, `session_start`, `session_end` in each game
2. **Storage**: Events → SQLite (WAL mode) with indexes on `(game, ts)`, `(player, session)`
3. **Metrics**: SQL + pandas → `calculate_house_edge_by_game()`, `calculate_arpu()`, `pareto_revenue_share()`, `cohort_retention_matrix()`, etc.
4. **Segmentation**: RFM scoring → Whale/Minnow/Regular labels, LTV by segment, churn risk
5. **Reports**: Jinja2 templates + Chart.js (CDN) → static `docs/` → GitHub Pages

---

## Important Constraints

- **No real money** — simulated balance only
- **No external APIs** — fully offline, deployable static site
- **Python 3.11+** — use modern typing (`list`, `dict`, `|` union)
- **Zero build step** — Chart.js/Tailwind via CDN in templates
- **Single codebase** — pygame app = data generator, no separate web backend

---

## Common Tasks

| Task | Where |
|------|-------|
| Add new game | Create `Games/NewGame.py` inheriting `Game`, add `@track_business_events` |
| New metric | Add function to `analytics/metrics.py`, return `pd.DataFrame` |
| New dashboard page | Add template to `analytics/reports/templates/`, register in `generator.py` |
| New segmentation | Add function to `analytics/segmentation.py` |
| Test metric | Add test case to `tests/test_business_metrics.py` |

---

## Git Workflow

- `main` branch deploys to GitHub Pages automatically
- Feature branches for new games/metrics
- PRs require: tests pass, lint clean, type check clean