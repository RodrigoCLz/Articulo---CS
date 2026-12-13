# Verificación en el bucle para agentes LLM que generan circuitos cuánticos

Repositorio del estudio empírico que respalda el manuscrito *Verificación en el bucle para agentes LLM que generan circuitos cuánticos: comprobaciones de especificación frente a un oráculo de referencia* (formato IEEE Conference A4, 7 páginas, en `paper/articulo.tex`). Incluye el arnés experimental, el catálogo de 67 tareas (50 base + 17 extendidas de Qiskit 2.x), el generador de mutantes, los protocolos congelados y desviaciones, los datos crudos de Ronda 2 y Ronda 1 (con la réplica no destructiva del oráculo), los scripts de análisis y figuras, la suite de 209 pruebas automatizadas y el manual de despliegue.

Para la guía detallada paso a paso de instalación, reproducción sin costo, ejecuciones en vivo y compilación LaTeX/Overleaf, consulte [`MANUAL_DESPLIEGUE.md`](MANUAL_DESPLIEGUE.md).

## Pregunta del estudio

Un agente basado en un modelo de lenguaje (LLM) que genera circuitos cuánticos en Qiskit suele producir código que ejecuta sin errores pero implementa una transformación distinta de la solicitada. Evaluar ese bucle únicamente con un oráculo de referencia confunde el aporte del agente con el de un verificador que ya conoce la solución. Este estudio separa explícitamente:

1. **Autocrítica ciega con presupuesto igualado (`B_tok`)** frente a retroalimentación de solo ejecución (`B`) y generación directa (`A`).
2. **Verificación realista derivada solo de la especificación (`C_spec`, Nivel 1)**, que nunca consulta el circuito de referencia.
3. **Verificación contra el circuito de referencia (`C_ref`, Nivel 2)**, reportada como cota superior no desplegable en producción.

## Diseño experimental (Ronda 2)

### Condiciones evaluadas

Todas las condiciones comparten el mismo enunciado en inglés, variante de razonamiento `medium`, un tope de 5 iteraciones (salvo `A`, 1 pasada) y un límite de `250 000` tokens por episodio en Ronda 2 (para absorber la sobrecarga fija de los envoltorios CLI; `20 000` por defecto en código para APIs REST directas, `D-46`). El oráculo chi-cuadrado corregido (regla de soporte nulo y corrección de Cochran) opera desde el episodio 1.

| Condición | Rol | Mecanismo en el bucle | Parada temprana |
|---|---|---|---|
| **A** | Línea base de una pasada | Una única llamada al modelo sin retroalimentación. | Tras iteración 1. |
| **B** | Línea base de solo ejecución | Ejecuta el circuito y valida número de qubits o ejecución de primitivas V2. Solo reintenta ante errores de sintaxis, importación, API o ejecución. | Al ejecutar sin error. |
| **B_tok** | **Línea base primaria de presupuesto igualado** | Devuelve errores de ejecución como `B`. Si ejecuta sin error, pide una autocrítica ciega frente al enunciado sin revelar veredictos ni oráculo. | Al responder `CONFIRMED` sin código o alcanzar 5 iteraciones. |
| **C_spec** | **Intervención primaria realista (Nivel 1)** | Verificación derivada solo de la especificación (`arnes/verificacion_especificacion.py`): análisis estático AST (bloqueo de APIs obsoletas de Qiskit 1.x y medidas prohibidas), oráculos analíticos, invariantes y pruebas metamórficas. Nunca invoca `tarea.construir()`. | Al aprobar todas las comprobaciones Nivel 1. |
| **C_ref** | **Cota superior de referencia (Nivel 2)** | Verificación contra el circuito de referencia (`arnes/evaluador.py`): equivalencia unitaria ($\le 8$ qubits, tol. $10^{-8}$ módulo fase global) o prueba chi-cuadrado corregida. | Al aprobar la verificación Nivel 2. |

### Catálogos de tareas (67 tareas)

