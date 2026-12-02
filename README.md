# Verificación en el bucle para agentes que generan circuitos cuánticos

Este repositorio contiene el estudio empírico que respalda el artículo *Verification Feedback for LLM Agents Generating Quantum Circuits: A Pre-registered Study with Negative Results on Effect Size* (en español en `paper/articulo.tex`, con el título en inglés aprobado). Incluye el arnés que ejecutó los episodios, el catálogo de tareas, los mutantes, el preregistro, los datos crudos, los scripts de análisis y el texto del artículo.

Todo el código y los nombres de archivo están en inglés o en español según el contexto. El artículo y este README están en español.

## Pregunta del estudio

Un agente basado en un modelo de lenguaje que genera circuitos cuánticos suele producir código que se ejecuta sin errores pero que no hace lo que debe (por ejemplo, una compuerta o una fase mal puesta). ¿Mejora la corrección si, además de los errores de ejecución, recibe retroalimentación de pruebas de verificación dentro del bucle?

## Diseño

Se comparan tres condiciones con el mismo enunciado base, los mismos modelos y la misma suite de evaluación reservada, que nunca se muestra al agente:

| Condición | Descripción |
|---|---|
| **A** | Una sola pasada, sin retroalimentación. |
| **B** | Hasta cinco iteraciones con retroalimentación de errores de ejecución. En el experimento, B terminó siempre en la primera iteración. |
| **C** | Hasta cinco iteraciones con retroalimentación de las pruebas del bucle: equivalencia de operadores unitarios (hasta 8 qubits) y prueba chi-cuadrado sobre distribuciones de salida. Las comprobaciones estáticas y las aserciones dinámicas del preregistro no se implementaron por limitaciones de tiempo. |

- **Tareas:** 50 tareas propias en 10 categorías (5 por categoría: 2 pequeñas, 2 medianas y 1 grande). Los enunciados están en inglés.
- **Modelos:** `gpt-6-luna` y `claude-haiku-5-5`, con esfuerzo de razonamiento `medium`, accedidos mediante OpenCode Go.
- **Repeticiones:** 4 por tarea, condición y modelo. Total: 50 × 3 × 2 × 4 = **1 200 episodios**.
- **Software:** Python 3.14.10, Qiskit 2.6.2 y Qiskit Aer 0.18.4 (versiones fijadas en `requirements.lock.txt`).

### Hipótesis

- **H1 (corrección):** C supera a B en pass@1 en al menos 10 puntos porcentuales, con límite inferior del IC95 % mayor que cero.
- **H2 (coste):** la razón de medianas de tokens por tarea entre C y B no supera 2.
- **H3 (detección de mutantes):** la suite del bucle de C detecta al menos 10 puntos más de mutantes no equivalentes que la línea base de solo ejecución. Se definió después de conocer H1 y H2, así que es un análisis secundario.

## Resultados principales

Tras detectar un defecto en el oráculo chi-cuadrado original (aprobaba circuitos que solo emitían estados de probabilidad nula), se reevaluaron los 1 200 circuitos finales sin nuevas llamadas a los modelos. Las cifras principales son las de ese reanálisis; las originales se conservan como referencia.

| Medida | Resultado |
|---|---|
| pass@1 (A / B / C) | 88,75 % / 89,25 % / 93,00 % |
| C − B | +3,75 pp, IC95 % [+0,25; +7,25] |
| H1 | No apoyada: la diferencia queda por debajo del umbral de 10 pp |
| H2 | Razón de medianas C/B = 1,04, cumple |
| H3 (suite de C) | 91,5 % macro, sobre 666 mutantes no equivalentes; B obtiene 0 % |
| Coste del experimento | 1,18 USD a precio de lista (precios por uso de OpenCode Console) |

El resultado es negativo respecto al umbral preregistrado. El artículo describe las limitaciones: B no reintentó, C es una versión reducida, no se ejecutó el régimen con ruido y las tareas variacionales no tienen referencia independiente.

## Estructura del repositorio

