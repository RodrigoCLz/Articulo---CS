# Validación mecánica del catálogo de tareas

`validar_tareas.py` reproduce `matriz_mecanica_50.csv` a partir de las 50 tareas
locales, sin llamadas a modelos ni acceso de red:

```bash
python -m analisis.validar_tareas
```

La ejecución usa el mismo entorno de Python/Qiskit del proyecto. Puede cambiarse
la ruta de salida con `--output ruta.csv`. La matriz registra por tarea: el
número de qubits solicitado por el enunciado generado y el de la referencia,
ausencia de medidas en la referencia, unitariedad para las tareas unitarias,
aprobación del oráculo corregido para las tareas de distribución (semilla
424242, 16 384 shots), soporte de probabilidad positiva y disponibilidad de
referencia matemática independiente (E1–E5, DFT).

La columna `fuente_documental` documenta analogías de tipo de tarea y fuentes
consultadas; no mide representatividad estadística, equivalencia con benchmarks
externos ni validación comunitaria. La comprobación Q verifica el texto final
generado por `enunciado_completo` contra la referencia del catálogo; no es una
revisión independiente del diseño de cada enunciado. La columna P resume el
soporte positivo que expone `Statevector.probabilities_dict`; no debe
interpretarse como una auditoría de todos los estados posibles. Los resultados
son controles internos reproducibles, no validación externa de las tareas.

## Variational and QAOA source/formula checks

`validar_variacionales.py` independently checks I1-I5 against each task's
explicit ordered rotation/entangler schedule. For J1-J5 it reports two distinct
comparisons, both computed from formulas rather than the task reference circuit:
whether the circuit matches the literal `RZZ(2*gamma)` and `RX(2*beta)` schedule
in the task specification, and whether it matches the canonical p=1 MaxCut
cost/mixer formula from Farhi et al. Reproduce and read the per-ID results with:

```bash
python -m analisis.validar_variacionales
```

The generated `validacion_variacionales_qaoa.csv` records separate
`estado_spec` and `estado_maxcut` fields, method, source, limitations, and
per-ID details. The VQE checks validate only that the implemented fixed-angle
circuits match the catalog's stated layered ansatz; Peruzzo et al. support the
variational expectation-minimization framework, not this particular ansatz or
its numeric angles. All J1-J5 pass the literal task-spec formula and fail the
canonical MaxCut objective `C = sum((I - ZiZj)/2)` from Farhi et al.:
`rzz(+2*gamma)` implements `exp(-i*gamma*ZiZj)`, opposite in sign to the
cost unitary `exp(-i*gamma*C)` up to a global phase. This distinction preserves
the requested circuit and historical results while making clear that matching
the task specification is not the same as canonical MaxCut correctness. These
checks do not establish external representativeness or scientific optimality.

Suggested manuscript wording: “Las tareas QAOA siguen el signo de rotación
especificado, pero este difiere del unitario de costo de MaxCut de Farhi et al.;
por ello, no se presentan como implementaciones canónicas de QAOA-MaxCut.”
