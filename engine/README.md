# engine/ (adaptador ZFCX)

Este producto REUSA el motor estocastico ZFCX como modulo versionado, pero mantiene independencia total:
- Sin acceso a la BD de otros productos.
- Sin compartir credenciales ni tenants.
- Contrato de entrada: eventos normalizados {ts, cell, sensor, features, quality}.
- Contrato de salida: {p_threat, level, trend, explain}.

Modulos ZFCX a integrar: Kalman 1D (rafaga), fusion Bayes/log-odds (p-bit), PiezoGraph (propagacion por celdas), SuperfluidPipeline (ingesta), ThermalGovernor (ahorro), Sealed hash (auditoria).
