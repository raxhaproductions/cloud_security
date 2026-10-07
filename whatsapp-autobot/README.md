# WhatsApp Auto-Reply Bot for an Auto Vehicle Business

A self-hosted WhatsApp bot that:

1. **Replies to customers automatically** on the business WhatsApp number.
2. **Collects customer details** (name, phone, CNIC, city, what they want, vehicle details), which is the job the data-entry person does now.
3. **Writes everything to an Excel sheet automatically**: one row per customer, plus a full chat log.
4. **Uses a free, open-source AI model (Ollama)** running on your own PC to polish replies (English / Urdu / Roman Urdu) and answer questions from your business info.
5. **Lets the owner take over** any chat from their own WhatsApp with simple commands.

Everything runs on your own computer, and no paid AI service is needed.

```
Customer's WhatsApp
      │
      ▼
Meta WhatsApp Cloud API ──webhook──►  Cloudflare Tunnel / ngrok  ──►  this bot (python run.py)
                                                                        │   ├─ conversation flow (autobot/conversation.py)
                                                                        │   ├─ Ollama AI on localhost (autobot/llm.py)
                                                                        │   ├─ Excel file  data/customers.xlsx
                                                                        │   └─ SQLite chat state  data/bot.db
      ▲                                                                 │
      └──────────────────────── reply via Cloud API ◄───────────────────┘
```

## What the conversation looks like

| Customer | Bot |
|---|---|
| Assalam o alaikum | Welcome to Khan Autos… What is your full name? |
| mera naam Usman Tariq hai | Thank you, Usman Tariq. Please share your CNIC (13 digits)… or type 'skip' |
| 3520212345671 | Which city are you in? |
| main Lahore se hoon | How can we help? 1. Buy 2. Sell 3. Service 4. Parts 5. Other |
| 1 | Which vehicle are you looking for? Make, model, year and budget? |
| Corolla 2018 budget 42 lakh | Your details have been saved, our team will contact you soon. (+ an AI answer from your stock list) |
| showroom kab khulta hai? | *(AI answer from business_info.md)* Hum Monday se Saturday 10 AM se 8 PM tak khule hain… |

With the AI turned on, replies come back in the customer's own language (Roman Urdu in, Roman Urdu out).

Excel result (sheet **Customers**):

| Customer Name | Phone | CNIC | City | Interest | Vehicle / Query | Status | Last Message | First Contact | Last Updated |
|---|---|---|---|---|---|---|---|---|---|
| Usman Tariq | 923330000000 | 35202-1234567-1 | Lahore | Buy a vehicle | Corolla 2018 budget 42 lakh | New lead | … | … | … |

Sheet **Messages** keeps every incoming and outgoing message with a timestamp.

**Status values:** `Registering` (did not finish), `New lead`, `Pending reply` (asked something the bot could not answer), `Wants human reply`, `Replied by staff`, `Handled by staff`, `Bot active`.

---

## Setup (about 1 hour the first time)

### 0. What you need
- A Windows / Linux / Mac PC that stays on during business hours. 16 GB RAM is recommended for the AI; 8 GB works with a smaller model.
- Python 3.10 or newer: <https://www.python.org/downloads/> (on Windows, tick **"Add Python to PATH"**).
- A phone number for the bot. See the note in step 4 about using the business's existing number.
- A Facebook account to create the Meta developer app.

