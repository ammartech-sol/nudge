package com.ammar.nudge

import android.app.AlertDialog
import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.content.ActivityNotFoundException
import android.content.DialogInterface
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
import androidx.lifecycle.ViewModelProvider
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.textfield.TextInputLayout
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId

class MainActivity : AppCompatActivity() {

    private lateinit var vm: MainViewModel
    private lateinit var inputLayout: TextInputLayout
    private lateinit var input: EditText
    private lateinit var card: MaterialCardView
    private lateinit var badge: TextView
    private lateinit var cardTitle: TextView
    private lateinit var cardDetails: TextView
    private lateinit var btnPrimary: MaterialButton
    private lateinit var btnSecondary: MaterialButton
    private lateinit var btnCancel: MaterialButton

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

        // Model smoke test is switched off for the demo, turn it back on to test the model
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

        vm = ViewModelProvider(this)[MainViewModel::class.java]
        vm.outcome.observe(this) { render(it) }
        vm.hint.observe(this) { inputLayout.hint = it }

        findViewById<MaterialButton>(R.id.runButton).setOnClickListener { runCommand() }
        findViewById<MaterialButton>(R.id.historyButton).setOnClickListener { openList("history") }
        findViewById<MaterialButton>(R.id.notesButton).setOnClickListener { openList("notes") }
        findViewById<MaterialButton>(R.id.todosButton).setOnClickListener { openList("todos") }
        findViewById<MaterialButton>(R.id.settingsButton).setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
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
            "wake me in 30 minutes",
            "timer for 10 minutes",
            "schedule dentist next friday at 4 pm",
            "take me to Lahore Fort",
            "add a note buy milk",
            "add call mom to my to-do list",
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

    private fun openList(kind: String) {
        startActivity(Intent(this, ItemsActivity::class.java).putExtra(ItemsActivity.KIND, kind))
    }

    private fun runCommand() {
        val text = input.text.toString().trim()
        if (text.isEmpty()) {
            input.error = "Type a command first"
            return
        }
        val answering = vm.isWaiting()
        vm.submit(text)
        if (answering) input.setText("")
    }

    private fun render(o: Outcome?) {
        if (o == null) {
            card.visibility = View.GONE
            return
        }
        card.visibility = View.VISIBLE
        btnPrimary.visibility = View.VISIBLE
        btnSecondary.visibility = View.GONE
        btnCancel.text = "Cancel"
        btnCancel.setOnClickListener { vm.clear() }
        when (o) {
            is Outcome.Act -> renderAct(o)
            is Outcome.Ask -> renderAsk(o)
            is Outcome.Decline -> renderDecline(o)
        }
    }

    private fun renderAct(o: Outcome.Act) {
        badge.text = "ACT"
        badge.setTextColor(0xFF2E7D32.toInt())
        cardTitle.text = Describe.title(o)
        cardDetails.text = Describe.details(o).joinToString("\n") { "${it.first}: ${it.second}" }
        btnPrimary.text = "Confirm"
        btnPrimary.setOnClickListener { confirm(o) }
        btnSecondary.visibility = View.VISIBLE
        btnSecondary.text = "Edit"
        btnSecondary.setOnClickListener { showEditDialog(o) }
    }

    private fun renderAsk(o: Outcome.Ask) {
        badge.text = "ASK"
        badge.setTextColor(0xFFB26A00.toInt())
        cardTitle.text = o.question
        cardDetails.text = "I need one more detail before I act."
        when (o.field) {
            "time" -> {
                btnPrimary.text = "Pick time"
                btnPrimary.setOnClickListener {
                    TimePickerDialog(this, { _, h, m -> vm.answerTime(o, h, m) }, 9, 0, false).show()
                }
            }
            "ampm" -> {
                btnPrimary.text = "AM"
                btnPrimary.setOnClickListener { vm.answerAmPm(o, false) }
                btnSecondary.visibility = View.VISIBLE
                btnSecondary.text = "PM"
                btnSecondary.setOnClickListener { vm.answerAmPm(o, true) }
            }
            "date" -> {
                btnPrimary.text = "Pick date"
                btnPrimary.setOnClickListener {
                    val d = LocalDate.now().plusDays(1)
                    DatePickerDialog(this, { _, y, mo, day -> vm.answerDate(o, LocalDate.of(y, mo + 1, day)) },
                        d.year, d.monthValue - 1, d.dayOfMonth).show()
                }
            }
            else -> {
                btnPrimary.text = "Answer"
                btnPrimary.setOnClickListener {
                    vm.waitForTypedAnswer(o)
                    input.setText("")
                    input.requestFocus()
                }
            }
        }
    }