- **Catálogo base (`tareas/catalogo.py`, 50 tareas `A1–J5`):** 10 categorías × 5 tareas (Bell/GHZ, Deutsch-Jozsa, Bernstein-Vazirani, Grover, QFT, teleportación, codificación superdensa, QPE, ansatz variacional y variante QAOA-ZZ literal; 2 pequeñas, 2 medianas y 1 grande por categoría). Doce tareas son deterministas (`D1, D2, G1–G5, H1–H5`).
- **Catálogo extendido (`tareas/catalogo_extendido.py`, 17 tareas `K1–N4`):** diseñado para reducir el efecto techo y ejercitar APIs modernas de Qiskit 2.x en 4 categorías: `K1–K5` algoritmos avanzados de 5 a 9 qubits (incluido QAOA-MaxCut canónico $p = 2$), `L1–L4` circuitos dinámicos (`if_test` y `classical.expr`, prohibiendo `c_if`), `M1–M4` circuitos parametrizados y Primitivas V2 (`StatevectorSampler`, `StatevectorEstimator`), y `N1–N4` síntesis y transpilación hacia `GenericBackendV2`.

### Conjuntos de datos publicados

| Conjunto | Directorio | Catálogo | Condiciones | Modelos y repeticiones | Episodios | Notas |
|---|---|---|---|---|---:|---|
| **Ronda 2A** | `resultados/experimento_v2_base/` | Base (50 tareas) | 5 (`A`, `B`, `B_tok`, `C_spec`, `C_ref`) | `copilot/auto` × 1 rep | **250** | Oráculo corregido activo desde el episodio 1; 85 parciales de `codex/gpt-6-luna` archivados en `codex_parcial_*` (`D-48`). |
| **Ronda 2B** | `resultados/experimento_v2_extendido/` | Extendido (17 tareas) | 5 (`A`, `B`, `B_tok`, `C_spec`, `C_ref`) | `codex/gpt-6-luna` y `copilot/auto` × 2 reps | **340** | Parciales de `opencode/nemotron-3.5-super-vl-free` (16) y `codex/gpt-5.6-terra` (5) archivados fuera de los CSV balanceados (`D-48`). |
| **Ronda 1 (histórica + replay)** | `resultados/experimento/` | Base (50 tareas) | 3 (`A`, `B`, `C`) | `opencode-go/gpt-6-luna` y `opencode-go/claude-haiku-5-5` × 4 reps | **1 200** | Datos originales intactos + réplica no destructiva del oráculo corregido (`*_replay*`, 70 cambios de veredicto; 1,18 USD). |

- **Entorno registrado en Ronda 2:** Python 3.14.4 (3.14.10 en Ronda 1), Qiskit 2.6.2, Qiskit Aer 0.18.4 (`requirements.lock.txt`) y clientes CLI `GitHub Copilot CLI 1.0.125`, `codex-cli 0.174.0` y `opencode 1.19.6`.
- **Simulación:** 8 192 shots en el bucle de verificación (semillas derivadas de `20261121`); 16 384 shots en la suite reservada (`arnes/heldout.py`, invisible para todas las condiciones, con doble registro `resuelta_spec` y `resuelta_ref`). El régimen con ruido despolarizante (`--ruido`) era opcional y no se ejecutó.

### Hipótesis confirmatorias (Ronda 2)

El análisis confirmatorio primario es el **bootstrap pareado sobre tareas** (10 000 remuestreos) con `modelo` como factor de efecto fijo (`delta_fe`), complementado con GEE logístico intercambiable y GLMM bayesiano variacional (`analisis/sensibilidad_mixta.py`). Las comparaciones secundarias se ajustan con el procedimiento de Holm.

- **H1a (criterio primario relativo al margen, `RRR`):** reducción relativa de error $\mathrm{RRR}(C_{\text{spec}}, B_{\text{tok}}) = (\text{tasa}_{C_{\text{spec}}} - \text{tasa}_{B_{\text{tok}}}) / (1 - \text{tasa}_{B_{\text{tok}}}) \ge 0{,}50$ e IC95 % inferior $> 0$ (no evaluable si $\text{tasa}_{B_{\text{tok}}} \ge 0{,}98$).
- **H1b (criterio absoluto de continuidad):** diferencia `C_spec − B_tok >= +0,10` (+10 pp) e IC95 % inferior $> 0$.
- **H2 (costo):** razón de medianas de tokens totales por tarea `C_spec / B_tok <= 2,0` (`D-16`).
- **H3 (fuerza de la suite sobre mutantes):** diferencia de puntuación de mutación frente a la línea base de solo ejecución `B` $\ge +0{,}10$ e IC95 % $> 0$ (propiedad de la suite de verificación, no del modelo; `D-39`, `D-40`).

