# from tools.task_tools import prepare_task


# def main() -> None:
#     history: list[tuple[str, str]] = []
#     print("Enter a task, or type 'history' or 'exit'.")

#     while True:
#         instruction = input("What task should I prepare? ").strip()

#         if instruction.lower() == "exit":
#             return
#         if instruction.lower() == "history":
#             for speaker, message in history:
#                 print(f"{speaker}: {message}")
#             continue

#         history.append(("You", instruction))
#         title, _, due_date = instruction.partition(" by ")

#         if title.strip() and not due_date.strip():
#             question = "When should this task be due?"
#             history.append(("Assistant", question))
#             due_date = input(f"{question} ")
#             history.append(("You", due_date))

#         try:
#             draft = prepare_task(title, due_date)
#             reply = f"Task draft: {draft['title']} (due {draft['due_date']})"
#         except ValueError as error:
#             reply = str(error)

#         print(reply)
#         history.append(("Assistant", reply))


# if __name__ == "__main__":
#     main()


import argparse
import os
from dataclasses import dataclass, field
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from assistant import AssistantReply, create_gemini_client, get_assistant_reply
from providers.api_provider import TaskManager, TaskManagerError
from providers.quotation_provider import QuotationService, QuotationServiceError
from tools.crm_tools import CustomerMatch
from tools.quotation_tools import QuotationDraft
from tools.reporting_tools import summarize_invoices
from tools.task_tools import task_create_payload


APPROVAL_PROMPT = "Type 'approve' to create this task or 'cancel' to discard it."


@dataclass
class CustomerSelection:
    task: dict[str, str] | None
    matches: list[CustomerMatch]
    quotation: QuotationDraft | None = None


def customer_options(matches: list[CustomerMatch]) -> str:
    options = "\n".join(f"{index}. {customer.label}" for index, customer in enumerate(matches[:10], 1))
    if len(matches) > 10:
        options += "\nShowing the first 10 matches. Refine your search to see a different match."
    return options


def preview_quotation(
    draft: QuotationDraft, service: QuotationService, company_name: str,
    customer: CustomerMatch | None = None,
) -> tuple[str, dict | None]:
    pricing = draft.pricing()
    try:
        totals = service.calculate(pricing)
    except QuotationServiceError as error:
        return str(error), None
    customer_details = {"name": customer.name if customer else draft.customer}
    if customer and customer.organization:
        customer_details["company"] = customer.organization
    payload = {
        **pricing, "company": {"name": company_name}, "customer": customer_details,
    }
    customer_label = customer.label if customer else f"{draft.customer} (entered for this draft)"
    heading = f"Quotation preview\nFrom: {company_name}\nCustomer: {customer_label}"
    lines = [
        f"- {item['description']}: {item['quantity']:g} × {item['unit_price']:.2f} {draft.currency}"
        + (f" ({item['discount'] * 100:g}% off)" if item["discount"] else "")
        for item in draft.items
    ]
    breakdown = "\n".join(
        f"{label}: {totals[key]:,.2f} {draft.currency}"
        for label, key in (
            ("Subtotal", "subtotal"), ("Overall discount", "discount_amount"),
            ("Tax", "tax_amount"), ("Total", "total"),
        )
    )
    text = "\n".join((heading, *lines, breakdown, "Type 'approve' to generate the PDF or 'cancel'."))
    return text, payload


def prepare_quotation_request(
    draft: QuotationDraft, service: QuotationService, company_name: str, crm: TaskManager | None,
) -> tuple[str, dict | None, CustomerSelection | None]:
    customer = None
    if crm is not None:
        try:
            matches = crm.search_customers(draft.customer)
        except TaskManagerError as error:
            return f"Customer lookup failed. {error}", None, None
        if not matches:
            return "No matching customers. Try a different name, email, or organization.", None, None
        if len(matches) > 1:
            text = f"{customer_options(matches)}\nType 'select customer 1' or another result number."
            return text, None, CustomerSelection(None, matches[:10], quotation=draft)
        customer = matches[0]
    text, payload = preview_quotation(draft, service, company_name, customer)
    return text, payload, None


def show_customer_timeline(task_manager: TaskManager, customer: CustomerMatch) -> str:
    heading = f"Timeline for {customer.label}"
    try:
        entries = task_manager.customer_timeline(customer.id)
    except TaskManagerError as error:
        return f"{heading}\n{error}"
    text = "\n".join(entry.label for entry in entries[:10]) or "No timeline entries found."
    if len(entries) > 10:
        text += "\nShowing the first 10 timeline entries."
    return f"{heading}\n{text}"


