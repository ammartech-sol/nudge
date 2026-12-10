package com.ammar.nudge

enum class AskField { TIME, AMPM, TEXT }

sealed class Outcome {
    data class Act(
        val tool: String,
        val title: String,
        val details: List<Pair<String, String>>,
        val args: Map<String, String>
    ) : Outcome()

    data class Ask(
        val tool: String,
        val field: AskField,
        val question: String,
        val args: Map<String, String> = emptyMap(),
        val template: String = ""
    ) : Outcome()

    data class Decline(val reason: String) : Outcome()
}

object StandInParser {

    private val explicitTime = Regex("""(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b""")
    private val bareTime = Regex("""\bat\s+(\d{1,2})(?::(\d{2}))?\b""")
    private val durationRe = Regex("""(\d+)\s*(second|sec|minute|min|hour|hr)""")
    private val anyTime = Regex("""(?:\bat\s+)?\b\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b""", RegexOption.IGNORE_CASE)
    private val dayWords = Regex("""\b(tomorrow|today|tonight)\b""", RegexOption.IGNORE_CASE)

    fun parse(raw: String): Outcome {
        val text = raw.trim()
        val t = text.lowercase()
        val day = when {
            "tomorrow" in t -> "tomorrow"
            "today" in t || "tonight" in t -> "today"
            else -> null
        }
        return when {
            "alarm" in t -> withTime("set_alarm", t, emptyMap(), "What time should the alarm ring?")
            "timer" in t -> timer(t)
            "note" in t -> {
                val body = after(text, t, "note:", "note that", "note")
                if (body.isBlank()) askText("add_note", "What should the note say?", "note %s")
                else act("add_note", mapOf("text" to body))
            }
            "todo" in t || "to-do" in t || "to do" in t -> {
                val m = Regex("""add (.+?) to (?:my |the )?(?:to-?do|todo|to do)""").find(t)
                val body = if (m != null) text.substring(m.groups[1]!!.range)
                else after(text, t, "todo", "to-do", "to do")
                if (body.isBlank()) askText("add_todo", "What is the task?", "todo %s")
                else act("add_todo", mapOf("text" to body))
            }
            "map" in t || "navigate to" in t || "directions to" in t -> {
                var q = t
                for (w in listOf("show me", "show", "on the map", "on map", "the map", "map of", "map", "navigate to", "directions to", "please")) {
                    q = q.replace(w, " ")
                }
                q = q.trim().replace(Regex("""\s+"""), " ")
                if (q.isEmpty() || q == "it" || q == "this" || q == "that") {
                    askText("show_map", "Which place should I show?", "show %s on the map")
                } else {
                    val place = q.split(" ").joinToString(" ") { w -> w.replaceFirstChar { c -> c.uppercase() } }
                    act("show_map", mapOf("query" to place))
                }
            }
            t.startsWith("text ") || t.startsWith("message ") || "send a text" in t || "send a message" in t -> {
                val m = Regex("""^(?:text|message)\s+(\S+)\s+(.+)$""", RegexOption.IGNORE_CASE).find(text)
                if (m != null) act("draft_text", mapOf("to" to m.groupValues[1], "body" to m.groupValues[2]))
                else askText("draft_text", "What should the message say, and to whom?", "text %s")
            }
            "remind me" in t || "schedule" in t || "calendar" in t || "meeting" in t ||
                    "event" in t || "appointment" in t -> calendar(text, t, day)
            else -> Outcome.Decline("I can't do that one.")
        }
    }

    // Answers to ask cards
    fun answerTime(ask: Outcome.Ask, hour: Int, minute: Int): Outcome.Act =
        act(ask.tool, ask.args + ("time" to hhmm(hour, minute)))

    fun answerAmPm(ask: Outcome.Ask, pm: Boolean): Outcome.Act {
        val h = ask.args.getValue("hour").toInt()
        val m = ask.args.getValue("minute").toInt()
        return act(ask.tool, ask.args + ("time" to hhmm(to24(h, pm), m)))
    }

    fun answerText(ask: Outcome.Ask, answer: String): Outcome =
        parse(ask.template.replace("%s", answer))

