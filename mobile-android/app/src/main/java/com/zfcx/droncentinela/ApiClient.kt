package com.zfcx.droncentinela

import android.content.Context
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit

class ApiClient(private val context: Context) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()

    private val prefs = context.getSharedPreferences("dc_prefs", Context.MODE_PRIVATE)
    private val jsonType = "application/json; charset=utf-8".toMediaType()

    fun anonId(): String {
        val existing = prefs.getString("anon_id", null)
        if (!existing.isNullOrBlank()) return existing
        val created = "dev-" + UUID.randomUUID().toString().replace("-", "").take(16)
        prefs.edit().putString("anon_id", created).apply()
        return created
    }

    fun token(): String? = prefs.getString("token", null)

    fun setToken(token: String) {
        prefs.edit().putString("token", token).apply()
    }

    fun hasConsent(): Boolean = prefs.getBoolean("consent_accepted", false)

    fun setConsentAccepted(v: Boolean) {
        prefs.edit().putBoolean("consent_accepted", v).apply()
    }

    fun activateConsent(): Result<String> {
        val body = JSONObject().apply {
            put("consent", true)
            put("device_name", "android-s1")
            put("consent_version", "v2-2026-12-17-android")
            put("consent_location", true)
            put("consent_anonymous_cell", true)
            put("consent_audio", false)
        }
        val req = Request.Builder()
            .url("${BuildConfig.API_BASE}/api/activate")
            .post(body.toString().toRequestBody(jsonType))
            .header("X-DC-Device", anonId())
            .build()
        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) return Result.failure(IllegalStateException("HTTP ${resp.code}: $text"))
            val obj = JSONObject(text)
            val token = obj.optString("token", "")
            if (token.isBlank()) return Result.failure(IllegalStateException("Sin token: $text"))
            setToken(token)
            setConsentAccepted(true)
            return Result.success(token)
        }
    }

    fun postEvent(
        sensor: String,
        confidence: Double,
        note: String,
        source: String = "sim",
        evidence: String = "synthetic",
        lat: Double? = null,
        lon: Double? = null,
        accuracyM: Double? = null,
        bearing: Double? = null,
        distanceM: Double? = null,
        speedMps: Double? = null,
        altitudeM: Double? = null
    ): Result<JSONObject> {
        val tok = token() ?: return Result.failure(IllegalStateException("No hay token. Activa gobernanza primero."))
        val body = JSONObject().apply {
            put("sensor", sensor)
            put("confidence", confidence)
            put("note", note)
            put("source", source)
            put("evidence", evidence)
            if (bearing != null) put("bearing", bearing)
            if (distanceM != null) put("distance_m", distanceM)
            if (speedMps != null) put("speed_mps", speedMps)
            if (altitudeM != null) put("altitude_m", altitudeM)
            if (lat != null) put("user_lat", lat)
            if (lon != null) put("user_lon", lon)
            if (accuracyM != null) put("user_accuracy_m", accuracyM)
        }
        val req = Request.Builder()
            .url("${BuildConfig.API_BASE}/api/events")
            .post(body.toString().toRequestBody(jsonType))
            .header("Authorization", "Bearer $tok")
            .header("X-DC-Device", anonId())
            .build()
        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) return Result.failure(IllegalStateException("HTTP ${resp.code}: $text"))
            return Result.success(JSONObject(text))
        }
    }
}
