# Sensibilidad de H1: modelos logísticos con efecto aleatorio por tarea

Generado por `analisis/sensibilidad_mixta.py`. No editar a mano.

Tasa observada de B (referencia): 0.892. Resultado: resuelta en la suite reservada.

| Modelo | Coef. C vs B (logit) | IC95% | Diferencia de probabilidad aprox. | Cumple (≥ 0,10 e IC > 0) |
|---|---|---|---|---|
| Mixto bayesiano (efecto aleatorio por tarea, VB) | +0.941 | [+0.408, +1.474] | +0.063 | no |
| GEE logístico, intercambiable por tarea | +0.470 | [-0.096, +1.036] | +0.038 | no |

## Lectura

- Las diferencias puntuales aproximadas son +0.063 (mixto) y +0.038 (GEE); ninguna alcanza 0,10. El IC95% de GEE incluye cero; GEE no confirma una diferencia positiva.
- El modelo mixto es bayesiano aproximado (desviación D-41). El GEE es la comprobación frecuentista.
- GEE: p = 0.104 para C frente a B.