```
arnes/          Ejecución de episodios: cliente de modelos, transporte HTTP, evaluador,
                verificación del bucle (C), piloto, comprobación de conexión y experimento.
tareas/         Catálogo de 50 tareas, generador de mutantes y utilidades de enunciados.
analisis/       Scripts de análisis, figuras, tablas, potencia, sensibilidad y validación de tareas.
tests/          Pruebas automatizadas (89 pruebas).
resultados/
  piloto/       Piloto de 120 episodios: registros, tope de tokens y coste.
  experimento/  Experimento completo: episodios, llamadas, metadatos, análisis y reanálisis.
paper/          Artículo (IEEEtran, en español), bibliografía, figuras y tablas.
PREREGISTRO.md  Protocolo preregistrado (versión congelada con la etiqueta prereg-v1).
DECISIONES.md   Registro de decisiones y desviaciones, numeradas de D-01 a D-44.
requirements.lock.txt  Versiones exactas de las dependencias.
```

### Datos del experimento

- `resultados/experimento/episodios.csv` y `llamadas.jsonl`: registros históricos, generados antes de corregir el oráculo.
- `resultados/experimento/episodios_replay.csv` y `episodios_replay_veredictos.csv`: reevaluación con el oráculo corregido. La columna `nuevo_final` marca los cuatro episodios truncados como no resueltos.
- `resultados/experimento/replay_oraculo.md`: procedencia del reanálisis, cómo reproducirlo y qué significa cada columna.
- `resultados/experimento/*_replay*`: tablas y análisis del reanálisis. Los archivos sin sufijo son la evaluación histórica.
- `analisis/resultados_*_replay.json`: cifras del reanálisis que usan las figuras del artículo.

## Requisitos

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
```

Para los comandos que llaman a los modelos hay que exportar la clave como variable de entorno. Nunca se escribe en archivos ni en el historial:

```bash
export OPENCODE_GO_API_KEY="..."
```

## Cómo reproducir

### Sin llamadas a modelos (gratis)

Verificar el código y las tareas:

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python -m analisis.validar_tareas
.venv/bin/python analisis/validar_variacionales.py
```

Recalcular el análisis a partir de los datos guardados:

```bash
.venv/bin/python analisis/analizar_experimento.py
.venv/bin/python -m analisis.h3_mutantes
.venv/bin/python -m analisis.figuras
.venv/bin/python -m analisis.sensibilidad_mixta
.venv/bin/python analisis/potencia.py
```

Reproducir el reanálisis con el oráculo corregido:

```bash
.venv/bin/python -m analisis.reanalizar_oraculo \
  --replay resultados/experimento/episodios_replay_veredictos.csv \
  --h3 analisis/resultados_h3_replay.json \
  --output /ruta/de/salida
```

El script no sobrescribe los archivos históricos. Las salidas de `--output` deben compararse con las versiones `_replay` publicadas.

### Con llamadas a modelos (cuesta dinero)

El experimento completo costó 1,18 USD a precio de lista. Antes de ejecutarlo, confirma el presupuesto disponible.

```bash
.venv/bin/python -m arnes.comprobar   # una llamada mínima por modelo
.venv/bin/python -m arnes.piloto      # piloto de 120 episodios
.venv/bin/python -m arnes.experimento # 1 200 episodios; se puede reanudar
```

`arnes.experimento` guarda cada episodio al terminarlo y no repite los que ya están en `episodios.csv`. Se detiene si el coste acumulado supera 6 USD.

## Artículo

- `paper/articulo.tex`: fuente del artículo. Usa la clase `IEEEtran` en modo `conference` y el paquete `babel` en español.
- `paper/referencias.bib`: bibliografía en formato IEEE.
- `paper/figuras/` y `paper/tablas/`: figuras y tablas del artículo. Las versiones `_replay` son las que usa el texto.

Para compilar, sube la carpeta `paper/` a Overleaf con `referencias.bib`, `figuras/` y `tablas/`.

## Decisiones y desviaciones

`PREREGISTRO.md` fija el diseño antes de llamar a los modelos. Cualquier cambio posterior está registrado en `DECISIONES.md` con su motivo. Las desviaciones más relevantes son:

- El tope de tokens por episodio (D-36) y el modelo de sensibilidad (D-41).
- La definición de H3 después de conocer H1 y H2 (D-39).
- El oráculo chi-cuadrado corregido y el reanálisis post hoc (ver `replay_oraculo.md`).
- Las comprobaciones estáticas y las aserciones dinámicas de C no se implementaron por limitaciones de tiempo (D-44).

## Limitaciones

Están desarrolladas en la sección de limitaciones del artículo. Las principales: el resultado depende de 50 tareas propias y de dos modelos; el experimento no incluye ruido; y la versión de la pasarela OpenCode Go no quedó registrada.

## Licencia

[VERIFICAR] No se ha definido una licencia para el repositorio.
