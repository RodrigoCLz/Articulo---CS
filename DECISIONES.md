# DECISIONES

Registro de decisiones de diseño. Cada entrada indica fecha, motivo y estado.

Estados:
- **APROBADA:** decidida por el usuario.
- **PROPUESTA:** recomendada por el asistente; pendiente de aprobación.
- **PENDIENTE:** falta un dato o una decisión para cerrar el punto.
- **REGISTRO DE CAMBIO:** modificación posterior a una decisión ya aprobada.

Regla: ningún cambio a una decisión aprobada se aplica después de congelar el preregistro (`prereg-v1`) sin una entrada nueva aquí.

---

## Modelos y ejecución

### D-01 · Variante de razonamiento `medium` en ambos modelos
- **Fecha:** 2026-11-20
- **Motivo:** coste razonable y mismo nivel para las tres condiciones. Con `high`, el razonamiento multiplicaba los tokens de salida.
- **Estado:** APROBADA.

### D-21 · Modelos: solo API, sin modelos locales
- **Fecha:** 2026-11-20
- **Motivo:** la RTX 3050 de 4 GB solo admite modelos pequeños o cuantizados. El usuario decidió usar modelos de OpenCode Go.
- **Modelos:** `opencode-go/gpt-6-luna` y `opencode-go/claude-haiku-5-5`.
- **Estado:** APROBADA.

### D-07 · Temperatura fija donde el modelo la acepte
- **Fecha:** 2026-11-21
- **Motivo:** permite reducir variación entre repeticiones. Los parámetros que un modelo ignora se registran, porque algunos modelos con razonamiento no aceptan temperatura.
- **Alternativas descartadas:** temperatura por defecto del proveedor (no se controla) y temperatura 0 forzada (puede no ser aceptada).
- **Estado:** APROBADA (opción C).

### D-13 · Versiones fijas: Qiskit 2.x con lockfile
- **Fecha:** 2026-11-21
- **Motivo:** los cambios de API entre versiones (por ejemplo, la eliminación de `execute` en Qiskit 1.x) confundirían corrección con deriva de versión.
- **Verificación (PyPI, 2026-11-21):** Qiskit 2.6.2 publica wheels `cp310-abi3` para Linux x86_64, que sirven para Python 3.14. qiskit-aer 0.18.4 publica wheels `cp314` para Linux. **Falta la instalación real** en el entorno del proyecto; se hace en la Fase 2 y se registra en el lockfile.
- **Si la instalación falla:** Python 3.12 con `uv` dentro del proyecto, registrado como desviación en este archivo.
- **Estado:** APROBADA (opción B). Compatibilidad verificada en metadatos; pendiente de instalación real.

---

## Diseño experimental

### D-04 · 4 repeticiones por tarea y condición
- **Fecha:** 2026-11-20
- **Motivo:** presupuesto disponible. La regla anterior ("5 si el costo ≤ 70%, si no 3") queda sustituida por un valor fijo.
- **Consecuencia:** la simulación de potencia debe hacerse con 4 repeticiones.
- **Estado:** APROBADA.

### D-15 · 50 tareas, 10 categorías × 5
- **Fecha:** 2026-11-21
- **Decisión:** 50 tareas organizadas en 10 categorías de 5 tareas. Categorías: Bell/GHZ, Deutsch-Jozsa, Bernstein-Vazirani, Grover, QFT, teleportación, superdense coding, estimación de fase (QPE), un algoritmo variacional y QAOA. Por categoría: 2 pequeñas, 2 medianas y 1 grande, dentro del límite de 8 qubits.
- **Motivo:** el usuario eligió 50 tareas para mejorar la potencia de H1 (D-25). Se amplió de 6 a 10 categorías para mantener 5 tareas por categoría.
- **Versión anterior:** 30 tareas, 6 categorías × 5 (aprobada el 2026-11-21 y sustituida el mismo día).
- **Consecuencia:** 1200 episodios por modelo y configuración, frente a 720 con 30 tareas. El coste sube en la misma proporción.
- **Estado:** APROBADA (REGISTRO DE CAMBIO sobre la versión de 30 tareas).

### D-05 · Solo tareas propias; sin Qiskit HumanEval como held-out
- **Fecha:** 2026-11-21
- **Motivo:** Qiskit HumanEval es público desde 2024, así que es posible que los modelos lo hayan visto durante el entrenamiento. Chang et al. (preprint) documenta el problema de los benchmarks públicos.
- **Estado:** APROBADA.

### D-06 · Sin control B-tok
- **Fecha:** 2026-11-21
- **Motivo:** el usuario decidió no incluirlo. Consecuencia: la conclusión de H1 se limita a "C supera a B". No podemos atribuir la mejora a la verificación frente a gastar más tokens.
- **Estado:** APROBADA. Registrado como limitación.

### D-14 · Parada temprana
- **Fecha:** 2026-11-21
- **Motivo:** presupuesto. B termina al pasar sus comprobaciones de ejecución, y C al pasar sus pruebas del bucle. Ninguna termina por las pruebas reservadas.
- **Estado:** APROBADA (criterio de parada).

### D-14b · Iteraciones máximas: 5 por episodio
- **Fecha:** 2026-11-21
- **Motivo:** tope que limita el coste sin ser arbitrario para tareas de 1 a 8 qubits. Con `medium`, cinco iteraciones dan un coste acotado y permiten que C corrija errores que un solo reintento no corrige.
- **Decidido por:** asistente, por delegación del usuario.
- **Estado:** APROBADA POR DELEGACIÓN.

### D-02 · Tope de tokens por episodio, fijado tras el piloto
- **Fecha:** 2026-11-21
- **Decisión:** la **regla** se fija ahora y el **valor** se fija después del piloto (Fase 5).
  - Tope por episodio: T = 5 × q95 de tokens por llamada medidos en el piloto, redondeado a miles hacia arriba.
  - Justificación: 5 es el máximo de iteraciones (D-14b). Con T, un episodio cubre el 95% de las llamadas en el peor caso razonable.
  - Un episodio que supera T se trunca y cuenta como **no resuelto**. Se reporta el número de truncados por condición y modelo.
  - Si el coste total estimado de la Fase 6 excede la cuota disponible, la desviación se registra aquí antes de cambiar el número de repeticiones.
