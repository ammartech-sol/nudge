package com.ammar.nudge

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.YearMonth
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

// ---------- what the parser understands (mirrors ml/rules.py) ----------
sealed class TimeSpec {
    object None : TimeSpec()
    object Vague : TimeSpec()
    data class Exact(val h: Int, val m: Int) : TimeSpec()
    data class Bare(val h: Int, val m: Int) : TimeSpec()   // 12-hour reading
    data class Rel(val min: Int) : TimeSpec()
}

sealed class WhenSpec {
    object Today : WhenSpec()
    object Tomorrow : WhenSpec()
    data class Days(val n: Int) : WhenSpec()
    data class Weekday(val wd: Int) : WhenSpec()   // Monday = 0
    data class DayNum(val n: Int) : WhenSpec()
    data class MonthDay(val m: Int, val d: Int) : WhenSpec()
    data class Fixed(val date: LocalDate) : WhenSpec()
    object Past : WhenSpec()
    object Vague : WhenSpec()
}

data class Draft(
    val tool: String,
    val title: String? = null,
    val body: String? = null,
    val text: String? = null,
    val query: String? = null,
    val mode: String? = null,
    val seconds: Int? = null,
    val time: TimeSpec = TimeSpec.None,
    val whenSpec: WhenSpec? = null
)

sealed class Outcome {
    data class Act(val tool: String, val args: Map<String, String>) : Outcome()
    data class Ask(val draft: Draft, val field: String, val question: String) : Outcome()
    data class Decline(val reason: String, val message: String) : Outcome()
}

// ---------- the labeling rules (Kotlin copy of ml/rules.py) ----------
object Rules {
    fun nextWeekday(now: LocalDateTime, wd: Int): LocalDate {
        var d = (wd - (now.dayOfWeek.value - 1) + 7) % 7
        if (d == 0) d = 7
        return now.toLocalDate().plusDays(d.toLong())
    }

    fun nextDayNum(now: LocalDateTime, n: Int): LocalDate? {
        val today = now.toLocalDate()
        var ym = YearMonth.from(today)
        for (i in 0 until 14) {
            if (n <= ym.lengthOfMonth()) {
                val c = ym.atDay(n)
                if (c.isAfter(today)) return c
            }
            ym = ym.plusMonths(1)
        }
        return null
    }

    fun monthDay(now: LocalDateTime, m: Int, d: Int): LocalDate? {
        val today = now.toLocalDate()
        return try {
            val c = LocalDate.of(today.year, m, d)
            if (!c.isBefore(today)) c else LocalDate.of(today.year + 1, m, d)
        } catch (e: java.time.DateTimeException) {
            null
        }
    }

    fun resolveWhen(w: WhenSpec, now: LocalDateTime): LocalDate? = when (w) {
        WhenSpec.Today -> now.toLocalDate()
        WhenSpec.Tomorrow -> now.toLocalDate().plusDays(1)
        is WhenSpec.Days -> now.toLocalDate().plusDays(w.n.toLong())
        is WhenSpec.Weekday -> nextWeekday(now, w.wd)
        is WhenSpec.DayNum -> nextDayNum(now, w.n)
        is WhenSpec.MonthDay -> monthDay(now, w.m, w.d)
        is WhenSpec.Fixed -> w.date
        WhenSpec.Past -> null
        WhenSpec.Vague -> null
    }

    fun nextOccurrence(now: LocalDateTime, h: Int, m: Int): LocalDate {
        val c = now.withHour(h).withMinute(m).withSecond(0).withNano(0)
        return (if (c.isAfter(now)) c else c.plusDays(1)).toLocalDate()
    }

    fun to24(h: Int, pm: Boolean): Int = h % 12 + if (pm) 12 else 0

    fun periodHour(h: Int, period: String): Int = when (period) {
        "morning" -> to24(h, false)
        "afternoon", "evening" -> to24(h, true)
        else -> if (h in 6..11) to24(h, true) else to24(h, false)   // "at night"
    }

    fun hhmm(h: Int, m: Int): String = "%02d:%02d".format(h, m)

    private fun ask(d: Draft, field: String) = Outcome.Ask(d, field, question(d, field))

    private fun unsupported() = Outcome.Decline("unsupported_feature", "I can't do that part yet.")

