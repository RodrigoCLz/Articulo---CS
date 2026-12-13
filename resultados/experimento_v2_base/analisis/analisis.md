# Análisis confirmatorio (experimento)

Generado por `analisis/analizar_experimento.py`. No editar a mano.

- **Análisis primario declarado (PREREGISTRO §6, D-03, D-17):** bootstrap pareado sobre tareas (10000 remuestreos; semilla base 20261121; efecto fijo por modelo con semilla 20261123).
- Episodios: 250. Coste a precio de lista: 0.0 USD.
- Condiciones evaluadas: A, B, B_tok, C_spec, C_ref. Par primario: **C_spec − B_tok**.

## H1 (corrección, análisis primario): C_spec − B_tok

| Comparación | Diferencia media (pooled) | IC95% | p (bootstrap) | p (Holm) |
|---|---|---|---|---|
| **C_spec − B_tok** (primaria, agregada) | +0.180 | [+0.060, +0.300] | 0.0028 | — |
| C_spec − B (secundaria) | +0.120 | [+0.040, +0.220] | 0.0034 | 0.014 |
| C_ref − B_tok (secundaria) | +0.200 | [+0.100, +0.320] | 0.0000 | 0.000 |
| C_spec − A (secundaria) | +0.060 | [-0.020, +0.140] | 0.2436 | 0.731 |
| C_ref − C_spec (secundaria) | +0.020 | [+0.000, +0.060] | 0.7148 | 0.792 |
| B_tok − B (secundaria) | -0.060 | [-0.180, +0.060] | 0.3960 | 0.792 |

**Criterio absoluto de H1 (≥ +0.10 y límite inferior > 0):** SE CUMPLE. Soporte por modelo: **fuerte**.

### Bootstrap pareado con `modelo` como efecto fijo (C_spec − B_tok, B6)

| Estrato / contraste | Diferencia | IC95% | p (bilateral) | p (Holm) | Cumple H1 |
|---|---|---|---|---|---|
| **Efecto fijo por modelo (`delta_fe`)** | +0.1800 | [+0.0600, +0.3000] | 0.0018 | — | sí |
| copilot/auto | +0.1800 | [+0.0600, +0.3000] | 0.0018 | — | sí |

- Prueba ómnibus de heterogeneidad entre modelos: Q = 0.000000, p = 1.0000. Interacción `modelo × condición` detectada: **no**.

### Reducción relativa de error respecto al margen (`RRR`, criterio ≥ 0.50, B3)

Fórmula: `RRR(C_spec, B_tok) = (tasa_C_spec − tasa_B_tok) / (1 − tasa_B_tok)` (proporción de fallos residuales de `B_tok` eliminados por `C_spec`).

| Ámbito | Tasa base | Tasa trat. | Margen (1 − base) | RRR | IC95% | p | Cumple RRR (≥ 0,50 e IC > 0) |
|---|---|---|---|---|---|---|---|
| Agregado (pooled) | 0.7800 | 0.9600 | 0.2200 | +0.818 | [+0.500, +1.000] | 0.0030 | sí |
| Efecto fijo por modelo | 0.7800 | 0.9600 | 0.2200 | +0.818 | [+0.500, +1.000] | 0.0030 | sí |
| copilot/auto | 0.7800 | 0.9600 | 0.2200 | +0.818 | [+0.500, +1.000] | 0.0030 | sí |

- Soporte RRR por modelo: **fuerte**.

## Tasas pass@1 por modelo y condición

| Modelo | A | B | B_tok | C_spec | C_ref | C_spec − B_tok | IC95% | Cumple H1 |
|---|---|---|---|---|---|---|---|---|
| copilot/auto | 0.900 | 0.840 | 0.780 | 0.960 | 0.980 | +0.180 | [+0.060, +0.300] | sí |

## H2 (costo): razón de medianas de tokens C_spec / B_tok

| Modelo | Razón | IC95% | Cumple H2 (≤ 2) |
|---|---|---|---|
| copilot/auto | 0.463 | [0.410, 0.507] | sí |
| agregado | 0.463 | [0.409, 0.507] | sí |

## Truncados (tope de 20 000 tokens, D-36)

| Modelo | Condición | Truncados |
|---|---|---|
| copilot/auto | A | 0 |
| copilot/auto | B | 0 |
| copilot/auto | B_tok | 0 |
| copilot/auto | C_spec | 0 |
| copilot/auto | C_ref | 0 |

## Diagnóstico pass@4 frente a pass@1: concentración vs cobertura (B3)

| Condición (agregado) | pass@1 | pass@4 | Resueltas ≥1 rep | Resueltas todas | Parciales | 0 aciertos (tareas) | Truncados |
|---|---|---|---|---|---|---|---|
| A | 0.9000 | 0.9000 | 45/50 | 45/50 | 0 | 5 (D4, E1, E5, G3, G5) | 0 |
| B | 0.8400 | 0.8400 | 42/50 | 42/50 | 0 | 8 (B2, C3, E1, E2, E4, E5, G3, G5) | 0 |
| B_tok | 0.7800 | 0.7800 | 39/50 | 39/50 | 0 | 11 (B1, B2, B3, B5, C2, E1, E2, G3, G4, G5, H2) | 0 |
| C_spec | 0.9600 | 0.9600 | 48/50 | 48/50 | 0 | 2 (E4, G5) | 0 |
| C_ref | 0.9800 | 0.9800 | 49/50 | 49/50 | 0 | 1 (G5) | 0 |

