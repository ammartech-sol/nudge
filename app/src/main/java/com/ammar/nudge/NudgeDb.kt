package com.ammar.nudge

import android.content.Context
import androidx.lifecycle.LiveData
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase

@Entity(tableName = "history")
data class HistoryItem(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val createdAt: Long,
    val summary: String
)

@Entity(tableName = "notes")
data class Note(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val createdAt: Long,
    val text: String
)

@Entity(tableName = "todos")
data class Todo(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val createdAt: Long,
    val text: String,
    val done: Boolean = false
)

@Dao
interface HistoryDao {
    @Insert
    fun insert(item: HistoryItem)

    @Query("SELECT * FROM history ORDER BY createdAt DESC")
    fun all(): LiveData<List<HistoryItem>>

    @Query("DELETE FROM history WHERE id = :id")
    fun delete(id: Long)
}

@Dao
interface NoteDao {
    @Insert
    fun insert(item: Note)

    @Query("SELECT * FROM notes ORDER BY createdAt DESC")
    fun all(): LiveData<List<Note>>

    @Query("DELETE FROM notes WHERE id = :id")
    fun delete(id: Long)
}

@Dao
interface TodoDao {
    @Insert
    fun insert(item: Todo)

    @Query("SELECT * FROM todos ORDER BY done ASC, createdAt DESC")
    fun all(): LiveData<List<Todo>>

    @Query("UPDATE todos SET done = :done WHERE id = :id")
    fun setDone(id: Long, done: Boolean)

    @Query("DELETE FROM todos WHERE id = :id")
    fun delete(id: Long)
}

@Database(entities = [HistoryItem::class, Note::class, Todo::class], version = 1, exportSchema = false)
abstract class NudgeDb : RoomDatabase() {
    abstract fun history(): HistoryDao
    abstract fun notes(): NoteDao
    abstract fun todos(): TodoDao

    companion object {
        @Volatile
        private var instance: NudgeDb? = null

        fun get(context: Context): NudgeDb =
            instance ?: synchronized(this) {
                instance ?: Room.databaseBuilder(context.applicationContext, NudgeDb::class.java, "nudge.db")
                    .build()
                    .also { instance = it }
            }
    }
}