    fun question(d: Draft, field: String): String = when (field) {
        "ampm" -> {
            val t = d.time as TimeSpec.Bare
            "Is that %d:%02d AM or PM?".format(t.h, t.m)
        }
        "time" -> if (d.tool == "set_alarm") "What time should the alarm ring?" else "What time does it start?"
        "date" -> "Which day?"
        "title" -> "What is the event called?"
        "body" -> "What should the message say?"
        "query" -> "Which place should I show?"
        "seconds" -> "How long should the timer run?"
        else -> if (d.tool == "add_todo") "What is the task?" else "What should the note say?"
    }

    fun decide(d: Draft, now: LocalDateTime): Outcome = when (d.tool) {
        "set_alarm" -> alarm(d, now)
        "set_timer" -> {
            val s = d.seconds
            if (s != null && s > 0) Outcome.Act(d.tool, mapOf("seconds" to s.toString())) else ask(d, "seconds")
        }
        "create_calendar_event" -> calendar(d, now)
        else -> simple(d)
    }

    private fun alarm(d: Draft, now: LocalDateTime): Outcome {
        val t = d.time
        val w = d.whenSpec
        val date = w?.let { resolveWhen(it, now) }
        return when (t) {
            is TimeSpec.Rel ->
                if (t.min >= 1440) {
                    unsupported()
                } else {
                    val at = now.truncatedTo(ChronoUnit.MINUTES).plusMinutes(t.min.toLong())
                    Outcome.Act(d.tool, mapOf("time" to hhmm(at.hour, at.minute)))
                }
            is TimeSpec.Exact ->
                if (w != null && date != nextOccurrence(now, t.h, t.m)) unsupported()
                else Outcome.Act(d.tool, mapOf("time" to hhmm(t.h, t.m)))
            is TimeSpec.Bare -> ask(d, "ampm")
            else -> ask(d, "time")
        }
    }

    private fun calendar(d: Draft, now: LocalDateTime): Outcome {
        val title = d.title
        if (title.isNullOrBlank()) return ask(d, "title")
        val t = d.time
        if (t is TimeSpec.Bare) return ask(d, "ampm")
        val w = d.whenSpec
        val date = w?.let { resolveWhen(it, now) }
        if (t is TimeSpec.Exact) {
            val day = date ?: (if (w == null) nextOccurrence(now, t.h, t.m) else return ask(d, "date"))
            return Outcome.Act(d.tool, mapOf("title" to title, "date" to day.toString(), "time" to hhmm(t.h, t.m)))
        }
        return if (date == null) ask(d, "date") else ask(d, "time")
    }

    private fun simple(d: Draft): Outcome {
        val (field, value) = when (d.tool) {
            "draft_text" -> "body" to d.body
            "show_on_map" -> "query" to d.query
            else -> "text" to d.text
        }
        if (value.isNullOrBlank()) return ask(d, field)
        return if (d.tool == "show_on_map") {
            Outcome.Act(d.tool, mapOf("query" to value, "mode" to (d.mode ?: "place")))
        } else {
            Outcome.Act(d.tool, mapOf(field to value))
        }
    }
}

// ---------- reading the request text (this is the part the model will replace) ----------
object StandInParser {
    private fun rx(p: String) = Regex(p, RegexOption.IGNORE_CASE)

