package com.ammar.nudge

import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton
import java.io.File
import java.util.concurrent.Executors

class SettingsActivity : AppCompatActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)
        findViewById<TextView>(R.id.modelText).text =
            "FunctionGemma 270M test export (not used by the app yet).\nParser in use: rule-based stand-in."
        findViewById<TextView>(R.id.storageText).text = storageSummary()
        findViewById<MaterialButton>(R.id.deleteButton).setOnClickListener { confirmDelete() }
        findViewById<MaterialButton>(R.id.backButton).setOnClickListener { finish() }
    }

    private fun storageSummary(): String {
        val model = File(getExternalFilesDir(null), "model.litertlm")
        val modelText = if (model.exists()) "%.0f MB".format(model.length() / 1_048_576.0) else "not on this phone yet"
        val dbBytes = databaseList().filter { it.startsWith("nudge.db") }.sumOf { getDatabasePath(it).length() }
        return "Model file: $modelText\nDatabase: ${"%.1f".format(dbBytes / 1024.0)} KB"
    }

    private fun confirmDelete() {
        AlertDialog.Builder(this)
            .setTitle("Delete my data?")
            .setMessage("This removes your history, notes, to-dos and profile from this phone.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Delete") { _, _ ->
                Executors.newSingleThreadExecutor().execute {
                    NudgeDb.get(this).clearAllTables()
                    getSharedPreferences("profile", MODE_PRIVATE).edit().clear().apply()
                    runOnUiThread {
                        startActivity(
                            Intent(this, MainActivity::class.java)
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
                        )
                    }
                }
            }
            .show()
    }
}