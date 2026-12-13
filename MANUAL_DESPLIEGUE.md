# Manual de Despliegue y Reproducción

Guía técnica paso a paso para instalar, verificar, reproducir los análisis y figuras, ejecutar nuevas corridas opcionales y compilar el manuscrito del repositorio **`Articulo---CS`** (*Verificación en el bucle para agentes LLM que generan circuitos cuánticos: comprobaciones de especificación frente a un oráculo de referencia*).

> **Ruta rápida sin costo:** las secciones 1 a 4 y la sección 6 permiten verificar las 209 pruebas automatizadas, reproducir todos los resultados estadísticos, tablas y figuras de Ronda 2 y de la réplica histórica de Ronda 1, y compilar el PDF del manuscrito **sin realizar ninguna llamada a LLM ni consumir saldo o cuota**.

---

## 1. Requisitos previos del sistema

| Componente | Requisito recomendado | Uso |
|---|---|---|
| **Sistema operativo** | Linux o macOS (entorno de referencia: Linux x86\_64) | Ejecución del entorno Python, Qiskit Aer y compilación LaTeX. |
| **Python** | **Python 3.14** (entorno verificado: `3.14.4`; compatible con las dependencias fijadas en `requirements.lock.txt`) | Suite de pruebas, análisis estadístico, figuras y arnés experimental. |
| **Control de versiones** | `git` $\ge 2.30$ | Clonado del repositorio y verificación de la etiqueta `prereg-v2`. |
| **Compilación LaTeX** *(opcional)* | TeX Live o TinyTeX con `latexmk`, `pdflatex`, `IEEEtran`, `babel` (`texlive-lang-spanish`), `booktabs`, `array`, `cite` y `url` | Compilación local de `paper/articulo.tex` (no necesaria si se compila en Overleaf). |
| **Clientes CLI o APIs LLM** *(opcional)* | `copilot`, `codex` y/o `opencode` autenticados localmente, o claves API por variable de entorno | Únicamente si se ejecutan nuevas corridas en vivo con `arnes/experimento.py` (Sección 5). |

---

## 2. Clonado e instalación en entorno virtual aislado

Trabaje siempre dentro de un entorno virtual aislado (`.venv/` está excluido del control de versiones en `.gitignore`) para evitar conflictos con paquetes del sistema y preservar la coincidencia exacta con las versiones fijadas en `requirements.lock.txt` (`qiskit==2.6.2`, `qiskit-aer==0.18.4`, `numpy==2.5.4`, `pandas==3.1.1`, `statsmodels==0.15.0`, `matplotlib==3.11.2`, `pytest==9.2.0`).

### Opción A: usando `python3 -m venv`

```bash
git clone https://github.com/RodrigoCLz/Articulo---CS.git
cd Articulo---CS

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.lock.txt
```

### Opción B: usando `uv`

```bash
git clone https://github.com/RodrigoCLz/Articulo---CS.git
cd Articulo---CS

uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
```

### Verificación rápida del entorno instalado

```bash
.venv/bin/python -c "import qiskit, qiskit_aer, numpy, pandas, statsmodels, matplotlib; print('qiskit:', qiskit.__version__, 'aer:', qiskit_aer.__version__, 'numpy:', numpy.__version__)"
```

Resultado esperado:

```text
qiskit: 2.6.2 aer: 0.18.4 numpy: 2.5.4
```

### Buenas prácticas de aislamiento y credenciales

- Mantenga el entorno dentro de `.venv/` y nunca instale `requirements.lock.txt` de forma global con `sudo pip`.
- **Nunca guarde claves API, tokens ni cookies dentro del repositorio** (ni en archivos `.env` versionados ni en commits de `git`). Si utiliza proveedores HTTP en la Sección 5, expórtelos únicamente como variables de entorno en la sesión activa o utilice la autenticación nativa del CLI correspondiente.
- El transporte del arnés (`arnes/transporte.py`) aplica una lista blanca estricta de cabeceras diagnósticas y descarta cualquier cabecera de autenticación o cookie antes de escribir en `llamadas.jsonl` o `metadatos.json`.

---

## 3. Verificación de la instalación (suite de pruebas)

Ejecute la suite completa de pruebas automatizadas desde la raíz del repositorio:

```bash
.venv/bin/python -m pytest -q tests
```