def prepare_request(
    result: AssistantReply, task_manager: TaskManager | None
) -> tuple[str, dict[str, str] | None, CustomerSelection | None]:
    if task_manager is None:
        return result.text, None, None
    if len(result.task_drafts) + len(result.customer_searches) > 1:
        return f"{result.text}\nPlease look up one customer or prepare one task at a time.", None, None

    task = None
    search = None
    include_timeline = False
    if result.task_drafts:
        draft = result.task_drafts[0]
        try:
            task = task_create_payload(draft)
        except ValueError as error:
            return f"{result.text}\n{error}", None, None
        search = draft.get("customer_search")
    elif result.customer_searches:
        lookup = result.customer_searches[0]
        search = lookup.search
        include_timeline = lookup.include_timeline

    if not search:
        text = f"{result.text}\n{APPROVAL_PROMPT}" if task else result.text
        return text, task, None

    try:
        matches = task_manager.search_customers(search)
    except TaskManagerError as error:
        return f"{result.text}\nCustomer lookup failed. {error}", None, None
    if not matches:
        return f"{result.text}\nNo matching customers. Try a different name, email, or organization.", None, None
    if task is not None and len(matches) == 1:
        customer = matches[0]
        text = f"{result.text}\nCustomer: {customer.label}\n{APPROVAL_PROMPT}"
        return text, {**task, "customer_id": customer.id}, None
    if include_timeline and len(matches) == 1:
        return show_customer_timeline(task_manager, matches[0]), None, None

    visible = matches[:10]
    text = f"{result.text}\n{customer_options(matches)}"
    if task is None and not include_timeline:
        return text, None, None
    action = "view the timeline" if task is None else "link the draft"
    text += f"\nType 'select customer 1' (or another result number) to {action}."
    return text, None, CustomerSelection(task, visible)


def prepare_task_command(command: str, task_manager: TaskManager | None) -> tuple[str, str | None]:
    if task_manager is None:
        return "Set TASK_MANAGER_API_URL to list or complete tasks.", None
    if command == "list tasks":
        try:
            tasks = task_manager.list_tasks()
        except TaskManagerError as error:
            return str(error), None
        reply = "\n".join(task.label for task in tasks[:10]) or "No tasks found."
        if len(tasks) > 10:
            reply += "\nShowing the first 10 tasks."
        return reply, None

    try:
        task_id = str(UUID(command.removeprefix("complete task").strip()))
    except ValueError:
        return "Enter 'complete task' followed by an ID from 'list tasks'.", None
    try:
        task = task_manager.get_task(task_id)
    except TaskManagerError as error:
        return str(error), None
    if task.status in ("done", "cancelled"):
        return f"This task is already {task.status}: {task.label}", None
    return f"Mark this task complete? {task.label}\nType 'approve' or 'cancel'.", task.id


def show_task_overview(command: str, service: TaskManager | None) -> str:
    if service is None:
        return "Set TASK_REMINDERS_API_URL to Aamna's Task Manager API base URL."
    try:
        if command == "task reminders":
            reminders = service.task_reminders()
            text = "\n".join(reminders[:10]) or "No task reminders found."
            return text + ("\nShowing the first 10 reminders." if len(reminders) > 10 else "")
        progress = service.task_progress()
    except TaskManagerError as error:
        return str(error)
    status = progress["by_status"]
    return (
        f"Task progress: {progress['completed_percent']:g}% complete\n"
        f"Total: {progress['total']} | To do: {status['todo']} | In progress: {status['in_progress']}\n"
        f"Done: {status['done']} | Cancelled: {status['cancelled']}\n"
        f"Overdue: {progress['overdue']} | Due soon: {progress['due_soon']}"
    )


def workspace_sales_report(task_manager: TaskManager | None, *, signed_in: bool) -> str:
    if task_manager is None or not signed_in:
        return "Sign in to your shared workspace to view its sales report."
    try:
        return summarize_invoices(task_manager.invoice_records())
    except (TaskManagerError, ValueError) as error:
        return f"Sales report unavailable. {error}"