    private const val WD = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
    private const val MON = "january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept|sep|october|oct|november|nov|december|dec"
    private val monthKeys = listOf("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    private val weekdays = WD.split("|")
    private fun monthIndex(s: String) = monthKeys.indexOf(s.lowercase().take(3)) + 1

    fun parse(raw: String, now: LocalDateTime = LocalDateTime.now()): Outcome {
        val text = raw.trim()
        val t = text.lowercase()
        val tool = detectTool(t)
        if (tool == null || noToolRe.containsMatchIn(t)) {
            return Outcome.Decline("no_tool", "I can't do that one.")
        }
        val unsupported = inviteRe.containsMatchIn(t) || locationRe.containsMatchIn(t) ||
                ((tool == "set_alarm" || tool == "create_calendar_event") && repeatRe.containsMatchIn(t)) ||
                (" and " in t && distinctTools(t) >= 2)
        if (unsupported) return Outcome.Decline("unsupported_feature", "I can't do that part yet.")
        val tonight = "tonight" in t
        val draft = when (tool) {
            "set_alarm" -> alarmDraft(text, t, tonight)
            "set_timer" -> Draft("set_timer", seconds = parseDuration(t, true))
            "add_note" -> Draft("add_note", text = firstGroup(noteRes, text))
            "add_todo" -> Draft("add_todo", text = firstGroup(todoRes, text))
            "draft_text" -> Draft("draft_text", body = firstGroup(textRes, text))
            "show_on_map" -> mapDraft(text, t)
            else -> calendarDraft(text, tonight)
        }
        return Rules.decide(draft, now)
    }

    // ----- answers to an ask card -----
    fun answerAmPm(a: Outcome.Ask, pm: Boolean, now: LocalDateTime): Outcome {
        val t = a.draft.time as TimeSpec.Bare
        return Rules.decide(a.draft.copy(time = TimeSpec.Exact(Rules.to24(t.h, pm), t.m)), now)
    }

    fun answerTime(a: Outcome.Ask, h: Int, m: Int, now: LocalDateTime): Outcome =
        Rules.decide(a.draft.copy(time = TimeSpec.Exact(h, m)), now)

    fun answerDate(a: Outcome.Ask, date: LocalDate, now: LocalDateTime): Outcome =
        Rules.decide(a.draft.copy(whenSpec = WhenSpec.Fixed(date)), now)

    fun answerText(a: Outcome.Ask, answer: String, now: LocalDateTime): Outcome {
        val d = a.draft
        val updated = when (a.field) {
            "title" -> d.copy(title = answer)
            "body" -> d.copy(body = answer)
            "query" -> d.copy(query = answer)
            "seconds" -> d.copy(seconds = parseDuration(answer, true))
            else -> d.copy(text = answer)
        }
        return Rules.decide(updated, now)
    }

    // ----- which tool, and what must be declined -----
    private val toolRes = listOf(
        "set_alarm" to rx("""\b(?:alarm|wake me)\b"""),
        "set_timer" to rx("""\b(?:timer|countdown)\b"""),
        "add_note" to rx("""\b(?:note|write down|remember that)\b"""),
        "add_todo" to rx("""\b(?:to-?do|todo|task)\b"""),
        "create_calendar_event" to rx("""\b(?:remind|reminder|remember to)\b"""),
        "show_on_map" to rx("""\b(?:map|navigate|directions?|route|where is|how do i get|take me|get me to|i want to go|locate)\b"""),
        "draft_text" to rx("""\b(?:text|message|msg|sms)\b"""),
        "create_calendar_event" to rx("""\b(?:schedule|calendar|event|appointment|meeting|invite)\b""")
    )

    private fun detectTool(t: String): String? = toolRes.firstOrNull { it.second.containsMatchIn(t) }?.first

    private fun distinctTools(t: String): Int =
        toolRes.filter { it.second.containsMatchIn(t) }.map { it.first }.toSet().size

    private val noToolRe = rx("""\b(?:cancel|delete|remove|erase|clear)\b|^(?:list|read)\b|\bshow my\b|\bmark .+ as done\b|\bread my\b|\bwhat alarms\b|\bwhat.s on my\b""")
    private val repeatRe = rx("""\b(?:every|daily|weekly|recurring|repeat|repeating)\b""")
    private val inviteRe = rx("""\binvite\b""")
    private val locationRe = rx("""\bwhen i (?:get|reach|leave|arrive|am near|am at)\b""")

    // ----- day words -----
    private class WRule(val re: Regex, val make: (MatchResult) -> WhenSpec)

    private val whenRules = listOf(
        WRule(rx("""\b(?:today|tonight)\b""")) { WhenSpec.Today },
        WRule(rx("""\b(?:tomorrow|tmrw)\b""")) { WhenSpec.Tomorrow },
        WRule(rx("""\bin (\d+) days?\b""")) { WhenSpec.Days(it.groupValues[1].toInt()) },
        WRule(rx("""\b(?:yesterday|last (?:$WD))\b""")) { WhenSpec.Past },
        WRule(rx("""\b(?:sometime next week|next week|this weekend|sometime|one day)\b""")) { WhenSpec.Vague },
        WRule(rx("""\b(?:on |next |this )?($WD)\b""")) { WhenSpec.Weekday(weekdays.indexOf(it.groupValues[1].lowercase())) },
        WRule(rx("""\b(?:on )?($MON)\.? (\d{1,2})(?:st|nd|rd|th)?\b""")) {
            WhenSpec.MonthDay(monthIndex(it.groupValues[1]), it.groupValues[2].toInt())
        },
        WRule(rx("""\b(?:on )?(\d{1,2})(?:st|nd|rd|th)? ($MON)\b""")) {
            WhenSpec.MonthDay(monthIndex(it.groupValues[2]), it.groupValues[1].toInt())
        },
        WRule(rx("""\b(?:on )?(?:the )?(\d{1,2})(?:st|nd|rd|th)\b""")) { WhenSpec.DayNum(it.groupValues[1].toInt()) }
    )

    private fun extractWhen(s: String): Pair<WhenSpec?, String> {
        for (r in whenRules) {
            val m = r.re.find(s) ?: continue
            return r.make(m) to s.removeRange(m.range)
        }
        return null to s
    }

    // ----- time words -----
    private val periodRe = rx("""\b(?:in the |this |at )?(morning|afternoon|evening|night)\b""")

    private fun applyPeriod(b: TimeSpec.Bare, rest: String): Pair<TimeSpec, String> {
        val m = periodRe.find(rest) ?: return b to rest
        val h24 = Rules.periodHour(b.h, m.groupValues[1].lowercase())
        return TimeSpec.Exact(h24, b.m) to rest.removeRange(m.range)
    }

    private fun extractTime(rest: String, bareAnywhere: Boolean): Pair<TimeSpec, String> {
        rx("""\bnoon\b""").find(rest)?.let { return TimeSpec.Exact(12, 0) to rest.removeRange(it.range) }
        rx("""\bmidnight\b""").find(rest)?.let { return TimeSpec.Exact(0, 0) to rest.removeRange(it.range) }

        rx("""(?:\b(?:at|for)\s+)?\b(half past|quarter past|quarter to)\s+(\d{1,2})(?:\s*([ap])\.?m\b)?""").find(rest)?.let { m ->
            val after = rest.removeRange(m.range)
            val kind = m.groupValues[1].lowercase()
            var h = m.groupValues[2].toInt()
            val mins = when (kind) {
                "half past" -> 30
                "quarter past" -> 15
                else -> 45
            }
            if (kind == "quarter to") h = if (h == 1) 12 else h - 1
            val ap = m.groupValues[3].lowercase()
            if (ap.isNotEmpty()) return TimeSpec.Exact(Rules.to24(h, ap == "p"), mins) to after
            return applyPeriod(TimeSpec.Bare(h, mins), after)
        }

        rx("""(?:\b(?:at|for)\s+)?\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\b""").find(rest)?.let { m ->
            val h = m.groupValues[1].toInt()
            val mins = m.groupValues[2].ifEmpty { "0" }.toInt()
            return TimeSpec.Exact(Rules.to24(h, m.groupValues[3].lowercase() == "p"), mins) to rest.removeRange(m.range)
        }

        rx("""(?:\b(?:at|for)\s+)?\b(\d{1,2}):(\d{2})\b""").find(rest)?.let { m ->
            val h = m.groupValues[1].toInt()
            val mins = m.groupValues[2].toInt()
            val after = rest.removeRange(m.range)
            return when {
                h == 0 || h in 13..23 -> TimeSpec.Exact(h, mins) to after
                h in 1..12 -> applyPeriod(TimeSpec.Bare(h, mins), after)
                else -> TimeSpec.None to after
            }
        }

        val prep = rx("""\b(?:at|for)\s+(\d{1,2})\b(?!\s*(?:minutes?|mins?|hours?|hrs?|seconds?|secs?|days?|:))""")
        val m = prep.find(rest) ?: if (bareAnywhere) rx("""(?<![\d:])\b(\d{1,2})\b(?![:\d])""").find(rest) else null
        if (m != null) {
            val h = m.groupValues[1].toInt()
            val after = rest.removeRange(m.range)
            return when {
                h == 0 || h in 13..23 -> TimeSpec.Exact(h, 0) to after
                h in 1..12 -> applyPeriod(TimeSpec.Bare(h, 0), after)
                else -> TimeSpec.None to after
            }
        }

        periodRe.find(rest)?.let { return TimeSpec.Vague to rest.removeRange(it.range) }
        rx("""\b(?:later|sometime)\b""").find(rest)?.let { return TimeSpec.Vague to rest.removeRange(it.range) }
        return TimeSpec.None to rest
    }

    private fun tonightFix(t: TimeSpec, tonight: Boolean): TimeSpec =
        if (tonight && t is TimeSpec.Bare) TimeSpec.Exact(Rules.to24(t.h, true), t.m) else t

    // ----- durations -----
    fun parseDuration(raw: String, defaultMinutes: Boolean): Int? {
        val t = raw.lowercase()
        if (Regex("""\bhalf an hour\b""").containsMatchIn(t)) return 1800
        if (Regex("""\ban hour and a half\b""").containsMatchIn(t)) return 5400
        var total = 0.0
        var found = false
        for (m in Regex("""(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b""").findAll(t)) {
            val n = m.groupValues[1].toDouble()
            val unit = m.groupValues[2]
            total += n * when {
                unit.startsWith("h") -> 3600.0
                unit.startsWith("m") -> 60.0
                else -> 1.0
            }
            found = true
        }
        if (!found && Regex("""\ban hour\b""").containsMatchIn(t)) return 3600
        if (found) return Math.round(total).toInt().takeIf { it > 0 }
        if (defaultMinutes) {
            Regex("""\b(\d+)\b""").find(t)?.let { return it.groupValues[1].toInt() * 60 }
        }
        return null
    }

    // ----- one drafter per tool -----
    private fun alarmDraft(text: String, t: String, tonight: Boolean): Draft {
        val dur = parseDuration(t, false)
        if (dur != null && Regex("""\b(in|from now)\b""").containsMatchIn(t)) {
            return Draft("set_alarm", time = TimeSpec.Rel(maxOf(1, (dur + 30) / 60)))
        }
        val (w, r1) = extractWhen(text)
        val (time, _) = extractTime(r1, true)
        return Draft("set_alarm", time = tonightFix(time, tonight), whenSpec = w)
    }

    private fun calendarDraft(text: String, tonight: Boolean): Draft {
        val (w, r1) = extractWhen(text)
        val (time, r2) = extractTime(r1, false)
        return Draft("create_calendar_event", title = cleanTitle(r2), time = tonightFix(time, tonight), whenSpec = w)
    }

    private val leadRules = listOf(
        rx("""^(?:please|pls|hey|ok|yo|can you|could you)\b[ ,]*"""),
        rx("""^(?:remind me|reminder|remember|set a reminder|create a reminder)\b(?: to)?[ :,]*"""),
        rx("""^(?:calendar|schedule|set up|add|put|create|new)\b[ :,]*"""),
        rx("""^(?:an?|the)\s+(?:calendar )?(?:event|appointment)\b[ :,]*"""),
        rx("""^(?:event|calendar event)\b[ :,]*"""),
        rx("""^(?:an?|the)\s+"""),
        rx("""^to\s+""")
    )
    private val tailRules = listOf(
        rx("""\s*\b(?:to|on|in|into|for) (?:my|the) calendar\W*$"""),
        rx("""\s*\b(?:on|at|for|in|to|by)\W*$"""),
        rx("""[\s,.:;!?]+$""")
    )

    private fun cleanTitle(s: String): String? {
        var t = s.replace(Regex("""\s+"""), " ").trim()
        var changed = true
        while (changed) {
            changed = false
            for (r in leadRules + tailRules) {
                val n = t.replace(r, "").trim()
                if (n != t) {
                    t = n
                    changed = true
                }
            }
        }
        return t.ifBlank { null }
    }

    private val noteRes = listOf(
        rx("""^(?:please\s+)?(?:make a note that|make a note|add a note|save a note|write a note|take a note|new note|note down|note that|write down|remember that|note)\b[:\s]*(.*)$""")
    )
    private val todoRes = listOf(
        rx("""^(?:please\s+)?add\s+(.+?)\s+to\s+(?:my\s+|the\s+)?(?:to-?do|todo|tasks?)(?:\s+list)?\W*$"""),
        rx("""^(?:please\s+)?put\s+(.+?)\s+on\s+(?:my\s+|the\s+)?(?:to-?do|todo)(?:\s+list)?\W*$"""),
        rx("""^(?:please\s+)?(?:add task|add a task|add a to-?do|new to-?do|to-?do|todo)\b[:\s]*(.*)$""")
    )
    private val textRes = listOf(
        rx("""(?:saying|that says|says)\s+(.+)$"""),
        rx("""^(?:text|message|msg|sms)\s*:\s*(.+)$"""),
        rx("""^(?:text|message|msg|sms)\s+\w+\s*:\s*(.+)$""")
    )

    private fun firstGroup(res: List<Regex>, text: String): String? {
        val s = text.trim()
        for (r in res) {
            val m = r.find(s) ?: continue
            return m.groupValues[1].trim().ifEmpty { null }
        }
        return null
    }

    private val dirRe = rx("""(?:navigate to|directions to|route to|how do i get to|take me to|get me to|i want to go to)\s+(.+)$""")
    private val placeRes = listOf(
        rx("""(?:show(?: me)?|find|open|locate)\s+(.+?)\s+on\s+(?:the\s+)?map"""),
        rx("""where is\s+(.+)$"""),
        rx("""map of\s+(.+)$"""),
        rx("""^locate\s+(.+)$""")
    )
    private val pronouns = setOf("it", "this", "that", "there", "here")

    private fun queryOrNull(q: String): String? {
        val v = q.trim()
        return if (v.isEmpty() || v.lowercase() in pronouns) null else v
    }

    private fun mapDraft(text: String, t: String): Draft {
        val clean = text.trim().trimEnd('.', '!', '?')
        dirRe.find(clean)?.let { return Draft("show_on_map", query = queryOrNull(it.groupValues[1]), mode = "directions") }
        for (r in placeRes) {
            r.find(clean)?.let { return Draft("show_on_map", query = queryOrNull(it.groupValues[1]), mode = "place") }
        }
        val dir = Regex("""navigate|direction|route|take me|get me|how do i get""").containsMatchIn(t)
        return Draft("show_on_map", mode = if (dir) "directions" else "place")
    }
}

// ---------- text shown on the card ----------
object Describe {
    fun title(a: Outcome.Act): String = when (a.tool) {
        "set_alarm" -> "Set alarm"
        "set_timer" -> "Set timer"
        "create_calendar_event" -> "Create calendar event"
        "draft_text" -> "Draft a text"
        "add_note" -> "Add note"
        "add_todo" -> "Add to-do"
        else -> if (a.args["mode"] == "directions") "Get directions" else "Show on map"
    }