- **Resultado esperado:** `209 passed` (código de salida `0`, sin llamadas de red ni consumo de API).
- **Qué valida:** las 50 tareas base (`tareas/catalogo.py`), las 17 tareas extendidas de Qiskit 2.x (`tareas/catalogo_extendido.py`), la verificación Nivel 1 basada en especificación (`C_spec`), el oráculo chi-cuadrado corregido con regla de soporte nulo (`C_ref`), la línea base `B_tok`, el enrutamiento multi-CLI con mocks, los estimadores estadísticos (bootstrap efecto fijo, `RRR`, `pass@k`, GEE y GLMM VB), la generación de figuras/tablas y el reanálisis del oráculo.

### Validaciones mecánicas adicionales del catálogo base (opcional, sin costo)

```bash
# Reproducir matriz mecánica de las 50 tareas base en un archivo temporal
.venv/bin/python -m analisis.validar_tareas --output /tmp/matriz_mecanica_50.csv

# Validar analíticamente las tareas variacionales I1–I5 y QAOA J1–J5
# (escribe analisis/validacion_variacionales_qaoa.csv)
.venv/bin/python -m analisis.validar_variacionales
```

---

## 4. Reproducción de análisis, tablas y figuras (sin llamadas a LLM ni costo)

Todos los comandos siguientes leen únicamente los datos versionados en `resultados/` y escriben sus salidas en `/tmp/repro_v2/` (o `/tmp/replay-oraculo-verificado/`) para no sobrescribir los artefactos publicados del repositorio.

### 4.1 Análisis confirmatorio de Ronda 2A y Ronda 2B (`analisis/analizar_experimento.py`)

```bash
# Ronda 2A — Catálogo base (250 episodios, copilot/auto, 1 rep.)
.venv/bin/python -m analisis.analizar_experimento \
  --episodios resultados/experimento_v2_base/episodios.csv \
  --llamadas resultados/experimento_v2_base/llamadas.jsonl \
  --h3 analisis/resultados_h3_replay.json \
  --par-primario C_spec-B_tok \
  --pares C_spec-B,C_ref-B_tok,C_spec-A,C_ref-C_spec,B_tok-B \
  --salida /tmp/repro_v2/2a

# Ronda 2B — Catálogo extendido (340 episodios, codex/gpt-6-luna y copilot/auto, 2 reps.)
.venv/bin/python -m analisis.analizar_experimento \
  --episodios resultados/experimento_v2_extendido/episodios.csv \
  --llamadas resultados/experimento_v2_extendido/llamadas.jsonl \
  --h3 analisis/resultados_h3_replay.json \
  --par-primario C_spec-B_tok \
  --pares C_spec-B,C_ref-B_tok,C_spec-A,C_ref-C_spec,B_tok-B \
  --salida /tmp/repro_v2/2b
```

Cada ejecución genera `analisis.md` y `resultados_experimento.json` (idénticos byte a byte a los archivos publicados en `resultados/experimento_v2_*/analisis/resultados_experimento.json`) en el directorio `--salida` indicado.

> **Nota sobre `--h3` y `--pares`:** pasar `--h3 analisis/resultados_h3_replay.json` garantiza las cifras corregidas de H3 (`0,915` macro / `0,914` agrupado; por defecto el script lee `analisis/resultados_h3.json` previo a la corrección, `0,696`). El argumento `--pares` fija las 5 comparaciones secundarias reportadas en el manuscrito (Tablas II y IV); si se omite, el script evalúa las 9 comparaciones secundarias posibles entre las cinco condiciones.

Cifras clave esperadas:

- **Ronda 2A:** `C_spec − B_tok = +0,180` IC95 % `[+0,060; +0,300]` (`p = 0,0028`; efecto fijo `p = 0,0018`), `RRR = 0,818` `[+0,500; +1,000]`, `H2 = 0,463` `[0,409; 0,507]`.
- **Ronda 2B:** `C_spec − B_tok = +0,0588` IC95 % `[0,0000; +0,1324]` (`p = 0,0754`; efecto fijo `p = 0,0778`), `RRR = 0,800` `[+0,069; +1,000]`, `C_ref − C_spec = 0,000`, `H2 = 0,499` `[0,296; 0,501]`.

### 4.2 Análisis de sensibilidad y reconciliación Bootstrap / GEE / GLMM (`analisis/sensibilidad_mixta.py`)