### 1. Install the bot
```bash
cd whatsapp-autobot
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env      # Linux/Mac: cp .env.example .env
```
Open `.env` in Notepad and set `BUSINESS_NAME` and `ADMIN_NUMBERS` (the owner's WhatsApp number, e.g. `923001234567`).

### 2. Install the open-source AI (Ollama)
1. Download and install from <https://ollama.com/download>.
2. Download a model (one time):
   ```bash
   ollama pull qwen2.5:7b      # good with English + Urdu/Roman Urdu, needs ~8 GB free RAM
   # smaller PCs:  ollama pull qwen2.5:3b   then set OLLAMA_MODEL=qwen2.5:3b in .env
   ```
3. Ollama runs in the background on `http://localhost:11434`. Check it with `ollama list`.

If Ollama is off or too slow, the bot **still works**. It just sends the plain built-in messages and marks unanswered questions as `Pending reply` in Excel.

### 3. Try it without WhatsApp (recommended)
```bash
python -m autobot.simulate
```
Chat in the terminal as a customer, then open `data/customers.xlsx` to see the rows. To test admin commands, use `python -m autobot.simulate --phone 923001234567` with the number from `ADMIN_NUMBERS`.

### 4. Connect WhatsApp (Meta WhatsApp Cloud API, official and free to start)
1. Go to <https://developers.facebook.com/apps> → **Create app** → choose **Business** type → add the **WhatsApp** product.
2. In **WhatsApp → API Setup**, add and verify the business phone number. Copy the **Phone number ID** into `WA_PHONE_NUMBER_ID`.
3. Create a **permanent access token**: in <https://business.facebook.com/settings> → *Users → System users* → add an admin system user → *Generate token* for your app with the permissions `whatsapp_business_messaging` and `whatsapp_business_management`. Put it in `WA_ACCESS_TOKEN`. (The temporary token on the API Setup page expires after 24 hours.)
4. **App settings → Basic → App secret** → copy it into `WA_APP_SECRET`. The bot uses it to reject fake webhook calls.
5. Make up a long random `WA_VERIFY_TOKEN` and put it in `.env`.

> **About the phone number:** a number used by the Cloud API normally cannot stay logged into the regular WhatsApp / WhatsApp Business phone app. The simplest option is a new SIM just for the bot. Meta also offers "coexistence", which keeps the WhatsApp Business app and the API on the same number. It is set up through Meta's Embedded Signup or a WhatsApp partner (BSP), so check Meta's current docs if the owner wants to keep the existing number.

### 5. Make your PC reachable from Meta (free tunnel)
Meta must be able to reach the bot over HTTPS. You don't need a server or a static IP; use a tunnel.

**Option A: Cloudflare Tunnel (free, fixed URL if you have a domain on Cloudflare)**
```bash
# install cloudflared: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
cloudflared tunnel --url http://localhost:5000        # quick test: prints https://xxxx.trycloudflare.com
```
For permanent use, create a *named tunnel* to a hostname like `bot.yourdomain.com` so the URL never changes.

**Option B: ngrok** (free plan gives one fixed domain)
```bash
ngrok http 5000 --domain=your-name.ngrok-free.app
```

### 6. Start the bot and register the webhook
```bash
python run.py
```
In the Meta app → **WhatsApp → Configuration → Webhook**:
- Callback URL: `https://<your-tunnel-address>/webhook`
- Verify token: the same `WA_VERIFY_TOKEN`
- Click **Verify and save**, then **Manage** → subscribe to the **messages** field.

Send a WhatsApp message to the business number, and the bot should answer. Check `http://localhost:5000/health` to see if the AI is up.

### 7. Keep it running
- **Windows:** create a `start-bot.bat`:
  ```bat
  cd /d C:\path\to\whatsapp-autobot
  call .venv\Scripts\activate
  python run.py
  ```
  Add it (and the tunnel command) to *Task Scheduler → Create Task → Trigger: At log on*.
- **Linux:** use a systemd service (`ExecStart=/path/.venv/bin/python /path/run.py`, `Restart=always`).

---

## Daily use for the owner

From an `ADMIN_NUMBERS` WhatsApp, send these to the bot number:

| Command | What it does |
|---|---|
| `/reply 923001234567 Your Civic is ready for test drive` | Sends your message to the customer and pauses the bot for that chat |
| `/pause 923001234567` | Bot stops replying to that customer (you handle it) |
| `/resume 923001234567` | Bot replies again |
| `/info 923001234567` | Shows that customer's saved details |
| `/help` | Lists commands |

The owner also gets a WhatsApp summary of every **new lead** and every customer who asks for a **human** ("agent", "owner", "call me", "baat karni hai"…). Set `NOTIFY_ADMINS=false` to stop these.

A customer who has finished registration can send `update my details` to go through the questions again.

## Using your existing Excel sheet

Set `EXCEL_PATH` to your file and `EXCEL_CUSTOMER_SHEET` to the sheet's tab name. The bot:
- finds columns by their header (row 1). It understands common names such as *Name*, *Mobile*, *Contact*, *CNIC No*, *Address*, *Remarks*,
- adds any missing columns (Status, Last Message…) at the end without touching your existing columns,
- matches customers by phone number, so `0300-1234567` typed by staff and `923001234567` from WhatsApp count as the **same person** (the row is updated, not duplicated).

**Make a backup copy first.**

> **If the file is open in Excel** (Windows locks it), the bot can't save. It keeps the changes in `customers.xlsx.pending.jsonl` and writes them automatically on the next message after Excel is closed. To view live data without blocking the bot, open a *copy* of the file, or close Excel when you're done.

## Maintenance guide

| I want to… | Edit |
|---|---|
| Change what the bot can answer (timings, stock, prices, address) | `business_info.md`, then restart. The AI only answers from this file. |
| Change the wording of questions/messages | `TEXT`, `DETAIL_QUESTIONS` in `autobot/conversation.py` |
| Add/remove menu options | `INTERESTS`, `INTEREST_KEYWORDS`, `DETAIL_QUESTIONS` in `autobot/conversation.py` |
| Add a new question (e.g. email) | Add a state + `_on_<state>` method in `autobot/conversation.py`, and a column in `CUSTOMER_FIELDS` in `autobot/excel_store.py` |
| Change words that trigger "talk to a human" | `HANDOFF` regex in `autobot/conversation.py` |
| Use a different AI model | `ollama pull <model>` and set `OLLAMA_MODEL` in `.env` |
| Turn the AI off | `LLM_ENABLED=false` |
| See errors | `data/bot.log` |

Project layout:
```
run.py                    start the server
autobot/config.py         reads .env
autobot/app.py            web server (webhook endpoint)
autobot/bot.py            ties everything together, logs messages to Excel
autobot/conversation.py   the question flow + admin commands   ← most edits happen here
autobot/excel_store.py    Excel read/write
autobot/llm.py            Ollama prompts (polish / extract / answer)
autobot/sessions.py       remembers where each customer is in the flow (SQLite)
autobot/whatsapp.py       WhatsApp Cloud API send/receive
autobot/validators.py     CNIC / phone / name / city cleaning
business_info.md          knowledge the AI answers from
tests/                    automated tests: run `python -m pytest`
```

Run the tests after every change:
```bash
python -m pytest
```

**Backups:** copy the `data/` folder (Excel + `bot.db`) daily, for example to Google Drive or OneDrive.

## Important notes
- **Privacy:** CNIC numbers are sensitive personal data. Keep the PC password-protected, don't share the Excel file publicly, and keep backups private.
- **WhatsApp rules:** the bot replies inside the 24-hour window after a customer messages, which Meta allows with free-form text. Messages to customers who have not written in 24 hours (for example a late `/reply`) must use an approved *template*, and Meta will reject plain text. Check Meta's current pricing page; replies to customer-initiated chats are free at the time of writing.
- **Unofficial libraries** (WhatsApp-Web automation) were intentionally not used: they break often and can get the business number banned.

## Troubleshooting
| Problem | Fix |
|---|---|
| Meta says webhook verification failed | Bot and tunnel must both be running; `WA_VERIFY_TOKEN` must match exactly; URL must end with `/webhook` |
| Bot receives but doesn't reply | Check `data/bot.log`. `401`/`190` = wrong or expired token; `131030` = recipient not in the allowed test list (in development mode add test numbers on the API Setup page) |
| Webhook returns 401 | `WA_APP_SECRET` is wrong |
| Replies are plain / not polished | Ollama not running or model not pulled: run `ollama list`, check `/health` |
| Replies are slow | Use a smaller model (`qwen2.5:3b`), or a PC with a GPU |
| Excel not updating | File is open in Excel. Close it; queued changes are written on the next message |