- **Motivo:** el coste real por llamada con `medium` no se conoce todavía. Fijar el valor antes de medirlo sería adivinar.
- **Presupuesto de referencia:** unos **3 USD** a precio de lista para las ~2 800 llamadas de los dos modelos (supuestos: 3 000 tokens de entrada y 1 500 de salida por llamada, precio base, sin caché). Lo aprueba el usuario como referencia, sin conocer el límite de su cuota.
- **Control durante el piloto:** si el coste medido por llamada implica un total mayor que **el doble** de la referencia (unos 6 USD), la ejecución se detiene y se reporta antes de la Fase 6.
- **Límite de cuota:** el usuario no puede compartirlo. Se trata como desconocido, y la referencia de 3 USD es el control.
- **Estado:** REGLA APROBADA. Referencia de 3 USD APROBADA por el usuario. Valor del tope por episodio fijado en D-36 (T = 20 000).

---

## Análisis estadístico

### D-03 · Unidad de análisis: la tarea
- **Fecha:** 2026-11-21
- **Motivo:** las repeticiones de la misma tarea no son independientes. Bootstrap pareado sobre tareas.
- **Estado:** APROBADA.

### D-09 · Shots 8192, α = 0,01 por prueba con Bonferroni por programa
- **Fecha:** 2026-11-21
- **Motivo:** equilibrio entre potencia y coste de simulación. La corrección por programa evita falsos positivos.
- **Estado:** APROBADA.

### D-17 · Análisis por modelo y regresión mixta de sensibilidad
- **Fecha:** 2026-11-21
- **Decisión:** evaluar H1 por modelo. Soporte fuerte: se cumple en ambos modelos. Soporte parcial: solo en uno, y se declara. El agregado se reporta con el modelo como efecto fijo. Análisis de sensibilidad con regresión logística mixta con efecto aleatorio de tarea.
- **Motivo:** evita que un solo modelo sostenga la conclusión.
- **Decidido por:** asistente, por delegación del usuario.
- **Estado:** APROBADA POR DELEGACIÓN.

### D-16 · Definición de la razón de H2
- **Fecha:** 2026-11-21
- **Decisión:** calcular los tokens totales de cada par tarea-condición (incluyendo razonamiento). Reportar la razón de medianas entre C y B, con IC95% por bootstrap sobre tareas y el IQR. No promediar razones tarea por tarea.
- **Motivo:** la razón de medianas es estable cuando B resuelve pocas tareas.
- **Decidido por:** asistente, por delegación del usuario.
- **Estado:** APROBADA POR DELEGACIÓN.

### D-19 · Control de tamaño en H3
- **Fecha:** 2026-11-21
- **Decisión:** igualar el total de shots por suite de pruebas entre condiciones. Si una suite tiene más pruebas, tiene menos shots por prueba, y viceversa.
- **Motivo:** más pruebas casi siempre detectan más mutantes. Sin este control, H3 mediría cantidad y no calidad de las aserciones.
- **Decidido por:** asistente, por delegación del usuario.
- **Estado:** APROBADA POR DELEGACIÓN.

---

## Pruebas, equivalencia y mutación

### D-11 · Held-out con entradas, shots, semillas, propiedades y referencia independiente
- **Fecha:** 2026-11-21
- **Motivo:** combina varias fuentes de error y evita depender de una sola referencia.
- **Estado:** APROBADA (opción C).

### D-12 · Mutantes separados por familias
- **Fecha:** 2026-11-21
- **Motivo:** el bucle de C y la medición de H3 no pueden usar los mismos mutantes, porque la métrica quedaría sesgada.
- **Familias del bucle:** cambiar compuerta y alterar ángulo.
- **Familias reservadas para H3:** eliminar compuerta, intercambiar qubits y añadir compuerta.
- **Estado:** APROBADA (opción A).

### D-22 · Equivalencia hasta 8 qubits
- **Fecha:** 2026-11-21
- **Motivo:** los métodos exactos escalan hasta cierto número de qubits (Wei et al., DAC 2022). Por encima de ese límite, solo se usan pruebas estadísticas.
- **Estado:** APROBADA (punto 5 del plan revisado).

### D-10 · Tolerancias de equivalencia
- **Fecha:** 2026-11-21
- **Motivo:** en el caso ideal, 1e-8 módulo fase global. Con ruido, umbral de fidelidad calibrado como percentil 1 de referencia contra referencia, con semillas distintas.
- **Estado:** APROBADA (opción A).

### D-08 · Ruido despolarizante con tasas fijas
- **Fecha:** 2026-11-21
- **Motivo:** modelo explícito y reproducible. Cumple el requisito de "con y sin modelo de ruido". Las tasas son de orden de magnitud típico de hardware actual, pero no se calibraron contra ningún dispositivo: el resultado es un escenario de sensibilidad, no una predicción.
- **Valores:** 0,001 por compuerta de 1 qubit y 0,01 por compuerta de 2 qubits.
- **Decidido por:** asistente, por delegación del usuario.
- **Estado:** APROBADA POR DELEGACIÓN.

---

## Idioma, formato y otros

### D-25 · Potencia insuficiente para el umbral de 10 puntos (hallazgo; resuelto con 50 tareas)
- **Fecha:** 2026-11-21
- **Hallazgo:** `analisis/potencia.md` (generado por `analisis/potencia.py`, semilla 20261121). Con 30 tareas y 4 repeticiones, la potencia para δ = 0,10 es de 0,34 a 0,46 según el baseline de B. Con 50 tareas es de 0,31 a 0,51. Para δ = 0,15 sube a 0,61–0,78 con 30 tareas y 0,62–0,88 con 50 tareas.
- **Causa:** el criterio de apoyo exige que la diferencia observada sea ≥ 0,10. Si el efecto real es exactamente 0,10, el resultado observado queda por debajo la mitad de las veces.
- **Decisión tomada:** el usuario eligió **50 tareas** (D-15). El umbral de 10 puntos se mantiene. Con 50 tareas, la potencia sigue siendo baja para efectos cercanos a 10 puntos (0,31–0,51), por lo que el artículo debe declarar que **H1 tiene potencia adecuada solo para efectos de unos 15 puntos o más**.
- **Opciones si se quiere más potencia:** (a) subir a 50 tareas (más coste); (b) mantener 30 tareas y reportar H1 como confirmatoria solo para efectos grandes (≥ 15 puntos); (c) fijar un umbral distinto. Requiere tu decisión.
- **Estado:** RESUELTO por la elección de 50 tareas (D-15). Las limitaciones de potencia se declaran en el artículo.