@dataclass
class AssistantSession:
    history: list[tuple[str, str]] = field(default_factory=list)
    model_history: list[tuple[str, str]] = field(default_factory=list)
    pending_task: dict[str, str] | None = None
    pending_completion: str | None = None
    pending_quotation: dict | None = None
    customer_selection: CustomerSelection | None = None

    @property
    def approval_pending(self) -> bool:
        return any((self.pending_task, self.pending_completion, self.pending_quotation))

    def respond(
        self, instruction: str, client, task_manager: TaskManager | None = None, *,
        signed_in: bool = False, quotation_service: QuotationService | None = None,
        company_name: str = "Draft quotation", quotation_dir: Path = Path("quotations"),
        reminders_service: TaskManager | None = None,
    ) -> str:
        instruction = instruction.strip()
        command = instruction.lower()
        if command == "history":
            return "\n".join(f"{speaker}: {message}" for speaker, message in self.history)
        if not instruction:
            return ""

        self.history.append(("You", instruction))
        self.model_history.append(("You", instruction))
        model_reply = None
        if command == "approve":
            if self.customer_selection is not None:
                if self.customer_selection.quotation is not None:
                    reply = "Choose a customer before approving this quotation."
                elif self.customer_selection.task is not None:
                    reply = "Choose a customer before approving this task."
                else:
                    reply = "Choose a customer to view the timeline."
            elif self.pending_quotation is not None and quotation_service is not None:
                payload, self.pending_quotation = self.pending_quotation, None
                try:
                    saved = quotation_service.save_pdf(payload, quotation_dir)
                except QuotationServiceError as error:
                    reply = str(error)
                else:
                    reply = f"Quotation PDF saved to: {saved}"
                    model_reply = "The approved quotation PDF was generated and saved locally."
            elif self.pending_completion is not None and task_manager is not None:
                task_id = self.pending_completion
                self.pending_completion = None
                try:
                    task = task_manager.complete_task(task_id)
                except TaskManagerError as error:
                    reply = str(error)
                else:
                    reply = f"Task completed: {task.label}"
                    model_reply = "The approved task was marked complete."
            elif self.pending_task is None or task_manager is None:
                reply = (
                    "There is no draft ready to approve." if quotation_service
                    else "There is no task draft ready to approve."
                )
            else:
                approved_task = self.pending_task
                self.pending_task = None
                try:
                    task_id = task_manager.create_task(approved_task)
                except TaskManagerError as error:
                    reply = str(error)
                else:
                    reply = f"Task created: {approved_task['title']} (ID: {task_id})"
        elif command == "cancel":
            if self.pending_quotation is not None or (self.customer_selection and self.customer_selection.quotation):
                reply = "Quotation draft cancelled."
            elif self.pending_completion is not None:
                reply = "Task completion cancelled."
            elif self.customer_selection is not None and self.customer_selection.task is None:
                reply = "Timeline lookup cancelled."
            elif self.pending_task or self.customer_selection:
                reply = "Task draft cancelled."
            else:
                reply = "There is no task to cancel."
            self.pending_task = None
            self.pending_completion = None
            self.pending_quotation = None
            self.customer_selection = None
        elif command == "select customer" or command.startswith("select customer "):
            if self.customer_selection is None or task_manager is None:
                reply = "There is no customer request waiting for a selection."
            else:
                choice = command.removeprefix("select customer").strip()
                customer = next(
                    (match for index, match in enumerate(self.customer_selection.matches, 1)
                     if str(index) == choice),
                    None,
                )
                if customer is None:
                    reply = "Enter 'select customer' followed by one of the listed numbers."
                elif self.customer_selection.quotation is not None and quotation_service is not None:
                    draft = self.customer_selection.quotation
                    self.customer_selection = None
                    model_reply = "Customer selected for the quotation preview."
                    reply, self.pending_quotation = preview_quotation(draft, quotation_service, company_name, customer)
                elif self.customer_selection.task is None:
                    self.customer_selection = None
                    model_reply = "The selected customer's timeline was requested."
                    reply = show_customer_timeline(task_manager, customer)
                else:
                    self.pending_task = {**self.customer_selection.task, "customer_id": customer.id}
                    self.customer_selection = None
                    model_reply = "Customer selected for the pending task."
                    reply = f"Selected customer: {customer.label}\n{APPROVAL_PROMPT}"
        elif command == "list tasks" or command == "complete task" or command.startswith("complete task "):
            self.pending_task = None
            self.pending_quotation = None
            self.customer_selection = None
            reply, self.pending_completion = prepare_task_command(command, task_manager)
            model_reply = "Task Manager command handled in the terminal."
        elif command == "sales report":
            self.pending_task = None
            self.pending_quotation = None
            self.pending_completion = None
            self.customer_selection = None
            reply = workspace_sales_report(task_manager, signed_in=signed_in)
            model_reply = "The workspace sales report was requested."
        elif command in ("task reminders", "task progress"):
            self.pending_task = None
            self.pending_quotation = None
            self.pending_completion = None
            self.customer_selection = None
            reply = show_task_overview(command, reminders_service)
            model_reply = "Task overview command handled in the terminal."
        else:
            self.pending_completion = None
            self.pending_quotation = None
            result = get_assistant_reply(
                client, self.model_history, enable_customer_tools=task_manager is not None and signed_in,
                enable_quotations=quotation_service is not None,
            )
            model_reply = result.text
            if result.sales_report:
                self.pending_task = None
                self.customer_selection = None
                if result.task_drafts or result.quotation_drafts or result.customer_searches:
                    reply = "Please request the sales report separately from other actions."
                else:
                    reply = workspace_sales_report(task_manager, signed_in=signed_in)
                model_reply = "The workspace sales report was requested."
            elif len(result.quotation_drafts) == 1 and not (result.task_drafts or result.customer_searches):
                self.pending_task = None
                self.customer_selection = None
                if quotation_service is not None:
                    reply, self.pending_quotation, self.customer_selection = prepare_quotation_request(
                        result.quotation_drafts[0], quotation_service, company_name,
                        task_manager if signed_in else None,
                    )
                else:
                    reply = "Set QUOTATION_API_URL to prepare a quotation."
            elif result.quotation_drafts:
                self.pending_task = None
                self.customer_selection = None
                reply = "Please prepare one quotation or perform one other action at a time."
            else:
                reply, self.pending_task, self.customer_selection = prepare_request(result, task_manager)
        self.history.append(("Assistant", reply))
        self.model_history.append(("Assistant", model_reply if model_reply is not None else reply))
        return reply


