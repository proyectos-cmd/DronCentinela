# DronCentinela — Estado / Capitalización (2026-12-18)

## Resumen ejecutivo
Producto defensivo (detección/alerta temprana, sin interferencia) desplegado en:
- **URL:** https://droncentinela.zfcxengine.com
- **Health:** `/health` (db=true, demo=true)
- **Backend:** FastAPI + SQLite (`infra/droncentinela.db`)
- **Túnel:** Cloudflare `core-prod` -> `localhost:8010`

## Cambios capitalizados (esta fase)

### 1) UX gobernanza + segundo plano unificados
- Un solo CTA: **“Aceptar y activar protección + alertas”**.
- Al aceptar: registra consentimiento auditable + activa token + solicita permiso de notificaciones + suscribe push.
- Si el usuario ya tenía push pero no gobernanza, se le muestra aviso suave para completar en 1 paso.
- SW actualizado a `dc-v3` y navegación `network-first` para HTML.

### 2) Evidencia real (Fase A+B)
- Corregido `/api/activate`: persiste `devices` + `consent_audit` en SQLite (antes fallaba silenciosamente).
- `/api/events` exige token real (401 sin token).
- Nuevas columnas en `events`: `uid`, `source`, `evidence`, `geo_target`.
- `source`: `sim | sensor | unknown` (históricos=unknown).
- `geo=1` cuando hay `user_lat/lon` válida (<=40m) y consentimiento de ubicación.
- `cell` solo con consentimiento de geocelda anónima.
- Eventos `source=sensor` no inventan cinemática si faltan datos (marca `incomplete`).
- Tabla `ground_truth` + endpoint `POST /api/events/{uid}/feedback` (`verified|false_positive`).
- Export calibración: `GET /api/admin/evidence?key=...`

### 3) UI
- Etiqueta de estado movida al **domo** (superior derecha, sin marco), alto contraste + barrido/reflejo tipo radar.
- Eventos simulados marcados **SIMULADO**.
- Botones de feedback en eventos reales.
- Geolocalización solo inicia con consentimiento aceptado + `consent_location`.

### 4) Operación / métricas
- Script autoarranque: `infra/start_droncentinela.ps1` (idempotente por puerto 8010).
- Lanzador en Startup usuario: `DronCentinela-API.cmd`.
- `/api/admin/stats` ahora incluye: `consent_activations`, `evidence`, `devices.unique_devices_total`, `total_hits_all_time`, `metrics_note`.
- JS duplicado principal limpiado (bloque duplicado eliminado).

### 5) Android S1 (iniciado)
- Carpeta: `mobile-android/` (Kotlin/Gradle skeleton).
- Flujo: activar gobernanza -> guardar token -> enviar evento (`sim`/`sensor`) a API.
- Pendiente S2: integrar escaneo OpenDroneID (Bluetooth/Wi-Fi NAN/Beacon) y servicio foreground.

## Estado observado (2026-12-18)
- `consent_activations`: 9 (registros; pueden repetirse por mismo dispositivo).
- `push_subs`: 1 activo.
- `devices.unique_devices_total`: 5 (incluye curl de prueba).
- Dispositivo principal activo (CO): `dev-r7iio2...` (push activo).
- `events_total`: 12.
  - 10 históricos `unknown` (sin token).
  - 2 nuevos `sim` con `uid/token_id/celda/evidence`.
- `source=sensor` reales: 0.
- `ground_truth`: 0.

## Brechas pendientes (orden)
1. Primer evento real de campo `source=sensor` (OpenDroneID).
2. S2 Android: integrar receptor OpenDroneID abierto y enviar detecciones reales.
3. Alerta “tipo sismo” 100% garantizada: app nativa + foreground + FCM (gratis).
4. Prueba de campo controlada + etiquetado verified/false_positive.
5. Endurecer arranque como servicio SYSTEM (Startup usuario ya creado) y monitoreo.
6. Deduplicar métricas por `anon_id` en consentimientos (hoy cuenta activaciones).
7. Limpieza técnica restante: normalizar encoding mojibake histórico en HTML, secrets por .env robusto.