### D-26 · Piloto con 5 tareas adicionales
- **Fecha:** 2026-11-21
- **Decisión:** el piloto usa 5 tareas **fuera** del conjunto de 50. No entran en el análisis confirmatorio.
- **Motivo:** si el piloto usara tareas del conjunto de 50, las tareas se usarían para ajustar el presupuesto y luego para evaluar H1. Eso introduce un sesgo de selección. El costo es 5 tareas adicionales en el diseño del piloto.
- **Estado:** APROBADA por el usuario (2026-11-21).

### D-27 · Límite de contexto por llamada: menos de 100 000 tokens
- **Fecha:** 2026-11-21
- **Hallazgo:** el catálogo de OpenCode Go tiene dos tramos de precio para Haiku 5.5. Por encima de 100 000 tokens de contexto, el precio es cinco veces mayor (entrada 0,50 $/M, salida 2,50 $/M, lectura de caché 0,05 $/M). El registro de una solicitud de esta conversación (301 059 tokens de caché, 575 de salida) cuesta 0,0167 $ con ese tramo, que es exactamente lo que muestra el panel.
- **Decisión:** el arnés registra el contexto de cada llamada y **no envía llamadas por encima de 100 000 tokens**. Un episodio que lo supera se trunca y cuenta como no resuelto, igual que con el tope de D-02. Los prompts del experimento son del orden de 3 000 tokens, muy por debajo del límite.
- **Motivo:** mantener el precio de lista y que el coste sea predecible.
- **Coste estimado con precio base:** unos 3 $ para los 2800 llamadas de los dos modelos (ver la estimación anterior). Con el tramo alto, el mismo volumen costaría varias veces más.
- **Consecuencia para esta conversación:** cada turno nuevo relee todo el contexto. Por eso el coste sube con la longitud del chat. La Fase 6 debe ejecutarse desde el arnés, no desde esta conversación.
- **Estado:** APROBADA por el usuario (2026-11-21).

### D-28 · Variante `medium` explícita en el arnés
- **Fecha:** 2026-11-21
- **Hallazgo:** el registro de esta sesión indica `Reasoning: adaptive`. La variante `medium` no se aplica por defecto en la sesión interactiva.
- **Decisión:** el arnés envía la variante `medium` en cada llamada y la registra en cada episodio. No depende de la configuración por defecto.
- **Estado:** APROBADA por el usuario (2026-11-21).

### D-20 · Redacción en español
- **Fecha:** 2026-11-20
- **Motivo:** el usuario decidió escribir en español y traducir después.
- **Estado:** APROBADA.

### D-18 · Plantilla IEEE conference en español
- **Fecha:** 2026-11-21
- **Decisión:** `IEEEtran` en modo `conference`, con `\usepackage[spanish]{babel}`. La traducción al inglés, si se necesita para una venue, se hace después.
- **Motivo:** formato IEEE estándar para congresos; el idioma sigue la decisión D-20.
- **Decidido por:** asistente, por delegación del usuario.
- **Estado:** APROBADA POR DELEGACIÓN.

### D-23 · Alcance de fuentes: solo lo que se puede verificar
- **Fecha:** 2026-11-21
- **Motivo:** la Fase 0 solo afirma contenido de fuentes con texto completo. Las demás quedan como `[VERIFICAR]` (ver REVISION_FUENTES.md).
- **Estado:** REGISTRO DE CAMBIO del plan original (que pedía usar las fuentes en su totalidad).

### D-24 · DOI manual en `aportes.json`
- **Fecha:** 2026-11-21
- **Motivo:** el conversor detectaba DOI de financiadores o artefactos (QuraTest y Quito). Ahora se puede fijar el DOI por archivo.
- **Estado:** REGISTRO DE CAMBIO técnico.

---

### D-29 · Enunciados de las tareas en inglés
- **Fecha:** 2026-11-21
- **Decisión:** los enunciados que se envían a los modelos están en inglés. El código y los identificadores también. El artículo sigue en español.
- **Motivo:** los modelos y las APIs de Qiskit están documentados en inglés; el idioma del prompt es una variable que conviene fijar en el preregistro.
- **Estado:** APROBADA por el usuario (2026-11-21).

### D-30 · Nivel α con una sola prueba por programa
- **Fecha:** 2026-11-21
- **Decisión:** α = 0,01 es el nivel por programa. Si un programa aplica n pruebas, cada una usa 0,01/n (Bonferroni). Las tareas de distribución aplican una sola chi-cuadrado, así que su α es 0,01.
- **Interpretación:** el preregistro dice "α = 0,01 por prueba con Bonferroni por programa". Se implementa como nivel familiar por programa dividido entre pruebas. Si se quiere otra lectura, se cambia aquí antes de congelar.
- **Estado:** APROBADA por el usuario (2026-11-21). Lectura: 0,01 es el nivel por programa; con una prueba por programa el valor efectivo es 0,01.

### D-31 · Limitaciones de las tareas de distribución
- **Fecha:** 2026-11-21
- **Hallazgo:** en las tareas de estado (preparación de Bell, GHZ, teleportación y codificación densa), el criterio de distribución compara solo la base computacional o la base X fijada en la referencia. Un error de fase que no cambie esas distribuciones no se detecta.
- **Consecuencia:** H1 y H3 se miden sobre lo que el criterio ve. Se declara en el artículo.
- **Estado:** REGISTRO DE LIMITACIÓN.

