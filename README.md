# Blinkit Hot Wheels Stock Monitor

A Python application that monitors Hot Wheels availability on Blinkit across multiple delivery locations.

## Features

- Monitor multiple Blinkit delivery locations.
- Search using configurable keywords and filters.
- Monitor specific Blinkit product URLs.
- Detect new products and restocks.
- Maintain product stock history.
- Configurable polling intervals and random jitter.
- Maintain a persistent product catalogue.
- Set individual product preferences: WATCH, IGNORE or UNDECIDED.
- Review newly discovered products through Telegram.
- Send notifications through Telegram, Twilio WhatsApp, Twilio voice calls and CallMeBot.

## Telegram Commands

| Command | Description |
|---|---|
| `/start` | Display instructions |
| `/help` | Display available commands |
| `/catalogue` | Browse active products |
| `/review` | Review newly discovered products |

The catalogue provides individual WATCH, IGNORE and UNDECIDED controls, page-wide WATCH and IGNORE actions, and pagination.

Only products marked WATCH can generate stock alerts.

New products are initially marked WATCH and flagged for review.

## Installation

Requirements:
- Python 3
- Git
- Playwright with Chromium

Clone the repository:

    git clone https://github.com/nikhilnain/hotwheels-v1.git
    cd hotwheels-v1

Create a virtual environment:

    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    playwright install chromium

On Linux, install browser dependencies if required:

    playwright install-deps chromium

## Configuration

Copy the example configuration:

    cp config.example.yaml config.yaml

Edit `config.yaml` and configure:
- Search keywords and product filters.
- Optional Blinkit product URLs.
- Delivery location names and coordinates.
- Polling interval and jitter.
- Stock debounce duration.
- Notification credentials.

Never publish your private `config.yaml` or Telegram credentials.

## Running

Start continuous monitoring:

    python bot.py

Other options:

| Command | Description |
|---|---|
| `python bot.py --once` | One monitoring run |
| `python bot.py --show` | Show browser window |
| `python bot.py --dump` | Save diagnostic browser data |
| `python bot.py --test-alert` | Test notifications |

The Telegram controller runs automatically during continuous monitoring when enabled.

## Linux systemd Service

The application can run continuously as a systemd service.

Example:

    [Unit]
    Description=Blinkit Hot Wheels Stock Monitor
    After=network-online.target
    Wants=network-online.target

    [Service]
    Type=simple
    User=YOUR_USERNAME
    WorkingDirectory=/path/to/hotwheels-v1
    ExecStart=/path/to/hotwheels-v1/venv/bin/python /path/to/hotwheels-v1/bot.py
    Restart=always
    RestartSec=30

    [Install]
    WantedBy=multi-user.target

Replace the username and paths with your installation details.

## Project Files

| File | Purpose |
|---|---|
| `bot.py` | Main monitoring application |
| `catalogue_manager.py` | Product catalogue management |
| `telegram_catalogue.py` | Telegram controller |
| `config.example.yaml` | Public configuration template |
| `requirements.txt` | Python dependencies |
| `state.json` | Stock monitoring state |
| `catalogue.json` | Product catalogue |
| `preferences.json` | Product preferences |
| `telegram_state.json` | Telegram polling state |

Runtime data, credentials, logs and virtual environments should remain local.

## Disclaimer

This is an independent personal project. It is not affiliated with or endorsed by Blinkit or Mattel.

Blinkit's website and availability information may change. Use reasonable polling intervals and follow applicable website terms.
