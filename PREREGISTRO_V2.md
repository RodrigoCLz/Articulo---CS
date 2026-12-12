# PREREGISTRO V2 (Ronda 2 — Protocolo Revisado)

**Título de trabajo:** Retroalimentación de verificación para agentes LLM que generan circuitos cuánticos: estudio empírico en dos niveles de verificación y catálogo extendido de Qiskit 2.x

**Estado:** LISTO PARA CONGELAR. **No ejecutar ninguna llamada real a LLM de la Ronda 2 antes de congelar.**

**Fecha de redacción:** 2026-12-12

**Congelación y sellado (B5):**
1. Verificar pruebas automatizadas en verde y árbol limpio sobre el commit de congelación que contiene `PREREGISTRO_V2.md`, `DECISIONES.md`, `DESVIACIONES.md`, el arnés (`arnes/*`), el catálogo extendido (`tareas/catalogo_extendido.py`) y los scripts de análisis (`analisis/*`).
2. Crear y publicar la etiqueta anotada inmutable `git tag -a prereg-v2 -m "Congelación del protocolo Ronda 2"` y registrar su hash completo antes de la primera llamada a API.
3. **Registro externo recomendado (OSF Registries):** depositar una copia fechada de `PREREGISTRO_V2.md` y el hash del commit `prereg-v2` en OSF para obtener un sello de tiempo externo independiente antes de iniciar la ejecución en vivo.
4. **Aislamiento estricto de artefactos:** toda ejecución de Ronda 2 escribe en directorios aislados (`resultados/experimento_v2_base/`, `resultados/experimento_v2_extendido/` y, opcionalmente, `resultados/experimento_v2_ruido/`). Los archivos históricos de la Ronda 1 en `resultados/experimento/` y `PREREGISTRO.md` nunca se sobrescriben.

Cada modificación posterior a la etiqueta `prereg-v2` se registrará como nueva entrada numerada en `DECISIONES.md` (`D-47+`) con fecha, hash de commit y justificación explícita antes de analizar los datos afectados.

---

## 1. Preguntas de investigación (Ronda 2)

1. **RQ1 (valor realista de la verificación frente a presupuesto igualado, B2 + B4):** Un agente LLM con verificación en el bucle derivada únicamente de la especificación (`C_spec`, sin acceso al circuito de referencia) ¿genera circuitos cuánticos más correctos que una línea base de reintentos ciegos con presupuesto igualado (`B_tok`) y que una línea base de solo errores de ejecución (`B`)?
2. **RQ2 (cota superior de oráculo perfecto, B2):** ¿Cuál es la brecha entre la verificación realista basada en especificación (`C_spec`) y un oráculo de circuito de referencia (`C_ref`, reportado explícitamente como cota superior no disponible en uso real)?
3. **RQ3 (dificultad, Qiskit 2.x y concentración vs cobertura, B3 + B4):** ¿Cómo cambia el efecto de la verificación en tareas más difíciles y en APIs recientes de Qiskit 2.x (circuitos dinámicos, Primitivas V2, transpilación), y la verificación amplía la cobertura de tareas (`pass@4`) o concentra aciertos (`pass@1`)?
4. **RQ4 (costo, latencia y generalidad entre escalas de modelo, B7):** ¿Cuál es el sobrecoste en tokens, latencia y coste por solución correcta, y el efecto difiere entre modelos pequeños y un modelo grande (interacción `modelo × condición`, B6 + B7)?

---

## 2. Hipótesis y criterios de decisión confirmatorios

Los umbrales quedan fijados antes de ejecutar la Ronda 2. La **unidad de análisis** es la tarea (`D-03`). El **análisis confirmatorio primario** es el **bootstrap pareado sobre tareas con `modelo` como factor de efecto fijo** (`delta_fe`, 10 000 remuestreos, §6).

### H1 — Corrección funcional (comparación primaria: `C_spec` frente a `B_tok`)

Para resolver simultáneamente el efecto techo observado en Ronda 1 (B3) y el sesgo de clave de respuestas (B2) y presupuesto desigual (B4), H1 se evalúa mediante **dos criterios explícitos** sobre la comparación primaria **`C_spec − B_tok`**:

- **H1a (criterio primario relativo al margen, B3 — Reducción Relativa de Error, `RRR`):**
  $$\text{RRR}(C_{\text{spec}}, B_{\text{tok}}) = \frac{\text{tasa}_{C_{\text{spec}}} - \text{tasa}_{B_{\text{tok}}}}{1 - \text{tasa}_{B_{\text{tok}}}}$$
  - **Criterio de apoyo:** $\widehat{\text{RRR}}_{\text{FE}} \ge \mathbf{0{,}50}$ (eliminar al menos la mitad de los fallos residuales de `B_tok`) **y** límite inferior del IC95% bootstrap pareado $> 0$.
  - **Regla de techo extremo:** si $\text{tasa}_{B_{\text{tok}}} \ge 0{,}98$ (margen de mejora $< 2\text{ pp}$), H1a se declara **no evaluable por techo extremo** en ese estrato y se reporta descriptivamente.
- **H1b (criterio absoluto de continuidad con Ronda 1):**
  - **Criterio de apoyo:** $\hat{\delta}_{\text{FE}}(C_{\text{spec}} - B_{\text{tok}}) \ge \mathbf{+0{,}10}$ (+10 puntos porcentuales) **y** límite inferior del IC95% bootstrap pareado $> 0$.
- **Comparaciones secundarias de H1 (corrección de Holm sobre la familia secundaria):**
  `C_spec − B`, `C_spec − A`, `C_ref − B_tok`, `C_ref − B`, `C_ref − A`, `C_ref − C_spec`, `B_tok − B`, `B_tok − A` y `B − A`.
- **Estratos preespecificados (reportados de forma separada además del total):**
  1. **Catálogo completo (67 tareas):** confirmatorio principal.
  2. **Subconjunto base (50 tareas, `A1–J5`):** comparación directa con Ronda 1 bajo el oráculo corregido activo desde el episodio 1 (B1).
  3. **Subconjunto extendido (17 tareas, `K1–N4`):** sensibilidad en tareas difíciles y APIs de Qiskit 2.x (B3, B4).
- **Soporte por modelo (D-17):**
  - *Fuerte:* el criterio se cumple en **todos** los modelos evaluados.
  - *Parcial:* se cumple en un subconjunto propio de los modelos (y se evalúa la interacción `modelo × condición`).
  - *No apoyada:* no se cumple en ningún modelo.

### H2 — Costo computacional y latencia

- **Comparación primaria:** razón de medianas de tokens totales por tarea (entrada + salida + razonamiento, `D-16`) de `C_spec / B_tok`, con IC95% por bootstrap pareado sobre tareas.
- **Criterio de apoyo:** razón de medianas `C_spec / B_tok ≤ 2,0`.
- **Reportes secundarios obligatorios:** razón de medianas `C_spec / B` y `C_ref / B_tok`, desglose por tipo de token (entrada, salida, razonamiento), latencia mediana/media por llamada y episodio (`latencia_ms_total`) y coste en USD por solución correcta.

### H3 — Capacidad de detección de mutantes (propiedad de las suites de verificación)

- Se evalúan **por separado** la suite Nivel 1 (`C_spec`, sin circuito de referencia) y la suite Nivel 2 (`C_ref`, con referencia) sobre mutantes de las familias reservadas H3 (eliminar compuerta, intercambiar qubits, añadir compuerta; 6 mutantes/familia/tarea, semilla fija `20261121`), frente a la comprobación de solo ejecución de `B`.
- **Criterio de apoyo:** diferencia de puntuación de mutación $\ge +0{,}10$ e IC95% bootstrap sobre tareas $> 0$ (si la línea base de ejecución supera 90 %, se declara no evaluable).
- **Regla de agregación y transparencia:** se reportan obligatoriamente tanto la **media macro por tarea** como la **proporción agrupada (pooled) por mutantes**, junto con el recuento exacto de mutantes generados, equivalentes excluidos e indeterminados incluidos. Se declara explícitamente que H3 mide la fuerza discriminativa de las suites y no el rendimiento de los modelos (`D-40`).

### Análisis secundario preespecificado: `pass@4` frente a `pass@1` (B3)