```bash
# Sensibilidad Ronda 2A
.venv/bin/python -m analisis.sensibilidad_mixta \
  --episodios resultados/experimento_v2_base/episodios.csv \
  --salida /tmp/repro_v2/2a/sensibilidad.md \
  --salida-json /tmp/repro_v2/2a/sensibilidad.json

# Sensibilidad Ronda 2B
.venv/bin/python -m analisis.sensibilidad_mixta \
  --episodios resultados/experimento_v2_extendido/episodios.csv \
  --salida /tmp/repro_v2/2b/sensibilidad.md \
  --salida-json /tmp/repro_v2/2b/sensibilidad.json
```

Valores esperados para `C_spec` frente a `B_tok`:

- **Ronda 2A:** GEE `+1,912` logit (`p = 0,0113`, `ICC = 0,388`), GLMM VB `+2,485` logit (`sigma_u = 2,173`).
- **Ronda 2B:** GEE `+1,724` logit (`p = 0,0887`, `ICC = 0,097`), GLMM VB `+1,904` logit (`sigma_u = 1,766`).

### 4.3 Regeneración de figuras vectoriales y tablas LaTeX de Ronda 2 (`analisis/figuras.py`)

```bash
# Figuras (2a_*.pdf) y tablas (2a_*.tex) de Ronda 2A
SOURCE_DATE_EPOCH=0 .venv/bin/python -m analisis.figuras \
  --episodios resultados/experimento_v2_base/episodios.csv \
  --llamadas resultados/experimento_v2_base/llamadas.jsonl \
  --analisis-json /tmp/repro_v2/2a/resultados_experimento.json \
  --h3-json /tmp/repro_v2/omitir_h3.json \
  --fig-dir /tmp/repro_v2/figuras_v2 \
  --tab-dir /tmp/repro_v2/tablas_v2 \
  --prefijo 2a_

# Figuras (2b_*.pdf) y tablas (2b_*.tex) de Ronda 2B
SOURCE_DATE_EPOCH=0 .venv/bin/python -m analisis.figuras \
  --episodios resultados/experimento_v2_extendido/episodios.csv \
  --llamadas resultados/experimento_v2_extendido/llamadas.jsonl \
  --analisis-json /tmp/repro_v2/2b/resultados_experimento.json \
  --h3-json /tmp/repro_v2/omitir_h3.json \
  --fig-dir /tmp/repro_v2/figuras_v2 \
  --tab-dir /tmp/repro_v2/tablas_v2 \
  --prefijo 2b_

# Tabla H3 con el oráculo corregido (tablas_v2/h3.tex)
.venv/bin/python -c "import json; from pathlib import Path; from analisis.figuras import tabla_h3; tabla_h3(json.loads(Path('analisis/resultados_h3_replay.json').read_text(encoding='utf-8')), Path('/tmp/repro_v2/tablas_v2/h3.tex'))"
```

> El argumento `--h3-json /tmp/repro_v2/omitir_h3.json` (ruta inexistente) evita escribir archivos duplicados `2a_h3.tex` y `2b_h3.tex`; `h3.tex` se genera una sola vez a partir de `analisis/resultados_h3_replay.json`. Las salidas coinciden con `paper/figuras_v2/` y `paper/tablas_v2/`.

### 4.4 Réplica no destructiva del oráculo de Ronda 1 (`analisis/reanalizar_oraculo.py`)

Reproduce el reanálisis completo de los 1 200 episodios históricos de Ronda 1 (`resultados/experimento/`) sin modificar ningún archivo versionado:

```bash
SOURCE_DATE_EPOCH=0 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m analisis.reanalizar_oraculo \
  --replay resultados/experimento/episodios_replay_veredictos.csv \
  --h3 analisis/resultados_h3_replay.json \
  --output /tmp/replay-oraculo-verificado
```

Salidas generadas en `/tmp/replay-oraculo-verificado/`:

- `resultados/experimento/episodios.csv`, `analisis.md`, `exploratorio_categorias.md`, `sensibilidad.md`
- `analisis/resultados_experimento.json`, `analisis/resultados_h3.json`
- `paper/figuras/{tasas,diferencias,categorias,tokens}.pdf` y `paper/tablas/{h1,pass,costo,h3}.tex`

Las cifras verificadas coinciden con los archivos `*_replay*` publicados (`pass@1` A `0,8875`, B `0,8925`, C `0,9300`, `C − B = +0,0375`, H3 `0,915` macro / `0,914` agrupado).

*(Opcional)* Para recalcular H3 desde cero sobre los 730 mutantes del catálogo base con el oráculo corregido (sin llamadas a LLM):

```bash
.venv/bin/python -m analisis.h3_mutantes
```