### D-32 · Transporte HTTP
- **Fecha:** 2026-11-21
- **Verificado en la documentación (no en una llamada):** base `https://opencode.ai/inference/go`. Catálogo `https://opencode.ai/inference/go/v1/models` y página de Go. GPT-6 Luna: API Responses en `/openai/v1/responses`, con `reasoning.effort` (valores incluyen `medium`). Claude Haiku 5.5: API Messages en `/anthropic/v1/messages`, con `thinking: {type: adaptive}` y `output_config.effort`. Haiku 5.5 no admite `temperature`. Ver también la guía de Anthropic: los modelos 4.7 o posteriores rechazan `budget_tokens`.
- **Cabeceras requeridas por OpenCode Go:** User-Agent propio (`articulo-arnes/0.1`) y `x-opencode-session` estable por conversación. Implementado en `arnes/transporte.py`.
- **Comprobación real (2026-11-21):** Haiku 5.5 responde OK con `x-api-key`, variante `medium` y sin `temperature`. GPT-6 Luna devolvió HTTP 400 (`temperature` no soportado); se quitó de la petición y se registra como parámetro ignorado. **Pendiente:** repetir `python -m arnes.comprobar` para confirmar GPT-6 Luna sin temperatura.
- **Claves:** solo variable de entorno `OPENCODE_GO_API_KEY`. No está definida en este entorno; la comprobación falla con mensaje claro si falta.
- **Estado:** IMPLEMENTADO Y PROBADO CON TRANSPORTE SIMULADO. Pendiente de comprobación real.

### D-33 · Retención de datos de los proveedores (limitación)
- **Fecha:** 2026-11-21
- **Hallazgo (documentación de OpenCode Go, Privacy):** GPT-6 Luna y Claude Haiku 5.5 retienen las peticiones 30 días para monitoreo de abuso. Las tareas son originales y no contienen datos personales, pero el artículo debe declararlo.
- **Acción del usuario:** comprobar en Settings › Privacy del workspace que el ajuste por defecto (sin endpoints que entrenen con los datos) sigue activo.
- **Estado:** REGISTRO DE LIMITACIÓN.

### D-34 · Piloto: estado
- **Fecha:** 2026-11-21
- **Hecho:** 5 tareas fuera del catálogo (`tareas/piloto.py`, P1 a P5, con pruebas unitarias). Ejecutor (`arnes/piloto.py`) con control de coste de 6 USD (precio de lista, tramos base y alto de cada modelo) y registro por llamada.
- **Bloqueado:** no se ha ejecutado. Falta la clave `OPENCODE_GO_API_KEY` en el entorno.
- **Decisión tomada por delegación del usuario:** el piloto se ejecutará en cuanto la comprobación de D-32 funcione, dentro del control de 6 USD.
- **Estado:** BLOQUEADO por la clave.

### D-35 · Resultado del piloto y tope de tokens
- **Fecha:** 2026-11-21
- **Ejecución:** `arnes/piloto.py` completo: 120 episodios, 120 llamadas, coste 0,0176 USD a precio de lista. No se detuvo por control. Datos en `resultados/piloto/`.
- **Tope de tokens (D-02):** tokens por llamada: mediana 322, q95 702, máximo 911. **T = 5 × q95 → 4 000 tokens por episodio.** Con T = 4 000 no se trunca ningún episodio del piloto (`analisis/fijar_tope.py`, `resultados/piloto/tope.md`).
- **Limitación 1 (grave):** todos los episodios se resolvieron en la primera llamada. El piloto no ejercita reintentos ni el crecimiento del prompt con retroalimentación. El q95 mide solo primeras llamadas. Con prompts que incluyen código previo, las llamadas posteriores serán más largas. **Riesgo:** T puede quedarse corto en tareas difíciles.
- **Limitación 2 (razonamiento):** GPT-6 Luna produce razonamiento en todas las llamadas. Haiku 5.5 lo produce en 5 o 6 de 20 llamadas por condición: `adaptive` decide cuándo pensar. Esto afecta a H2 (tokens incluyendo razonamiento) y debe declararse.
- **Estimación de presupuesto (D-02):** la referencia de 3 USD asumía 3 000 tokens de entrada y 1 500 de salida por llamada. El piloto mide 322 tokens por llamada en tareas fáciles. Es una cota superior, pero las tareas reales tendrán más tokens e iteraciones.
- **Decisión pendiente del usuario:** aceptar T = 4 000 tal como dice la regla, o fijarlo más alto por la limitación 1. Propuesta del asistente: aceptar la regla y registrar el riesgo, porque cambiarla después de ver los datos sería un ajuste a posteriori.
- **Estado:** RESULTADO REGISTRADO. Pendiente de la decisión sobre T.

### D-36 · Tope de tokens por episodio: T = 20 000 (desviación de D-02)
- **Fecha:** 2026-11-21
- **Decisión:** T = 20 000 tokens por episodio, en lugar de T = 4 000 que resultaba de la regla 5 × q95 del piloto.
- **Motivos:**
  1. El piloto no ejercitó reintentos (120 de 120 episodios resueltos en la primera llamada). Su q95 no representa las llamadas posteriores, que incluyen el código anterior y el error.
  2. Con T = 4 000, un episodio de C o B con varias llamadas se truncaría con facilidad y contaría como no resuelto. Eso sesga H1 a favor de A (una sola llamada) y convierte el tope en un artefacto de la comparación.
  3. El coste no es la restricción: 0,0176 USD para 120 episodios del piloto, muy por debajo de la referencia de 3 USD. El tope solo debe impedir ejecuciones descontroladas.
- **Consecuencia:** el valor no sale de la regla original. Se declara como desviación en el preregistro antes de la Fase 6. No se usan los datos de los episodios del experimento para ajustarlo.
- **Verificación prevista:** reportar cuántos episodios se truncan con T por condición y modelo. Si alguno se acerca a T, se declara.
- **Estado:** APROBADA por el usuario (2026-11-21).

### D-37 · Ejecutor de la Fase 6 añadido después de `prereg-v1`
- **Fecha:** 2026-11-21
- **Hecho:** `arnes/experimento.py` ejecuta las 50 tareas × 3 condiciones × 2 modelos × 4 repeticiones = 1 200 episodios. Muestra progreso, guarda cada episodio y cada llamada al terminarlos, puede reanudarse y se detiene si el coste supera 6 USD. Escribe `metadatos.json` con el commit, las versiones y los parámetros.
- **Efecto sobre el diseño:** ninguno. Usa los parámetros congelados: T = 20 000 (D-36), 4 repeticiones, semillas de bucle y condiciones del preregistro.
- **Por qué se añadió después:** el ejecutor no existía al congelar. El tag `prereg-v1` no se mueve.
- **Estado:** REGISTRO.

