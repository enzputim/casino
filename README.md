# PyStake Casino Simulator

PyStake is a fullscreen casino-game simulator built with Python, pygame-ce, and Pymunk. It includes Blackjack, Coin Flip, Dice, Dragon Tower, Hi-Lo, Keno, Limbo, Mines, Plinko, Pump, and Roulette.

The balance is simulated in memory for gameplay; it is not connected to payments or real-money wagering.

## Requirements

- Python supported by the current `pygame-ce` and `pymunk` releases
- The packages listed in [`requirements.txt`](requirements.txt)

Python 3.15.2 has been tested on Windows. The `pygame-ce` package provides the `pygame` import used by the game.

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
# Trigger deploy