def main(*, prompt_task_token: bool = False) -> None:
    session = AssistantSession()
    with create_gemini_client() as client:
        api_url = os.getenv("TASK_MANAGER_API_URL", "").strip()
        token = os.getenv("TASK_MANAGER_TOKEN", "").strip()
        if prompt_task_token:
            if not api_url:
                raise SystemExit("Set TASK_MANAGER_API_URL before signing in to Task Manager.")
            token = getpass("Paste Swagger's data.access_token, then press Return: ").strip()
            if not token:
                raise SystemExit("No access token was pasted. Restart and paste data.access_token.")
        try:
            task_manager = TaskManager(api_url, token) if api_url else None
        except ValueError as error:
            raise SystemExit(f"Task Manager configuration error: {error}") from error
        quotation_url = os.getenv("QUOTATION_API_URL", "").strip()
        quotation_token = os.getenv("QUOTATION_API_TOKEN", "").strip()
        quotation_service = None
        if quotation_url:
            try:
                quotation_service = QuotationService(quotation_url, quotation_token)
            except ValueError as error:
                print(f"Quotation configuration error: {error}")
        company_name = os.getenv("QUOTATION_COMPANY_NAME", "").strip() or "Draft quotation"
        quotation_dir = Path(os.getenv("QUOTATION_OUTPUT_DIR", "").strip() or "quotations").expanduser()
        reminders_url = os.getenv("TASK_REMINDERS_API_URL", "").strip()
        reminders_service = None
        if reminders_url:
            try:
                reminders_token = os.getenv("TASK_REMINDERS_TOKEN", "").strip()
                parsed = urlsplit(reminders_url)
                if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
                    raise ValueError("Use HTTPS for a shared reminders API.")
                reminders_service = TaskManager(reminders_url, reminders_token)
            except ValueError as error:
                print(f"Reminders configuration error: {error}")
        if prompt_task_token and task_manager is not None:
            try:
                workspace = task_manager.authorized_workspace()
            except TaskManagerError as error:
                raise SystemExit(str(error)) from error
            print(f"Signed in to Task Manager workspace: {workspace}")

        print("Enter a request, or type 'history' or 'exit'.")
        while True:
            instruction = input("What would you like me to do? ").strip()
            if instruction.lower() == "exit":
                return
            if instruction:
                print(session.respond(
                    instruction, client, task_manager, signed_in=bool(token),
                    quotation_service=quotation_service, company_name=company_name,
                    quotation_dir=quotation_dir, reminders_service=reminders_service,
                ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Executive Assistant")
    parser.add_argument(
        "--prompt-task-token",
        action="store_true",
        help="Prompt for the hosted Task Manager access token and verify the workspace.",
    )
    main(prompt_task_token=parser.parse_args().prompt_task_token)
