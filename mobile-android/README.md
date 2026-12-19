# DronCentinela Android (S1)

Esqueleto Android (Kotlin/Gradle) para la app nativa de DronCentinela.

## Estado (S1)
- UI mínima (estado + log).
- Acepta gobernanza y activa dispositivo contra la API (`/api/activate`).
- Guarda token anónimo localmente.
- Envía evento de prueba al backend (`/api/events`) con `source=sim`.
- Solicita permisos: ubicación, Bluetooth scan/connect, notificaciones.

## S2 (siguiente)
- Integrar escaneo OpenDroneID (Bluetooth Legacy / Long Range / Wi-Fi NAN / Beacon) usando código abierto:
  - https://github.com/opendroneid/receiver-android (Apache-2.0)
  - https://github.com/opendroneid/opendroneid-core-c (Apache-2.0)
- Mapear detección RID -> evento backend:
  - `source="sensor"`
  - `evidence="rid_ble" | "rid_wifi_nan" | "rid_wifi_beacon"`
  - `user_lat/lon/accuracy` (con consentimiento)
  - bearing/distancia/altura/velocidad cuando estén disponibles
- Servicio foreground para monitoreo continuo.
- Alertas locales + push nativo (FCM) para modo “alerta sísmica” (gratis; requiere proyecto Firebase gratuito).

## Backend
- Base: `https://droncentinela.zfcxengine.com`
- Activación: `POST /api/activate`
- Eventos: `POST /api/events` (Bearer token)
- Feedback: `POST /api/events/{uid}/feedback`
- Evidencia admin: `GET /api/admin/evidence?key=...`

## Abrir
1. Abrir la carpeta `mobile-android/` en Android Studio (Giraffe+ / Koala+).
2. Dejar que genere/sincronice Gradle wrapper.
3. Ejecutar en dispositivo Android real (Bluetooth/Wi-Fi scanning no es fiable en emulador).

## Nota
Proyecto defensivo. No interfiere drones. Todo el scoring/fusión queda en backend.