Tenga en cuenta que `analisis/h3_mutantes.py` escribe directamente sobre `analisis/resultados_h3.json` y `resultados/experimento/h3.md`; ejecútelo en una copia o restaure con `git checkout` si desea mantener intacto el histórico original de Ronda 1.

---

## 5. Ejecución de nuevas corridas del arnés experimental (opcional / en vivo)

> **Aviso de costo y cuota:** esta sección realiza llamadas reales a modelos LLM. El consumo económico o de solicitudes depende del plan de suscripción de cada CLI o de la tarifa vigente del proveedor HTTP configurado. Para proveedores con tarifa registrada en `arnes/piloto.py`, el arnés detiene la ejecución automáticamente si el coste acumulado supera `6,00 USD`.

### 5.1 Autenticación de proveedores

El parámetro `--proveedor auto` (por defecto en `arnes/experimento.py`) enruta cada identificador `<proveedor>/<modelo>` según su prefijo:

| Prefijo del modelo | Proveedor (`--proveedor`) | Autenticación requerida |
|---|---|---|
| `copilot/*` | `copilot-cli` | Binario `copilot` instalado y autenticado con sesión activa de GitHub Copilot CLI. |
| `codex/*` | `codex-cli` | Binario `codex` instalado y autenticado con cuenta activa de Codex CLI. |
| `opencode/*` | `opencode-cli` | Binario `opencode` instalado y autenticado localmente (los MCP locales se desactivan dinámicamente durante la corrida). |
| `opencode-go/*` | `opencode-go` | Variable de entorno `OPENCODE_GO_API_KEY`. |
| `openai/*`, `openai-responses/*` | `openai`, `openai-responses` | Variable de entorno `OPENAI_API_KEY`. |
| `anthropic/*` | `anthropic` | Variable de entorno `ANTHROPIC_API_KEY`. |
| `openrouter/*` | `openrouter` | Variable de entorno `OPENROUTER_API_KEY`. |

Para proveedores HTTP, exporte únicamente la variable necesaria en la sesión de terminal antes de lanzar el arnés:

```bash
export OPENAI_API_KEY="su_clave_aqui"
# o OPENCODE_GO_API_KEY / ANTHROPIC_API_KEY / OPENROUTER_API_KEY según corresponda
```

### 5.2 Prueba de humo acotada (recomendada antes de una corrida completa)

```bash
.venv/bin/python -m arnes.experimento \
  --salida /tmp/humo_v2 \
  --proveedor auto \
  --modelos copilot/auto \
  --condiciones A,B,B_tok,C_spec,C_ref \
  --catalogo todos \
  --tareas G3,L1 \
  --reps 1 \
  --workers 2 \
  --tope-tokens 250000
```

### 5.3 Corridas completas sobre catálogo base y catálogo extendido

Especifique siempre un directorio `--salida` aislado; el ejecutor rechaza mezclar configuraciones nuevas dentro del directorio histórico `resultados/experimento/`.

```bash
# Catálogo base (50 tareas A1–J5, equivalente a Ronda 2A)
.venv/bin/python -m arnes.experimento \
  --salida resultados/corrida_base_nueva \
  --proveedor auto \
  --modelos copilot/auto \
  --condiciones A,B,B_tok,C_spec,C_ref \
  --catalogo base \
  --reps 1 \
  --workers 4 \
  --tope-tokens 250000

# Catálogo extendido (17 tareas K1–N4, equivalente a Ronda 2B)
.venv/bin/python -m arnes.experimento \
  --salida resultados/corrida_extendido_nueva \
  --proveedor auto \
  --modelos codex/gpt-6-luna,copilot/auto \
  --condiciones A,B,B_tok,C_spec,C_ref \
  --catalogo extendido \
  --reps 2 \
  --workers 4 \
  --tope-tokens 250000
```

> **Por qué `--tope-tokens 250000`:** el valor por defecto en código es `20 000` tokens (pensado para APIs HTTP sin envoltorio). Los clientes CLI `codex-cli` y `opencode-cli` añaden ~38 000–42 000 tokens fijos de sistema por llamada (`D-46`); usar `250 000` evita truncamientos artificiales mientras `llamadas.jsonl` registra por separado tokens de entrada, salida y razonamiento.

### 5.4 Reanudación automática (*resume*)

`arnes/experimento.py` escribe incrementalmente cada episodio completado en `episodios.csv` y cada llamada en `llamadas.jsonl`. Si una corrida se interrumpe por red, cuota o cancelación manual, vuelva a ejecutar exactamente el mismo comando con el mismo `--salida`: el ejecutor detecta las claves `(tarea, condicion, modelo, repeticion)` ya presentes en `episodios.csv` y ejecuta únicamente los episodios pendientes.