### Descomposición de Δpass@4 (agregado)

| Comparación | Δpass@1 | Δpass@4 | Inversión | Concentración (tareas / aciertos / Δpass@4) | Pérdida cobertura (tareas / Δpass@4) | Nueva cobertura | Regresión parcial (con trunc.) |
|---|---|---|---|---|---|---|---|
| C_spec − B_tok | +0.1800 | +0.1800 | no | 0 (0 aciertos; +0.0000) | 1 (E4; -0.0200) | 10 (B1, B2, B3, B5, C2, E1, E2, G3, G4, H2; +0.2000) | 0 (trunc.: —; +0.0000) |
| C_spec − A | +0.0600 | +0.0600 | no | 0 (0 aciertos; +0.0000) | 1 (E4; -0.0200) | 4 (D4, E1, E5, G3; +0.0800) | 0 (trunc.: —; +0.0000) |
| C_ref − B_tok | +0.2000 | +0.2000 | no | 0 (0 aciertos; +0.0000) | 0 (—; +0.0000) | 10 (B1, B2, B3, B5, C2, E1, E2, G3, G4, H2; +0.2000) | 0 (trunc.: —; +0.0000) |
| C_ref − A | +0.0800 | +0.0800 | no | 0 (0 aciertos; +0.0000) | 0 (—; +0.0000) | 4 (D4, E1, E5, G3; +0.0800) | 0 (trunc.: —; +0.0000) |
| C_spec − B | +0.1200 | +0.1200 | no | 0 (0 aciertos; +0.0000) | 0 (—; +0.0000) | 6 (B2, C3, E1, E2, E5, G3; +0.1200) | 0 (trunc.: —; +0.0000) |

## H3 (detección de mutantes, D-39)

- Puntuación de la suite de C: 0.696. Línea base de B: 0.000.
- Diferencia C − B: +0.696 [IC95% +0.583, +0.802].
- Mutantes: 730 generados; 64 equivalentes excluidos; 18 indeterminados incluidos; 666 evaluados.
- **H3: SE CUMPLE** (lectura: fuerza de la suite, no efecto sobre los modelos; ver D-40).

## Métricas complementarias (PREREGISTRO §7)

### pass@1, pass@2 y pass@4

| Modelo | Condición | pass@1 | pass@2 | pass@4 |
|---|---|---|---|---|
| agregado | A | 0.900 [0.800, 0.980] | — | — |
| agregado | B | 0.840 [0.740, 0.940] | — | — |
| agregado | B_tok | 0.780 [0.660, 0.880] | — | — |
| agregado | C_spec | 0.960 [0.900, 1.000] | — | — |
| agregado | C_ref | 0.980 [0.940, 1.000] | — | — |
| copilot/auto | A | 0.900 [0.820, 0.980] | — | — |
| copilot/auto | B | 0.840 [0.740, 0.940] | — | — |
| copilot/auto | B_tok | 0.780 [0.660, 0.880] | — | — |
| copilot/auto | C_spec | 0.960 [0.900, 1.000] | — | — |
| copilot/auto | C_ref | 0.980 [0.940, 1.000] | — | — |

Por modelo, se usa el número de repeticiones por tarea de cada modelo; la fila *agregado* agrupa todos los modelos.

### Iteraciones por episodio

| Modelo | Condición | Media | Máximo | Episodios con reintento | Llamadas |
|---|---|---|---|---|---|
| copilot/auto | A | 1.000 | 1 | 0 de 50 | 50 |
| copilot/auto | B | 1.000 | 1 | 0 de 50 | 50 |
| copilot/auto | B_tok | 2.200 | 5 | 50 de 50 | 110 |
| copilot/auto | C_spec | 1.400 | 5 | 9 de 50 | 70 |
| copilot/auto | C_ref | 1.300 | 5 | 7 de 50 | 65 |

Llamadas en `llamadas.jsonl`: 345. Coinciden con la suma de iteraciones: sí.

### Tokens por episodio (suma de todas las llamadas del episodio, todos los modelos)

| Condición | Entrada (mediana) | Salida (mediana) | Razonamiento (mediana) | Total (mediana) | Total (media) |
|---|---|---|---|---|---|
| A | 3278 | 389 | 294 | 3948 | 4490 |
| B | 3276 | 356 | 262 | 3880 | 4468 |
| B_tok | 6926 | 829 | 672 | 8381 | 10205 |
| C_spec | 3284 | 384 | 246 | 3883 | 7513 |
| C_ref | 3284 | 397 | 281 | 3957 | 6587 |

### Costo por solución correcta

| Condición | Coste total (USD) | Resueltas | USD por resuelta |
|---|---|---|---|
| A | 0.0000 | 45 | 0.00000 |
| B | 0.0000 | 42 | 0.00000 |
| B_tok | 0.0000 | 39 | 0.00000 |
| C_spec | 0.0000 | 48 | 0.00000 |
| C_ref | 0.0000 | 49 | 0.00000 |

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
