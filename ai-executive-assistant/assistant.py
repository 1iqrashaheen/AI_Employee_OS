# import os

# from google import genai
# from google.genai import types

# from tools.message_tools import draft_follow_up
# from tools.task_tools import prepare_task


# def main() -> None:
#     instruction = input("What would you like me to do? ")

#     config = types.GenerateContentConfig(
#         tools=[prepare_task, draft_follow_up],
#         automatic_function_calling=types.AutomaticFunctionCallingConfig(
#             disable=True
#         ),
#         system_instruction=(
#             "Use prepare_task for task drafts and draft_follow_up for follow-up "
#             "messages. Ask for any missing details. Do not invent dates, names, "
#             "or topics. Keep the date wording the user provided."
#         ),
#     )

#     with genai.Client(api_key=os.environ["GEMINI_API_KEY"]) as client:
#         response = client.models.generate_content(
#             model="gemini-3.5-flash-lite",
#             contents=instruction,
#             config=config,
#         )

#     if response.function_calls:
#         for call in response.function_calls:
#             print(f"Suggested function: {call.name}")
#             print(f"Details: {call.args}")
#     else:
#         print(response.text or "Gemini returned no suggestion.")


# if __name__ == "__main__":
#     main()

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from tools.crm_tools import CustomerSearch, find_customer, prepare_customer_task, show_customer_history
from tools.message_tools import draft_follow_up
from tools.quotation_tools import QUOTATION_PARAMETERS, QuotationDraft, prepare_quotation
from tools.reporting_tools import show_sales_report
from tools.task_tools import prepare_task


@dataclass
class AssistantReply:
    text: str
    task_drafts: list[dict[str, str]] = field(default_factory=list)
    customer_searches: list[CustomerSearch] = field(default_factory=list)
    quotation_drafts: list[QuotationDraft] = field(default_factory=list)
    sales_report: bool = False
    knowledge_question: str | None = None
    steps: list["AssistantReply"] = field(default_factory=list)


def create_gemini_client() -> genai.Client:
    load_dotenv(Path(__file__).with_name(".env"))
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("Add GEMINI_API_KEY to the .env file next to assistant.py.")
    return genai.Client(api_key=api_key)


def text_argument(arguments: dict, name: str) -> str:
    value = arguments.get(name, "")
    if not isinstance(value, str):
        raise ValueError(f"The {name.replace('_', ' ')} must be text.")
    return value


def ask_company_knowledge(question: str) -> str:
    """Ask a factual question about company policies, procedures or documents."""
    question = question.strip()
    if not 1 <= len(question) <= 1000:
        raise ValueError("Enter a company knowledge question of up to 1,000 characters.")
    return question


def report_unavailable_actions(actions: str) -> str:
    """List every requested operation the assistant cannot perform.

    Use for sending email or quotations, booking calendar events, scheduling
    conditional reminders, and tracking replies. These require separate services.
    """
    actions = actions.strip()
    if not actions or len(actions) > 1000:
        raise ValueError("Some actions are unavailable. Please ask for a supported action.")
    return actions


def run_suggested_function(
    call: types.FunctionCall, *, enable_customer_tools: bool = False, enable_quotations: bool = False,
    enable_knowledge: bool = False,
) -> AssistantReply:
    arguments = call.args or {}

    if call.name == "prepare_task":
        task = prepare_task(
            title=text_argument(arguments, "title"),
            due_date=text_argument(arguments, "due_date"),
        )
        return AssistantReply(
            f"Task draft: {task['title']} (due {task['due_date']})", [task]
        )

    if call.name == "draft_follow_up":
        message = draft_follow_up(
            recipient=text_argument(arguments, "recipient"),
            topic=text_argument(arguments, "topic"),
        )
        return AssistantReply(message)

    if enable_customer_tools and call.name in ("find_customer", "show_customer_history"):
        search_term = text_argument(arguments, "search")
        include_timeline = call.name == "show_customer_history"
        search = show_customer_history(search_term) if include_timeline else find_customer(search_term)
        return AssistantReply(f"Customer search: {search}", customer_searches=[CustomerSearch(search, include_timeline)])

    if enable_customer_tools and call.name == "prepare_customer_task":
        task = prepare_customer_task(
            title=text_argument(arguments, "title"),
            due_date=text_argument(arguments, "due_date"),
            customer_search=text_argument(arguments, "customer_search"),
        )
        return AssistantReply(
            f"Task draft: {task['title']} (due {task['due_date']})", [task]
        )

    if enable_customer_tools and call.name == "show_sales_report":
        return AssistantReply(show_sales_report(), sales_report=True)

    if enable_quotations and call.name == "prepare_quotation":
        draft = prepare_quotation(arguments)
        return AssistantReply(f"Quotation draft for {draft.customer}", quotation_drafts=[draft])

    if enable_knowledge and call.name == "ask_company_knowledge":
        question = ask_company_knowledge(text_argument(arguments, "question"))
        return AssistantReply(f"Company knowledge: {question}", knowledge_question=question)

    if call.name == "report_unavailable_actions":
        actions = report_unavailable_actions(text_argument(arguments, "actions"))
        return AssistantReply(
            f"Unavailable actions: {actions}\nAsk separately for the supported steps you want to take."
        )

    raise ValueError("I can prepare task drafts and follow-up messages.")


