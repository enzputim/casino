# PyStake Casino Simulator

PyStake is a fullscreen casino-game simulator built with Python, pygame-ce, and Pymunk. It includes Blackjack, Coin Flip, Dice, Dragon Tower, Hi-Lo, Keno, Limbo, Mines, Plinko, Pump, and Roulette.

The balance is simulated in memory for gameplay; it is not connected to payments or real-money wagering.

## Requirements

- Python supported by the current `pygame-ce` and `pymunk` releases
- The packages listed in [`requirements.txt`](requirements.txt)

Python 3.11+ is supported (CI runs on Python 3.13). The `pygame-ce` package provides the `pygame` import used by the game.

## Setup

Create a virtual environment and install the dependencies from the repository root.

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### macOS or Linux

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

## Run

Start the game from the repository root:

### Windows (PowerShell)

```powershell
.\.venv\Scripts\python.exe MainMenu.py
```

### macOS or Linux

```sh
./.venv/bin/python MainMenu.py
```

## How to play

Enter an initial simulated balance to open the game menu. Select a game to play; use the mouse wheel to scroll the menu when needed. Press Escape to return from a game to the menu or to quit from the menu. Click the balance display to add more simulated credits.

## Business Intelligence Dashboard

The playable games double as a data source. Game methods decorated with `@track_business_events` emit session, bet, win, loss and session-end events to SQLite. The analytics layer turns that event log into a static business-intelligence site that is deployed to GitHub Pages:

**Live dashboard: [enzputim.github.io/casino](https://enzputim.github.io/casino/)**

Every page is designed to be readable on its own:

- **Executive Dashboard** — gross gaming revenue (GGR), ARPU, session economics, weekly wager/revenue momentum and a guided tour.
- **Unit Economics** — how wager volume becomes revenue at a 96% return-to-player (4% house edge), realized edge by game with 95% confidence intervals, revenue mix and bet-size concentration.
- **Player Value** — Whale / High Value / Regular / Minnow tiers by lifetime wager volume, the wager-concentration curve and each tier's share of volume and expected house margin.
- **Risk & Volatility** — the observed distribution of daily house P&L, 5th-percentile VaR, losing-day and losing-session rates, and the largest single payouts.
- **Big Winners & Losers** — groups players by lifetime wager tier and shows the luckiest and unluckiest player in each tier.
- **Methodology & Simulation** — the simulation engine, player archetypes, data pipeline, every formula with worked examples, value/risk definitions and honest limitations.

A standalone Monte Carlo RTP check (`scripts/run_simulation.py`) independently validates the configured 4% house edge with 100,000 bets per game.

All numbers come from simulated balances and a documented deterministic seed (`scripts/seed_data.py`, 600 players, 12 sessions per player, 60 bets per session, seed 42). There is no real money, account system, personal data or external data API.

### Rebuild the dashboard locally

```sh
# Install runtime and development dependencies
./.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt

# Seed a fresh demo database (defaults: 600 players, 12 sessions, 60 bets, seed 42)
./.venv/bin/python -m scripts.seed_data

# Regenerate the static site into docs/
./.venv/bin/python -m scripts.generate_reports --output docs

# Run the independent Monte Carlo RTP validation
./.venv/bin/python -m scripts.run_simulation --hands 100000

# Quality gates used in CI
./.venv/bin/ruff check analytics/ scripts/ tests/
./.venv/bin/mypy analytics/ scripts/ --ignore-missing-imports
./.venv/bin/pytest -q
```

Open `docs/index.html` locally or push to `main` — GitHub Actions lints, type-checks, tests, seeds the default demo, regenerates `docs/`, and deploys it to GitHub Pages.
