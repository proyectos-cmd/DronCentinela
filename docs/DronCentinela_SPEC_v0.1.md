# DronCentinela (by ZFCX Engine) - Especificacion MVP v0.1

## Nombre
- Producto: **DronCentinela** (recomendado)
- Variantes: Dron Centinela, DroneCentinela, AeroCentinela
- Linea: ZFCX Centinela / zfcxengine.com

## Proposito (defensivo)
Alerta temprana tipo "alarma sismica" para presencia de drones potencialmente peligrosos.
El usuario instala, autoriza permisos una vez y recibe alerta automatica solo cuando hay riesgo cercano.
No interfiere senales ni toma control de dispositivos; solo detecta, fusiona evidencia y alerta.

## Principios
- Cero friccion: sin operacion manual.
- Automatico y silencioso; alerta solo cuando importa.
- Adaptativo: funciona rural/urbano; cooperativo (RID) y no cooperativo (sin RID).
- Fisicas reales + estocastica: modelos de propagacion + probabilidad de amenaza/confianza.
- Privacidad y blindaje legal: consentimiento explicito, minimo dato, auditoria.

## Panel de Gobernanza (una sola vez)
Permisos opt-in: ubicacion, Bluetooth/Wi-Fi scan (RID), microfono (acustica), notificaciones.
Opciones: modo ahorro, aportar a red comunitaria (anonimo), pausar, borrar datos.
Aviso: sistema de alerta temprana; no garantiza deteccion/proteccion; no realiza interferencia.

## Arquitectura MVP
- App movil (Android primero): escaneo RID (BLE/Wi-Fi NAN/Beacon, ASTM F3411 OpenDroneID), features acusticas on-device, boton "estoy a salvo / falsa alarma", geocerca.
- Nodos opcionales: ESP32+mic / SDR (868/915/2.4/5.8 GHz) para no cooperativos.
- Backend: ingesta de eventos, motor de fusion estocastica, geoceldas (H3), dedupe, push.
- Motor ZFCX (reuso): p-bit/Ising (fusion creencia), Kalman 1D (rafagas), PiezoGraph (propagacion por celdas), SuperfluidPipeline (ingesta/back-pressure), ThermalGovernor (ahorro), Sealed/hash (auditoria), snapshots PG.

## Senales (modelo de observacion)
- RID (cooperativo): decodificacion OpenDroneID, RSSI->rango (log-distance), validez.
- Acustica (no cooperativo): FFT/STFT, armonicos rotor, MFCC, SNR, atenuacion/distancia.
- Reporte ciudadano: geolocalizado, con confianza.
- RF nodo (opcional): deteccion energia/enlaces conocidos (sin decodificar contenido).

## Motor de decision (estocastico)
Estado por celda: P(amenaza | evidencia), nivel {verde,amarillo,rojo}, tendencia.
Fusion log-odds/Bayes; decaimiento temporal; filtro anti-parpadeo; CUSUM/HMM para cambio.
Salida: alerta con confianza y radio, nunca certeza absoluta.

## UI (estilo Lapsus: simple, rojo)
Pantalla unica: semaforo grande (verde/amarillo/rojo), "ultima senal hace X min", radio.
Boton unico: "Estoy a salvo / Falsa alarma". Panel gobernanza separado.

## KPIs
- Tasa deteccion en piloto controlado (RID y acustico)
- Falsas alarmas por hora/usuario
- Latencia evento->alerta
- Consumo bateria %/hora
- Cobertura por celda

## Backlog inicial (sprints)
S1: PoC receptor RID Android (fork OpenDroneID receiver) + mapa local + log eventos.
S2: modulo acustico on-device (energia+armonicos+Kalman) + calibracion ruido urbano/rural.
S3: backend FastAPI + geocelda H3 + fusion log-odds + push geocercado.
S4: panel gobernanza + modo ahorro + auditoria sellada.
S5: piloto de campo controlado (solo alerta), metricas y ajuste de umbrales.

## Riesgos y limites (declarados)
- Drones no cooperativos pueden no emitir RID; deteccion no garantizada.
- Acustica sensible a ruido/viento; requiere fusion multi-senal.
- Legal: solo deteccion/alerta. Sin jamming, sin takeover, sin interferencia.