## Resultados principales

### Ronda 2A y Ronda 2B (H1 y H2)

| Medida | Ronda 2A — Catálogo base (250 ep.) | Ronda 2B — Catálogo extendido (340 ep.) |
|---|---|---|
| `pass@1` (`A` / `B` / `B_tok` / `C_spec` / `C_ref`) | `0,900` / `0,840` / `0,780` / `0,960` / `0,980` | `0,868` / `0,868` / `0,926` / `0,985` / `0,985` |
| `pass@4` agregado | No estimable (1 rep.) | `1,000` en las cinco condiciones |
| **Par primario `C_spec − B_tok`** (IC95 %) | **`+0,180` `[+0,060; +0,300]`** (`p = 0,0028`; FE `p = 0,0018`) | **`+0,0588` `[0,0000; +0,1324]`** (`p = 0,0754`; FE `p = 0,0778`) |
| **H1b (absoluto $\ge +0{,}10$)** | **Se cumple** | **No se cumple** (IC incluye cero y `< +0,10`) |
| **`RRR(C_spec, B_tok)`** (IC95 %) | **`0,818` `[+0,500; +1,000]`** (`p = 0,0030`) | **`0,800` `[+0,069; +1,000]`** (`p = 0,0501`) |
| **H1a (relativo $\ge 0{,}50$)** | **Se cumple** | **Se cumple en agregado** (apoyo parcial por modelo: `copilot/auto` `1,000`; `codex/gpt-6-luna` `0,667 [0,000; 1,000]`) |
| `C_ref − C_spec` (cota superior vs especificación) | `+0,020` `[0,000; +0,060]` (`p Holm = 0,792`) | `0,000` `[0,000; 0,000]` (`p Holm = 1,000`) |
| `C_spec − B` (vs solo ejecución) | `+0,120` `[+0,040; +0,220]` (`p Holm = 0,014`) | `+0,118` `[+0,059; +0,191]` (`p Holm = 0,000`) |
| `B_tok − B` (autocrítica ciega vs solo ejecución) | `-0,060` `[-0,180; +0,060]` (`p Holm = 0,792`) | `+0,059` `[-0,015; +0,147]` (`p Holm = 0,334`) |
| Sensibilidad GEE / GLMM VB (`C_spec` vs `B_tok`) | GEE `+1,912` logit (`+0,180`, `p = 0,0113`); GLMM `+2,485` (`+0,197`) | GEE `+1,724` logit (`+0,060`, `p = 0,0887`); GLMM `+1,904` (`+0,062`) |
| **H2 (`C_spec / B_tok`, tokens por tarea, D-16)** | **`0,463` `[0,409; 0,507]`** — **Se cumple** | **`0,499` `[0,296; 0,501]`** — **Se cumple** |
| Episodios truncados / Coste USD (suscripción CLI) | `0` / `0,00 USD` | `0` / `0,00 USD` |

En Ronda 2B por modelo, `copilot/auto` obtuvo `pass@1` de `0,971 / 1,000 / 0,941 / 1,000 / 1,000` y `codex/gpt-6-luna` obtuvo `0,765 / 0,735 / 0,912 / 0,971 / 0,971` (en `B` se activaron reintentos reales por errores de ejecución de Qiskit 2.x en 2 de 34 episodios de `codex/gpt-6-luna`, tarea `M4`, media `1,088` iteraciones, frente a `0/400` en Ronda 1).

### H3 (fuerza de detección de mutantes, oráculo corregido)

