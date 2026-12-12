# CarBravo price monitor

Watches your [CarBravo search](https://www.carbravo.com/shopping/inventory/search?comparedVins=&dealerBac=&fuelEconomy=45%2C109&radius=250&sort=distance%2CASC&zipCode=64101) every 30 minutes, stores listings in **MySQL** and a **Google Sheet**, and sends **Telegram** alerts when a car is added, removed, or changes price.

The site is a JavaScript app. This project opens the public search page in a real browser (Playwright). CarBravo's `robots.txt` blocks `/api/*`, so this tool does not call those endpoints.

## What you still need to send me

1. **Telegram bot token** from [@BotFather](https://t.me/BotFather) (steps below).
2. **Telegram chat ID** (a number). `@aaronlee0516` is your username, not the chat ID.
3. **Google Sheet ID** after you create a sheet and share it with the service account.
4. **MySQL** running on this PC (or Docker Desktop). Tell me if you already have MySQL and what the password is.

Until those are in `.env`, the monitor cannot send alerts or write the sheet.

---

## How to get a bot token from @BotFather

1. Open Telegram (phone or desktop).
2. Search for **[@BotFather](https://t.me/BotFather)** — the official account with a blue check.
3. Tap **Start**.
4. Send:

   ```
   /newbot
   ```

5. BotFather asks for a **name**. This is the display name, for example:

   ```
   CarBravo Price Alerts
   ```

6. BotFather asks for a **username**. It must end in `bot`, for example:

   ```
   carbravo_price_alerts_bot
   ```

   If that name is taken, try another.

7. BotFather replies with a token that looks like:

   ```
   123456789:AAHxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```

8. Copy that token into `.env` as `TELEGRAM_BOT_TOKEN`. Treat it like a password. Do not paste it in a public chat.

### Then get your chat ID

A username like `@aaronlee0516` cannot receive bot messages by itself. The bot needs your numeric chat ID.

1. In Telegram, search for **the bot you just created**.
2. Open it and press **Start**, or send `hi`.
3. From this project folder run:

   ```bat
   .venv\Scripts\python.exe scripts\get_chat_id.py
   ```

4. Copy the number it prints into `.env` as `TELEGRAM_CHAT_ID`.

To revoke a leaked token later, open @BotFather and send `/revoke`.

Official Telegram notes: [From BotFather to Hello World](https://core.telegram.org/bots/tutorial).

---

## One-time setup on this PC

### 1. Python

Python 3 is already available via `py -3`.

```bat
cd /d E:\project\car_price_scraping
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

### 2. MySQL

Pick one:

**Option A — Docker Desktop** (if you install it):

```bat
docker compose up -d
```

**Option B — MySQL Installer** from [dev.mysql.com](https://dev.mysql.com/downloads/installer/). Create a database `carbravo` and a user, then:

```bat
.venv\Scripts\python.exe scripts\init_db.py
```

### 3. Google Sheet

1. Create a blank Google Sheet. Copy the ID from the URL:

   `https://docs.google.com/spreadsheets/d/THIS_IS_THE_ID/edit`

2. In [Google Cloud Console](https://console.cloud.google.com/) create a project.
3. Enable **Google Sheets API** and **Google Drive API**.
4. Create a **service account**, then create a JSON key.
5. Save the JSON as `credentials/google-service-account.json`.
6. Open the JSON and copy `client_email` (looks like `...@....iam.gserviceaccount.com`).
7. In the Google Sheet, click **Share** and give that email **Editor** access.
8. Put the spreadsheet ID in `.env` as `GOOGLE_SPREADSHEET_ID`.

The monitor writes two tabs: `Inventory` (current list) and `Price History` (adds / removals / price changes).

### 4. Config

```bat
copy .env.example .env
```

Edit `.env` and fill `MYSQL_*`, `TELEGRAM_*`, and `GOOGLE_*`.

---

## Daily use

| What | How |
| --- | --- |
| One check now | Double-click `run_once.bat` |
| Keep watching every 30 minutes | Double-click `run_monitor.bat` and leave the window open |
| Start with Windows | Run `scripts\setup_windows_task.ps1` in PowerShell |

The first successful run **seeds** MySQL and the sheet. It sends one Telegram summary, not hundreds of "new car" messages. After that, you get alerts for:

- new listing
- listing gone
- price change

## Fields stored

VIN, year, make, model, series/trim, brand, category, price, mileage, distance, address, dealer, status (Bravo / Budget / Low Mileage / deal badges), listing URL, first seen, last seen.

Category is filled when the card shows a body type. Some tiles only show year / make / model / price / miles.

## Notes

- Your PC must be on for the 30-minute checks.
- Be polite: one browser visit every 30 minutes is the default.
- If CarBravo changes their page layout, run `scripts\probe_page.py` and we can update the card parser.