    fun details(a: Outcome.Act): List<Pair<String, String>> = when (a.tool) {
        "set_alarm" -> listOf("Time" to prettyTime(a.args.getValue("time")))
        "set_timer" -> listOf("Length" to prettyLength(a.args.getValue("seconds").toInt()))
        "create_calendar_event" -> listOf(
            "Title" to a.args.getValue("title"),
            "Date" to prettyDate(a.args.getValue("date")),
            "Time" to prettyTime(a.args.getValue("time"))
        )
        "draft_text" -> listOf("Message" to a.args.getValue("body"))
        "add_note" -> listOf("Note" to a.args.getValue("text"))
        "add_todo" -> listOf("Task" to a.args.getValue("text"))
        else -> listOf("Place" to a.args.getValue("query"))
    }

    fun prettyTime(v: String): String = LocalTime.parse(v).format(DateTimeFormatter.ofPattern("h:mm a", Locale.US))

    fun prettyDate(v: String): String = LocalDate.parse(v).format(DateTimeFormatter.ofPattern("EEE d MMM yyyy", Locale.US))

    fun prettyLength(s: Int): String {
        val parts = ArrayList<String>()
        if (s / 3600 > 0) parts.add("${s / 3600} h")
        if (s % 3600 / 60 > 0) parts.add("${s % 3600 / 60} min")
        if (s % 60 > 0 || parts.isEmpty()) parts.add("${s % 60} sec")
        return parts.joinToString(" ")
    }
}

// ---------- checks used by the Edit dialog ----------
object Validate {
    fun field(key: String, raw: String): String? {
        val v = raw.trim()
        return when (key) {
            "title", "body", "text", "query" -> when {
                v.isEmpty() -> "Cannot be empty"
                v.length > 200 -> "At most 200 characters"
                else -> null
            }
            "seconds" -> if (v.toIntOrNull()?.let { it in 1..86400 } == true) null else "A whole number of seconds, 1 to 86400"
            "time" -> if (Regex("""([01]\d|2[0-3]):[0-5]\d""").matches(v)) null else "Use HH:MM, like 18:30"
            "date" -> try {
                LocalDate.parse(v)
                null
            } catch (e: Exception) {
                "Use YYYY-MM-DD, like 2026-12-20"
            }
            "mode" -> if (v == "place" || v == "directions") null else "Use place or directions"
            else -> null
        }
    }
}