| Medida | Resultado (`analisis/resultados_h3_replay.json`, `paper/tablas_v2/h3.tex`) |
|---|---|
| Mutantes generados / equivalentes excluidos / evaluados | `730` / `64` / `666` (incluye `18` indeterminados de >8 qubits) |
| Suite de referencia (`C_ref` / `C`) — **media macro por tarea** | **`91,5 %`** (`0,915`) |
| Suite de referencia (`C_ref` / `C`) — **agregado por mutantes (pooled)** | **`91,4 %`** (`609/666 = 0,914`) |
| Línea base de solo ejecución (`B`) | `0,0 %` (`0,000`) |
| Diferencia `C − B` [IC95 %] | **`+0,915` `[+0,886; +0,942]`** — **H3 se cumple** (sustituye al `0,696` del oráculo defectuoso de Ronda 1) |

La puntuación de mutación se midió sobre la suite de referencia (Nivel 2) en el catálogo base; la evaluación independiente de `C_spec` (Nivel 1) sobre mutantes queda declarada como trabajo futuro en el manuscrito.

### Trazabilidad histórica: Ronda 1 y réplica no destructiva del oráculo

En Ronda 1 se detectó un defecto en `chi_cuadrado` que aprobaba circuitos con conteos en estados de probabilidad esperada nula (12 tareas deterministas). La réplica no destructiva de los 1 200 episodios históricos (`resultados/experimento/replay_oraculo.md`) produjo **70 cambios de veredicto** (todos de aprobado a rechazado: 67 por estados de probabilidad nula y 3 por tiempo límite de 60 s; los 4 truncados se mantienen en `0`), con tasas `pass@1` de **88,75 % (`A`) / 89,25 % (`B`) / 93,00 % (`C`)**, diferencia `C − B = +3,75 pp` IC95 % `[+0,25; +7,25]` (`p = 0,0474`, H1 no apoyada frente a `+10 pp`) y `H2 = 1,040`. Todos los archivos originales de Ronda 1 permanecen intactos.

## Estructura del repositorio

```text
arnes/                  Ejecutor de episodios, verificador Nivel 1 (C_spec), evaluador Nivel 2 (C_ref),
                        suite reservada (heldout.py), transporte multi-CLI/HTTP, piloto y experimento.
tareas/                 Catálogo base (50 tareas A1–J5), catálogo extendido Qiskit 2.x (17 tareas K1–N4),
                        tareas piloto y generador/clasificador de mutantes.
analisis/               Scripts de análisis confirmatorio, sensibilidad GEE/GLMM, figuras/tablas,
                        réplica del oráculo (reanalizar_oraculo.py), H3, potencia y validadores.
tests/                  Suite automatizada de 209 pruebas unitarias y de regresión.
resultados/
  piloto/               Piloto histórico de Ronda 1 (120 episodios).
  experimento/          Ronda 1 histórica (1 200 episodios) y réplica no destructiva (*_replay*).
  experimento_v2_base/  Ronda 2A (250 episodios balanceados, parciales de Codex archivados y analisis/).
  experimento_v2_extendido/
                        Ronda 2B (340 episodios balanceados, parciales de Nemotron/Terra y analisis/).
paper/
  articulo.tex          Manuscrito final de Ronda 2 (IEEEtran conference A4, 7 páginas, en español).
  referencias.bib       Bibliografía verificada (27 entradas, 100 % citadas).
  tablas_v2/            Tablas LaTeX de Ronda 2A, Ronda 2B y H3 corregido.
  figuras_v2/           Figuras vectoriales PDF de Ronda 2A y Ronda 2B.
  tablas/, figuras/     Tablas y figuras históricas de Ronda 1 (conservadas por trazabilidad).
PREREGISTRO_V2.md       Protocolo congelado de Ronda 2 (etiqueta git prereg-v2, commit 0b312aa).
PREREGISTRO.md          Protocolo histórico de Ronda 1 (commits 0d9c6a8 y 16741ed).
DESVIACIONES.md         Procedencia git de Ronda 1 y tabla fechada de desviaciones (D-06 a D-45).
DECISIONES.md           Registro completo de decisiones y desviaciones (D-01 a D-48).
MANUAL_DESPLIEGUE.md    Manual paso a paso de instalación, verificación, reproducción y compilación.
requirements.lock.txt   Dependencias exactas fijadas (Qiskit 2.6.2, Qiskit Aer 0.18.4, statsmodels, etc.).
```

## Inicio rápido

