# 🎯 OneShot Tasks

**Minimalist Telegram capture & Morning Coffee Briefing wired to Google Tasks and GitHub Issues.**

OneShot Tasks removes list-gardening overhead by capturing single-step tasks straight into your Google Tasks **`Todo`** list, quarantining ideas into **`Someday`**, and sending one low-noise **Morning Coffee Briefing** at `06:00` (Brisbane time) so you can pick 1–3 items for your Bullet Journal.

---

## ✨ Features

### 1. Single-Step Capture
Send any natural-language message to the bot:
* **Standard tasks** → saved directly as a single task in **`Todo`** (with optional `#!` to prefix `⭐`).
* **Ideas (`idea: ...` or AI-detected)** → saved to **`Someday`** with a 30-day maturity date so shiny objects stay out of your daily view.

### 2. The "Now" View (`.` or `now`)
Send `.` or `now` to surface **one** open task from `Todo` (prioritizing items due today or overdue), with inline `✅ Complete Task` and `⏭️ Not Now` buttons.

### 3. Morning Coffee Briefing (`06:00` daily & `/nudge`)
Synthesizes:
* **Weather & Calendar** (`reality_handler.py`, `calendar_handler.py`)
* **Google Tasks**: `Todo` items, `Chore Cadence` items due today/overdue, and `Active Focus`
* **GitHub Issues** (`github_handler.py`): pulls the `next`-labeled open issue (or falls back to the lowest-numbered open issue) for each repo in `GITHUB_REPOS`.

### 4. Low-Noise Lifecycle
* **No repetitive polling:** Energy check-ins and task decomposition are disabled.
* **30-day Incubator (`09:00` daily):** Pings only when a `Someday` idea reaches maturity (`✅ Move to Todo` or `🗑️ Trash it`).
* **14-day Shame-Free Decay (`03:00` daily):** Moves untouched `Todo` tasks (without future due dates) to `Someday` and summarizes them on the 1st of each month (`10:00`).

---

## 🚀 Docker Deployment

1. Configure `.env` in your compose directory:
   ```env
   TELEGRAM_BOT_TOKEN=your_token_here
   GEMINI_API_KEY=your_key_here
   DAILY_PUSH_CHAT_ID=your_telegram_id
   AUTHORIZED_USER_ID=your_telegram_id
   GITHUB_TOKEN=ghp_optional_pat_for_private_repos
   GITHUB_REPOS=sthomasmcclane/Hypewriter,sthomasmcclane/spinneret
   ```
2. Build and start:
   ```bash
   docker compose up -d --build
   ```