### D-38 · Resultado confirmatorio del experimento (2026-11-22)
- **Datos:** 1 200 episodios, sin duplicados, coste 1,18 USD a precio de lista, 4 truncados (2 por modelo en C).
- **H1 (C − B, agregada):** diferencia +0,037, IC95% [+0,013, +0,068]. **No cumple** el criterio de ≥ 0,10. Soporte: **no apoyada**. Por modelo: Haiku +0,025 [0,000, +0,055]; GPT-6 Luna +0,050 [+0,005, +0,105]. Ninguno cumple el umbral.
- **Secundarias (Holm):** C − A +0,048, p Holm = 0,002. B − A +0,010, p Holm = 0,544.
- **Causa principal: efecto techo.** B resuelve ~94–97 % de las tareas. Con B en ese nivel, la ganancia máxima posible sobre B es de ~5 puntos. El preregistro (§6) asumió bases de 40–70 % para calcular la potencia (D-25). **El diseño no podía detectar 10 puntos con este conjunto de tareas.** Es un resultado negativo que se reporta tal cual; no se cambia el criterio después de ver los datos.
- **H2 (costo):** razón de medianas C / B = 1,04 agregada [0,91, 1,37]; por modelo 1,02 (Haiku) y 1,09 (GPT). **Cumple** (≤ 2).
- **H3:** no calculado. **Pregunta abierta:** el preregistro no define con precisión qué suite de pruebas se mide ni con qué mutantes (§9 y D-19 mencionan suites de C y de solo ejecución, pero no bastan para calcular la métrica). No se define ahora para no ajustar el criterio a los datos. Requiere decisión del usuario y, si cambia la definición, una desviación registrada.
- **Limitación adicional:** los 4 truncados cuentan como no resueltos (D-36). No afectan a la conclusión: el resultado de C − B no cambia de signo aunque se resolvieran.
- **Script:** `analisis/analizar_experimento.py` → `resultados/experimento/analisis.md`.
- **Estado:** RESULTADO REGISTRADO.

### D-39 · Definición de H3 (desviación registrada, 2026-11-22)
- **Motivo:** el preregistro no definía H3 con precisión. Comparar la detección de mutantes de C con la de B da ~0 % para B, porque B solo comprueba que el código ejecuta, y no mide la calidad de las aserciones.
- **Definición:** H3 mide la **suite de pruebas del bucle de C** sobre **mutantes de referencia de las familias H3** (eliminar compuerta, intercambiar qubits, añadir compuerta). Las familias del bucle no se usan aquí, porque C las vería durante su ejecución.
- **Muestra:** 6 mutantes por familia y tarea (18 por tarea, semilla 20261121), sobre las 50 tareas. Los mutantes equivalentes se excluyen; se reporta cuántos quedan en cada grupo.
- **Línea base:** la comprobación de solo ejecución de B. Se reporta como dato, no como comparación formal.
- **Criterio:** se mantienen el umbral de 10 pp y el IC95% > 0, con bootstrap sobre tareas. Si la línea base superara el 90 %, H3 se declararía no evaluable. Con la definición actual, la línea base esperada es cercana a 0 %.
- **Coste:** sin llamadas a modelos.
- **Estado:** APROBADA por el usuario (2026-11-22), registrada antes de calcularla.

### D-40 · Resultado de H3 y análisis exploratorio (2026-11-22)
- **H3 (según D-39):** 730 mutantes de familias H3 (64 equivalentes excluidos, 18 indeterminados incluidos). Puntuación de la suite de C: **0,696**. Línea base de B: **0,000**. Diferencia +0,696, IC95% [+0,583; +0,802]. **Se cumple** el criterio (≥ 0,10, IC inferior > 0).
- **Lectura obligada:** H3 mide la fuerza de la suite del bucle, no el efecto de C sobre los modelos. Es una propiedad de la verificación, y no sustituye a H1. La comparación con B es con una línea base que nunca detecta mutantes de circuito, así que el resultado es esperable por construcción. Se declara así en el artículo.
- **Exploratorio (no confirmatorio):** la ganancia de C sobre A y B se concentra en Bernstein-Vazirani (Haiku A 15/20, B 14/20, C 19/20) y QFT (GPT-6 Luna A 10/20, B 10/20, C 19/20). Las demás categorías están cerca del techo. Es una pista para un estudio de seguimiento, no una conclusión.
- **Archivos:** `resultados/experimento/h3.md`, `analisis/resultados_h3.json`, `resultados/experimento/exploratorio_categorias.md`.
- **Estado:** RESULTADOS REGISTRADOS. Análisis de sensibilidad (regresión mixta, D-17) pendiente.

### D-41 · Sensibilidad de H1 y desviación en el modelo mixto (2026-11-22)
- **Desviación:** D-17 pedía regresión logística mixta con efecto aleatorio de tarea. `statsmodels` no tiene un GLMM logístico frecuentista. Se usa `BinomialBayesMixedGLM` (aproximación variacional, bayesiana). Es un resultado aproximado: sus intervalos pueden ser más estrechos que los verdaderos. Se complementa con un GEE logístico con estructura intercambiable por tarea, que es frecuentista.
- **Resultado:** efecto de C frente a B en logit: +1,85 [+0,88; +2,81] (mixto) y +1,60 [+0,33; +2,87] (GEE). Diferencia de probabilidad aproximada: +0,040 y +0,038. **Ninguno cumple** el umbral de 10 puntos, y ambos coinciden con el análisis principal.
- **Archivos:** `analisis/sensibilidad_mixta.py`, `resultados/experimento/sensibilidad.md`. `requirements.lock.txt` añade `statsmodels`.
- **Estado:** RESULTADO REGISTRADO. Análisis de la Fase 7 completo.

### D-42 · Título del artículo (2026-11-22)
- **Anterior:** "Verification-in-the-Loop LLM Agents for Quantum Code Generation: An Empirical Study with Dynamic Assertions and Mutation Testing".
- **Nuevo (aprobado por el usuario):** "Verification Feedback for LLM Agents Generating Quantum Circuits: A Pre-registered Study with Negative Results on Effect Size".
- **Motivo:** "dynamic assertions" tiene un sentido técnico (aserciones dentro del circuito) que el bucle no implementa; "mutation testing" es solo la evaluación de H3, no un componente del agente; y el título anterior sugería un efecto que H1 no confirmó.
- **Estado:** APROBADA por el usuario.