### 1. Instalación en entorno virtual aislado

```bash
git clone https://github.com/RodrigoCLz/Articulo---CS.git
cd Articulo---CS
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
```

### 2. Verificación con la suite de pruebas (sin llamadas a LLM)

```bash
.venv/bin/python -m pytest -q tests
```

Resultado esperado: `209 passed`.

### 3. Reproducción de análisis, figuras y réplica histórica (sin costo)

```bash
# Análisis confirmatorio y sensibilidad de Ronda 2A y Ronda 2B en directorio temporal
.venv/bin/python -m analisis.analizar_experimento \
  --episodios resultados/experimento_v2_base/episodios.csv \
  --llamadas resultados/experimento_v2_base/llamadas.jsonl \
  --h3 analisis/resultados_h3_replay.json \
  --par-primario C_spec-B_tok \
  --pares C_spec-B,C_ref-B_tok,C_spec-A,C_ref-C_spec,B_tok-B \
  --salida /tmp/repro_v2/2a

.venv/bin/python -m analisis.sensibilidad_mixta \
  --episodios resultados/experimento_v2_base/episodios.csv \
  --salida /tmp/repro_v2/2a/sensibilidad.md \
  --salida-json /tmp/repro_v2/2a/sensibilidad.json

.venv/bin/python -m analisis.analizar_experimento \
  --episodios resultados/experimento_v2_extendido/episodios.csv \
  --llamadas resultados/experimento_v2_extendido/llamadas.jsonl \
  --h3 analisis/resultados_h3_replay.json \
  --par-primario C_spec-B_tok \
  --pares C_spec-B,C_ref-B_tok,C_spec-A,C_ref-C_spec,B_tok-B \
  --salida /tmp/repro_v2/2b

.venv/bin/python -m analisis.sensibilidad_mixta \
  --episodios resultados/experimento_v2_extendido/episodios.csv \
  --salida /tmp/repro_v2/2b/sensibilidad.md \
  --salida-json /tmp/repro_v2/2b/sensibilidad.json

# Réplica no destructiva del oráculo de Ronda 1
SOURCE_DATE_EPOCH=0 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m analisis.reanalizar_oraculo \
  --replay resultados/experimento/episodios_replay_veredictos.csv \
  --h3 analisis/resultados_h3_replay.json \
  --output /tmp/replay-oraculo-verificado
```

### 4. Compilación local del artículo LaTeX

```bash
cd paper
latexmk -pdf -interaction=nonstopmode articulo.tex
```

Para regenerar todas las figuras y tablas de Ronda 2 (`analisis/figuras.py`), ejecutar nuevas corridas en vivo (`arnes/experimento.py`), subir el manuscrito a Overleaf o resolver incidencias de entorno, consulte [`MANUAL_DESPLIEGUE.md`](MANUAL_DESPLIEGUE.md).

## Protocolo, desviaciones y limitaciones

- **Protocolo congelado de Ronda 2:** `PREREGISTRO_V2.md`, sellado en la etiqueta anotada `prereg-v2` (commit `0b312aa`, 12 de diciembre de 2026), sin depósito externo en OSF.
- **Desviaciones registradas:** `DECISIONES.md` (`D-46`–`D-48`) y la Tabla I de `paper/articulo.tex` documentan con fecha los recortes de muestra por límites de cuota de proveedores (2A y 2B reportadas por separado, parciales archivados), el enrutamiento dinámico de `copilot/auto` (294/49/2 llamadas en 2A; 190/16/3 en 2B), la omisión del régimen opcional con ruido y el coste `0 USD` en planes de suscripción CLI.
- **Procedencia histórica de Ronda 1:** `DESVIACIONES.md` documenta los commits `0d9c6a8` y `16741ed` (21 de noviembre de 2026, sin etiqueta `prereg-v1`) y las desviaciones `D-06`–`D-45`.
- **Limitaciones principales:** catálogo propio de 67 tareas sobre Qiskit 2.6.2, simulación ideal sin ruido, `C_ref` comparte oráculo con la evaluación reservada (cota superior), y H3 medido sobre Nivel 2 en el catálogo base.

## Licencia

No se ha definido una licencia explícita en el repositorio.
