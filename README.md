# Examen práctico del tercer parcial — Dashboard financiero

**Estudiante:** Ariff Iazid Medina Gómez

## 0. Diagnóstico inicial

Antes de modificar código se ejecutó `pytest` (resultado: **4 passed, 8 failed,
3 skipped**) y se enviaron consultas GraphQL con `TestClient` usando las
sesiones de demostración.

| # | Síntoma reproducido | Evidencia | Hipótesis inicial |
|---|---|---|---|
| 1 | Saldo y días de la serie incorrectos | Banco 01–07/nov con `admin-empresa-a`: `openingBalance = 1000.00` (esperado `1200.00`), `closingBalance = 11249.00` (esperado `1450.00`), solo 4 puntos (esperados 7) y el día 03 con ingreso `9999.00` | `build_financial_series` usa solo el saldo base, no filtra `is_active` y solo genera puntos para los días que tienen movimientos |
| 2 | Una sesión consulta cuentas de otra empresa | `admin-empresa-a` obtuvo la serie de `account-b-private` (`5000.00 → 7500.00`) y la de `account-a-closed` (`300.00`); además creó un movimiento (`tx-102`) en la cuenta de Empresa B | `get_account_for_session` solo valida que la cuenta exista; no compara `company_id` ni `is_active`, y la mutación usa la misma función |
| 3 | La misma llave crea dos movimientos | Dos `createTransaction` con la llave `k1` devolvieron `tx-100` y `tx-101` | `Store.create_transaction` ignora `idempotency_key` y siempre inserta |
| 4 | Una respuesta lenta reemplaza una más reciente | Código de `dashboard/app.js`: `loadSeries` pinta cualquier respuesta que llegue, sin comprobar si sigue siendo la más reciente (comprobado después en el navegador) | No hay cancelación ni número de secuencia; gana la última respuesta en llegar, no la última petición |

**Orden de trabajo y motivo:**

1. **Aislamiento (TODO 1):** es una fuga de datos y afecta tanto consultas como
   mutaciones. Además, la serie usa esta función, así que conviene corregirla primero.
2. **Serie financiera (TODO 2):** es lo que más puntos vale y no depende del resto.
3. **Idempotencia (TODO 3):** el cambio queda aislado en `store.py`.
4. **Orden asíncrono (TODO 4):** es solo de frontend y se verifica manualmente.
5. **Pruebas propias (TODO 5)** y README final (TODO 6).
