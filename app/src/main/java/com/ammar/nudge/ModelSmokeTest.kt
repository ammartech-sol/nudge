package com.ammar.nudge

import android.content.Context
import android.util.Log
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import java.io.File

object ModelSmokeTest {
    private const val TAG = "NudgeModelTest"

    fun run(context: Context) {
        val modelFile = File(context.getExternalFilesDir(null), "model.litertlm")
        if (!modelFile.exists()) {
            Log.e(TAG, "Model not found at ${modelFile.absolutePath}")
            return
        }
        val config = EngineConfig(
            modelPath = modelFile.absolutePath,
            backend = Backend.CPU(),
            cacheDir = context.cacheDir.path
        )
        val start = System.nanoTime()
        Engine(config).use { engine ->
            engine.initialize()
            Log.i(TAG, "Loaded in ${(System.nanoTime() - start) / 1_000_000} ms")
            engine.createConversation().use { conversation ->
                val t = System.nanoTime()
                val reply = conversation.sendMessage("Turn on the flashlight")
                Log.i(TAG, "Replied in ${(System.nanoTime() - t) / 1_000_000} ms: $reply")
                engine.createConversation().use { conversation ->
                    val t = System.nanoTime()
                    val reply = conversation.sendMessage("Turn on the flashlight")
                    Log.i(TAG, "Replied in ${(System.nanoTime() - t) / 1_000_000} ms: $reply")
                    Thread.sleep(30_000) // keep the model loaded so memory can be measured
                }
            }
        }
    }
}