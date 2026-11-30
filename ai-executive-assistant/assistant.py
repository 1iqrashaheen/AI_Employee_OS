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


def run_suggested_function(
    call: types.FunctionCall, *, enable_customer_tools: bool = False, enable_quotations: bool = False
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

    raise ValueError("I can prepare task drafts and follow-up messages.")


def ask_gemini(client: genai.Client, history: list[tuple[str, str]]) -> str:
    return get_assistant_reply(client, history).text


def get_assistant_reply(
    client: genai.Client, history: list[tuple[str, str]], *,
    enable_customer_tools: bool = False, enable_quotations: bool = False,
) -> AssistantReply:
    conversation = [
        types.Content(
            role="user" if speaker == "You" else "model",
            parts=[types.Part(text=message)],
        )
        for speaker, message in history
    ]

    tools = [prepare_task, draft_follow_up]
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
    config = types.GenerateContentConfig(
        tools=tools,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        system_instruction=(
            "Use draft_follow_up for follow-up messages. Use earlier messages to "
            "understand follow-ups and keep "
            "draft details the user hasn't changed. Ask for missing details. "
            "Do not invent dates, names, or topics. Keep date wording as provided. "
            "Task creation is handled by the app after approval. "
            f"{task_guidance} Never claim a task was created. {quotation_guidance}"
        ),
    )

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=conversation,
            config=config,
        )
    except errors.APIError as error:
        return AssistantReply(f"Gemini request failed (HTTP {error.code}). Please try again.")

    if not response.function_calls:
        return AssistantReply(response.text or "Gemini returned no suggestion.")

    replies = []
    task_drafts = []
    customer_searches = []
    quotation_drafts = []
    sales_report = False
    for call in response.function_calls:
        try:
            reply = run_suggested_function(
                call, enable_customer_tools=enable_customer_tools, enable_quotations=enable_quotations
            )
        except ValueError as error:
            replies.append(str(error))
        else:
            replies.append(reply.text)
            task_drafts.extend(reply.task_drafts)
            customer_searches.extend(reply.customer_searches)
            quotation_drafts.extend(reply.quotation_drafts)
            sales_report = sales_report or reply.sales_report
    return AssistantReply("\n\n".join(replies), task_drafts, customer_searches, quotation_drafts, sales_report)


def main() -> None:
    instruction = input("What would you like me to do? ").strip()
    if instruction:
        with create_gemini_client() as client:
            print(ask_gemini(client, [("You", instruction)]))


if __name__ == "__main__":
    main()