### 5.5 Régimen opcional con ruido despolarizante (`--ruido`)

Para evaluar sensibilidad en simulación con ruido despolarizante (siempre en un directorio separado):

```bash
.venv/bin/python -m arnes.experimento \
  --salida resultados/experimento_v2_ruido \
  --proveedor auto \
  --modelos copilot/auto \
  --condiciones A,B,B_tok,C_spec,C_ref \
  --catalogo extendido \
  --reps 1 \
  --workers 2 \
  --tope-tokens 250000 \
  --ruido \
  --p1-ruido 0.001 \
  --p2-ruido 0.01
```

---

## 6. Compilación del artículo LaTeX (local y en Overleaf)

### 6.1 Compilación local con `latexmk`

Desde la raíz del repositorio:

```bash
cd paper
latexmk -pdf -interaction=nonstopmode articulo.tex
```

Verificación del PDF resultante (`paper/articulo.pdf`):

```bash
pdfinfo articulo.pdf | grep -E "Pages|Page size"
```

Resultado esperado:

- **Tamaño de página:** A4 (`595.276 x 841.89 pts`).
- **Extensión:** `7` páginas (formato IEEE Conference a doble columna).
- **Integridad:** `0` advertencias `Overfull \hbox`, `0` citas o referencias indefinidas y `27/27` entradas de `referencias.bib` citadas.

Para eliminar archivos auxiliares de LaTeX conservando `articulo.pdf`:

```bash
latexmk -c articulo.tex
```

### 6.2 Compilación en Overleaf

- **Proyecto nuevo (recomendado):** en Overleaf seleccione **New Project → Upload Project** y suba el paquete autónomo `overleaf_articulo_v2.zip` (contiene `articulo.tex`, `referencias.bib`, `tablas_v2/` y `figuras_v2/`).
- **Actualización de un proyecto existente:** reemplace `articulo.tex`, `referencias.bib` y las carpetas `tablas_v2/` y `figuras_v2/`.
- **Configuración requerida en Overleaf (*Menu*):**
  - **Compiler:** `pdfLaTeX`
  - **Main document:** `articulo.tex`

---

## 7. Solución de problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| `pip install -r requirements.lock.txt` falla al buscar `qiskit==2.6.2` o `qiskit-aer==0.18.4` | Versión de Python o arquitectura distinta de las ruedas compiladas para Python 3.14. | Instale Python 3.14 (p. ej. `uv python install 3.14`), cree un `.venv` limpio y reinstale `requirements.lock.txt`. |
| `latexmk: command not found`, `File 'IEEEtran.cls' not found` o error de `babel` en español | Falta TeX Live o el paquete de idioma español / clase IEEE. | En Debian/Ubuntu: `sudo apt install texlive-latex-extra texlive-publishers texlive-lang-spanish latexmk`. En TinyTeX: `tlmgr install ieeetran babel-spanish booktabs latexmk`. Alternativamente, compile en Overleaf con `overleaf_articulo_v2.zip`. |
| `ValueError: Se prohíbe mezclar configuraciones nuevas en el directorio histórico resultados/experimento` | Se invocó `arnes.experimento` con opciones de Ronda 2 sin especificar `--salida`. | Añada un directorio de salida dedicado, por ejemplo `--salida resultados/mi_corrida_v2`. |
| `ERROR transporte` o agotamiento de cuota / tiempo límite (300 s) en `codex`, `copilot` u `opencode` | Límite de uso del plan CLI o sesión expirada del cliente local. | Verifique la autenticación (`copilot --version`, `codex --version`, `opencode --version`) y cuota disponible; luego reanude exactamente con el mismo `--salida`. Los episodios ya completados no se repiten. |
| Todos los episodios de `codex/*` u `opencode/*` se marcan como `truncado=1` en la iteración 1 | Se dejó el tope por defecto de `20 000` tokens en un envoltorio CLI con ~40 000 tokens de contexto fijo. | Pase explícitamente `--tope-tokens 250000` (ver `D-46` en `DECISIONES.md`). |
| Las cifras de H3 en un `analisis.md` recién generado muestran `0,696` en lugar de `0,915` | Se ejecutó `analisis.analizar_experimento` sin el argumento `--h3`. | Incluya `--h3 analisis/resultados_h3_replay.json` en la invocación. |
