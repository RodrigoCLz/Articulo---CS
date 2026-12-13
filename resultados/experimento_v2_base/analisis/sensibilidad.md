# Sensibilidad de H1 y reconciliación de estimadores (Bootstrap / GEE / GLMM)

Generado por `analisis/sensibilidad_mixta.py`. No editar a mano.

Comparación focal: **C_spec frente a B_tok** (tasa observada de `B_tok`: 0.7800; `C_spec`: 0.9600). Condiciones: A, B, B_tok, C_spec, C_ref. Modelos como efecto fijo (`+ C(modelo)`): copilot/auto.

## Resumen de sensibilidad (modelos logísticos)

| Modelo | Coef. C_spec vs B_tok (logit) | IC95% | Diferencia de probabilidad aprox. | Cumple (≥ 0,10 e IC > 0) |
|---|---|---|---|---|
| Mixto bayesiano (efecto aleatorio por tarea, VB) | +2.485 | [+1.058, +3.912] | +0.197 | sí |
| GEE logístico, intercambiable por tarea | +1.912 | [+0.433, +3.391] | +0.180 | sí |

## Tabla de reconciliación: Bootstrap primario vs GEE vs GLMM (C_spec − B_tok, B6)

| Método | Rol | Estimando | Escala original | IC95% (escala original) | Δ probabilidad | p | Excluye 0 | Cumple H1 (≥ 0,10) |
|---|---|---|---|---|---|---|---|---|
| Bootstrap pareado por tarea (primario, pooled) | Primario (protocolo) | Marginal (diferencia de riesgo) | +0.1800 | [+0.0600, +0.3000] | +0.1800 | 0.0030 | sí | sí |
| Bootstrap pareado por tarea con modelo efecto fijo (primario, B6) | Primario (efecto fijo modelo) | Marginal estratificado por modelo | +0.1800 | [+0.0600, +0.3000] | +0.1800 | 0.0018 | sí | sí |
| GEE logístico (intercambiable por tarea, sándwich, + C(modelo)) | Sensibilidad frecuentista | Marginal (promedio poblacional, logit) | +1.912 logit | [+0.433, +3.391] | +0.1800 | 0.0113 | sí | sí |
| GLMM bayesiano variacional (intercepto tarea, VB, + C(modelo)) | Sensibilidad bayesiana (D-41) | Condicional específico de tarea (logit) | +2.485 logit | [+1.058, +3.912] | +0.1970 | — | sí | sí |

### Cuantificación de la no colapsabilidad logística (GLMM condicional → marginal)

- Desviación estándar del intercepto aleatorio de tarea (GLMM VB): `σ_u = 2.1730` (correlación intra-tarea intercambiable en GEE: `ICC = 0.3877`).
- Factor de atenuación de Zeger–Liang–Albert (`κ = 1 / sqrt(1 + (c·σ_u)²)`): `0.6163`.
- Logit GLMM condicional `+2.4852` × `κ` = **`+1.5316`** (frente a GEE marginal `+1.9124`).
- Diferencia de probabilidad marginal equivalente del GLMM atenuado: **`+0.1625`** (frente a GEE `+0.1800` y bootstrap efecto fijo `+0.1800`).

## Contrastes completos frente a `B_tok` y efectos fijos de `modelo`

| Término | GEE (logit [IC95%], p) | GLMM VB (logit [IC95%]) |
|---|---|---|
| Condición `A` vs `B_tok` | +0.932 [-0.029, +1.892], p=0.0574 | +1.238 [+0.145, +2.332] |
| Condición `B` vs `B_tok` | +0.393 [-0.374, +1.159], p=0.3155 | +0.420 [-0.523, +1.363] |
| Condición `C_spec` vs `B_tok` | +1.912 [+0.433, +3.391], p=0.0113 | +2.485 [+1.058, +3.912] |
| Condición `C_ref` vs `B_tok` | +2.626 [+0.714, +4.538], p=0.0071 | +3.138 [+1.489, +4.787] |

## Lectura y reconciliación

- Las diferencias puntuales aproximadas son +0.197 (mixto) y +0.180 (GEE); ninguna alcanza 0,10. Ambos IC95% del coeficiente C_spec frente a B_tok excluyen cero.
- Jerarquía analítica (PREREGISTRO §6, D-03): el **bootstrap pareado sobre tareas** (ahora reforzado con `modelo` como factor de efecto fijo) es el **análisis primario**. GEE y GLMM son análisis de sensibilidad para comprobar la estabilidad de la conclusión de H1.
- No colapsabilidad logística (GLMM frente a GEE): el GLMM estima un efecto **condicional** (específico de tarea, logit = +2.485) manteniendo fijo el intercepto aleatorio de cada tarea, mientras que el GEE estima un efecto **marginal** (promedio poblacional, logit = +1.912). Dada la fuerte heterogeneidad entre tareas (σ_u = 2.173 en GLMM; ICC = 0.388 en GEE), la aproximación de Zeger–Liang–Albert predice un factor de atenuación κ = 0.616, que reduce el logit condicional de +2.485 a +1.532 (diferencia marginal aproximada +0.1625, en línea con GEE +0.1800 y bootstrap +0.1800). Convertir el logit condicional directamente en la tasa marginal de B_tok (0.7800 → +0.1970) sobrestima la ganancia poblacional.
- Subestimación de varianza en Bayes Variacional (VB, D-41): `BinomialBayesMixedGLM.fit_vb()` emplea una aproximación gaussiana factorizada de campo medio que subestima sistemáticamente la varianza posterior frente a MCMC exacto o al estimador sándwich robusto de GEE, produciendo intervalos más estrechos.
- Concordancia sobre H1 y divergencia en el umbral p = 0,05 (Bootstrap vs GEE): ambos estiman el mismo efecto marginal (+0.1800 frente a +0.1800) y **coinciden en rechazar H1** (ninguno alcanza +0,10). La diferencia en significación frente a cero (bootstrap p = 0.0018 frente a GEE p = 0.0113) refleja la diferencia de escala (diferencia lineal de proporciones no paramétrica frente a Wald simétrico en escala logit cerca del techo 0.780 con fuerte correlación intra-tarea).
- GEE: p = 0.0113 para C_spec frente a B_tok.
