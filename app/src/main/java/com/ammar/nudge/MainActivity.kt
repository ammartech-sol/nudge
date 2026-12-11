package com.ammar.nudge

import android.app.TimePickerDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.AlarmClock
import android.provider.CalendarContract
import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.textfield.TextInputLayout
import java.util.Calendar

class MainActivity : AppCompatActivity() {

    private lateinit var inputLayout: TextInputLayout
    private lateinit var input: EditText
    private lateinit var card: MaterialCardView
    private lateinit var badge: TextView
    private lateinit var cardTitle: TextView
    private lateinit var cardDetails: TextView
    private lateinit var btnPrimary: MaterialButton
    private lateinit var btnSecondary: MaterialButton
    private lateinit var btnCancel: MaterialButton

    private var lastCommand = ""
    private var pendingAsk: Outcome.Ask? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_NO)
        super.onCreate(savedInstanceState)

        // First launch: no saved profile yet, so go to the profile screen
        val name = getSharedPreferences("profile", MODE_PRIVATE).getString("name", null)
        if (name == null) {
            startActivity(Intent(this, ProfileActivity::class.java))
            finish()
            return
        }

        // Model smoke test is switched off for the demo, turn it back on after the lecture
        // Thread { ModelSmokeTest.run(applicationContext) }.start()

        setContentView(R.layout.activity_main)
        findViewById<TextView>(R.id.greetingText).text = "Hi, $name"

        inputLayout = findViewById(R.id.inputLayout)
        input = findViewById(R.id.commandInput)
        card = findViewById(R.id.resultCard)
        badge = findViewById(R.id.cardBadge)
        cardTitle = findViewById(R.id.cardTitle)
        cardDetails = findViewById(R.id.cardDetails)
        btnPrimary = findViewById(R.id.btnPrimary)
        btnSecondary = findViewById(R.id.btnSecondary)
        btnCancel = findViewById(R.id.btnCancel)

        findViewById<MaterialButton>(R.id.runButton).setOnClickListener { runCommand() }
        findViewById<MaterialButton>(R.id.historyButton).setOnClickListener {
            startActivity(Intent(this, HistoryActivity::class.java))
        }
        input.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_SEND) {
                runCommand()
                true
            } else false
        }

        val box = findViewById<LinearLayout>(R.id.examplesBox)
        val density = resources.displayMetrics.density
        listOf(
            "remind me to call Sam tomorrow at 6",
            "set an alarm",
            "set an alarm at 7 am",
            "timer for 10 minutes",
            "show it on the map",
            "show Lahore on the map",
            "add a note buy milk",
            "book me a flight to Dubai"
        ).forEach { example ->
            val row = TextView(this)
            row.text = "\u2192  $example"
            row.textSize = 15f
            row.setTextColor(0xFF3B5BDB.toInt())
            row.setPadding(0, (10 * density).toInt(), 0, (10 * density).toInt())
            row.setOnClickListener {
                input.setText(example)
                runCommand()
            }
            box.addView(row)
        }
    }

    private fun runCommand() {
        val text = input.text.toString().trim()
        if (text.isEmpty()) {
            input.error = "Type a command first"
            return
        }
        val pending = pendingAsk
        if (pending != null) {
            pendingAsk = null
            inputLayout.hint = "What should I do?"
            input.setText("")
            render(StandInParser.answerText(pending, text))
            return
        }
        lastCommand = text
        render(StandInParser.parse(text))
    }

    private fun render(o: Outcome) {
        card.visibility = View.VISIBLE
        btnPrimary.visibility = View.VISIBLE
        btnSecondary.visibility = View.GONE
        btnCancel.text = "Cancel"
        btnCancel.setOnClickListener { card.visibility = View.GONE }

        when (o) {
            is Outcome.Act -> {
                badge.text = "ACT"
                badge.setTextColor(0xFF2E7D32.toInt())
                cardTitle.text = o.title
                cardDetails.text = o.details.joinToString("\n") { "${it.first}: ${it.second}" }
                btnPrimary.text = "Confirm"
                btnPrimary.setOnClickListener { confirm(o) }
                btnSecondary.visibility = View.VISIBLE
                btnSecondary.text = "Edit"
                btnSecondary.setOnClickListener {
                    card.visibility = View.GONE
                    input.setText(lastCommand)
                    input.setSelection(lastCommand.length)
                    input.requestFocus()
                }
            }
            is Outcome.Ask -> {
                badge.text = "ASK"
                badge.setTextColor(0xFFB26A00.toInt())
                cardTitle.text = o.question
                cardDetails.text = "I need one more detail before I act."
                when (o.field) {
                    AskField.TIME -> {
                        btnPrimary.text = "Pick time"
                        btnPrimary.setOnClickListener {
                            TimePickerDialog(this, { _, h, m ->
                                render(StandInParser.answerTime(o, h, m))
                            }, 9, 0, false).show()
                        }
                    }
                    AskField.AMPM -> {
                        btnPrimary.text = "AM"
                        btnPrimary.setOnClickListener { render(StandInParser.answerAmPm(o, false)) }
                        btnSecondary.visibility = View.VISIBLE
                        btnSecondary.text = "PM"
                        btnSecondary.setOnClickListener { render(StandInParser.answerAmPm(o, true)) }
                    }
                    AskField.TEXT -> {
                        btnPrimary.text = "Answer"
                        btnPrimary.setOnClickListener {
                            pendingAsk = o
                            inputLayout.hint = o.question
                            input.setText("")
                            input.requestFocus()
                        }
                    }
                }
            }
            is Outcome.Decline -> {
                badge.text = "DECLINE"
                badge.setTextColor(0xFFB3261E.toInt())
                cardTitle.text = o.reason
                cardDetails.text = "I can: set an alarm or timer, create a calendar event, " +
                        "draft a text, add a note or to-do, show a place on the map."
                btnPrimary.visibility = View.GONE
                btnCancel.text = "OK"
            }
        }
    }

    private fun confirm(a: Outcome.Act) {
        try {
            when (a.tool) {
                "set_alarm" -> {
                    val (h, m) = a.args.getValue("time").split(":").map { it.toInt() }
                    startActivity(
                        Intent(AlarmClock.ACTION_SET_ALARM)
                            .putExtra(AlarmClock.EXTRA_HOUR, h)
                            .putExtra(AlarmClock.EXTRA_MINUTES, m)
                            .putExtra(AlarmClock.EXTRA_MESSAGE, "Nudge alarm")
                    )
                }
                "set_timer" -> startActivity(
                    Intent(AlarmClock.ACTION_SET_TIMER)
                        .putExtra(AlarmClock.EXTRA_LENGTH, a.args.getValue("seconds").toInt())
                        .putExtra(AlarmClock.EXTRA_MESSAGE, "Nudge timer")
                )
                "show_map" -> startActivity(
                    Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(a.args.getValue("query"))))
                )
                "create_calendar_event" -> startActivity(calendarIntent(a))
                "draft_text" -> startActivity(
                    Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:"))
                        .putExtra("sms_body", a.args.getValue("body"))
                )
                else -> Toast.makeText(this, "Saved (Room storage comes later)", Toast.LENGTH_SHORT).show()
            }
            HistoryStore.add(a.title + ": " + a.details.joinToString(", ") { it.second })
            card.visibility = View.GONE
            input.setText("")
        } catch (e: ActivityNotFoundException) {
            Toast.makeText(this, "No app on this phone can do that", Toast.LENGTH_LONG).show()
        } catch (e: SecurityException) {
            Toast.makeText(this, "Permission missing: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun calendarIntent(a: Outcome.Act): Intent {
        val (h, m) = a.args.getValue("time").split(":").map { it.toInt() }
        val cal = Calendar.getInstance()
        cal.set(Calendar.HOUR_OF_DAY, h)
        cal.set(Calendar.MINUTE, m)
        cal.set(Calendar.SECOND, 0)
        cal.set(Calendar.MILLISECOND, 0)
        val day = a.args["day"]
        if (day == "tomorrow" || (day == null && cal.timeInMillis < System.currentTimeMillis())) {
            cal.add(Calendar.DAY_OF_YEAR, 1)
        }
        return Intent(Intent.ACTION_INSERT)
            .setData(CalendarContract.Events.CONTENT_URI)
            .putExtra(CalendarContract.Events.TITLE, a.args.getValue("title"))
            .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, cal.timeInMillis)
    }
}