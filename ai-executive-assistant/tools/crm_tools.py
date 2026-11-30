from dataclasses import dataclass

from tools.task_tools import prepare_task


def _display(value: str) -> str:
    return "".join(char for char in value if char.isprintable()).strip()


@dataclass(frozen=True)
class CustomerMatch:
    id: str
    name: str
    organization: str = ""
    email: str = ""

    @property
    def label(self) -> str:
        fields = map(_display, (self.name, self.organization, self.email))
        return " | ".join(filter(None, fields)) or self.id


@dataclass(frozen=True)
class CustomerSearch:
    search: str
    include_timeline: bool = False


@dataclass(frozen=True)
class TimelineEntry:
    title: str
    category: str
    status: str
    at: str

    @property
    def label(self) -> str:
        return f"{_display(self.at)} | {_display(self.category)} | {_display(self.title)} [{_display(self.status)}]"


def find_customer(search: str) -> str:
    """Find a customer by name, email, organization, or phone."""
    search = search.strip()
    if not search or len(search) > 100:
        raise ValueError("Enter a customer name, email, organization, or phone in 1–100 characters.")
    return search


def show_customer_history(search: str) -> str:
    """Show the recent timeline of tasks and records for a customer found by search."""
    return find_customer(search)


def prepare_customer_task(title: str, due_date: str, customer_search: str) -> dict[str, str]:
    """Prepare a task that must be linked to a customer resolved from the CRM."""
    task = prepare_task(title, due_date)
    return {**task, "customer_search": find_customer(customer_search)}
