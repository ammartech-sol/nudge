from datetime import datetime

REASONS = ["no_tool", "unsupported_feature"]

# "time" = HH:MM 24h, "date" = YYYY-MM-DD, "int" = positive integer, "text" = free text
SPEC = {
    "set_alarm":             {"time": "time"},
    "set_timer":             {"seconds": "int"},
    "create_calendar_event": {"title": "text", "date": "date", "time": "time"},
    "draft_text":            {"body": "text"},
    "add_note":              {"text": "text"},
    "add_todo":              {"text": "text"},
    "show_on_map":           {"query": "text", "mode": "text"},
}

_DESC = {
    "time": "Time of day, 24-hour HH:MM",
    "date": "Date, YYYY-MM-DD",
    "seconds": "Length in seconds",
    "title": "Short event title",
    "body": "Message text only",
    "text": "The text to save",
    "query": "Place name or address",
    "mode": "place to show a place, directions to get a route",
}
_TYPE = {"time": "string", "date": "string", "int": "integer", "text": "string"}


def _tool(name, description):
    props = {k: {"type": _TYPE[t], "description": _DESC[k]} for k, t in SPEC[name].items()}
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": props, "required": list(props)}}}


ALL_ARGS = {k: t for spec in SPEC.values() for k, t in spec.items()}
_ask_props = {
    "tool": {"type": "string", "description": "The tool the request is for"},
    "field": {"type": "string", "description": "The one missing argument, or ampm"},
}
_ask_props.update({k: {"type": _TYPE[t], "description": "Already known value"} for k, t in ALL_ARGS.items()})

TOOLS = [
    _tool("set_alarm", "Sets an alarm for a clock time."),
    _tool("set_timer", "Starts a countdown timer."),
    _tool("create_calendar_event", "Creates a calendar event on a date and time."),
    _tool("draft_text", "Opens the messaging app with the text prefilled. The user picks the recipient."),
    _tool("add_note", "Saves a note."),
    _tool("add_todo", "Adds an item to the to-do list."),
    _tool("show_on_map", "Shows a place on the map or gets directions to it."),
    {"type": "function", "function": {
        "name": "ask", "description": "Asks for one missing detail before acting.",
        "parameters": {"type": "object", "properties": _ask_props, "required": ["tool", "field"]}}},
    {"type": "function", "function": {
        "name": "decline", "description": "Says the request cannot be done. reason is no_tool or unsupported_feature.",
        "parameters": {"type": "object", "properties": {"reason": {"type": "string", "description": "no_tool or unsupported_feature"}},
                       "required": ["reason"]}}},
]


def system_text(now: datetime) -> str:
    return (f"Current date and time given in YYYY-MM-DDTHH:MM:SS format: {now:%Y-%m-%dT%H:%M:%S}\n"
            f"Day of week is {now:%A}\n"
            "You are a model that can do function calling with the following functions")