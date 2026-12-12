import os
import re
import random
import logging
import datetime
from zoneinfo import ZoneInfo
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler

import tasks_handler
import reality_handler
import github_handler

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
AUTHORIZED_USER_ID = os.getenv("AUTHORIZED_USER_ID")
DAILY_PUSH_CHAT_ID = os.getenv("DAILY_PUSH_CHAT_ID") or AUTHORIZED_USER_ID


def parse_markers(text):
    """Strips #1 / #! markers and returns (clean_text, is_starred, is_idea)."""
    is_starred = False

    def _strip(match):
        nonlocal is_starred
        if '!' in match.group(1):
            is_starred = True
        return ''

    cleaned = re.sub(r'#([1!]+)(?=\s|$)', _strip, text).strip()
    cleaned = re.sub(r'\s+', ' ', cleaned)

    is_idea = False
    if cleaned.lower().startswith('idea:'):
        is_idea = True
        cleaned = cleaned[5:].strip()

    return cleaned, is_starred, is_idea


def format_tasks_for_briefing(briefing_data):
    """Formats Google Tasks briefing data into clean scannable sections."""
    today = briefing_data['today']
    sections = []

    chores = briefing_data.get('chores_due', [])
    if chores:
        lines = ["🐄 Due Chores:"] + [f"• {c['title']} (due {c['due']})" for c in chores]
        sections.append("\n".join(lines))

    todos = briefing_data.get('todo', [])
    if todos:
        lines = ["✅ Todo:"]
        for t in todos:
            due = t.get('due')
            if due and due <= today:
                due_str = f" [DUE {due}]"
            elif due:
                due_str = f" [due {due}]"
            else:
                due_str = ""
            lines.append(f"• {t['title']}{due_str}")
        sections.append("\n".join(lines))

    focus = briefing_data.get('active_focus', [])
    if focus:
        lines = ["🎯 Active Focus:"] + [f"• {f_item['title']}" for f_item in focus]
        sections.append("\n".join(lines))

    return "\n\n".join(sections) if sections else "No open tasks in Todo or Chore Cadence today."


def build_morning_briefing_text():
    """Gathers weather, calendar, Google Tasks, and GitHub next issues into a deterministic briefing."""
    now_str = datetime.datetime.now(ZoneInfo("Australia/Brisbane")).strftime("%a %d %b")
    weather = reality_handler.get_weather()
    calendar = reality_handler.get_today_events()
    briefing_data = tasks_handler.get_morning_briefing_tasks()
    tasks_block = format_tasks_for_briefing(briefing_data)
    github_summary = github_handler.get_active_projects_summary()

    parts = [
        f"☕ Morning Coffee Briefing ({now_str})",
        f"🌤️ {weather}\n📅 {calendar}",
        tasks_block,
        f"🐙 GitHub Next:\n{github_summary}",
    ]
    return "\n\n".join(p for p in parts if p)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to OneShot Tasks.\n\n"
        "Type naturally to capture a task to Todo, prefix with `idea:` for Someday, "
        "send `.` for a single Now suggestion, or /nudge for your Morning Coffee Briefing.",
        parse_mode="Markdown"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "• Send any text → saved to `Todo` (add `#!` to ⭐ star)\n"
        "• Prefix with `idea:` → saved to `Someday` (30-day incubator)\n"
        "• Send `.` or `now` → surface 1 task to do right now\n"
        "• `/nudge` → run your Morning Coffee Briefing now",
        parse_mode="Markdown"
    )