    private fun renderDecline(o: Outcome.Decline) {
        badge.text = "DECLINE"
        badge.setTextColor(0xFFB3261E.toInt())
        cardTitle.text = o.message
        cardDetails.text = "I can: set an alarm or timer, create a calendar event, " +
                "draft a text, add a note or to-do, show a place on the map."
        btnPrimary.visibility = View.GONE
        btnCancel.text = "OK"
    }

    // ----- Edit with validation -----
    private fun showEditDialog(a: Outcome.Act) {
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(48, 24, 48, 0)
        val fields = LinkedHashMap<String, EditText>()
        for ((key, value) in a.args) {
            val label = TextView(this)
            label.text = when (key) {
                "time" -> "time (HH:MM, 24-hour)"
                "date" -> "date (YYYY-MM-DD)"
                "seconds" -> "seconds"
                "mode" -> "mode (place or directions)"
                else -> key
            }
            label.textSize = 12f
            val edit = EditText(this)
            edit.setText(value)
            edit.setSingleLine(true)
            box.addView(label)
            box.addView(edit)
            fields[key] = edit
        }
        val dialog = AlertDialog.Builder(this)
            .setTitle("Edit")
            .setView(box)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Save", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener {
                var ok = true
                val newArgs = LinkedHashMap<String, String>()
                for ((key, edit) in fields) {
                    val error = Validate.field(key, edit.text.toString())
                    if (error != null) {
                        edit.error = error
                        ok = false
                    } else {
                        newArgs[key] = edit.text.toString().trim()
                    }
                }
                if (ok) {
                    dialog.dismiss()
                    vm.outcome.value = a.copy(args = newArgs)
                }
            }
        }
        dialog.show()
    }

    // ----- Confirm: hand the action to the phone -----
    private fun confirm(a: Outcome.Act) {
        val intent = intentFor(a)
        if (intent != null) {
            if (intent.resolveActivity(packageManager) == null) {
                Toast.makeText(this, "No app on this phone can do that", Toast.LENGTH_LONG).show()
                return
            }
            try {
                startActivity(intent)
            } catch (e: ActivityNotFoundException) {
                Toast.makeText(this, "No app on this phone can do that", Toast.LENGTH_LONG).show()
                return
            } catch (e: SecurityException) {
                Toast.makeText(this, "Permission missing: ${e.message}", Toast.LENGTH_LONG).show()
                return
            }
        } else {
            Toast.makeText(this, if (a.tool == "add_note") "Note saved" else "To-do saved", Toast.LENGTH_SHORT).show()
        }
        vm.record(a)
        vm.clear()
        input.setText("")
    }

    private fun intentFor(a: Outcome.Act): Intent? = when (a.tool) {
        "set_alarm" -> {
            val (h, m) = a.args.getValue("time").split(":").map { it.toInt() }
            Intent(AlarmClock.ACTION_SET_ALARM)
                .putExtra(AlarmClock.EXTRA_HOUR, h)
                .putExtra(AlarmClock.EXTRA_MINUTES, m)
                .putExtra(AlarmClock.EXTRA_MESSAGE, "Nudge alarm")
        }
        "set_timer" -> Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, a.args.getValue("seconds").toInt())
            .putExtra(AlarmClock.EXTRA_MESSAGE, "Nudge timer")
        "show_on_map" -> {
            val q = Uri.encode(a.args.getValue("query"))
            if (a.args["mode"] == "directions") {
                Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/maps/dir/?api=1&destination=$q"))
            } else {
                Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=$q"))
            }
        }
        "create_calendar_event" -> calendarIntent(a)
        "draft_text" -> Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:"))
            .putExtra("sms_body", a.args.getValue("body"))
        else -> null   // note and to-do are saved in Room by the ViewModel
    }

    private fun calendarIntent(a: Outcome.Act): Intent {
        val date = LocalDate.parse(a.args.getValue("date"))
        val (h, m) = a.args.getValue("time").split(":").map { it.toInt() }
        val start = LocalDateTime.of(date, LocalTime.of(h, m))
            .atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        return Intent(Intent.ACTION_INSERT)
            .setData(CalendarContract.Events.CONTENT_URI)
            .putExtra(CalendarContract.Events.TITLE, a.args.getValue("title"))
            .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, start)
            .putExtra(CalendarContract.EXTRA_EVENT_END_TIME, start + 60 * 60 * 1000L)
    }
}