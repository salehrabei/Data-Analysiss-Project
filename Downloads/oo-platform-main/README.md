# oo-platform

OO is an intelligence platform that collects news from Telegram channels, stores them in MongoDB + ChromaDB, and serves them through a REST API.

## Setup

```bash
python -m venv env
source env/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

## Running

### Web server

```bash
python -m services.web
```

Starts the FastAPI server on port 8000.

### Telegram collector

Collects new messages from configured channels (newest since last run):

```bash
python -m services.telegram_collector                      # all channels
python -m services.telegram_collector --channel AjaNews    # one channel
```

### Telegram sweep

Sweeps historical messages backward toward message 0:

```bash
python -m services.telegram_sweep                    # all channels
python -m services.telegram_sweep --channel AjaNews  # one channel
```

## API Endpoints

Base prefix: `/e5999e406a717c6e/90d74936a600ef87`

| Method | Path | Description | Params |
|--------|------|-------------|--------|
| GET | `/ded729c0bb44125b` | Health check | -- |
| GET | `{base}/191d3da56f3de717` | List news (paginated) | `source`, `page`, `page_size` |
| GET | `{base}/d87d8b3da62dd261` | Get latest N news items | `n` (default 10, max 200) |
| GET | `{base}/052e56739dd37d11/{n}` | Get news from last N hours | `n` (1-168) |
| GET | `{base}/1b56362a084435fe` | Get news since a datetime | `since` (ISO 8601) |
| GET | `{base}/238fab0d3d20026e` | Text search (by days) | `q`, `days` (default 7) |
| GET | `{base}/8956f8a9f1634184` | Text search since a datetime | `q`, `since` (ISO 8601) |
| GET | `{base}/d7d8646604cb46aa/{n}` | Text search last N hours | `q`, `n` (1-168) |
| GET | `{base}/33366a1fd0ce2568` | Semantic search | `q`, `n` (default 10, max 50) |
| GET | `{base}/8046f86f8b2fbf4e` | Semantic search since a datetime | `q`, `since` (ISO 8601), `n` (max 50) |
| GET | `{base}/cb9f3aae615340af/{n}` | Semantic search last N hours | `q`, `n` (1-168), `n_results` (max 50) |
| GET | `{base}/b1fb9b9e7d12ebf7/{news_id}` | Get single news item by ID | -- |

## Server Installation (Ubuntu/Debian)

Full steps to go from a fresh Linux server to a running platform.

### 1. Install system dependencies

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git redis-server
```

### 2. Install and secure MongoDB

Install MongoDB:

```bash
sudo apt install -y gnupg curl
curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc | sudo gpg -o /usr/share/keyrings/mongodb-server-8.0.gpg --dearmor
echo "deb [ signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu $(lsb_release -cs)/mongodb-org/8.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-8.0.list
sudo apt update
sudo apt install -y mongodb-org
sudo systemctl enable --now mongod
```

Create an admin user and a database user:

```bash
mongosh
```

```js
use admin
db.createUser({
  user: "admin",
  pwd: "PASSWORD",
  roles: [{ role: "userAdminAnyDatabase", db: "admin" }]
})

use oo
db.createUser({
  user: "oo_user",
  pwd: "PASSWORD",
  roles: [{ role: "readWrite", db: "oo" }]
})

exit
```

Enable authentication by editing the MongoDB config:

```bash
sudo nano /etc/mongod.conf
```

Find the `#security:` section and change it to:

```yaml
security:
  authorization: enabled
```

Restart MongoDB:

```bash
sudo systemctl restart mongod
```

Verify authentication works:

```bash
mongosh -u oo_user -p PASSWORD --authenticationDatabase oo
```

Then set the matching connection string in your `.env`:

```
MONGO_URL=mongodb://oo_user:Tozfeek123$$$$$$$$$$$@localhost:27017/oo?authSource=oo
MONGO_DATABASE=oo
```

### 3. Install and start Redis

Redis is used for real-time news delivery (Pub/Sub) to the live feed.

```bash
sudo systemctl enable --now redis-server
```

Verify it's running:

```bash
redis-cli ping
```

Should print `PONG`.

### 4. Clone the repo

```bash
sudo mkdir -p /opt/oo-platform
sudo chown $USER:$USER /opt/oo-platform
git clone https://github.com/skittoo/oo-platform.git /opt/oo-platform
cd /opt/oo-platform
```

### 5. Create virtualenv and install dependencies

```bash
python3 -m venv env
source env/bin/activate
pip install -r requirements.txt
```

### 6. Configure environment

```bash
cp .env.example .env
nano .env
```

Fill in all values: MongoDB credentials, Telegram API keys, ChromaDB path, Redis URL, and bot token for alerts.

### 7. Authenticate Telegram session