def ask_gemini(client: genai.Client, history: list[tuple[str, str]]) -> str:
    return get_assistant_reply(client, history).text


def get_assistant_reply(
    client: genai.Client, history: list[tuple[str, str]], *,
    enable_customer_tools: bool = False, enable_quotations: bool = False, enable_knowledge: bool = False,
) -> AssistantReply:
    conversation = [
        types.Content(
            role="user" if speaker == "You" else "model",
            parts=[types.Part(text=message)],
        )
        for speaker, message in history
    ]

    tools = [prepare_task, draft_follow_up, report_unavailable_actions]
    task_guidance = "Use prepare_task for task creation requests."
    if enable_customer_tools:
        tools.extend([find_customer, prepare_customer_task, show_customer_history, show_sales_report])
        task_guidance = (
            "Use find_customer for a customer lookup, or show_customer_history when the user asks "
            "for a customer's timeline or history. "
            "For a task linked to a customer, including when the user asks both to find a customer "
            "and create a task, use only prepare_customer_task. Use the customer's name or other "
            "search terms the user gave. For other tasks use prepare_task. "
            "Use show_sales_report for a workspace-wide invoice sales summary. "
            "If the user asks for a time filter or an expense, say that filter or report is unavailable. "
            "Never infer report numbers from the conversation."
        )
    quotation_guidance = "Quotation generation is unavailable when the quotation service is not configured."
    if enable_quotations:
        tools.append(types.Tool(function_declarations=[types.FunctionDeclaration(
            name="prepare_quotation",
            description="Prepare a quotation preview. The app generates the PDF after approval.",
            parameters_json_schema=QUOTATION_PARAMETERS,
        )]))
        quotation_guidance = (
            "For a quotation use only prepare_quotation. Ask for any missing customer name, currency, "
            "item, quantity, or unit price. Never invent prices or add discounts or tax the user did not supply. "
            "Discount and tax arguments are in percentage points (for example 5 means 5 percent). "
            "Never claim to have generated, saved, or sent a quotation."
        )
    knowledge_guidance = "Company document answers require a configured Document Intelligence service."
    if enable_knowledge:
        tools.append(ask_company_knowledge)
        knowledge_guidance = (
            "Use ask_company_knowledge for factual questions about this company's documents and policies. "
            "Never invent company facts."
        )
    config = types.GenerateContentConfig(
        tools=tools,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        system_instruction=(
            "Use draft_follow_up for follow-up messages. Use earlier messages to "
            "understand follow-ups and keep "
            "draft details the user hasn't changed. Ask for missing details. "
            "Do not invent dates, names, or topics. Keep date wording as provided. "
            "Task creation is handled by the app after approval. "
            "For several supported actions with enough details, return one function call per action "
            "in the user's requested order. Ask for clarification before calling any tools if an action "
            "has missing details or depends on the result of an earlier action in a way that requires new input. "
            "First check every requested outcome against the tools actually enabled. If the user asks "
            "to send an email or quotation, book a meeting in a calendar, remind them based on a reply, "
            "or track replies, call only report_unavailable_actions and list each unavailable action. "
            "Never substitute a task for calendar booking or a message draft for monitoring replies. "
            "A user-requested draft to be sent later is supported. For example, 'draft an email' is "
            "a draft, 'send an email' is delivery, 'schedule a meeting' is calendar booking and "
            "'remind me if he does not reply' is conditional monitoring. When a request mixes any "
            "unavailable action with supported actions, still call only report_unavailable_actions. "
            f"{task_guidance} Never claim a task was created. {quotation_guidance} {knowledge_guidance}"
        ),
    )

    try:
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite",
            contents=conversation,
            config=config,
        )
    except errors.APIError as error:
        return AssistantReply(f"Gemini request failed (HTTP {error.code}). Please try again.")

    if not response.function_calls:
        return AssistantReply(response.text or "Gemini returned no suggestion.")

    unavailable_calls = [call for call in response.function_calls if call.name == "report_unavailable_actions"]
    if unavailable_calls:
        try:
            return AssistantReply("\n\n".join(run_suggested_function(call).text for call in unavailable_calls))
        except ValueError as error:
            return AssistantReply(str(error))

    # Retain each validated call in order so the session can review writes individually.
    steps = []
    for call in response.function_calls:
        try:
            steps.append(run_suggested_function(
                call, enable_customer_tools=enable_customer_tools, enable_quotations=enable_quotations,
                enable_knowledge=enable_knowledge,
            ))
        except ValueError as error:
            return AssistantReply(str(error))
    if len(steps) == 1:
        return steps[0]
    if len(steps) > 10:
        return AssistantReply("Please split this request into groups of up to ten actions.")
    return AssistantReply("\n\n".join(step.text for step in steps), steps=steps)


def main() -> None:
    instruction = input("What would you like me to do? ").strip()
    if instruction:
        with create_gemini_client() as client:
            print(ask_gemini(client, [("You", instruction)]))


if __name__ == "__main__":
    main()