### D-43 · Auditoría de completitud del análisis y desviaciones del preregistro (2026-11-22)
- **Motivo:** el usuario pidió comprobar si el análisis estaba completo. Se contrastó `PREREGISTRO.md` (§2 a §12) con el código y los datos.
- **Regenerado:** `resultados/experimento/analisis.md` incluye ahora H3 (desde `analisis/resultados_h3.json`), pass@2 y pass@4, iteraciones, tokens por tipo, coste por resuelta y una tabla de cumplimiento. Las cifras de H1 y H2 no cambian.
- **Hallazgo 1:** B nunca reintentó. Sus 400 episodios terminan en la primera iteración. C−B no mide el efecto de reintentos de B. Se declara en el artículo.
- **Hallazgo 2:** el bucle de C no implementa comprobaciones estáticas ni aserciones dinámicas (§3, §8). Solo implementa equivalencia de unitarias y chi-cuadrado.
- **Hallazgo 3:** la suite reservada no implementa propiedades metamórficas (§8).
- **Hallazgo 4:** no se encontró equivalencia parcial para circuitos con auxiliares (§9).
- **Hallazgo 5:** el régimen con ruido despolarizante (§10) no se ejecutó, y no existe la calibración del umbral (§9).
- **Hallazgo 6:** no se registraron tiempos por llamada (§7). `llamadas.jsonl` solo guarda la hora de inicio.
- **Decisión:** no se reejecuta ni se cambia el diseño después de ver los datos. Las desviaciones se declaran en el artículo (Limitaciones). Cualquier implementación de lo que falta se haría como estudio de seguimiento, con su propio preregistro.
- **Figuras y tablas:** `analisis/figuras.py` genera `paper/figuras/*.pdf` y `paper/tablas/*.tex`. El artículo las incluye con `\input` e `\includegraphics`.
- **Estado:** APLICADA; pendiente de aprobación del usuario para las desviaciones.

### D-44 · Motivo de la omisión de comprobaciones estáticas y aserciones dinámicas en C (2026-12-02)
- **Motivo:** el usuario indicó que las comprobaciones estáticas y las aserciones dinámicas previstas en `PREREGISTRO.md` (§3 y §8) no se implementaron por limitaciones de tiempo.
- **Consecuencia:** C es una versión reducida del diseño preregistrado. Así se declara en la sección de metodología y en las limitaciones del artículo (`paper/articulo.tex`).
- **Alcance:** no cambia datos ni resultados. Es solo la explicación de la desviación, que ya estaba declarada como hallazgo en D-43.
- **Estado:** APLICADA por instrucción del usuario.

### D-45 · Corrección post hoc del oráculo chi-cuadrado y reanálisis por replay (2026-11-30)
- **Commits:** `dfee576` (`dfee576dcb3c8d9d7da13c5c9559c53032fd386d`, `2026-11-30T01:14:20-05:00`, corrección del oráculo en `arnes/verificacion.py`), `e2923b8` (`e2923b8a676836f1690a1291d93da73557d343d0`, `2026-11-30T01:15:30-05:00`, replay integrado de episodios y H3) y `6f93015` (`6f9301565c43d17d68df5c7b2d3a4bcf8ce0b95f`, `2026-12-01T23:36:47-05:00`, columna `nuevo_final` preservando truncamiento).
- **Defecto detectado:** en Ronda 1, `chi_cuadrado` evaluaba únicamente los estados con probabilidad esperada positiva en la referencia. En circuitos deterministas (12 de 50 tareas: `D1, D2, G1–G5, H1–H5`, 24 % del catálogo), cualquier estado de probabilidad esperada nula recibía masa observada sin penalización y aprobaba con $p = 1$.
- **Corrección:** rechazar de inmediato toda salida que observe conteos en estados con probabilidad esperada nula (regla de soporte cero / regla de Cochran).
- **Impacto exacto en replay (1 200 episodios históricos conservados sin sobrescribir en `resultados/experimento/*_replay.*`):**
  - **70 cambios de veredicto** (todos de `1` a `0`): **A = 22**, **B = 24**, **C = 24**.
  - Desglose por causa: **67** por estados con probabilidad esperada nula observados + **3** por tiempo límite de 60 s en ejecución local.
  - Desglose por tarea: 63 en codificación superdensa (`G5 = 24`, `G3 = 20`, `G4 = 18`, `G2 = 1`), más `H2 = 2`, `I1 = 2`, `H1 = 1`, `H5 = 1`, `I2 = 1`.
  - Truncamiento preservado (D-36): los 4 episodios truncados a 20 000 tokens (todos en C: `C3`, `E4` y dos en `F4`) se mantienen en `0`, descartando 3 aprobaciones del replay bruto.
  - Tasas pass@1 resultantes: A `355/400 = 0,8875`, B `357/400 = 0,8925`, C `372/400 = 0,9300`; diferencia primaria `C − B = +0,0375` [IC95% `+0,0025; +0,0725`], `p = 0,0474` (H1 sigue sin cumplirse frente al umbral `+0,10`).
  - H3 recalculado sobre los 666 mutantes evaluados: media macro por tarea `0,915` [IC95% `+0,886; +0,942`], agregado por mutantes `609/666 = 0,914` (+151 mutantes detectados respecto al histórico `458/666 = 0,688`).
- **Limitación crítica:** el replay corrige la evaluación final de los circuitos ya generados, **no** las trayectorias en el bucle de C durante Ronda 1 (donde el oráculo defectuoso dejó a C sin señal de error en las 12 tareas deterministas). Por ello, la revisión externa (B1) exige reejecutar con el oráculo corregido activo desde el episodio 1.
- **Estado:** APLICADA (reanálisis post hoc documentado; los artefactos históricos de Ronda 1 permanecen intactos).

