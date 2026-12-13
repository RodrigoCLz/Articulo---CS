# Análisis confirmatorio (experimento)

Generado por `analisis/analizar_experimento.py`. No editar a mano.

- **Análisis primario declarado (PREREGISTRO §6, D-03, D-17):** bootstrap pareado sobre tareas (10000 remuestreos; semilla base 20261121; efecto fijo por modelo con semilla 20261123).
- Episodios: 340. Coste a precio de lista: 0.0 USD.
- Condiciones evaluadas: A, B, B_tok, C_spec, C_ref. Par primario: **C_spec − B_tok**.

## H1 (corrección, análisis primario): C_spec − B_tok

| Comparación | Diferencia media (pooled) | IC95% | p (bootstrap) | p (Holm) |
|---|---|---|---|---|
| **C_spec − B_tok** (primaria, agregada) | +0.059 | [+0.000, +0.132] | 0.0754 | — |
| C_spec − B (secundaria) | +0.118 | [+0.059, +0.191] | 0.0000 | 0.000 |
| C_ref − B_tok (secundaria) | +0.059 | [+0.000, +0.132] | 0.0780 | 0.234 |
| C_spec − A (secundaria) | +0.118 | [+0.029, +0.235] | 0.0218 | 0.087 |
| C_ref − C_spec (secundaria) | +0.000 | [+0.000, +0.000] | 1.0000 | 1.000 |
| B_tok − B (secundaria) | +0.059 | [-0.015, +0.147] | 0.1668 | 0.334 |

**Criterio absoluto de H1 (≥ +0.10 y límite inferior > 0):** NO SE CUMPLE. Soporte por modelo: **no apoyada**.

### Bootstrap pareado con `modelo` como efecto fijo (C_spec − B_tok, B6)

| Estrato / contraste | Diferencia | IC95% | p (bilateral) | p (Holm) | Cumple H1 |
|---|---|---|---|---|---|
| **Efecto fijo por modelo (`delta_fe`)** | +0.0588 | [+0.0000, +0.1324] | 0.0778 | — | no |
| codex/gpt-6-luna | +0.0588 | [+0.0000, +0.1471] | 0.2490 | — | no |
| copilot/auto | +0.0588 | [+0.0000, +0.1471] | 0.2426 | — | no |
| Interacción `modelo × condición` (copilot/auto - codex/gpt-6-luna) | +0.0000 | [-0.0882, +0.0882] | 1.0000 | 1.0000 | — |

- Prueba ómnibus de heterogeneidad entre modelos: Q = 0.000000, p = 1.0000. Interacción `modelo × condición` detectada: **no**.

### Reducción relativa de error respecto al margen (`RRR`, criterio ≥ 0.50, B3)

Fórmula: `RRR(C_spec, B_tok) = (tasa_C_spec − tasa_B_tok) / (1 − tasa_B_tok)` (proporción de fallos residuales de `B_tok` eliminados por `C_spec`).

| Ámbito | Tasa base | Tasa trat. | Margen (1 − base) | RRR | IC95% | p | Cumple RRR (≥ 0,50 e IC > 0) |
|---|---|---|---|---|---|---|---|
| Agregado (pooled) | 0.9265 | 0.9853 | 0.0735 | +0.800 | [+0.069, +1.000] | 0.0501 | sí |
| Efecto fijo por modelo | 0.9265 | 0.9853 | 0.0735 | +0.800 | [+0.069, +1.000] | 0.0501 | sí |
| codex/gpt-6-luna | 0.9118 | 0.9706 | 0.0882 | +0.667 | [+0.000, +1.000] | 0.1691 | no |
| copilot/auto | 0.9412 | 1.0000 | 0.0588 | +1.000 | [+1.000, +1.000] | 0.0000 | sí |

- Soporte RRR por modelo: **parcial**.

## Tasas pass@1 por modelo y condición

| Modelo | A | B | B_tok | C_spec | C_ref | C_spec − B_tok | IC95% | Cumple H1 |
|---|---|---|---|---|---|---|---|---|
| codex/gpt-6-luna | 0.765 | 0.735 | 0.912 | 0.971 | 0.971 | +0.059 | [+0.000, +0.147] | no |
| copilot/auto | 0.971 | 1.000 | 0.941 | 1.000 | 1.000 | +0.059 | [+0.000, +0.147] | no |

## H2 (costo): razón de medianas de tokens C_spec / B_tok

| Modelo | Razón | IC95% | Cumple H2 (≤ 2) |
|---|---|---|---|
| codex/gpt-6-luna | 0.499 | [0.285, 0.500] | sí |
| copilot/auto | 0.496 | [0.481, 0.565] | sí |
| agregado | 0.499 | [0.296, 0.501] | sí |

## Truncados (tope de 20 000 tokens, D-36)

