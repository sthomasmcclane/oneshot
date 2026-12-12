import os
import re
import datetime
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from google.auth.transport.requests import Request

SCOPES = ['https://www.googleapis.com/auth/tasks']
TOKEN_FILE = 'data/token.json'

TASK_LIST_TITLE = 'Todo'
TASK_LIST_SOMEDAY_TITLE = 'Someday'
TASK_LIST_CHORES_TITLE = 'Chore Cadence'
TASK_LIST_FOCUS_TITLE = 'Active Focus'


def get_service():
    """Authenticates and returns the Google Tasks service."""
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(TOKEN_FILE, 'w') as token:
                token.write(creds.to_json())
        else:
            raise Exception("Valid token.json not found. Please run oauth_setup.py first.")
    return build('tasks', 'v1', credentials=creds)


def get_or_create_list(service, title):
    """Finds a Google Tasks list by title, or creates it if missing."""
    results = service.tasklists().list(maxResults=50).execute()
    for item in results.get('items', []):
        if item['title'] == title:
            return item['id']
    new_list = service.tasklists().insert(body={'title': title}).execute()
    return new_list['id']


def get_or_create_tasklist(service):
    """Finds the primary 'Todo' list, or creates it if it doesn't exist."""
    return get_or_create_list(service, TASK_LIST_TITLE)


def create_task(title, metadata=None):
    """Creates a single-step task in the 'Todo' Google Tasks list."""
    metadata = metadata or {}
    service = get_service()
    tasklist_id = get_or_create_tasklist(service)

    notes_parts = []
    if metadata.get('context'):
        notes_parts.append(f"[Context: {metadata['context']}]")
    if metadata.get('duration'):
        notes_parts.append(f"[Duration: {metadata['duration']}]")

    task_body = {'title': title}
    if notes_parts:
        task_body['notes'] = "\n".join(notes_parts)

    scheduled_at = metadata.get('scheduled_at')
    if scheduled_at:
        # Google Tasks API expects RFC 3339 date/timestamp; date portion is honored
        date_part = str(scheduled_at)[:10]
        if re.match(r'^\d{4}-\d{2}-\d{2}$', date_part):
            task_body['due'] = f"{date_part}T00:00:00.000Z"

    return service.tasks().insert(tasklist=tasklist_id, body=task_body).execute()


def get_active_tasks():
    """Retrieves all incomplete top-level tasks from 'Todo'."""
    service = get_service()
    tasklist_id = get_or_create_tasklist(service)

    results = service.tasks().list(
        tasklist=tasklist_id,
        showCompleted=False,
        showHidden=False,
        maxResults=100,
    ).execute()

    tasks = []
    for item in results.get('items', []):
        if 'parent' in item:
            continue
        notes = item.get('notes', '')
        ctx_match = re.search(r'\[Context: (.*?)\]', notes)
        dur_match = re.search(r'\[Duration: (.*?)\]', notes)
        tasks.append({
            'id': item['id'],
            'title': item['title'],
            'due': item.get('due', '')[:10],
            'context': ctx_match.group(1) if ctx_match else 'general',
            'duration': dur_match.group(1) if dur_match else 'unknown',
        })
    return tasks


def get_morning_briefing_tasks():
    """Collects open Todo items, today's/overdue Chore Cadence items, and Active Focus items."""
    service = get_service()
    today = datetime.datetime.now().strftime('%Y-%m-%d')

    todo_id = get_or_create_list(service, TASK_LIST_TITLE)
    chores_id = get_or_create_list(service, TASK_LIST_CHORES_TITLE)
    focus_id = get_or_create_list(service, TASK_LIST_FOCUS_TITLE)

    def fetch_open(list_id):
        res = service.tasks().list(
            tasklist=list_id, showCompleted=False, showHidden=False, maxResults=100
        ).execute()
        return [i for i in res.get('items', []) if 'parent' not in i]

    todo_items = [
        {'title': t['title'], 'due': t.get('due', '')[:10]}
        for t in fetch_open(todo_id)
    ]

    chores_due = [
        {'title': t['title'], 'due': t.get('due', '')[:10]}
        for t in fetch_open(chores_id)
        if t.get('due') and t['due'][:10] <= today
    ]

    focus_items = [
        {'title': t['title'], 'due': t.get('due', '')[:10]}
        for t in fetch_open(focus_id)
    ]

    return {
        'today': today,
        'todo': todo_items,
        'chores_due': chores_due,
        'active_focus': focus_items,
    }


