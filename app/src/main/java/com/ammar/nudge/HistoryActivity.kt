package com.ammar.nudge

import android.os.Bundle
import android.widget.ArrayAdapter
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object HistoryStore {
    val items = mutableListOf<String>()

    fun add(entry: String) {
        val time = SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date())
        items.add(0, "$time   $entry")
    }
}

class HistoryActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_history)
        val list = findViewById<ListView>(R.id.historyList)
        list.emptyView = findViewById<TextView>(R.id.emptyText)
        list.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, HistoryStore.items)
        findViewById<MaterialButton>(R.id.backButton).setOnClickListener { finish() }
    }
}