Run the sweep once interactively to complete Telegram authentication (you'll be prompted for your phone number and code):

```bash
cd /opt/oo-platform
source env/bin/activate
python -m services.telegram_sweep --channel AjaNews
```

This creates the `telegram_session.session` file. Only needed once.

### 8. Set up the Telegram alert bot

```bash
python -m scripts.get_telegram_chat_ids
```

Copy the chat ID and set `TELEGRAM_LOG_CHAT_ID` in `.env`.

### 9. Start the web API (systemd)

```bash
sudo cp deploy/oo-platform.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now oo-platform
```

Verify it's running:

```bash
sudo systemctl status oo-platform
curl http://localhost:8000/ded729c0bb44125b
```

### 10. Set up cron jobs

```bash
crontab deploy/crontab.example
```

Verify the crontab was installed:

```bash
crontab -l
```

To stop all cron jobs:

```bash
crontab -r
```

To reload after changes to `deploy/crontab.example` (e.g. after a `git pull`):

```bash
crontab deploy/crontab.example
```

### 11. Create log directory

```bash
mkdir -p /opt/oo-platform/logs
```

### Managing the server

```bash
# Web API
sudo systemctl status oo-platform        # check status
sudo systemctl restart oo-platform       # restart
sudo systemctl stop oo-platform          # stop
sudo journalctl -u oo-platform -f        # live logs from systemd
sudo journalctl -u oo-platform --no-pager -n 30 # live logs from systemd

# Cron jobs
crontab -l                                # list scheduled jobs
crontab -r                                # stop all cron jobs
crontab deploy/crontab.example            # reload after changes

# Log files
tail -f /opt/oo-platform/logs/web.log          # web API logs
tail -f /opt/oo-platform/logs/collector.log    # collector logs
tail -f /opt/oo-platform/logs/sweep.log        # sweep logs

# Manual runs
cd /opt/oo-platform && source env/bin/activate
python -m services.telegram_collector                    # collect all
python -m services.telegram_collector --channel AjaNews  # collect one
python -m services.telegram_sweep                        # sweep all
python -m services.telegram_sweep --channel AjaNews      # sweep one
```

## Logging

Logs are written to `logs/` with rotating files per service (`web.log`, `collector.log`, `sweep.log`). Errors and job summaries are sent to Telegram via the bot configured in `.env`.

To set up Telegram alerts:
1. Create a bot via [@BotFather](https://t.me/BotFather)
2. Message the bot from your phone
3. Run `python -m scripts.get_telegram_chat_ids` to get your chat ID
4. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_LOG_CHAT_ID` in `.env`

## Website

The landing page is served by a standalone FastAPI app in the `website/` module.

### Running locally

```bash
python -m website.app
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

### Deploying to the server

1. Install nginx and set up the site:

```bash
sudo apt install nginx
sudo cp deploy/nginx/oo-website.conf /etc/nginx/sites-available/oo-website
sudo ln -s /etc/nginx/sites-available/oo-website /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
```

2. Edit the config to replace `YOUR_DOMAIN.com` with your actual domain:

```bash
sudo nano /etc/nginx/sites-available/oo-website
```

3. Test and reload nginx:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

4. Install the systemd service:

```bash
sudo cp deploy/oo-website.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now oo-website
```

5. Obtain an SSL certificate with certbot:

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d ooplatform.org -d www.ooplatform.org
```

Certbot auto-configures nginx and sets up certificate auto-renewal.

### Managing the website service

```bash
sudo systemctl status oo-website               # status
sudo systemctl restart oo-website              # restart
sudo systemctl stop oo-website                 # stop
sudo journalctl -u oo-website -f               # live logs
sudo journalctl -u oo-website -n 50            # last 50 lines

```

---

## News Agent Telegram Bot

The OO News Agent runs as a Telegram bot that answers news-related queries using the AI agent.

### Running locally

```bash
python -m oo_agents.telegram_agent.main
```

### Running on the server (systemd)

```bash
sudo cp deploy/oo-news-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now oo-news-bot
```

Verify it's running:

```bash
sudo systemctl status oo-news-bot
```

Managing the bot:

```bash
sudo systemctl restart oo-news-bot       # restart
sudo systemctl stop oo-news-bot          # stop
sudo journalctl -u oo-news-bot -f        # live logs
sudo journalctl -u oo-news-bot --no-pager -n 50  # last 50 lines
```

Make sure `TELEGRAM_NEWS_BOT_TOKEN` is set in `/opt/oo-platform/.env` before starting.

## TODO — Agent Performance Optimisation

- [ ] **Add MongoDB indexes** — the `telegram_news` collection has no indexes beyond `_id`. Every query does a full scan of 70k+ docs. Add indexes on `timestamp`, `id` (unique), `source_id + message_id`, and a text index on `text_content`. Best place: `agent/tools.py` `init()` using `create_index` (idempotent).
- [ ] **Limit tool output size** — queries like `get_news_last_n_hours(24)` return 864 full documents as tool output. Cap results at 20–30 items and strip unnecessary fields (`_id`, `collected_at`, `grouped_id`, `media`, `reference_urls`) so the LLM only sees `id`, `source`, `text_content`, `timestamp`.
- [ ] **Consolidate tools from 11 to ~5** — many tools are redundant time-filter variants. Merge into: `get_latest_news`, `search_text`, `semantic_search`, `get_news_by_id`, `list_news`. Fewer tools = smaller prompt = faster LLM decisions.
- [ ] **Set `max_turns=3`** on `Runner.run()` to prevent runaway agent loops.
- [ ] **Fix typing indicator** — Telegram's typing indicator expires after 5s. Add a background task that re-sends it every 4s while the agent is working.