- Se calculan `pass@1`, `pass@2` y `pass@4` con el estimador insesgado de Chen et al. (2021) por modelo y agregado.
- Se reporta la **descomposición aditiva exacta** de $\Delta\text{pass@4}$ en: (i) nueva cobertura (tareas con 0 aciertos en la línea base que pasan a $\ge 1$ acierto), (ii) concentración de aciertos en tareas ya resolubles, (iii) pérdida total de cobertura (tareas con 0 aciertos en todas las repeticiones del tratamiento) y (iv) regresión parcial (identificando episodios truncados). Esto permite distinguir si la verificación amplía la frontera de tareas resolubles o únicamente aumenta la consistencia en tareas ya alcanzables.

---

## 3. Condiciones experimentales (5 brazos, B1 + B2 + B4)

Todas las condiciones comparten el mismo prompt base en inglés (`D-29`), el mismo conjunto de modelos, el mismo presupuesto máximo de iteraciones (`MAX_ITER = 5`, `D-14b`) y el mismo tope de tokens por episodio (`--tope-tokens 250000` en Ronda 2 por sobrecarga fija de envoltorios CLI, manteniendo `20 000` como valor por defecto de API REST pura en código; véase §7 y `D-46`).

| Condición | Rol | Mecanismo del bucle | Parada temprana |
|---|---|---|---|
| **A** | Línea base una pasada | Una única llamada al LLM sin retroalimentación. | Tras iteración 1. |
| **B** | Línea base solo ejecución | Ejecuta el código (y valida número de qubits o ejecución de primitiva V2). Solo reintenta si ocurre error de sintaxis, importación, API o ejecución. | Al ejecutar sin error. |
| **B_tok** | **Línea base primaria de presupuesto igualado (B4)** | Si falla la ejecución, devuelve el error como `B`. Si ejecuta sin error, pide una **autocrítica ciega** del circuito frente al enunciado **sin revelar ningún veredicto de pruebas ni oráculo**, hasta `MAX_ITER = 5` o hasta que el modelo responda `CONFIRMED` sin bloque de código. | Al responder `CONFIRMED` sin código (o alcanzar `MAX_ITER` / `T`). |
| **C_spec** | **Intervención primaria realista (Nivel 1, B2)** | Verificación en el bucle derivada exclusivamente de la especificación (`arnes/verificacion_especificacion.py`): análisis estático AST (bloqueo de APIs obsoletas de Qiskit 1.x y medidas prohibidas) + oráculos analíticos, invariantes y pruebas metamórficas. **Nunca invoca `tarea.construir()`.** | Al aprobar todas las comprobaciones Nivel 1. |
| **C_ref** | **Cota superior de referencia (Nivel 2, B2)** | Verificación en el bucle contra el circuito de referencia (`arnes/evaluador.py`): equivalencia unitaria ($\le 8$ qubits, tol $10^{-8}$ módulo fase global) o prueba chi-cuadrado corregida (con rechazo estricto de estados con probabilidad esperada nula, B1). Reportada explícitamente como **cota superior**. | Al aprobar la verificación Nivel 2. |

---

## 4. Oráculo corregido en bucle y suite reservada (B1 + B2)

- **Oráculo chi-cuadrado corregido activo desde el episodio 1 (B1):** en `arnes/verificacion.py` (commit `dfee576`), cualquier conteo observado en un estado con probabilidad esperada nula según la distribución teórica o de referencia produce rechazo inmediato (`estado con probabilidad esperada nula observado`), eliminando la ceguera de Ronda 1 en las 12 tareas deterministas (`D1, D2, G1–G5, H1–H5`) y en las nuevas tareas deterministas del catálogo extendido.
- **Corrección por multiplicidad:** cuando una tarea ejecuta $m > 1$ pruebas estadísticas independientes dentro de `C_spec` o de la suite reservada, el umbral por prueba se ajusta con `alpha_bonferroni(m) = 0,01 / m` (`D-30`).
- **Parámetros de simulación:**
  - Bucle de verificación: **8 192 shots**, semillas derivadas de `SEED_BUCLE = 20261121` por `(tarea, repetición, iteración)`.
  - Suite reservada (`arnes/heldout.py`, nunca visible por ninguna condición): **16 384 shots**, semillas disjuntas derivadas de `SEED_HELDOUT`, entradas y parámetros no vistos cuando aplica.
