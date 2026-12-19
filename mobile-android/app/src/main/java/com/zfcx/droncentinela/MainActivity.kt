package com.zfcx.droncentinela

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : AppCompatActivity() {

    private lateinit var api: ApiClient
    private lateinit var statusText: TextView
    private lateinit var logText: TextView

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { result ->
        val granted = result.filterValues { it }.keys
        val denied = result.filterValues { !it }.keys
        appendLog("Permisos concedidos: ${granted.joinToString().ifBlank { "(ninguno)" }}")
        if (denied.isNotEmpty()) appendLog("Permisos pendientes: ${denied.joinToString()}")
        refreshStatus()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        api = ApiClient(this)
        statusText = findViewById(R.id.statusText)
        logText = findViewById(R.id.logText)

        findViewById<Button>(R.id.btnConsent).setOnClickListener { doActivate() }
        findViewById<Button>(R.id.btnPermissions).setOnClickListener { requestNeededPermissions() }
        findViewById<Button>(R.id.btnTestEvent).setOnClickListener { sendTestEvent() }
        findViewById<Button>(R.id.btnScan).setOnClickListener {
            appendLog("S2 pendiente: integrar escaneo OpenDroneID (Bluetooth/Wi-Fi NAN/Beacon).")
            appendLog("Base lista: API + consentimiento + token + evidencia real/sim.")
        }

        appendLog("Dispositivo: ${api.anonId()}")
        refreshStatus()
    }

    private fun refreshStatus() {
        val consent = if (api.hasConsent()) "aceptada" else "pendiente"
        val token = if (!api.token().isNullOrBlank()) "ok" else "no"
        val loc = hasPerm(Manifest.permission.ACCESS_FINE_LOCATION)
        val bt = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) hasPerm(Manifest.permission.BLUETOOTH_SCAN) else true
        val notif = if (Build.VERSION.SDK_INT >= 33) hasPerm(Manifest.permission.POST_NOTIFICATIONS) else true
        statusText.text = "Estado:\n" +
                "• Gobernanza: $consent\n" +
                "• Token: $token\n" +
                "• Ubicación: ${if (loc) "ok" else "pendiente"}\n" +
                "• Bluetooth scan: ${if (bt) "ok" else "pendiente"}\n" +
                "• Notificaciones: ${if (notif) "ok" else "pendiente"}\n" +
                "• API: ${BuildConfig.API_BASE}"
    }

    private fun doActivate() {
        appendLog("Activando gobernanza...")
        lifecycleScope.launch {
            val result = withContext(Dispatchers.IO) { runCatching { api.activateConsent() }.getOrElse { Result.failure(it) } }
            result.onSuccess {
                appendLog("Gobernanza activada. Token guardado.")
            }.onFailure {
                appendLog("Error activando: ${it.message}")
            }
            refreshStatus()
        }
    }

    private fun sendTestEvent() {
        appendLog("Enviando evento de prueba (sim)...")
        lifecycleScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching {
                    api.postEvent(
                        sensor = "rid_sim",
                        confidence = 0.55,
                        note = "evento simulado desde Android S1",
                        source = "sim",
                        evidence = "synthetic",
                        bearing = 120.0,
                        distanceM = 450.0,
                        speedMps = 12.0,
                        altitudeM = 90.0
                    )
                }.getOrElse { Result.failure(it) }
            }
            result.onSuccess { obj ->
                val level = obj.optString("level", "?")
                val targets = obj.optJSONArray("targets")
                val uid = targets?.optJSONObject(0)?.optString("uid", "") ?: ""
                appendLog("Evento OK. level=$level uid=$uid")
            }.onFailure {
                appendLog("Error enviando evento: ${it.message}")
            }
        }
    }

    private fun requestNeededPermissions() {
        val perms = mutableListOf(
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            perms += Manifest.permission.BLUETOOTH_SCAN
            perms += Manifest.permission.BLUETOOTH_CONNECT
        }
        if (Build.VERSION.SDK_INT >= 33) {
            perms += Manifest.permission.POST_NOTIFICATIONS
        }
        val missing = perms.filter { !hasPerm(it) }
        if (missing.isEmpty()) {
            appendLog("Todos los permisos ya concedidos.")
            refreshStatus()
            return
        }
        permissionLauncher.launch(missing.toTypedArray())
    }

    private fun hasPerm(p: String): Boolean =
        ContextCompat.checkSelfPermission(this, p) == PackageManager.PERMISSION_GRANTED

    private fun appendLog(msg: String) {
        val ts = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date())
        logText.text = logText.text.toString() + "[$ts] $msg\n"
    }
}
