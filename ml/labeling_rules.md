# Nudge labeling rules (v1)

Every request gets exactly one output: act, ask or decline.
The tools and argument formats are in contract.py.

## Act
Act when all of these are true:
- the request is explicit
- exactly one tool fits
- every argument is stated or fully determined
- the tool can do all of it

## Ask
Ask when one tool clearly fits but an argument is missing or ambiguous.
Ask for ONE field only, in this order:
1. content (title, text, body, query, seconds)
2. ampm
3. date
4. time (only when no hour was given at all)
   Include the arguments already known. The app finds the next missing one in code.

## Decline
- no_tool: nothing fits (flights, calls, email, WhatsApp, weather, questions, chat, or a statement with no request)
- unsupported_feature: a tool fits but cannot do part of it (repeating alarms, inviting people, location reminders, several actions in one request, an alarm whose named day is not the next time that clock time occurs)

## Times
- Explicit am/pm, 24-hour (18:30, at 18), noon and midnight: act.
- A bare hour from 1 to 12 (at 6, 6:30): ask(ampm), with time filled in as the 12-hour reading (06:30).
- A period word settles it: morning is am; afternoon, evening and tonight are pm.
- Vague times (later, after lunch): ask(time).
- A relative alarm ("alarm in 30 minutes", "wake me in 2 hours") is set_alarm with the current time plus that offset, as 24-hour HH:MM. The current time comes from the prompt, to the minute. An offset of 24 hours or more is decline(unsupported_feature). The word "timer" always means set_timer.

## Dates
- today and tonight mean today. tomorrow means today plus 1.
- A weekday name, with or without "next" or "this" (Friday, next Friday), means the first such day after today. The card shows the full date so the user can Edit it.
- A month plus day (Dec 20) means its next occurrence.
- A day number alone (the 20th) leads to ask(date).
- A date in the past leads to ask(date).
- Calendar events need a date and a time, so no day word at all means ask(date).

## Tool choice
- "remind me to X" with a day or time becomes a calendar event.
- note, write down, remember that become add_note.
- to-do, task, add X to my list become add_todo.
- directions to, navigate to become show_on_map.
- "alarm in 30 minutes" becomes set_timer.

## Arguments
- Copy the user's wording. Do not polish it.
- title is the event without its time words. body is the message text only.
- Messy phrasing and typos still act if the meaning is clear.