def complete_task(task_id):
    """Marks a task as completed in 'Todo'."""
    service = get_service()
    tasklist_id = get_or_create_tasklist(service)
    task = service.tasks().get(tasklist=tasklist_id, task=task_id).execute()
    task['status'] = 'completed'
    service.tasks().update(tasklist=tasklist_id, task=task_id, body=task).execute()


def delete_task(task_id):
    """Deletes a task from 'Todo'."""
    service = get_service()
    tasklist_id = get_or_create_tasklist(service)
    service.tasks().delete(tasklist=tasklist_id, task=task_id).execute()


def create_shiny_object(title):
    """Saves a new idea to 'Someday' with a 30-day maturity date."""
    service = get_service()
    tasklist_id = get_or_create_list(service, TASK_LIST_SOMEDAY_TITLE)
    maturity_date = (datetime.datetime.now() + datetime.timedelta(days=30)).strftime('%Y-%m-%d')
    notes = f"[Maturity: {maturity_date}]\nIncubating shiny object."
    service.tasks().insert(tasklist=tasklist_id, body={'title': title, 'notes': notes}).execute()


def get_mature_shiny_objects():
    """Returns 'Someday' items whose 30-day maturity date has arrived."""
    service = get_service()
    tasklist_id = get_or_create_list(service, TASK_LIST_SOMEDAY_TITLE)
    results = service.tasks().list(
        tasklist=tasklist_id, showCompleted=False, showHidden=False, maxResults=100
    ).execute()

    today = datetime.datetime.now().strftime('%Y-%m-%d')
    mature_tasks = []
    for item in results.get('items', []):
        match = re.search(r'\[Maturity: (\d{4}-\d{2}-\d{2})\]', item.get('notes', ''))
        if match and match.group(1) <= today:
            mature_tasks.append({'id': item['id'], 'title': item['title']})
    return mature_tasks


def delete_shiny_object(task_id):
    service = get_service()
    tasklist_id = get_or_create_list(service, TASK_LIST_SOMEDAY_TITLE)
    service.tasks().delete(tasklist=tasklist_id, task=task_id).execute()


def get_shiny_object_title(task_id):
    service = get_service()
    tasklist_id = get_or_create_list(service, TASK_LIST_SOMEDAY_TITLE)
    task = service.tasks().get(tasklist=tasklist_id, task=task_id).execute()
    return task.get('title', 'Unknown Task')


def archive_stale_tasks(days=14):
    """
    Finds tasks in 'Todo' that haven't been updated in `days` (and don't have a future due date),
    moves them to 'Someday', and logs their titles for the monthly review.
    """
    service = get_service()
    tasklist_id = get_or_create_tasklist(service)
    someday_list_id = get_or_create_list(service, TASK_LIST_SOMEDAY_TITLE)

    results = service.tasks().list(
        tasklist=tasklist_id, showCompleted=False, showHidden=False, maxResults=100
    ).execute()
    items = results.get('items', [])

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    cutoff_date = now_utc - datetime.timedelta(days=days)
    today_str = datetime.datetime.now().strftime('%Y-%m-%d')

    archived_titles = []
    for item in items:
        if 'parent' in item:
            continue

        # Don't archive tasks explicitly scheduled for a future date
        due_str = item.get('due', '')[:10]
        if due_str and due_str > today_str:
            continue

        latest_update_str = item.get('updated', '')
        if not latest_update_str:
            continue

        try:
            clean_str = latest_update_str.replace('Z', '+0000')
            fmt = '%Y-%m-%dT%H:%M:%S.%f%z' if '.' in clean_str else '%Y-%m-%dT%H:%M:%S%z'
            updated_dt = datetime.datetime.strptime(clean_str, fmt)
        except Exception:
            continue

        if updated_dt < cutoff_date:
            body = {'title': item['title'], 'notes': item.get('notes', '')}
            service.tasks().insert(tasklist=someday_list_id, body=body).execute()
            service.tasks().delete(tasklist=tasklist_id, task=item['id']).execute()
            archived_titles.append(item['title'])

    if archived_titles:
        os.makedirs('data', exist_ok=True)
        with open('data/archived_tasks.txt', 'a') as f:
            for title in archived_titles:
                f.write(title + '\n')

    return archived_titles