### D-46 · Revisión de ingeniería y protocolo para la Ronda 2 en respuesta a la revisión `Articulo_20` (2026-12-12)
- **Motivo:** atender de forma sistemática todas las observaciones técnicas (B1–B7) del informe de revisión por pares `Revision_Articulo_20_Verificacion_Circuitos_Cuanticos.docx` (Antonio Arroyo Paz, EPIS-UNSA, `2026-12-04`) antes de ejecutar la Ronda 2 con llamadas reales a LLM.
- **Cambios de diseño e infraestructura adoptados:**
  1. **B1 (oráculo corregido en bucle y aislamiento):** el oráculo chi-cuadrado corregido (`dfee576`) opera en el bucle y en la suite reservada desde el episodio 1; las corridas de Ronda 2 escriben en directorios aislados (`resultados/experimento_v2/`) sin tocar jamás `resultados/experimento/`.
  2. **B2 (verificación en dos niveles):** separación explícita entre `C_spec` (Nivel 1: AST + oráculos analíticos, invariantes y metamórficos derivados únicamente de la especificación, sin invocar `tarea.construir()`) y `C_ref` (Nivel 2: circuito de referencia, reportado explícitamente como cota superior).
  3. **B3 (catálogo más difícil, umbral relativo `RRR` y diagnóstico `pass@4`):** ampliación con 17 tareas nuevas (`K1–K5` algoritmos avanzados de 5–9 qubits, `L1–L4` circuitos dinámicos Qiskit 2.x, `M1–M4` primitivas V2, `N1–N4` síntesis y transpilación; 67 tareas en total), incorporación de la reducción relativa de error respecto al margen `RRR >= 0,50` junto al umbral absoluto `+10 pp`, y diagnóstico cuantitativo `pass@4` frente a `pass@1` (concentración vs cobertura).
  4. **B4 (línea base de presupuesto igualado `B_tok`):** incorporación de `B_tok` (retroalimentación de ejecución más autocrítica ciega sin veredicto de pruebas) junto a `A` y `B`, de modo que la comparación primaria de Ronda 2 es `C_spec` frente a `B_tok`.
  5. **B5 (trazabilidad del preregistro y desviaciones):** creación de `DESVIACIONES.md` con procedencia exacta de commits de `PREREGISTRO.md` y tabla completa de desviaciones (`D-06` a `D-45`), y redacción de `PREREGISTRO_V2.md` para congelación explícita (`git tag prereg-v2`) y registro externo opcional en OSF antes de ejecutar Ronda 2.
  6. **B6 (claridad del análisis primario y reconciliación estadística):** declaración explícita del bootstrap pareado sobre tareas como análisis primario, incorporación del bootstrap pareado con `modelo` como factor de efecto fijo (`delta_fe` y prueba formal de interacción `modelo × condición`), y tabla cuantitativa de reconciliación Bootstrap / GEE (marginal) / GLMM VB (condicional, con atenuación de no colapsabilidad de Zeger–Liang–Albert y nota de subestimación variacional VB).
  7. **B7 (generalidad de modelos y telemetría de pasarela):** transporte multi-proveedor y multi-CLI (`TransportePluggable`: `codex-cli`, `copilot-cli`, `opencode-cli`, `opencode-go`, `openai`, `anthropic`, `openrouter`), fijando para la Ronda 2 tres modelos en tres proveedores (`codex/gpt-6-luna` vía `codex-cli 0.174.0`, `copilot/auto` → `mai-code-2-flash` vía `GitHub Copilot CLI 1.0.121` acotado por cuota, y el modelo grande `opencode/nemotron-3.5-super-vl-free` vía `opencode 1.19.6` con MCPs locales desactivados por `OPENCODE_CONFIG_CONTENT`), registrando por llamada latencia (`latencia_ms`), `modelo_resuelto` y cabeceras/metadatos sanitizados, además de `codex_cli_version`, `copilot_cli_version` y `opencode_cli_version` en `metadatos.json`.
  8. **Suites complementarias y margen de tokens para envoltorios CLI (`--tope-tokens 250000`):** Ronda 2 se divide en dos corridas aisladas: **Ronda 2A** (`resultados/experimento_v2_base/`: 50 tareas base × 5 condiciones × `codex/gpt-6-luna` y `opencode/nemotron-3.5-super-vl-free` × 2 reps = 1 000 episodios, más `copilot/auto` en las 12 tareas deterministas `D1, D2, G1–G5, H1–H5` × 5 condiciones × 1 rep = 60 episodios) y **Ronda 2B** (`resultados/experimento_v2_extendido/`: 17 tareas extendidas `K1–N4` × 5 condiciones × 3 modelos × 2 reps = 510 episodios). Debido a que los envoltorios CLI `codex-cli` y `opencode-cli` añaden ~38k–42k tokens fijos de prompt de sistema por llamada (frente a ~3,3k en `copilot-cli`), la Ronda 2 utiliza `--tope-tokens 250000` (preservando `20 000` como valor por defecto en código para APIs REST directas) y registra por separado `tokens_entrada`, `tokens_salida`, `tokens_razonamiento`, `latencia_ms` y `modelo_resuelto` en `llamadas.jsonl`.
- **Estado:** CONGELADA EN `PREREGISTRO_V2.md` PARA ETIQUETA `prereg-v2` (antes de cualquier ejecución de Ronda 2).

### D-47 · Ajustes de transporte CLI tras smoke test y repeticiones finales de Ronda 2A/2B (2026-12-12)
- **Motivo:** el smoke test previo de 6 episodios (`G3, L1` × `C_spec` × 3 modelos) detectó dos defectos operativos en los adaptadores CLI antes de lanzar la Ronda 2 completa, y se cerraron los conteos de repeticiones factibles manteniendo intacta la etiqueta histórica `prereg-v2`.
- **Correcciones de transporte (`arnes/transporte.py`, `tests/test_transporte.py`):**
  1. **`copilot-cli`:** omitir `--reasoning-effort` cuando el modelo solicitado es `auto` o `copilot/auto`, dado que `GitHub Copilot CLI 1.0.121` rechaza la combinación `--model auto --reasoning-effort ...` con código de salida 1 (se preserva el flag para modelos explícitos).
  2. **`codex-cli` y `opencode-cli`:** anteponer una directiva estricta de un solo turno sin herramientas (`IMPORTANTE: Responde directamente en un solo turno con el código Python solicitado. No ejecutes comandos, no uses herramientas ni leas/escribas archivos.`) a los prompts enviados por CLI, y pasar `--sandbox read-only` y `-c approval_policy="never"` en `codex exec` para impedir bucles agénticos de herramientas y agotamientos de tiempo/tokens.
