# Nudge labeling rules

Every request gets exactly one output: act, ask or decline.
The tools and argument formats are in contract.py.
Requests are in English only. Urdu and Roman Urdu are out of scope.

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
In ask(ampm), leave the date out if the user gave no day. The app adds it after the answer.

## Decline
- no_tool: nothing fits (flights, calls, email, WhatsApp, weather, questions, chat, a statement with no request, and requests to cancel, delete, read or list things, because every tool only creates something).
- unsupported_feature: a tool fits but cannot do part of it (repeating alarms or events, inviting people, location reminders, several actions in one request, an alarm whose named day is not the next time that clock time occurs).
- A label the tool cannot carry ("alarm for the gym", "pasta timer") is ignored, not declined. Decline only when the missing feature changes what happens. "lunch with Sam" is just a title. Only an explicit invite ("invite Sam to lunch") is unsupported_feature.
- "add X" with no list, note, task or calendar named ("add milk") is no_tool.

## Times
- Explicit am/pm, 24-hour (18:30, at 18), noon and midnight: act. 12 am is 00:00 and 12 pm is 12:00.
- Spoken forms are converted first: "half past 6" is 6:30 and "quarter to 7" is 6:45. Then the rules below apply.
- A bare hour from 1 to 12 (at 6, 6:30): ask(ampm), with time filled in as the 12-hour reading (06:30).
- This includes a leading zero (07:30). Hours 13 to 23 and 0 (18:30, 00:30) are 24-hour and act.
- A period word settles it: morning is am; afternoon, evening and tonight are pm. "At night" is pm for hours 6 to 11 and am for hours 12 to 5.
- Vague times (later, after lunch): ask(time).
- A relative alarm ("alarm in 30 minutes", "wake me in 2 hours") is set_alarm with the current time plus that offset, as 24-hour HH:MM. The current time comes from the prompt, to the minute. An offset of 24 hours or more is decline(unsupported_feature). The word "timer" always means set_timer.
- A timer length with no unit means minutes ("timer for 5" is 300 seconds). "Half an hour" is 1800, "an hour and a half" is 5400, and compound lengths add up. "Set a timer" with no length is ask(seconds).

## Dates
- today and tonight mean today. tomorrow means today plus 1. "In 3 days" means today plus 3.
- A weekday name, with or without "next" or "this" (Friday, next Friday), means the first such day after today. The card shows the full date so the user can Edit it.
- A month plus day (Dec 20) means that date this year if it is today or still ahead, otherwise next year.
- A day number alone (the 20th) means the next such day after today: this month if it is still ahead, otherwise next month. If a month has no such day (the 31st), use the next month that has it.
- A calendar event with a clock time but no day takes the next time that clock time occurs: today if it is still ahead of the current time, otherwise tomorrow. A calendar event with no day and no time asks for the date.
- A calendar event for today still acts even if the clock time has already passed.
- A date in the past (yesterday, last Friday) leads to ask(date).
- Vague dates (next week, this weekend, sometime) lead to ask(date).

## Tool choice
- "remind me to X" or "remember to X" with a day or time becomes a calendar event. With no day and no time, it asks for the date.
- note, write down, "remember that X" become add_note.
- to-do, task, add X to my list become add_todo.
- show_on_map has a mode. show, find, where is, "open X on the map" use mode place. navigate, directions, route, "how do I get to", "take me to X", "get me to X" and "I want to go to X" use mode directions.
- "alarm" and "wake me" mean set_alarm. "timer" means set_timer.
- A phrase that is only an event title and a clock time, with or without a day ("lunch with Sam tomorrow at 1 pm", "dentist at 6"), is a calendar event request. A bare hour asks AM or PM as usual.

## Arguments
- Copy the user's wording. Do not polish it.
- title is the event without its time words. body is the message text only.
- mode is exactly place or directions.
- Messy phrasing and typos still act if the meaning is clear.
- draft_text: drop the recipient. "text Sam saying hi" has the body "hi". The user picks the recipient in the messaging app.