| Modelo | Condición | Truncados |
|---|---|---|
| codex/gpt-6-luna | A | 0 |
| codex/gpt-6-luna | B | 0 |
| codex/gpt-6-luna | B_tok | 0 |
| codex/gpt-6-luna | C_spec | 0 |
| codex/gpt-6-luna | C_ref | 0 |
| copilot/auto | A | 0 |
| copilot/auto | B | 0 |
| copilot/auto | B_tok | 0 |
| copilot/auto | C_spec | 0 |
| copilot/auto | C_ref | 0 |

## Diagnóstico pass@4 frente a pass@1: concentración vs cobertura (B3)

| Condición (agregado) | pass@1 | pass@4 | Resueltas ≥1 rep | Resueltas todas | Parciales | 0 aciertos (tareas) | Truncados |
|---|---|---|---|---|---|---|---|
| A | 0.8676 | 1.0000 | 17/17 | 12/17 | 5 | 0 (ninguna) | 0 |
| B | 0.8676 | 1.0000 | 17/17 | 10/17 | 7 | 0 (ninguna) | 0 |
| B_tok | 0.9265 | 1.0000 | 17/17 | 13/17 | 4 | 0 (ninguna) | 0 |
| C_spec | 0.9853 | 1.0000 | 17/17 | 16/17 | 1 | 0 (ninguna) | 0 |
| C_ref | 0.9853 | 1.0000 | 17/17 | 16/17 | 1 | 0 (ninguna) | 0 |

### Descomposición de Δpass@4 (agregado)

| Comparación | Δpass@1 | Δpass@4 | Inversión | Concentración (tareas / aciertos / Δpass@4) | Pérdida cobertura (tareas / Δpass@4) | Nueva cobertura | Regresión parcial (con trunc.) |
|---|---|---|---|---|---|---|---|
| C_spec − B_tok | +0.0588 | +0.0000 | no | 3 (4 aciertos; +0.0000) | 0 (—; +0.0000) | 0 (—; +0.0000) | 0 (trunc.: —; +0.0000) |
| C_spec − A | +0.1176 | +0.0000 | no | 4 (8 aciertos; +0.0000) | 0 (—; +0.0000) | 0 (—; +0.0000) | 0 (trunc.: —; +0.0000) |
| C_ref − B_tok | +0.0588 | +0.0000 | no | 3 (4 aciertos; +0.0000) | 0 (—; +0.0000) | 0 (—; +0.0000) | 0 (trunc.: —; +0.0000) |
| C_ref − A | +0.1176 | +0.0000 | no | 4 (8 aciertos; +0.0000) | 0 (—; +0.0000) | 0 (—; +0.0000) | 0 (trunc.: —; +0.0000) |
| C_spec − B | +0.1176 | +0.0000 | no | 7 (8 aciertos; +0.0000) | 0 (—; +0.0000) | 0 (—; +0.0000) | 0 (trunc.: —; +0.0000) |

## H3 (detección de mutantes, D-39)

- Puntuación de la suite de C: 0.696. Línea base de B: 0.000.
- Diferencia C − B: +0.696 [IC95% +0.583, +0.802].
- Mutantes: 730 generados; 64 equivalentes excluidos; 18 indeterminados incluidos; 666 evaluados.
- **H3: SE CUMPLE** (lectura: fuerza de la suite, no efecto sobre los modelos; ver D-40).

## Métricas complementarias (PREREGISTRO §7)

### pass@1, pass@2 y pass@4