- **Doble registro de evaluación final:** al finalizar cada episodio, `arnes/heldout.py` evalúa y registra de manera independiente tanto el veredicto de especificación (`resuelta_spec`) como el veredicto de referencia (`resuelta_ref`), además del veredicto compuesto `resuelta_heldout` (siempre `0` si `truncado == 1`).

---

## 5. Catálogo de tareas (67 tareas = 50 base + 17 extendidas, B3 + B4)

1. **Catálogo base sin modificar (`tareas/catalogo.py`, 50 tareas `A1–J5`):** 10 categorías × 5 tareas (Bell/GHZ, Deutsch-Jozsa, Bernstein-Vazirani, Grover, QFT, teleportación, superdense coding, QPE, ansatz variacional y variante QAOA-ZZ literal). Se conserva idéntico para permitir comparación directa Ronda 1 → Ronda 2 con el oráculo corregido activo desde el episodio 1 (B1).
2. **Catálogo extendido (`tareas/catalogo_extendido.py`, 17 tareas `K1–N4`):** diseñado específicamente para romper el efecto techo (B3) y ejercitar errores reales de ejecución y APIs modernas de Qiskit 2.x (B4):

| Prefijo | Categoría | Tareas | Enfoque técnico |
|---|---|---|---|
| **K** | `algoritmos_avanzados` | 5 (`K1–K5`, 5–9 qubits) | Grover multimarcado, QPE no diádica, QAOA-MaxCut canónico $p = 2$ (convención Farhi et al., `RZZ(-gamma)`), sumador reversible de 2 bits con descomputación verificada de ancillas y GHZ de 9 qubits con fase en base X (supera el límite de 8 qubits de equivalencia matricial). |
| **L** | `circuitos_dinamicos` | 4 (`L1–L4`) | Circuitos dinámicos de Qiskit 2.x mediante `with qc.if_test(...)` y `qiskit.circuit.classical.expr`, prohibiendo la API eliminada `c_if()`. |
| **M** | `primitivas_v2` | 4 (`M1–M4`) | Circuitos parametrizados (`n_local`, `ParameterVector`, `assign_parameters`) y ejecución con Primitivas V2 (`StatevectorSampler`, `StatevectorEstimator` con PUBs). |
| **N** | `sintesis_transpilacion` | 4 (`N1–N4`) | Síntesis moderna (`synth_qft_full`, `n_local`) y transpilación hacia `GenericBackendV2` con `generate_preset_pass_manager`. |

Todas las 67 tareas son validadas mecánicamente antes de la congelación (pruebas unitarias en `tests/test_catalogo_extendido.py` y `tests/test_verificacion_especificacion.py`).

---

## 6. Plan estadístico: análisis primario y sensibilidad (B6)

1. **Análisis confirmatorio primario (declarado por protocolo):**
   - **Bootstrap pareado sobre tareas con `modelo` como factor de efecto fijo** (`analisis/analizar_experimento.py::bootstrap_efecto_fijo_modelo`, `N_BOOT = 10 000`, semilla fija `20261123`).
   - Cada réplica remuestrea **tareas** conjuntamente para todos los modelos, preservando la correlación intra-tarea entre modelos y ponderando de forma explícita e igualitaria los niveles fijos de `modelo` (`delta_fe`, IC95% percentil, $p$ bilateral).
   - Se evalúa formalmente la **interacción `modelo × condición`** mediante contrastes pareados $(\hat{\delta}_{m_j} - \hat{\delta}_{m_i})$ con IC95% bootstrap y ajuste de Holm (para $\ge 3$ modelos), más una prueba ómnibus de heterogeneidad $Q$ centrada bajo $H_0: \delta_1 = \dots = \delta_M$.
   - Se co-reporta el bootstrap pareado agregado (`pooled`, semilla `20261121`) para trazabilidad exacta con Ronda 1.
