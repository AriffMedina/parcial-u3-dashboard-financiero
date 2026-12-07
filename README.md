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

## 1. Ejecución

### Requisitos previos

- Python **3.10 o superior** (la entrega se probó con **Python 3.13.4**).
- Git.
- No se agregaron variables de ambiente ni configuración adicional. Los datos
  viven en memoria (`app/store.py`) y se reinician al detener el servidor.

### Clonar e instalar

```bash
git clone https://github.com/AriffMedina/parcial-u3-dashboard-financiero.git
cd parcial-u3-dashboard-financiero
python -m venv .venv
```

Activar el ambiente virtual:

```bash
# Linux / macOS
source .venv/bin/activate
# Windows (cmd)
.venv\Scripts\activate
# Windows (PowerShell); si la política de ejecución lo bloquea, ejecutar antes:
# Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.venv\Scripts\Activate.ps1
```

Instalar dependencias:

```bash
python -m pip install -r requirements.txt
```

### Iniciar la aplicación

```bash
uvicorn app.main:app --reload
```

- Dashboard: <http://127.0.0.1:8000>
- GraphiQL: <http://127.0.0.1:8000/graphql> (ejemplos en `operaciones.graphql`).
  Para autorizar, en el panel *Headers* agregar
  `{ "Authorization": "Bearer admin-empresa-a" }`.
- Si el puerto 8000 está ocupado: `uvicorn app.main:app --reload --port 8001`.

### Sesiones de demostración

Son tokens ficticios definidos en `app/store.py`; no son secretos.

| Token | Empresa | Permisos |
|---|---|---|
| `admin-empresa-a` | A | `accounts.read`, `transactions.read`, `transactions.write` |
| `consulta-empresa-a` | A | `accounts.read`, `transactions.read` |
| `admin-empresa-b` | B | los tres |
| `sin-lectura-empresa-a` | A | ninguno (token válido, sin permisos) |

### Pruebas

```bash
pytest
```

Resultado esperado: **15 passed, 0 failed, 0 skipped**. El aviso de
deprecación de Starlette/HTTPX no es una falla.

## 2. Diagnóstico y decisiones

### TODO 1 — Aislamiento entre empresas (`app/services.py`)

- **Síntoma y causa:** `admin-empresa-a` leía la serie de `account-b-private`
  y de `account-a-closed`, y podía crear movimientos en la cuenta de Empresa B.
  `get_account_for_session` solo comprobaba que la cuenta existiera.
- **Solución:** una sola condición rechaza con `ValidationError("Cuenta no disponible")`
  las cuentas inexistentes, inactivas o de otra empresa, después de exigir
  `accounts.read`. Como la consulta y la mutación usan la misma función, una
  sola regla protege a las dos.
