package com.ammar.nudge

import android.app.AlertDialog
import android.os.Bundle
import android.widget.ArrayAdapter
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.concurrent.Executors

class ItemsActivity : AppCompatActivity() {

    companion object {
        const val KIND = "kind"
    }

    private class Row(val label: String, val onTap: (() -> Unit)?, val onDelete: () -> Unit)

    private var rows: List<Row> = emptyList()
    private lateinit var adapter: ArrayAdapter<String>
    private val io = Executors.newSingleThreadExecutor()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_history)

        val db = NudgeDb.get(this)
        val title = findViewById<TextView>(R.id.titleText)
        val subtitle = findViewById<TextView>(R.id.subtitleText)
        val empty = findViewById<TextView>(R.id.emptyText)
        val list = findViewById<ListView>(R.id.historyList)
        adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, mutableListOf<String>())
        list.adapter = adapter
        list.emptyView = empty
        findViewById<MaterialButton>(R.id.backButton).setOnClickListener { finish() }
        list.setOnItemClickListener { _, _, pos, _ -> rows.getOrNull(pos)?.onTap?.invoke() }
        list.setOnItemLongClickListener { _, _, pos, _ ->
            askDelete(pos)
            true
        }

        when (intent.getStringExtra(KIND)) {
            "notes" -> {
                title.text = "Notes"
                subtitle.text = "Press and hold a note to delete it."
                empty.text = "No notes yet"
                db.notes().all().observe(this) { notes ->
                    show(notes.map { n -> Row(n.text, null) { io.execute { db.notes().delete(n.id) } } })
                }
            }
            "todos" -> {
                title.text = "To-dos"
                subtitle.text = "Tap to tick or untick. Press and hold to delete."
                empty.text = "No to-dos yet"
                db.todos().all().observe(this) { todos ->
                    show(todos.map { t ->
                        Row((if (t.done) "\u2713  " else "\u25CB  ") + t.text,
                            { io.execute { db.todos().setDone(t.id, !t.done) } }) {
                            io.execute { db.todos().delete(t.id) }
                        }
                    })
                }
            }
            else -> {
                title.text = "History"
                subtitle.text = "Confirmed actions, newest first. Press and hold to delete one."
                empty.text = "Nothing confirmed yet"
                val fmt = SimpleDateFormat("d MMM HH:mm", Locale.getDefault())
                db.history().all().observe(this) { items ->
                    show(items.map { h ->
                        Row(fmt.format(h.createdAt) + "   " + h.summary, null) { io.execute { db.history().delete(h.id) } }
                    })
                }
            }
        }
    }

    private fun show(newRows: List<Row>) {
        rows = newRows
        adapter.clear()
        adapter.addAll(newRows.map { it.label })
        adapter.notifyDataSetChanged()
    }

    private fun askDelete(pos: Int) {
        val row = rows.getOrNull(pos) ?: return
        AlertDialog.Builder(this)
            .setTitle("Delete this item?")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Delete") { _, _ -> row.onDelete() }
            .show()
    }
}