# DronCentinela
Producto independiente (vendible) de alerta temprana aerea tipo "alarma sismica".
Linea: ZFCX DronCentinela (zfcxengine.com). Codigo y operacion separados.

## Estructura
- mobile-android/   App Android (Kotlin). PoC S1: receptor RID (OpenDroneID BLE/Wi-Fi NAN/Beacon).
- backend/          API propia (FastAPI) + motor de fusion + geocerca + push.
- engine/           Adaptador al motor estocastico ZFCX (reuso como libreria/modulo, sin acoplar datos).
- infra/            docker-compose, .env.example, despliegue.
- docs/             Especificacion y arquitectura.
- legal/            Plantillas de consentimiento/gobernanza.

## Principios de independencia
- Base de datos propia (Postgres/PostGIS) y cuentas de clientes propias.
- Sin compartir tablas/credenciales con otros productos (Lapsus, etc.).
- El motor ZFCX se consume como modulo versionado; este producto mantiene su propio schema y dominio.
- Despliegue y dominio propios (ej. app.droncentinela.com / api.droncentinela.com, bajo zfcxengine.com).

## Estado
S0: estructura creada. Siguiente: S1 PoC receptor RID Android.