    private fun withTime(tool: String, t: String, args: Map<String, String>, question: String): Outcome {
        explicitTime.find(t)?.let { m ->
            val h = m.groupValues[1].toInt()
            val min = m.groupValues[2].ifEmpty { "0" }.toInt()
            val pm = m.groupValues[3] == "pm"
            return act(tool, args + ("time" to hhmm(to24(h, pm), min)))
        }
        bareTime.find(t)?.let { m ->
            val h = m.groupValues[1].toInt()
            val min = m.groupValues[2].ifEmpty { "0" }.toInt()
            return when {
                h in 1..12 -> Outcome.Ask(
                    tool, AskField.AMPM, "Is that %d:%02d AM or PM?".format(h, min),
                    args + mapOf("hour" to h.toString(), "minute" to min.toString())
                )
                h in 13..23 -> act(tool, args + ("time" to hhmm(h, min)))
                else -> Outcome.Ask(tool, AskField.TIME, question, args)
            }
        }
        return Outcome.Ask(tool, AskField.TIME, question, args)
    }

    private fun timer(t: String): Outcome {
        val m = durationRe.find(t)
            ?: return askText("set_timer", "How long should the timer run?", "timer for %s")
        val n = m.groupValues[1].toInt()
        val unit = m.groupValues[2]
        val secs = n * when {
            unit.startsWith("h") -> 3600
            unit.startsWith("m") -> 60
            else -> 1
        }
        return act("set_timer", mapOf("seconds" to secs.toString()))
    }

    private fun calendar(text: String, t: String, day: String?): Outcome {
        var title = ""
        for (k in listOf("remind me to ", "schedule an ", "schedule a ", "schedule ")) {
            val i = t.indexOf(k)
            if (i >= 0) {
                title = text.substring(i + k.length)
                break
            }
        }
        if (title.isEmpty() && "meeting" in t) title = "Meeting"
        title = title.replace(anyTime, " ").replace(dayWords, " ")
            .replace(Regex("""\s+"""), " ").trim().trim(',', '.')
        if (title.isEmpty()) {
            return askText("create_calendar_event", "What is the event called?", "schedule %s")
        }
        val args = mutableMapOf("title" to title)
        if (day != null) args["day"] = day
        return withTime("create_calendar_event", t, args, "What time does it start?")
    }

    fun act(tool: String, args: Map<String, String>): Outcome.Act = when (tool) {
        "set_alarm" -> Outcome.Act(tool, "Set alarm", listOf("Time" to pretty(args.getValue("time"))), args)
        "set_timer" -> Outcome.Act(tool, "Set timer", listOf("Length" to prettyLength(args.getValue("seconds").toInt())), args)
        "create_calendar_event" -> Outcome.Act(
            tool, "Create calendar event",
            listOfNotNull(
                "Title" to args.getValue("title"),
                args["day"]?.let { d -> "Day" to d.replaceFirstChar { c -> c.uppercase() } },
                "Time" to pretty(args.getValue("time"))
            ), args
        )
        "draft_text" -> Outcome.Act(
            tool, "Draft a text",
            listOf("To" to args.getValue("to") + " (you pick the contact in the messaging app)", "Message" to args.getValue("body")),
            args
        )
        "add_note" -> Outcome.Act(tool, "Add note", listOf("Note" to args.getValue("text")), args)
        "add_todo" -> Outcome.Act(tool, "Add to-do", listOf("Task" to args.getValue("text")), args)
        else -> Outcome.Act(tool, "Show on map", listOf("Place" to args.getValue("query")), args)
    }

    private fun askText(tool: String, question: String, template: String) =
        Outcome.Ask(tool, AskField.TEXT, question, emptyMap(), template)

    private fun after(text: String, lower: String, vararg keys: String): String {
        for (k in keys) {
            val i = lower.indexOf(k)
            if (i >= 0) return text.substring(i + k.length).trim(' ', ':', '.')
        }
        return ""
    }

    private fun to24(h: Int, pm: Boolean) = (h % 12) + if (pm) 12 else 0
    private fun hhmm(h: Int, m: Int) = "%02d:%02d".format(h, m)

    private fun pretty(hhmm: String): String {
        val (h, m) = hhmm.split(":").map { it.toInt() }
        return "%d:%02d %s".format(if (h % 12 == 0) 12 else h % 12, m, if (h < 12) "AM" else "PM")
    }

    private fun prettyLength(s: Int) = when {
        s % 3600 == 0 -> "${s / 3600} hour(s)"
        s % 60 == 0 -> "${s / 60} minute(s)"
        else -> "$s second(s)"
    }
}