async def nudge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    status_msg = await update.message.reply_text("☕ Fetching your briefing...")
    try:
        msg = build_morning_briefing_text()
        await status_msg.edit_text(msg)
    except Exception as e:
        logging.error(f"Error running /nudge: {e}")
        await status_msg.edit_text(f"❌ Error building briefing: {e}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    raw_text = update.message.text.strip()

    # 1. The "Now" View
    if raw_text == '.' or raw_text.lower() == 'now':
        await surface_now_task(update, context)
        return

    # 2. Programmatic Single-Step Capture
    try:
        clean_text, is_starred, is_idea = parse_markers(raw_text)
        task_title = clean_text
        if is_starred and not task_title.startswith("⭐"):
            task_title = f"⭐ {task_title}"

        if is_idea:
            tasks_handler.create_shiny_object(task_title)
            await update.message.reply_text(
                f"✨ *Saved to Someday:* {task_title}\n"
                f"I'll check back in 30 days before we commit any time to it.",
                parse_mode="Markdown",
            )
            return

        tasks_handler.create_task(task_title)
        await update.message.reply_text(f"✅ *{task_title}* saved to `Todo`!", parse_mode="Markdown")

    except Exception as e:
        logging.error(f"Error saving task: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def surface_now_task(update, context):
    try:
        tasks = tasks_handler.get_active_tasks()
        if not tasks:
            await update.message.reply_text("You have no open tasks in `Todo`!", parse_mode="Markdown")
            return

        today = datetime.datetime.now().strftime('%Y-%m-%d')
        due_now = [t for t in tasks if t.get('due') and t['due'] <= today]
        pool = due_now if due_now else tasks
        selected = random.choice(pool)

        keyboard = [[
            InlineKeyboardButton("✅ Complete Task", callback_data=f"complete_{selected['id']}"),
            InlineKeyboardButton("⏭️ Not Now", callback_data="skip"),
        ]]
        due_line = f"\n📅 Due: {selected['due']}" if selected.get('due') else ""
        msg = f"🎯 *Next up from Todo:*\n*{selected['title']}*{due_line}"
        await update.message.reply_text(msg, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Error surfacing task: {e}")
        await update.message.reply_text(f"Error pulling tasks from Google: {e}")


async def morning_nudge_job(context: ContextTypes.DEFAULT_TYPE):
    if not DAILY_PUSH_CHAT_ID:
        logging.warning("DAILY_PUSH_CHAT_ID not set; skipping morning briefing.")
        return
    try:
        msg = build_morning_briefing_text()
        await context.bot.send_message(chat_id=DAILY_PUSH_CHAT_ID, text=msg)
    except Exception as e:
        logging.error(f"Error in morning_nudge_job: {e}")


async def check_incubator_job(context: ContextTypes.DEFAULT_TYPE):
    if not DAILY_PUSH_CHAT_ID:
        return
    try:
        mature_tasks = tasks_handler.get_mature_shiny_objects()
        for task in mature_tasks:
            keyboard = [[
                InlineKeyboardButton("✅ Move to Todo", callback_data=f"incubatestart_{task['id']}"),
                InlineKeyboardButton("🗑️ Trash it", callback_data=f"incubatetrash_{task['id']}"),
            ]]
            msg = (
                f"🕰️ *30 Days Ago...*\n\n"
                f"You parked: *{task['title']}*\n\n"
                f"Still want to tackle this, or trash it?"
            )
            await context.bot.send_message(
                chat_id=DAILY_PUSH_CHAT_ID,
                text=msg,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown",
            )
    except Exception as e:
        logging.error(f"Error checking incubator: {e}")


async def check_decay_job(context: ContextTypes.DEFAULT_TYPE):
    try:
        logging.info("Running daily decay job...")
        tasks_handler.archive_stale_tasks(days=14)
    except Exception as e:
        logging.error(f"Error in decay job: {e}")


async def monthly_review_job(context: ContextTypes.DEFAULT_TYPE):
    if not DAILY_PUSH_CHAT_ID:
        return
    try:
        if os.path.exists('data/archived_tasks.txt'):
            with open('data/archived_tasks.txt', 'r') as f:
                titles = [t.strip() for t in f.read().splitlines() if t.strip()]

            if titles:
                msg = (
                    "🗓️ *Monthly Review*\n\n"
                    "Over the last 30 days, these cold `Todo` items were moved to `Someday`:\n\n"
                )
                msg += "\n".join(f"• {t}" for t in titles)
                msg += "\n\nThey're safely in `Someday` if you ever want them back."
                await context.bot.send_message(chat_id=DAILY_PUSH_CHAT_ID, text=msg, parse_mode="Markdown")
                os.remove('data/archived_tasks.txt')
    except Exception as e:
        logging.error(f"Error in monthly review job: {e}")


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data.startswith("complete_"):
        task_id = data.split("_", 1)[1]
        try:
            tasks_handler.complete_task(task_id)
            await query.edit_message_text("🏁 Task marked completed in `Todo`!", parse_mode="Markdown")
        except Exception as e:
            await query.edit_message_text(f"❌ Error completing task: {e}")

    elif data == "skip":
        await query.edit_message_text("⏭️ Skipped for now. Send '.' to pull another.")

    elif data.startswith("incubatestart_"):
        task_id = data.split("_", 1)[1]
        try:
            title = tasks_handler.get_shiny_object_title(task_id)
            tasks_handler.create_task(title)
            tasks_handler.delete_shiny_object(task_id)
            await query.edit_message_text(f"🚀 *{title}* moved to `Todo`!", parse_mode="Markdown")
        except Exception as e:
            await query.edit_message_text(f"❌ Error promoting project: {e}")

    elif data.startswith("incubatetrash_"):
        task_id = data.split("_", 1)[1]
        try:
            tasks_handler.delete_shiny_object(task_id)
            await query.edit_message_text("🗑️ Parked idea trashed.")
        except Exception as e:
            await query.edit_message_text(f"❌ Error trashing idea: {e}")


def main():
    if not TOKEN:
        logging.error("No TELEGRAM_BOT_TOKEN provided in environment variables.")
        return

    application = ApplicationBuilder().token(TOKEN).build()
    brisbane_tz = ZoneInfo("Australia/Brisbane")

    if application.job_queue:
        application.job_queue.run_daily(
            morning_nudge_job,
            time=datetime.time(hour=6, minute=0, second=0, tzinfo=brisbane_tz),
        )
        application.job_queue.run_daily(
            check_incubator_job,
            time=datetime.time(hour=9, minute=0, second=0, tzinfo=brisbane_tz),
        )
        application.job_queue.run_daily(
            check_decay_job,
            time=datetime.time(hour=3, minute=0, second=0, tzinfo=brisbane_tz),
        )
        application.job_queue.run_monthly(
            monthly_review_job,
            when=datetime.time(hour=10, minute=0, second=0, tzinfo=brisbane_tz),
            day=1,
        )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("nudge", nudge_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(CallbackQueryHandler(button_handler))

    application.run_polling()


if __name__ == '__main__':
    main()