| Modelo | Condición | pass@1 | pass@2 | pass@4 |
|---|---|---|---|---|
| agregado | A | 0.868 [0.750, 0.971] | 0.951 [0.882, 1.000] | 1.000 [1.000, 1.000] |
| agregado | B | 0.868 [0.779, 0.941] | 0.980 [0.951, 1.000] | 1.000 [1.000, 1.000] |
| agregado | B_tok | 0.926 [0.853, 0.985] | 0.990 [0.971, 1.000] | 1.000 [1.000, 1.000] |
| agregado | C_spec | 0.985 [0.956, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| agregado | C_ref | 0.985 [0.956, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| codex/gpt-6-luna | A | 0.765 [0.559, 0.941] | 0.824 [0.647, 1.000] | — |
| codex/gpt-6-luna | B | 0.735 [0.559, 0.882] | 0.882 [0.706, 1.000] | — |
| codex/gpt-6-luna | B_tok | 0.912 [0.824, 1.000] | 1.000 [1.000, 1.000] | — |
| codex/gpt-6-luna | C_spec | 0.971 [0.912, 1.000] | 1.000 [1.000, 1.000] | — |
| codex/gpt-6-luna | C_ref | 0.971 [0.912, 1.000] | 1.000 [1.000, 1.000] | — |
| copilot/auto | A | 0.971 [0.912, 1.000] | 1.000 [1.000, 1.000] | — |
| copilot/auto | B | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| copilot/auto | B_tok | 0.941 [0.853, 1.000] | 1.000 [1.000, 1.000] | — |
| copilot/auto | C_spec | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| copilot/auto | C_ref | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |

Por modelo, se usa el número de repeticiones por tarea de cada modelo; la fila *agregado* agrupa todos los modelos.

### Iteraciones por episodio

| Modelo | Condición | Media | Máximo | Episodios con reintento | Llamadas |
|---|---|---|---|---|---|
| codex/gpt-6-luna | A | 1.000 | 1 | 0 de 34 | 34 |
| codex/gpt-6-luna | B | 1.088 | 3 | 2 de 34 | 37 |
| codex/gpt-6-luna | B_tok | 2.706 | 5 | 34 de 34 | 92 |
| codex/gpt-6-luna | C_spec | 1.265 | 5 | 4 de 34 | 43 |
| codex/gpt-6-luna | C_ref | 1.441 | 5 | 9 de 34 | 49 |
| copilot/auto | A | 1.000 | 1 | 0 de 34 | 34 |
| copilot/auto | B | 1.000 | 1 | 0 de 34 | 34 |
| copilot/auto | B_tok | 2.029 | 3 | 34 de 34 | 69 |
| copilot/auto | C_spec | 1.118 | 2 | 4 de 34 | 38 |
| copilot/auto | C_ref | 1.000 | 1 | 0 de 34 | 34 |

Llamadas en `llamadas.jsonl`: 464. Coinciden con la suma de iteraciones: sí.

### Tokens por episodio (suma de todas las llamadas del episodio, todos los modelos)

| Condición | Entrada (mediana) | Salida (mediana) | Razonamiento (mediana) | Total (mediana) | Total (media) |
|---|---|---|---|---|---|
| A | 21620 | 225 | 35 | 23573 | 22101 |
| B | 21612 | 221 | 28 | 23558 | 23875 |
| B_tok | 45242 | 367 | 118 | 48579 | 58703 |
| C_spec | 23414 | 242 | 33 | 28736 | 27970 |
| C_ref | 21611 | 242 | 40 | 25686 | 31106 |

### Costo por solución correcta

| Condición | Coste total (USD) | Resueltas | USD por resuelta |
|---|---|---|---|
| A | 0.0000 | 59 | 0.00000 |
| B | 0.0000 | 59 | 0.00000 |
| B_tok | 0.0000 | 63 | 0.00000 |
| C_spec | 0.0000 | 67 | 0.00000 |
| C_ref | 0.0000 | 67 | 0.00000 |

## Cumplimiento del preregistro

| Elemento (PREREGISTRO) | Estado | Nota |
|---|---|---|
| H1 primaria y secundarias con Holm (§2, §6) | Ejecutado | Bootstrap pareado sobre tareas (primario), más variante con `modelo` como efecto fijo (B6). |
| Sensibilidad con regresión mixta y GEE (D-17) | Ejecutado | Ver `sensibilidad.md`; reconciliación bootstrap/GEE/GLMM (D-41, B6). |
| H1 relativa al margen (RRR ≥ 0,50) y diagnóstico pass@4 (B3) | Ejecutado | Ver secciones dedicadas arriba. |
| H2 con desglose de tokens y costo por resuelta (§7) | Ejecutado | Ver arriba. |
| H3 con equivalentes reportados (§7, §9) | Ejecutado | Ver `h3.md` (D-39). |
| pass@2 y pass@4 (§7) | Ejecutado | Ver arriba. |
| Iteraciones y tokens por episodio (§7) | Ejecutado | Ver arriba. |
| Potencia de H1 (§6) | Ejecutado | `analisis/potencia.md`. |
| Truncados por condición y modelo (§5, D-36) | Ejecutado | Ver tabla de truncados. |
| Tiempos por llamada y episodio (§7) | **No ejecutado en Ronda 1** | `llamadas.jsonl` de Ronda 1 solo guarda la hora de inicio; Ronda 2 registra `latencia_ms`. |
| Comprobaciones estáticas y aserciones dinámicas en el bucle de C (§3, §8) | **No implementado en Ronda 1** | Ronda 1 usó solo equivalencia y chi-cuadrado (D-44); Ronda 2 separa `C_spec` y `C_ref` (B2). |
| Propiedades metamórficas en la suite reservada (§8) | **No implementado en Ronda 1** | Implementado en Nivel 1 (`verificacion_especificacion.py`) para Ronda 2 (B2). |
| Equivalencia parcial con auxiliares (§9) | **No encontrado en Ronda 1** | Revisar cobertura de ancillas en catálogo extendido (K4). |
| Régimen con ruido despolarizante (§10) | **No ejecutado en Ronda 1** | Disponible con `--ruido` en Ronda 2. |
| Reintentos de B (§3, §11) | **Hallazgo Ronda 1** | En Ronda 1, B nunca reintentó (0 de 400). |
| Presupuesto igualado B-tok (§3) | Excluido en Ronda 1 | D-06 en Ronda 1; incluido como `B_tok` en Ronda 2 (B4). |
