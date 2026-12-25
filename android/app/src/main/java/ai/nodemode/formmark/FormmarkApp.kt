package ai.nodemode.formmark

import android.app.Application

class FormmarkApp : Application() {
    val engine: Engine by lazy { Engine(this) }

    override fun onCreate() {
        super.onCreate()
        Files.tidy(this)
    }
}
