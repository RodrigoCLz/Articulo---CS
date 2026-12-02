# Reanálisis local del oráculo chi-cuadrado

Este reanálisis es **post hoc**. Conserva `episodios.csv` y `analisis/resultados_h3.json` como datos históricos; los resultados corregidos usan el sufijo `_replay` y no sustituyen automáticamente las referencias del manuscrito.

## Procedencia y reproducción

- Veredictos: `resultados/experimento/episodios_replay_veredictos.csv`, copia de `/tmp/replay-chi2/episodios_replay.csv` (SHA-256 original `09bda33107a00dbd3fdb1c1213373a622923afd1d5219a454f701df394c7eeff0572`). Columnas: `viejo` (veredicto histórico), `nuevo` (veredicto bruto del oráculo corregido, que puede ser 1 en un truncado) y `nuevo_final` (veredicto que cuenta, con los cuatro truncados en 0). Usa `nuevo_final`; `reanalizar_oraculo` aplica la misma regla. Al añadir `nuevo_final` el SHA-256 del archivo cambió a `01e47ee36d2728f7edd20eb9a6ba3aec51c36dcd268831761b406cea1591c7f0`.
- H3 recalculado con el oráculo corregido: `analisis/resultados_h3_replay.json`, copia de `/tmp/replay-chi2/h3_replay.json` (SHA-256 `eea998c027cc3a50add3433da6a37118d0ebb83c53679ff29f91e98d2cbfacc0`).
- El CSV bruto de veredictos reevalúa también los episodios truncados, algo que **no hacía el experimento**. `analisis/reanalizar_oraculo.py` conserva como no resueltos los cuatro truncados antes de calcular cualquier tasa; tres aprobaciones del replay bruto quedan descartadas.
- Semillas: bootstrap confirmatorio `20261121`, métricas complementarias `20261122`, figuras `20261123`; 10 000 remuestreos. Entorno verificado: Python 3.12, NumPy 2.5.4, Matplotlib 3.11.2, pandas 3.1.1 y statsmodels 0.15.0. El ajuste mixto usa la semilla NumPy `20261121`.

Desde la raíz de este repositorio, con las dependencias de `requirements.lock.txt` instaladas:

```bash
SOURCE_DATE_EPOCH=0 OPENBLAS_NUM_THREADS=1 python -m analisis.reanalizar_oraculo \
  --replay resultados/experimento/episodios_replay_veredictos.csv \
  --h3 analisis/resultados_h3_replay.json \
  --output /tmp/replay-oraculo-verificado
```

El comando genera el CSV completo, los análisis confirmatorio, complementario, exploratorio y de sensibilidad, las cuatro figuras y las cuatro tablas en el directorio temporal. `SOURCE_DATE_EPOCH=0` fija la fecha interna de los PDF para que sus bytes sean reproducibles. El script escribe nombres sin sufijo. Los archivos del repositorio son esas salidas renombradas con `_replay`: `analisis.md` → `analisis_replay.md`, `exploratorio_categorias.md` → `exploratorio_categorias_replay.md`, `sensibilidad.md` → `sensibilidad_replay.md`, `episodios.csv` → `episodios_replay.csv`, `resultados_experimento.json` → `analisis/resultados_experimento_replay.json`, `resultados_h3.json` → `analisis/resultados_h3_replay.json`, y las figuras y tablas `*.pdf`/`*.tex` con el mismo nombre más `_replay`. `h3_replay.md` lo genera `analisis/h3_mutantes.py` con el JSON de replay, no `reanalizar_oraculo`. Comparación byte a byte con la salida regenerada: CSV de episodios, JSON de análisis, JSON de H3, tablas y markdown idénticos; las cuatro figuras, idénticas en píxeles.

## Resultados verificados

| Medida | Reanálisis |
|---|---:|
| pass@1 A / B / C | 0,8875 / 0,8925 / 0,9300 |
| C−B, IC95 % pareado | +0,0375 [ +0,0025; +0,0725 ] |
| C−A, IC95 % pareado | +0,0425 [ +0,0100; +0,0775 ] |
| B−A, IC95 % pareado | +0,0050 [ −0,0250; +0,0375 ] |
| H1 | no apoyada: +3,75 pp < umbral de 10 pp |
| H2, razón de medianas agregada | 1,0396; no cambia porque el consumo de tokens no cambió |
| H3, media macro por tarea | 0,914678 (IC95 % 0,886264–0,941835) |
| H3, agrupado por mutantes | 609/666 = 0,914414 |

Se comprobaron independientemente los 1 200 emparejamientos por clave, los 70 cambios de veredicto tras aplicar truncamiento, las tasas, la diferencia pareada C−B y su IC95 % por 10 000 remuestreos de tareas, y las agregaciones macro/agrupada de H3. El análisis canónico también calcula los valores p y Holm en `analisis/resultados_experimento_replay.json`: C−B p = 0,0474; C−A p Holm = 0,0140; B−A p Holm = 0,8378.

## Límites

Reevaluar la última respuesta corrige el veredicto, **no** los reintentos históricos de C, que se guiaron por el oráculo defectuoso. Tres rechazos nuevos del replay bruto fueron por tiempo límite de 60 s y podrían depender de la carga local. La sensibilidad GEE del replay tiene IC95 % del coeficiente C−B [−0,096; +1,036] y p = 0,104; no se debe describir como confirmación de una diferencia positiva. La tasa de B, 89,25 %, queda por debajo del umbral de 90 % usado para considerar H3 evaluable. No hubo nuevas llamadas a modelos ni gasto de API.