## Comandos útiles
```powershell
# health
curl.exe -s https://droncentinela.zfcxengine.com/health

# stats
curl.exe -s "https://droncentinela.zfcxengine.com/api/admin/stats?key=droncentinela-admin-2026"

# evidencia
curl.exe -s "https://droncentinela.zfcxengine.com/api/admin/evidence?key=droncentinela-admin-2026&limit=20"

# push test (admin)
curl.exe -X POST https://droncentinela.zfcxengine.com/api/push/test -H "x-admin-key: droncentinela-admin-2026"
```

## Capitalización adicional (2026-12-19) — i18n PWA
- **i18n propio (ES/EN/PT)** en `backend/app/static/index.html`:
  - Detección pasiva: `navigator.language` al primer ingreso (`es` por defecto; `en`/`pt` según navegador), persistido en `localStorage.dc_lang`.
  - Selector manual **ES/EN/PT** en la barra superior (`#langSel`), junto a CIVIL/TÁCTICO.
  - Diccionario `I18N` + textos gobernanza `GOV_TR` (intro, consentimiento, ARCO/GDPR, derechos, conservación).
  - `setLang()` aplica `data-i18n` (texto) y `data-i18n-html` (párrafos con `<b>`), actualiza `<html lang>`, selector, y re-renderiza estado/alertas si ya hay datos.
  - Voz guía usa `es-CO` / `en-US` / `pt-BR` según idioma activo.
  - Widgets traducidos: píldora de estado, leyenda, simuladores, métricas (dirección/distancia/ETA), overlay de emergencia, panel de gobernanza completo, CTA unificado, feedback y estados push.
- Validación: `node --check` del bloque JS (OK); cambio servido en producción vía túnel (misma URL).
- Nota: los textos de notificaciones push del servidor siguen en español; se pueden localizar en una fase siguiente (el cliente ya tiene idioma persistido).

### i18n PWA — cobertura completa (2026-12-19, revisión)
- Se amplió la traducción a **todo el contenido**, no solo botones:
  - Etiquetas/headers: espacio aéreo, domo, perfil, dirección, distancia, altura/ETA, panel de control, actividad, gobernanza, alertas, alerta en segundo plano, volumen, footer.
  - Instrucciones/notas: modo táctico/civil, uso defensivo, reflexo en rojo, paso único de push, nota de instalación Android.
  - Overlay de emergencia: título, DISTANCIA/ALTURA/LLEGA EN, dirección, cobertura inmediata, instrucciones.
  - Textos dibujados en canvas del perfil (`SIN OBJETIVO ACTIVO`, `ALTITUD`, `PERFIL LATERAL`, `OBJETIVO ACTIVO`, `distancia`, `ref. humana`) ahora pasan por `t()`.
  - `dirLabel()` usa abreviaturas por idioma (ej. `O/NO` ES, `W/NW` EN, `O/NO` PT).
  - Notas de eventos simulados (`zumbido`, `señal RF`, `avistamiento`) se generan ya en el idioma activo y se guardan así en el evento.
  - Textos dinámicos de telemetría y `celda` traducidos por plantillas (`tac_dynamic`).
  - Gobernanza: párrafos completos y checkboxes con `<b>` se sustituyen por `innerHTML` desde `GOV_TR` en los 3 idiomas.
- `LANG` se detecta de `navigator.language` y se persiste en `dc_lang`; `setLang()` aplica `data-i18n` + `data-i18n-html` y re-renderiza estado si ya hay datos.
- Validación: `node --check` OK; auditoría de claves (126 usadas, todas presentes en ES/EN/PT o `GOV_TR`); servicio en producción ya sirve los nuevos atributos.

