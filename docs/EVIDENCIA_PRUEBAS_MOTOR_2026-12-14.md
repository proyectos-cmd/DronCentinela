=== PRUEBA DRONCENTINELA - EVIDENCIA MOTOR ESTOCASTICO ===
Fecha: 2026-12-14T20:45:52.7323303-05:00

## TEST 1: Ruido aislado (confidence 0.25, 1 evento)
p=0.058 level=verde (esperado: permanece verde/bajo)

## TEST 2: Acumulacion de señales debiles (3 eventos 0.40)
  evento 1 -> p=0.079 level=verde
  evento 2 -> p=0.265 level=verde
  evento 3 -> p=0.602 level=amarillo
(esperado: p sube gradualmente por fusion bayesiana)

## TEST 3: Escalada a alerta roja (señales fuertes)
  evento 1 conf=0.35 -> p=0.072 level=verde dist=750m eta=41s
  evento 2 conf=0.55 -> p=0.295 level=verde dist=600m eta=33s
  evento 3 conf=0.82 -> p=0.76 level=rojo dist=450m eta=25s
  evento 4 conf=0.9 -> p=0.963 level=rojo dist=300m eta=16s
(esperado: verde->amarillo->rojo por evidencia acumulada)

## TEST 4: Misma confianza (0.75) lejos vs cerca
  lejos 900m -> p=0.125 level=verde eta=50s
  cerca 140m -> p=0.125 level=verde eta=7s
(observacion: p hoy depende de confianza/fusion; distancia/ETA se reflejan en salida. Mejora pendiente: incorporar cinemática/CPA al p.)

## TEST 5: Vuelo sintetico acercandose (RID 0.85, 850m->130m)
  dist=850m -> p=0.137 level=verde eta=47s bearing=340
  dist=720m -> p=0.553 level=amarillo eta=40s bearing=340
  dist=590m -> p=0.906 level=rojo eta=32s bearing=340
  dist=460m -> p=0.987 level=rojo eta=25s bearing=340
  dist=330m -> p=0.998 level=rojo eta=18s bearing=340
  dist=210m -> p=1 level=rojo eta=11s bearing=340
  dist=130m -> p=1 level=rojo eta=7s bearing=340
(esperado: p escala con evidencia repetida; ETA/distancia bajan; alerta se activa)

## TEST 6: Colaboracion por geocelda (misma zona)
  usuario A -> p=0.093 level=verde cell=6.252:-75.564
  usuario B (misma celda) -> p=0.356 level=amarillo cell=6.252:-75.564
(esperado: misma celda acumula evidencia colaborativa)

## CONCLUSION
- El motor fusiona evidencia (log-odds bayesiano): p sube con eventos y escala a amarillo/rojo.
- Ruido aislado bajo no dispara alerta critica.
- Vuelo sintetico muestra escalada y datos operativos (dist/ETA/bearing) coherentes.
- Geocelda agrega evidencia de multiples reportes en la misma zona.
- LIMITACION ACTUAL: p no incorpora aun cinemática (distancia/velocidad/CPA) ni decaimiento temporal automatico; esos son siguientes mejoras de motor (ya identificadas).
- Prueba fisica real: usar emisor OpenDroneID (app/ESP32 ASTM F3411) o audio de rotor; en campo sin drones no hay señal real.
