"""Turn the Meeting Assistant's action items into tasks.

The Meeting Assistant (Fatima, ``meeting-assistant`` branch) answers with::

    {"summary": "...", "key_decisions": [...],
     "action_items": [{"task": "...", "owner": "Sara" or null, "deadline": "2026-11-20" or null}]}

A task needs more than that: ``owner`` is a person's *name* (a task needs a user id) and
``deadline`` is a *date* (a task needs a date with a time zone). The rules used here:

* **Owner**: matched to a user by full name, or by first name if only one user has it
  (upper/lower case ignored). Otherwise the task is left unassigned and the name is kept
  in the description, so nothing is lost and nobody is guessed.
* **Deadline**: the task is due at 23:59 of that day in the team's time zone
  (``+05:00``, Pakistan, unless ``TASK_UTC_OFFSET`` says otherwise), so it is not shown
  as overdue during the day itself.
* **Repeats**: an item with the same title and due date as an existing task is skipped,
  so importing the same meeting twice does not double the tasks.

This file only decides what should be created; ``main.py`` does the creating (in memory
or through the shared backend).
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .schemas import Assignee, Task, TaskCreate

MAX_ITEMS = 100
TITLE_LIMIT = 200
DESCRIPTION_LIMIT = 5000


class ActionItem(BaseModel):
    task: str = ""
    owner: Optional[str] = None
    deadline: Optional[str] = None  # YYYY-MM-DD


class ImportRequest(BaseModel):
    """The Meeting Assistant's reply can be sent as it is: extra keys such as ``summary`` are ignored."""

    model_config = ConfigDict(extra="ignore")

    action_items: List[ActionItem] = Field(max_length=MAX_ITEMS)
    meeting_title: Optional[str] = Field(default=None, max_length=200)


@dataclass
class Planned:
    """What should happen to one action item."""

    title: str
    create: Optional[TaskCreate] = None
    skip_reason: Optional[str] = None
    fail_reason: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


def parse_utc_offset(value: str) -> timezone:
    """``+05:00`` -> a time zone. A wrong value stops the app at start-up instead of shifting dates."""
    match = re.fullmatch(r"([+-])(\d{2}):(\d{2})", value.strip())
    if not match or int(match.group(2)) > 14 or int(match.group(3)) > 59:
        raise ValueError(f"TASK_UTC_OFFSET must look like +05:00, not {value!r}")
    delta = timedelta(hours=int(match.group(2)), minutes=int(match.group(3)))
    return timezone(delta if match.group(1) == "+" else -delta)


def match_owner(name: str, people: Iterable[Assignee]):
    """Return (person or None, reason when there is no single match)."""
    wanted = " ".join(name.split()).casefold()
    people = list(people)
    matches = [p for p in people if p.full_name.casefold() == wanted]
    if not matches:
        matches = [p for p in people if p.full_name.split()[0].casefold() == wanted]
    if len(matches) == 1:
        return matches[0], None
    return None, "more than one user has this name" if matches else "no user with this name"


def _due_date(text: str, zone: timezone) -> Optional[datetime]:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:  # e.g. 2026-02-30
        return None
    return datetime.combine(day, time(23, 59), tzinfo=zone).astimezone(timezone.utc)


def _key(title: str, due: Optional[datetime]):
    return (" ".join(title.split()).casefold(), due)


def plan_import(request: ImportRequest, people: Iterable[Assignee], existing: Iterable[Task],
                zone: timezone) -> List[Planned]:
    people = list(people)
    seen = {_key(t.title, t.due_date) for t in existing}
    planned: List[Planned] = []

    for item in request.action_items:
        text = " ".join(item.task.split())
        if not text:
            planned.append(Planned(title="(empty)", fail_reason="The action item has no task text"))
            continue

        title = text if len(text) <= TITLE_LIMIT else text[: TITLE_LIMIT - 1] + "…"
        result = Planned(title=title)
        notes = ["From meeting: " + request.meeting_title.strip()] if (request.meeting_title or "").strip() \
            else ["Created from a meeting action item."]
        if title != text:
            notes.append("Full text: " + text)

        assignee_id = None
        owner = (item.owner or "").strip()
        if owner:
            person, reason = match_owner(owner, people)
            if person:
                assignee_id = person.id
            else:
                notes.append(f"Owner named in the meeting: {owner}")
                result.warnings.append(f"Left unassigned: {reason} ({owner})")

        due = None
        deadline = (item.deadline or "").strip()
        if deadline:
            due = _due_date(deadline, zone)
            if due is None:
                notes.append(f"Deadline named in the meeting: {deadline}")
                result.warnings.append(f"No due date set: '{deadline}' is not a date (YYYY-MM-DD)")

        key = _key(title, due)
        if key in seen:
            result.skip_reason = "A task with this title and due date already exists"
        else:
            seen.add(key)
            result.create = TaskCreate(title=title, description="\n".join(notes)[:DESCRIPTION_LIMIT],
                                       due_date=due, assignee_id=assignee_id, source="ai_agent")
        planned.append(result)
    return planned