### Auditoría de alertas auditivas/vibración (2026-12-19)
- **Causa raíz 1 (i18n):** `drawProfile(t, level)` tenía parámetro `t` que hacía sombra a la función global de traducción `t(k)`. Al traducir los textos del canvas se insertaron llamadas `t('canvas_*')` dentro de esa función → `TypeError: t is not a function`. Eso abortaba `render()` justo antes de `showEmergency()` y `maybeAlert()`, por eso el domo cambiaba de color pero no sonaba ni vibraba. Corregido: parámetro renombrado a `tg`.
- **Causa raíz 2 (demo):** los botones de simulación (`0.35`, `0.55`, `0.82`) no cruzaban el umbral de `amarillo` (p≥0.35) con la fusión bayesiana pura desde p=0.02. Ahora, solo para `source=sim`, el backend eleva `p` a `max(p, conf)` (demo explícitamente marcado SIMULADO). Los eventos `sensor` reales mantienen la fusión original sin boost.
- **Endurecimiento:** `playAlert()` ya valida `audioCtx` antes de usar `currentTime` (evita excepción si WebAudio no está disponible).
- **Nuevo botón “Probar sonido / vibración”** en el panel de alertas: emite beeps + vibración inmediatos, traducido a ES/EN/PT, para verificar sin depender del cambio de nivel.
- Verificación en vivo: activación + eventos `sim` devolvieron `amarillo (p=0.35)` y `rojo (p=0.868)`; reset posterior a `verde`. `node --check` OK. Backend reiniciado y `/health` OK.
- Nota: `navigator.vibrate` solo existe en móvil; en escritorio no hay vibración por hardware (no es un fallo de la app).

## Verificación final integral (2026-12-19)
### Cambio solicitado
- Se **eliminó el botón redundante** “Probar sonido / vibración” y sus claves i18n (`test_alerts`, `audio_unavailable`). La verificación auditiva/táctil queda en los botones de simulación existentes, que ahora escalan de nivel en el backend para `source=sim`.

### Pruebas ejecutadas (evidencia)
- `node --check` del JS principal: **OK**.
- Harness JS (VM con DOM simulado):
  - Detección pasiva: `navigator.language=en-US → en`, `pt-BR → pt`, `es-CO → es`.
  - `setLang('en'|'pt'|'es')`: actualiza `<html lang>`, píldora (`HIGH ALERT` / `ALERTA ALTA`), texto de cabecera y párrafos de gobernanza con `<b>` (GOV_TR).
  - `maybeAlert('amarillo')` → 1 vibración; `maybeAlert('rojo')` → 1 vibración.
  - `render(state rojo)` → **ok**, `pill=pill rojo`, mensaje traducido.
  - `dirLabel` por idioma: `N,NE,E,SE,S,SO,O,NO` (ES/PT) y `N,NE,E,SE,S,SW,W,NW` (EN).
  - Beeps: amarillo = 3 osciladores, rojo = 7 osciladores, modo silencio = 0.
- Backend / API público:
  - `/health` → `ok:true, db:true, demo:true`.
  - `/api/admin/stats` → `users_active=29`, `consent_activations=29`, `events_total=22`, `push_subs=1`, `unique_devices_total=8`, hits=3007.
  - `/api/admin/evidence` → `sim=12`, `unknown=10`, `sensor=0`, `labels=0`.
  - `/api/push/vapid` → clave pública OK.
  - `POST /api/push/test` → `sent:1, failed:0` (notificación real entregada a la suscripción activa).
  - Eventos de prueba: `sim 0.35 → amarillo (p=0.35)`, `sim 0.82 → rojo (p=0.868)`; reset posterior a `verde`.
- HTML en producción verificado: `id="langSel"`, `data-i18n="k_airspace"`, `function drawProfile(tg, level)`; **sin** `testAlerts` ni `test_alerts`.

### Conclusión
- Traductor **activo** otra vez: la causa de la “desactivación” fue el mismo `TypeError` de `drawProfile(t, level)` que abortaba el render; al corregirse, `setLang()` vuelve a aplicar idioma sin excepción.
- Alertas auditivas/vibración funcionales y ya no dependen de un botón extra.
- Pendiente estructural (sin cambios): primer evento `source=sensor` real y etiquetado `verified/false_positive`.