- **Conteos de repeticiones cerrados para la ejecución en vivo de Ronda 2 (preservando la etiqueta `prereg-v2` sin moverla):**
  - **Ronda 2B (`resultados/experimento_v2_extendido/`):** 17 tareas extendidas (`K1–N4`) × 5 condiciones (`A, B, B_tok, C_spec, C_ref`) × 3 modelos (`codex/gpt-6-luna`, `copilot/auto`, `opencode/nemotron-3.5-super-vl-free`) × **2 repeticiones** = 510 episodios (`--tope-tokens 250000 --proveedor auto`), con salvaguarda honesta de cuota para `copilot/auto`.
  - **Ronda 2A (`resultados/experimento_v2_base/`):** 50 tareas base (`A1–J5`) × 5 condiciones × 2 modelos (`codex/gpt-6-luna`, `opencode/nemotron-3.5-super-vl-free`) × **1 repetición** = 500 episodios (desviación operativa respecto a 2 repeticiones en D-46/`prereg-v2` para factibilidad de ejecución en vivo manteniendo cobertura completa del catálogo de 50 tareas y 5 condiciones), más `copilot/auto` en las 12 tareas deterministas (`D1, D2, G1–G5, H1–H5`) × 5 condiciones × **1 repetición** = 60 episodios (si la cuota de Copilot sigue disponible tras 2B).
- **Estado:** APLICADA antes de la ejecución en vivo de Ronda 2A y Ronda 2B.

### D-48 · Límites de cuota en OpenCode y Codex, enrutamiento dinámico de `copilot/auto` y datasets balanceados finales de Ronda 2 (2026-12-12)
- **Motivo:** durante la ejecución en vivo de la Ronda 2 ocurrieron dos bloqueos duros de cuota de proveedor que impidieron completar el diseño de 3 modelos en los dos directorios sin distorsionar los datos:
  1. **Muro de tiempo límite y cuota gratuita en `opencode-cli`:** `opencode/nemotron-3.5-super-vl-free` sufrió 20 agotamientos de tiempo límite de 300 s en `K1–K4` (completando solo 16 episodios en Ronda 2B). Al conmutar a modelos rápidos de OpenCode (`opencode/big-pickle`, `opencode/deepseek-v4.1-flash-free`, `opencode/nemotron-3.5-lightning-free`, `opencode/hy4-flash-free`, `opencode/mimo-v2.6-flash-free`, `opencode/flint-v1.1-free`, `opencode/iceman-free`), todos devolvieron `AI_APICallError: Free usage limit reached` en la pasarela de OpenCode (`OPENCODE_GO_API_KEY` no definida y `opencode auth list` sin suscripción activa de OpenCode Go). Los 16 episodios parciales de `nemotron` se separaron de `episodios.csv` en `resultados/experimento_v2_extendido/nemotron_parcial_episodios.csv` (`nemotron_parcial_llamadas.jsonl`).
  2. **Cambio autorizado a `codex/gpt-5.6-terra` y muro de cuota de cuenta ChatGPT en `codex-cli`:** con aprobación del coordinador se eligió `codex/gpt-5.6-terra` (latencia validada de ~4,9 s/llamada) como tercer modelo. Tras completar `codex/gpt-6-luna` en Ronda 2B (**170/170 episodios**), 5 episodios de `codex/gpt-5.6-terra` en Ronda 2B (`K1` completo y `K2 A`) y **85/250 episodios** de `codex/gpt-6-luna` en Ronda 2A (15 tareas completas `A1–C5` más parciales `D1–D3`), `codex-cli 0.174.0` alcanzó el límite duro de la cuenta ChatGPT (`You’ve hit your usage limit... try again at Jan 10th, 2027 10:56 PM`). Los 5 episodios parciales de `codex/gpt-5.6-terra` en Ronda 2B se archivaron en `resultados/experimento_v2_extendido/terra_parcial_*` y los 85 episodios parciales de `codex/gpt-6-luna` en Ronda 2A se archivaron en `resultados/experimento_v2_base/codex_parcial_*`.
  3. **Cobertura completa B1 en Ronda 2A con `copilot/auto`:** con aprobación del coordinador, `copilot/auto` se amplió de las 12 tareas deterministas a las **50 tareas base × 5 condiciones × 1 repetición = 250 episodios** en `resultados/experimento_v2_base/` (**0 errores de transporte**), de modo que el reanálisis con el oráculo chi-cuadrado corregido activo desde el episodio 1 tiene cobertura íntegra del catálogo base.
- **Modelos resueltos por llamada de `copilot/auto` (`llamadas.jsonl`):** `copilot/auto` enrutó dinámicamente por llamada según disponibilidad de la pasarela GitHub Copilot:
  - **Ronda 2B (`209` llamadas de `copilot/auto`):** `gpt-6-luna` (`190`), `mai-code-2-flash` (`16`), `gpt-5.6-luna` (`3`); `codex/gpt-6-luna` (`255` llamadas → `gpt-6-luna`).
  - **Ronda 2A (`345` llamadas de `copilot/auto`):** `gpt-6-luna` (`294`), `mai-code-2-flash` (`49`), `gpt-5.6-luna` (`2`).
- **Datasets balanceados analizados:**
  - **Ronda 2B (`resultados/experimento_v2_extendido/episodios.csv`):** **340 episodios** (17 tareas extendidas `K1–N4` × 5 condiciones `A, B, B_tok, C_spec, C_ref` × 2 modelos `codex/gpt-6-luna, copilot/auto` × 2 repeticiones).
  - **Ronda 2A (`resultados/experimento_v2_base/episodios.csv`):** **250 episodios** (50 tareas base `A1–J5` × 5 condiciones `A, B, B_tok, C_spec, C_ref` × 1 modelo `copilot/auto` × 1 repetición).
- **Estado:** APLICADA; artefactos parciales archivados fuera de los CSV balanceados para preservar integridad estadística sin pérdida de trazabilidad.

## Pendientes para congelar `prereg-v1`

| ID | Punto | Quién |
|---|---|---|
| D-02 | Presupuesto y tope de tokens | usuario (cuota) + piloto |
| D-13 | Instalación real de Qiskit 2.x y Aer en el entorno (Fase 2) | asistente |