- **Alternativa descartada:** usar mensajes distintos ("no existe", "pertenece
  a otra empresa"). Se descartó porque revelan que la cuenta existe y permiten
  enumerar identificadores ajenos.
- **Evidencia:** `test_foreign_account_is_not_visible`,
  `test_inactive_account_is_not_available` y la prueba propia
  `test_company_b_cannot_create_a_transaction_in_a_company_a_account`
  (mutación entre empresas: no crea filas ni filtra datos).

### TODO 2 — Serie financiera (`app/services.py`)

- **Síntoma y causa:** Banco 01–07/nov mostraba `1000.00 → 11249.00` con 4
  puntos. Había tres defectos: (1) el saldo inicial no sumaba los movimientos
  anteriores a `fromDate`, (2) no se filtraba `is_active`, (3) solo se
  generaban puntos para los días con movimientos.
- **Solución:** en una sola pasada se ignoran los movimientos inactivos y los
  posteriores a `toDate`. Los anteriores a `fromDate` se suman con signo al
  `openingBalance`, y los del período se agrupan por día. Después se recorre
  el calendario completo de `fromDate` a `toDate` (ambos incluidos) con
  `timedelta`, de modo que un día vacío queda en `0.00`. Todo se calcula con
  `Decimal` a partir de los datos, sin importes fijos en el código.
- **Alternativa descartada:** rellenar los huecos después en el frontend. Se
  descartó porque la invariante (todos los días presentes y el último saldo
  igual a `closingBalance`) debe garantizarla la API para cualquier cliente.
- **Evidencia:** las 4 pruebas visibles de la serie y la prueba propia
  `test_single_day_period_...` (período de un día con un movimiento justo en
  `fromDate`, un movimiento posterior excluido y
  `closing == opening + Σ net`).

### TODO 3 — Idempotencia (`app/store.py`)

- **Síntoma y causa:** dos envíos con la llave `k1` devolvieron `tx-100` y
  `tx-101`. `Store.create_transaction` ignoraba la llave.
- **Solución:** dentro del mismo `with self._lock` se busca una transacción
  con la misma llave **en la misma empresa**. Si existe y coinciden cuenta,
  fecha, tipo e importe (comparado como `Decimal`, por lo que `25` y `25.00`
  son iguales), se devuelve la existente. Si algún dato difiere, se lanza
  `ValidationError("La llave de idempotencia ya se usó con otros datos")`.
  Si no existe, se inserta. La comprobación y la inserción quedan en la misma
  sección crítica, así que dos peticiones concurrentes no pueden insertar
  las dos.
- **Alcance de la llave: única por empresa.** Si fuera global, Empresa B
  podría saber que Empresa A ya usó una llave (recibiría el error de
  "otros datos") o bloquearla usándola antes. Separarla por empresa mantiene
  el aislamiento del TODO 1.
- **Alternativa descartada:** comparar el importe como texto. Se descartó
  porque un reintento legítimo con `"25"` en lugar de `"25.00"` se rechazaría.
- **Evidencia:** las 2 pruebas visibles de idempotencia y la prueba propia
  `test_same_key_with_equivalent_decimal_amount_is_the_same_operation` (misma
  llave con importe equivalente devuelve el mismo id; otra llave con los
  mismos datos crea un movimiento nuevo).

### TODO 4 — Respuestas fuera de orden (`dashboard/app.js`)

- **Síntoma y causa:** `loadSeries` pintaba cualquier respuesta que llegara.
  Una petición lenta (1.2 s, 01–07/nov) terminaba después de una rápida
  (04–07/nov) y la sobrescribía.
- **Solución:** `AbortController`. Cada `loadSeries` cancela el controller
  anterior y guarda uno nuevo en `seriesController`. Solo se pinta la
  respuesta si su controller sigue siendo el vigente. En el `catch`, un
  `AbortError` (o una petición ya reemplazada) se ignora: no muestra error
  ni llama a `clearDashboard`, que habría borrado el resultado nuevo.
- **Qué pasa con la petición anterior:** el navegador cancela el `fetch` (en
  DevTools aparece como *canceled*) y su promesa se rechaza con `AbortError`,
  que se descarta en silencio. El servidor puede terminar de procesarla
  (es una lectura sin efectos), pero su respuesta ya no llega a la interfaz.
  La comprobación de identidad cubre además el caso límite en que la
  respuesta ya se había resuelto antes de llamar a `abort()`.
- **Alternativa descartada:** usar solo un número de secuencia. Funciona,
  pero la petición obsoleta sigue ocupando la red hasta terminar.
  `AbortController` la libera y, junto con la comprobación de identidad,
  ofrece la misma garantía.
- **Evidencia (Chrome headless con la secuencia del enunciado: 01–07 con
  1.2 s → Actualizar → 04–07 sin retraso → Actualizar):**

  | Versión | Tras la respuesta rápida | Tras la respuesta lenta |
  |---|---|---|
  | Original | 04–07, inicial $1,400.00 | **01–07, inicial $1,200.00** (incorrecto) |
  | Corregida | 04–07, inicial $1,400.00 | 04–07, inicial $1,400.00 (correcto) |

### TODO 5 — Pruebas propias (`tests/test_student.py`)

Las tres pruebas **fallan con el código original** (comprobado al restaurar
`app/` del commit base) y pasan con la corrección:

1. `test_single_day_period_moves_earlier_activity_to_opening_and_ignores_later_days`: financiera.
2. `test_company_b_cannot_create_a_transaction_in_a_company_a_account`: seguridad.
3. `test_same_key_with_equivalent_decimal_amount_is_the_same_operation`: idempotencia.

## 3. Resultados

- **pytest:** `15 passed` (11 visibles + 1 de salud + 3 propias), 0 fallidas,
  0 omitidas.
- **Banco 01–07 nov 2026:** saldo inicial **1200.00** (1000 base + 200 del
  31/oct), saldo final **1450.00**. Se muestran los 7 días.
- **Día sin movimientos:** el 2026-11-03 tiene un ingreso de 9,999.00, pero
  está **inactivo**, así que no participa. Ese día aparece con ingresos
  `0.00`, egresos `0.00` y net `0.00`, y conserva el saldo del día anterior
  (`1400.00`). Lo mismo ocurre del 05 al 07.
- **Repetir una llave:** dos envíos con la misma llave y los mismos datos
  devolvieron **`tx-100` y `tx-100`**, con una sola fila en el almacén. Antes
  de la corrección devolvían `tx-100` y `tx-101`.

## 4. Decisión arquitectónica

> Avisar al navegador cuando una cuenta entre en números rojos, aunque el
> cálculo ocurra en segundo plano.

**Propuesta: una combinación.** Internamente, una **cola con
publicación/suscripción**. Hacia el navegador, **SSE**.

**Flujo:**

1. `createTransaction` guarda el movimiento y, en la misma transacción de base
   de datos, un evento `TransactionCreated` en una tabla *outbox*. Así no se
   pierde un evento si el proceso falla entre guardar y publicar.
2. Un publicador lee la outbox y envía el evento a un tópico de la cola
   (por ejemplo, RabbitMQ, Redis Streams o Kafka).
3. Un worker de saldos consume el evento, recalcula el saldo y, si cruza de
   ≥ 0 a < 0, publica `AccountWentNegative {eventId, companyId, accountId, balance}`.
4. El servidor web está suscrito a ese tópico y reenvía el aviso por **SSE**
   solo a las conexiones de esa `companyId` (mismo aislamiento del TODO 1).

**Comunicación interna vs. transporte al navegador:** la cola o pub/sub
desacopla los servicios, persiste los mensajes y permite reintentos y varios
consumidores. Nada de eso le llega al navegador. SSE es solo el último tramo:
unidireccional (servidor → cliente), sobre HTTP, con reconexión automática y
`Last-Event-ID` incluidos en el navegador. WebSocket sería excesivo porque el
navegador no necesita enviar datos por ese canal. El polling agregaría
latencia y carga aunque no haya cambios.

**Consumidor desconectado:**

- *Worker caído:* los mensajes quedan en la cola (durable, con *ack* manual)
  y se procesan al volver.
- *Navegador desconectado:* el `EventSource` se reconecta y envía
  `Last-Event-ID`; el servidor reenvía las alertas posteriores guardadas.
  Además, al cargar el dashboard se consulta el estado actual, de modo que
  una alerta perdida no deja un saldo incorrecto en pantalla.

**Evento duplicado:** la cola garantiza *at-least-once*, así que el consumidor
debe ser idempotente. Cada evento lleva un `eventId` único. Antes de aplicar
su efecto, el consumidor registra el `eventId` en una tabla de eventos
procesados con restricción única, en la misma transacción que el efecto. Si
ya existe, se descarta. Además, la alerta solo se emite en la **transición**
de ≥ 0 a < 0, no en cada evento con saldo negativo, y el navegador ignora
`eventId` que ya mostró.

## 5. Uso responsable de IA

- **En qué se usó:** Claude Code para leer el código, reproducir los síntomas
  con `TestClient`, proponer las correcciones, automatizar la prueba del
  TODO 4 en Chrome headless y redactar este README.
- **Qué se corrigió o verificó:**
  - Una primera comprobación de las pruebas propias guardó con `git stash`
    también el archivo de pruebas y ejecutó la versión original (3 omitidas).
    Se repitió restaurando solo `app/` y se confirmó que las 3 fallan sin la
    corrección.
  - La captura del navegador se guardó por error dentro del proyecto y se
    retiró para no versionar archivos temporales.
  - Se revisó que la idempotencia comparara el importe como `Decimal` y no
    como texto, y que la llave no cruzara empresas.
- **Cómo se comprobaron las invariantes:** se compararon los valores contra la
  tabla del enunciado (Banco 1200 → 1450, siete días); se verificó
  `closing == opening + Σ net` en una prueba propia; se ejecutó la secuencia
  del TODO 4 contra la versión original y la corregida; y se corrió `pytest`
  completo después de cada TODO.
