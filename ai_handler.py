import os
import json
import logging
from datetime import datetime
from google import genai

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

MODEL_ID = 'gemini-2.5-flash'


def _strip_json_fences(content):
    content = content.strip()
    if content.startswith("```json"):
        content = content.split("```json", 1)[1].split("```", 1)[0].strip()
    elif content.startswith("```"):
        content = content.split("```", 1)[1].split("```", 1)[0].strip()
    return content


def extract_metadata(task_text):
    """
    Analyzes task text to extract lightweight metadata and a concise title.
    Falls back gracefully if Gemini is unavailable or rate-limited.
    """
    if not client:
        return {"title": task_text, "context": "general", "duration": "unknown", "scheduled_at": None, "is_shiny_object": False}

    prompt = f"""
    Analyze the following task and strictly infer the following parameters from natural language:
    1. Concise Title: A short, actionable version of the task.
    2. Context: Single word (e.g., home, farm, airbnb, errands, laptop, admin).
    3. Duration: (e.g., 15m, 1h, 4h).
    4. Schedule: Extract any time-based scheduling information (e.g., "tomorrow 9am", "next Monday"). Convert to an ISO 8601 date or timestamp string (e.g., "2026-05-11T15:30:00"). Reference now: {datetime.now().isoformat()}. If no schedule is found, return null.
    5. Is Shiny Object: Boolean (true or false). True ONLY if this is a speculative new project idea or non-urgent someday brainstorm rather than an actionable task.

    Task: {task_text}

    Return ONLY a JSON object.
    Example: {{"title": "Order batteries", "context": "errands", "duration": "15m", "scheduled_at": null, "is_shiny_object": false}}
    """

    try:
        response = client.models.generate_content(model=MODEL_ID, contents=prompt)
        return json.loads(_strip_json_fences(response.text))
    except Exception as e:
        logging.warning(f"Metadata extraction fallback for '{task_text}': {e}")
        return {
            "title": task_text,
            "context": "general",
            "duration": "unknown",
            "scheduled_at": None,
            "is_shiny_object": False,
        }


def generate_morning_nudge(weather_data, calendar_data, task_summary, github_summary=""):
    """
    Synthesizes reality data, due tasks/chores, and active GitHub issues
    into a concise Morning Coffee Briefing for BuJo planning.
    """
    if not client:
        return (
            f"☕ Morning Briefing\n\n"
            f"{weather_data}\n{calendar_data}\n\n"
            f"{task_summary}\n\n"
            f"GitHub Next:\n{github_summary}"
        ).strip()

    prompt = f"""
    You are a calm, practical personal assistant. It is 06:00 AM and the user is having morning coffee with their Bullet Journal.
    Write a short, scannable Morning Coffee Briefing based on the data below.
    Keep it concise and guilt-free: highlight what's due today, the weather/schedule, and 1-2 concrete next steps so they can pick 1-3 things for their BuJo.

    WEATHER: {weather_data}
    CALENDAR: {calendar_data}
    GOOGLE TASKS:
    {task_summary}
    ACTIVE GITHUB ISSUES:
    {github_summary}

    GUIDELINES:
    1. Start with a brief 1-2 sentence weather & calendar reality check.
    2. List today's due chores/todos clearly (bullet points are fine if brief).
    3. Highlight the next concrete issue/step for Active Focus (Hypewriter / Spinneret) without overwhelming them.
    """

    try:
        response = client.models.generate_content(model=MODEL_ID, contents=prompt)
        return response.text.strip()
    except Exception as e:
        logging.error(f"Error generating morning nudge: {e}")
        return (
            f"☕ *Morning Coffee Briefing* (offline fallback)\n\n"
            f"{weather_data}\n{calendar_data}\n\n"
            f"{task_summary}\n\n"
            f"*Active GitHub Next:*\n{github_summary}"
        ).strip()
