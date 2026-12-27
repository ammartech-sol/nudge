package com.ammar.nudge

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.MutableLiveData
import java.time.LocalDate
import java.time.LocalDateTime
import java.util.concurrent.Executors

class MainViewModel(app: Application) : AndroidViewModel(app) {
    val outcome = MutableLiveData<Outcome?>(null)
    val hint = MutableLiveData("What should I do?")

    private var lastCommand = ""
    private var waitingFor: Outcome.Ask? = null
    private val db = NudgeDb.get(app)
    private val io = Executors.newSingleThreadExecutor()

    fun lastText(): String = lastCommand

    fun isWaiting(): Boolean = waitingFor != null

    fun submit(text: String) {
        val waiting = waitingFor
        if (waiting != null) {
            waitingFor = null
            hint.value = "What should I do?"
            outcome.value = StandInParser.answerText(waiting, text, LocalDateTime.now())
        } else {
            lastCommand = text
            outcome.value = StandInParser.parse(text, LocalDateTime.now())
        }
    }

    fun waitForTypedAnswer(ask: Outcome.Ask) {
        waitingFor = ask
        hint.value = ask.question
    }

    fun answerAmPm(ask: Outcome.Ask, pm: Boolean) {
        outcome.value = StandInParser.answerAmPm(ask, pm, LocalDateTime.now())
    }

    fun answerTime(ask: Outcome.Ask, h: Int, m: Int) {
        outcome.value = StandInParser.answerTime(ask, h, m, LocalDateTime.now())
    }

    fun answerDate(ask: Outcome.Ask, date: LocalDate) {
        outcome.value = StandInParser.answerDate(ask, date, LocalDateTime.now())
    }

    fun clear() {
        outcome.value = null
        waitingFor = null
        hint.value = "What should I do?"
    }

    fun record(a: Outcome.Act) {
        val summary = Describe.title(a) + ": " + Describe.details(a).joinToString(", ") { it.second }
        val now = System.currentTimeMillis()
        io.execute {
            db.history().insert(HistoryItem(createdAt = now, summary = summary))
            when (a.tool) {
                "add_note" -> db.notes().insert(Note(createdAt = now, text = a.args.getValue("text")))
                "add_todo" -> db.todos().insert(Todo(createdAt = now, text = a.args.getValue("text")))
                else -> Unit
            }
        }
    }
}