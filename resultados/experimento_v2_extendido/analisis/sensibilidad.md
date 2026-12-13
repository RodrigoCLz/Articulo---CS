# Sensibilidad de H1 y reconciliación de estimadores (Bootstrap / GEE / GLMM)

Generado por `analisis/sensibilidad_mixta.py`. No editar a mano.

Comparación focal: **C_spec frente a B_tok** (tasa observada de `B_tok`: 0.9265; `C_spec`: 0.9853). Condiciones: A, B, B_tok, C_spec, C_ref. Modelos como efecto fijo (`+ C(modelo)`): codex/gpt-6-luna, copilot/auto.

## Resumen de sensibilidad (modelos logísticos)

| Modelo | Coef. C_spec vs B_tok (logit) | IC95% | Diferencia de probabilidad aprox. | Cumple (≥ 0,10 e IC > 0) |
|---|---|---|---|---|
| Mixto bayesiano (efecto aleatorio por tarea, VB) | +1.904 | [+0.256, +3.551] | +0.062 | no |
| GEE logístico, intercambiable por tarea | +1.724 | [-0.261, +3.709] | +0.060 | no |

## Tabla de reconciliación: Bootstrap primario vs GEE vs GLMM (C_spec − B_tok, B6)

| Método | Rol | Estimando | Escala original | IC95% (escala original) | Δ probabilidad | p | Excluye 0 | Cumple H1 (≥ 0,10) |
|---|---|---|---|---|---|---|---|---|
| Bootstrap pareado por tarea (primario, pooled) | Primario (protocolo) | Marginal (diferencia de riesgo) | +0.0588 | [+0.0000, +0.1324] | +0.0588 | 0.0756 | no | no |
| Bootstrap pareado por tarea con modelo efecto fijo (primario, B6) | Primario (efecto fijo modelo) | Marginal estratificado por modelo | +0.0588 | [+0.0000, +0.1324] | +0.0588 | 0.0778 | no | no |
| GEE logístico (intercambiable por tarea, sándwich, + C(modelo)) | Sensibilidad frecuentista | Marginal (promedio poblacional, logit) | +1.724 logit | [-0.261, +3.709] | +0.0596 | 0.0887 | no | no |
| GLMM bayesiano variacional (intercepto tarea, VB, + C(modelo)) | Sensibilidad bayesiana (D-41) | Condicional específico de tarea (logit) | +1.904 logit | [+0.256, +3.551] | +0.0618 | — | sí | no |

### Cuantificación de la no colapsabilidad logística (GLMM condicional → marginal)

- Desviación estándar del intercepto aleatorio de tarea (GLMM VB): `σ_u = 1.7656` (correlación intra-tarea intercambiable en GEE: `ICC = 0.0970`).
- Factor de atenuación de Zeger–Liang–Albert (`κ = 1 / sqrt(1 + (c·σ_u)²)`): `0.6937`.
- Logit GLMM condicional `+1.9036` × `κ` = **`+1.3205`** (frente a GEE marginal `+1.7241`).
- Diferencia de probabilidad marginal equivalente del GLMM atenuado: **`+0.0528`** (frente a GEE `+0.0596` y bootstrap efecto fijo `+0.0588`).

## Contrastes completos frente a `B_tok` y efectos fijos de `modelo`

| Término | GEE (logit [IC95%], p) | GLMM VB (logit [IC95%]) |
|---|---|---|
| Condición `A` vs `B_tok` | -0.702 [-1.777, +0.374], p=0.2011 | -0.827 [-1.682, +0.027] |
| Condición `B` vs `B_tok` | -0.702 [-1.684, +0.281], p=0.1615 | -0.827 [-1.682, +0.027] |
| Condición `C_spec` vs `B_tok` | +1.724 [-0.261, +3.709], p=0.0887 | +1.904 [+0.256, +3.551] |
| Condición `C_ref` vs `B_tok` | +1.724 [-0.261, +3.709], p=0.0887 | +1.904 [+0.256, +3.551] |
| Efecto fijo modelo `copilot/auto` | +2.199 [+0.827, +3.572], p=0.0017 | +2.626 [+1.533, +3.719] |

## Lectura y reconciliación

- Las diferencias puntuales aproximadas son +0.062 (mixto) y +0.060 (GEE); ninguna alcanza 0,10. El IC95% de GEE incluye cero; GEE no confirma una diferencia positiva.
- Jerarquía analítica (PREREGISTRO §6, D-03): el **bootstrap pareado sobre tareas** (ahora reforzado con `modelo` como factor de efecto fijo) es el **análisis primario**. GEE y GLMM son análisis de sensibilidad para comprobar la estabilidad de la conclusión de H1.
- No colapsabilidad logística (GLMM frente a GEE): el GLMM estima un efecto **condicional** (específico de tarea, logit = +1.904) manteniendo fijo el intercepto aleatorio de cada tarea, mientras que el GEE estima un efecto **marginal** (promedio poblacional, logit = +1.724). Dada la fuerte heterogeneidad entre tareas (σ_u = 1.766 en GLMM; ICC = 0.097 en GEE), la aproximación de Zeger–Liang–Albert predice un factor de atenuación κ = 0.694, que reduce el logit condicional de +1.904 a +1.321 (diferencia marginal aproximada +0.0528, en línea con GEE +0.0596 y bootstrap +0.0588). Convertir el logit condicional directamente en la tasa marginal de B_tok (0.9265 → +0.0618) sobrestima la ganancia poblacional.
- Subestimación de varianza en Bayes Variacional (VB, D-41): `BinomialBayesMixedGLM.fit_vb()` emplea una aproximación gaussiana factorizada de campo medio que subestima sistemáticamente la varianza posterior frente a MCMC exacto o al estimador sándwich robusto de GEE, produciendo intervalos más estrechos.
- Concordancia sobre H1 y divergencia en el umbral p = 0,05 (Bootstrap vs GEE): ambos estiman el mismo efecto marginal (+0.0588 frente a +0.0596) y **coinciden en rechazar H1** (ninguno alcanza +0,10). La diferencia en significación frente a cero (bootstrap p = 0.0778 frente a GEE p = 0.0887) refleja la diferencia de escala (diferencia lineal de proporciones no paramétrica frente a Wald simétrico en escala logit cerca del techo 0.926 con fuerte correlación intra-tarea).
- GEE: p = 0.0887 para C_spec frente a B_tok.