2. **Análisis de sensibilidad y reconciliación (`analisis/sensibilidad_mixta.py`):**
   - **GEE logístico con estructura de correlación intercambiable** por tarea, errores estándar robustos sándwich y término fijo `+ C(modelo)` (estimador frecuentista **marginal** / promedio poblacional, Liang y Zeger, 1986).
   - **GLMM logístico bayesiano variacional** (`BinomialBayesMixedGLM.fit_vb()`, semilla `20261121`) con intercepto aleatorio por tarea y `+ C(modelo)` (estimador **condicional** específico de tarea, `D-41`).
   - **Tabla de reconciliación obligatoria:** presenta lado a lado los cuatro estimadores (bootstrap pooled, bootstrap efecto fijo, GEE marginal, GLMM condicional), cuantifica la **no colapsabilidad logística** mediante el factor de atenuación de Zeger, Liang y Albert (1988) $\kappa = 1 / \sqrt{1 + (c \cdot \hat{\sigma}_u)^2}$ ($c = 16\sqrt{3}/(15\pi)$) y documenta explícitamente la subestimación de varianza de la aproximación variacional de campo medio (VB).
   - **Regla de precedencia:** ante discrepancias en el umbral $p = 0{,}05$ entre bootstrap y GEE/GLMM, la decisión confirmatoria se rige por el análisis primario (bootstrap pareado con efecto fijo de modelo), y los modelos logísticos se interpretan como comprobación de sensibilidad y dirección/magnitud del efecto.

---

## 7. Modelos, pasarela, diseño de corridas, telemetría y presupuesto (B7)

### 7.1 Modelos y pasarelas CLI congelados (3 modelos en 3 proveedores)

1. **`codex/gpt-6-luna`** (`codex-cli 0.174.0`): modelo pequeño que da continuidad a la familia evaluada en Ronda 1, ejecutado en aislamiento (`--ignore-user-config --ephemeral --skip-git-repo-check --json -C <tmp>`).
2. **`copilot/auto`** (resuelve a `mai-code-2-flash`, `GitHub Copilot CLI 1.0.121`): modelo pequeño adicional acotado por cuota de solicitudes premium de la cuenta, ejecutado en aislamiento (`-C <tmp> --no-custom-instructions --disable-builtin-mcps --available-tools ''`).
3. **`opencode/nemotron-3.5-super-vl-free`** (`opencode 1.19.6`): modelo grande para generalidad de escala (B7, contexto de 1M tokens / salida de 131k tokens), ejecutado en modo `--pure` con servidores MCP locales desactivados dinámicamente vía `OPENCODE_CONFIG_CONTENT`.

Las versiones reales de los tres clientes CLI (`codex_cli_version`, `copilot_cli_version`, `opencode_cli_version`) y el identificador `modelo_resuelto` se registran dinámicamente en `metadatos.json` y `llamadas.jsonl`.

### 7.2 Dos suites complementarias de Ronda 2 (aisladas de `resultados/experimento/`)

| Suite | Directorio de salida | Tareas | Condiciones | Modelos y repeticiones | Episodios | Propósito |
|---|---|---|---|---|---:|---|
| **Ronda 2A (base)** | `resultados/experimento_v2_base/` | 50 tareas base (`A1–J5`) + subconjunto determinista (`D1, D2, G1–G5, H1–H5`, 12 tareas) | 5 (`A`, `B`, `B_tok`, `C_spec`, `C_ref`) | `codex/gpt-6-luna` y `opencode/nemotron-3.5-super-vl-free`: 50 tareas × 2 reps (`1 000`); `copilot/auto`: 12 tareas deterministas × 1 rep (`60`) | **1 060** | Contrastar B1 con el oráculo corregido activo desde el episodio 1 y B2/B4 sobre el catálogo completo original, probando además B1 en Copilot CLI dentro de cuota. |
| **Ronda 2B (extendido)** | `resultados/experimento_v2_extendido/` | 17 tareas extendidas (`K1–N4`: algoritmos difíciles 5–9q y APIs Qiskit 2.x) | 5 (`A`, `B`, `B_tok`, `C_spec`, `C_ref`) | Los 3 modelos (`codex/gpt-6-luna`, `copilot/auto`, `opencode/nemotron-3.5-super-vl-free`) × 2 reps | **510** | Romper el efecto techo (B3), provocar errores reales de ejecución de Qiskit 2.x para ejercitar `B` y `B_tok` (B4), y comparar modelos pequeños frente a grande (B7). |

### 7.3 Parámetros de ejecución y divulgación de sobrecarga de tokens CLI

| Parámetro | Configuración congelada de Ronda 2 |
|---|---|
| **Variante de razonamiento** | `medium` en todos los modelos que admitan esfuerzo de razonamiento (`D-01`, `D-28`); cualquier parámetro ignorado se registra en `parametros_ignorados`. |
| **Iteraciones máximas por episodio** | **5** en `B`, `B_tok`, `C_spec` y `C_ref` (`D-14b`); **1** en `A`. |
| **Tope de tokens por episodio (divulgación CLI, `D-46`)** | **`--tope-tokens 250000`** en Ronda 2 (manteniendo `20 000` como valor por defecto en código para APIs REST sin envoltorio). **Motivo transparente:** `codex-cli` y `opencode-cli` añaden una sobrecarga fija de sistema del envoltorio CLI de ~38 000–42 000 tokens de entrada por llamada (incluso con servidores MCP desactivados en `opencode-cli`), frente a ~3 300 tokens en `copilot-cli`. Un tope de `20 000` truncaría el 100 % de los episodios de `codex-cli` y `opencode-cli` en la primera llamada por artefacto del cliente, no por generación excesiva. Se registran en `llamadas.jsonl` los conteos exactos por llamada (`tokens_entrada`, `tokens_salida`, `tokens_razonamiento`, `latencia_ms`, `modelo_resuelto`) para reportar tanto totales como tokens de salida/razonamiento libres de sobrecarga del envoltorio. |
| **Límite de contexto del prompt** | `100 000` tokens estimados por prompt enviado (`D-27`). |
| **Régimen con ruido (sensibilidad, D-08)** | Opcional en corrida separada (`--ruido`, $p_1 = 0{,}001$, $p_2 = 0{,}01$, salida `resultados/experimento_v2_ruido/`), evaluado como sensibilidad de hardware ruidoso, nunca mezclado con el régimen ideal. |
| **Telemetría obligatoria (B7)** | Por llamada (`llamadas.jsonl`): `modelo`, `modelo_resuelto` (ID real devuelto por API/CLI), `variante`, `hora_utc`, `latencia_ms`, tokens desglosados (`entrada`, `salida`, `razonamiento`, caché), `parametros_ignorados` y `cabeceras_pasarela` sanitizadas (`copilot_version`, `codex_version`, `opencode_version`, `thread_id`, `request_id`, `premium_requests` y cabeceras HTTP seguras; nunca credenciales ni cookies). En `metadatos.json`: commit git, `codex_cli_version`, `copilot_cli_version`, `opencode_cli_version`, Python, Qiskit, Qiskit Aer y parámetros completos de la corrida. |
| **Verificación de humo previa** | Antes de lanzar Ronda 2A/2B (y después de crear la etiqueta `prereg-v2`), se ejecuta una verificación aislada de 6 episodios en directorio temporal (`G3, L1` × `C_spec` × 3 modelos × 1 rep) para confirmar salida limpia, parseo de tokens y telemetría sin tocar el repositorio. |

---

## 8. Lista de verificación previa a congelar `prereg-v2`

- [x] Confirmar la identidad exacta de los 3 modelos (`codex/gpt-6-luna`, `copilot/auto`, `opencode/nemotron-3.5-super-vl-free`) y sus pasarelas CLI sin modificar el catálogo base ni las hipótesis.
- [x] Ejecutar la suite completa de pruebas automatizadas (`pytest`) con 0 fallos (207/207 pruebas en verde).
- [x] Verificar que `resultados/experimento/` (Ronda 1) y `PREREGISTRO.md` permanecen intactos.
- [ ] Hacer los 3 commits de unidad de trabajo y crear la etiqueta anotada inmutable `git tag -a prereg-v2 -m "Protocolo congelado Ronda 2 (B1-B7) antes de ejecucion en vivo"`.
- [ ] Registrar el hash del commit `prereg-v2` y copia de `PREREGISTRO_V2.md` en un registro externo con sello de tiempo (OSF Registries, recomendado en B5).
- [ ] Ejecutar Ronda 2A y Ronda 2B siempre en directorios aislados (`--salida resultados/experimento_v2_base` y `--salida resultados/experimento_v2_extendido`, nunca en `resultados/experimento/`).
