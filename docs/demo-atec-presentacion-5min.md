# Guion de presentación · Demo ATEC · 5 minutos

Guion para el bloque de 5 minutos del 3-dic-2026: alterna la animación
(`docs/demo-atec-animation-v3.html`) con la **UI real de Mender** sobre la
flota simulada. Las indicaciones están en español; lo que se dice en voz
alta va en inglés, entre comillas, listo para leer. Setup previo y
comandos: `docs/demo-atec.md`.

Idea del bloque: la animación *explica* (qué es un System, qué pasa dentro
del dron) y la UI *demuestra* (que pasa de verdad, en el server, con
evidencia). Cada corte entre una y otra dura 10–20 s; nunca más de 60 s
seguidos en la misma pantalla.

## Antes de empezar (checklist, 10 min antes)

- Simulador corriendo **reiniciado hace poco** (rearma el `fault_injection`),
  28 devices aceptados, grupos creados, releases `v1/v2/v2.1` subidas.
- Flota del grupo `uas-lidar` en `uas-lidar-v1` (si se ensayó antes, reset
  rápido de `docs/demo-atec.md` §6).
- Navegador con **5 pestañas** en este orden:
  1. Animación: `demo-atec-animation-v3.html?demo=c1&t=0` (`demo` elige el
     capítulo, `t=0` la abre pausada en 0:00). Cada capítulo se detiene solo
     en su último frame (el botón **Next chapter ⏭** se pone verde) y con
     ese botón o `↓` arranca el siguiente; `espacio` repite el actual. Las
     hélices siguen girando mientras está pausada.
  2. Mender → Devices, filtro `system_type = uas-lidar` (6 drones).
  3. Mender → Devices → `UAS-0142` → tab **System** (11 componentes en v1).
  4. Mender → Releases → `uas-lidar-v2` (component types y orden).
  5. Mender → Deployments (lista vacía o con los de ensayos anteriores).
- Zoom del navegador al 125 % para que las tablas se lean en el proyector.
- Terminal a mano (opcional) con el pid del simulador: `kill -USR1 <pid>`
  acelera cualquier poll si algo tarda.

## 0:00–0:35 · Baseline conocida (UI)

**Pantalla:** pestaña 2 (Devices, grupo `uas-lidar`). Pasar el mouse por
las columnas `artifact_name` = `uas-lidar-v1`, `mission_status` =
`mission-ready`. Quitar el filtro para mostrar los 26 Systems y 2 GCS en 5 grupos.

> "This is a representative fleet: eighteen drones of three types, eight
> ground vehicles of two types, plus two ground control stations. Every
> system is on a known software baseline, and the server knows it: this
> column is the installed manifest, this one is mission status. Twenty-six
> of twenty-six are mission-ready."

**Capacidad:** known software baselines.

## 0:35–1:05 · Qué es un System (animación, cap. 1)

**Pantalla:** pestaña 1, **play** del capítulo 1 (9 s). Pausar cuando entra
el paquete al mission computer (t ≈ 0:08).

> "To Mender a drone is not a device: it is a System. The mission computer
> is the only part that talks to the server. Behind it sit ten subcomponents
> with their own firmware on their own buses. A Manifest declares the full
> target state, component by component, and the order in which it is
> applied. That manifest is the unit of deployment."

## 1:05–1:35 · El manifest real y lanzar el deployment (UI)

**Pantalla:** pestaña 4 (Releases → `uas-lidar-v2`). Señalar la lista de
component types y el orden. Luego pestaña 5 → **Create deployment** →
release `uas-lidar-v2` → target: grupo `uas-lidar` → Create.

> "Here is that manifest in the server, version two, with every component
> type and its update order. I am deploying it to the LIDAR group only. The
> RADAR, the EO/IR and the ground vehicles are not in scope and will not be
> touched."

El deployment tarda ≤ 15 s en ser recogido (poll) y ~30 s en terminar por
device. Mientras tanto, pasar a la animación.

**Capacidad:** secure and coordinated delivery; controlled deployment.

## 1:35–2:05 · Update, fallo y rollback (animación, cap. 2)

**Pantalla:** pestaña 1, capítulo 2 completo (18 s, de 0:09 a 0:27). No
pausar: el ritmo lo lleva la animación.

> "Watch the order: host first, then each component over its bus. And
> here the LIDAR payload fails to commit. The orchestrator does not leave
> the drone half-done: it undoes, in reverse order, everything it had
> already updated. The drone returns exactly to the previous baseline and
> keeps operating as before. No drone is ever left with half an update."

**Capacidad:** recovery from an unsuccessful update.

## 2:05–2:50 · La evidencia (UI)

**Pantalla:** pestaña 5 (Deployments). El deployment muestra **5 success,
1 failure**. Entrar → `UAS-0142` → **View log**. Leer dos líneas:

> "That is exactly what just happened in the server. Five succeeded, one
> failed. The failed one is UAS-0142, and the log names the culprit:
> component PL-0142, the LIDAR payload, did not commit firmware v2. Then
> one rollback line per component, in reverse order, restored to v1. This
> is the record the auditor sees: who deployed what, when, and why it
> failed."

Pestaña 3 (`UAS-0142`, tab System): los 11 componentes de vuelta en v1 y
`mission_status: mission-ready`. Pestaña 2 (Devices): filtro
`mission_status = mission-ready` → 26 de 26.

> "And the drone itself is back on v1, intact and mission-ready: a
> rollback restores a known-good state, it does not take the vehicle out of
> service. During all of this the other twenty-five never stopped
> reporting. The failure lives in the deployment record, where the auditor
> looks for it."

**Capacidad:** centralized visibility and auditability; continued
availability of unaffected systems.

## 2:50–3:35 · Fix, fase 1: Test (UI + animación cap. 3)

**Pantalla:** pestaña 5 → **Create deployment** → release `uas-lidar-v2.1`
→ target: device `UAS-0142` → Create. (Buscar el device por `tail_number`.)

> "The fix is not a patch by hand: it is a new manifest, version 2.1, with
> the payload firmware corrected. Following Test-Fix-Test, it goes first to
> the drone that failed, as the test phase."

Mientras converge (~30 s): pestaña 1, capítulo 3 (13 s, de 0:27 a 0:40).

> "Same process, same order, and this time every component commits."

Volver a pestaña 5: el deployment a `UAS-0142` en **finished, success**.
Pestaña 3 (System tab de `UAS-0142`): componentes en `*-v2.1`,
`mission_status: mission-ready`.

**Capacidad:** Test-Fix-Test; controlled deployment and version management.

## 3:35–4:20 · Fix, fase 2: Fleet (UI + animación cap. 5)

**Pantalla:** pestaña 5 → **Create deployment** → `uas-lidar-v2.1` → grupo
`uas-lidar` → Create.

> "Test passed, so the same manifest now goes to the rest of the group."

Mientras converge: pestaña 1, capítulo 5 (12 s, de 0:54 a 1:06): la tira de
flota con el grupo LIDAR convergiendo y los demás grupos intactos.

> "At scale it is the same story: the deployment reaches only the group in
> scope. Everyone else keeps flying."

Volver a pestaña 5: **5 success, 1 already-installed** (el dron de la fase
1 no se vuelve a tocar). Nota: el deployment a grupo dinámico queda
*In progress* en la cabecera aunque los seis hayan terminado; lo que cuenta
es la lista por device.

## 4:20–5:00 · Cierre (UI)

**Pantalla:** pestaña 2 (Devices, sin filtro):
`artifact_name` muestra `uas-lidar-v2.1` en los seis LIDAR y `*-v1` en el
resto; `mission_status = mission-ready` en 26/26. Pestaña 5: los tres
deployments encadenados en la lista.

> "Twenty-six of twenty-six on their target manifest. Three deployments in
> the audit trail: the test that failed, the fix verified on one system,
> the rollout to the group. One documented rollback, zero half-applied
> systems. Known baselines, coordinated delivery, controlled deployment,
> recovery from failure, availability of unaffected systems, auditability,
> and Test-Fix-Test closed in software."

## Plan B si algo se atrasa

- **El deployment no aparece en los devices**: `kill -USR1 <pid>` (poll
  inmediato). Si el simulador no corre, la animación cubre los capítulos 2,
  3 y 5 completos; la UI se muestra con los deployments de un ensayo previo.
- **`UAS-0142` no falla** (presupuesto `times` ya consumido): el simulador
  no se reinició tras el ensayo. Seguir con la animación para el fallo y
  mostrar en la UI el log del deployment fallido del ensayo anterior (los
  deployments viejos quedan en la lista).
- **Se acaba el tiempo**: saltar 3:35–4:20 (fase 2) y cerrar con la
  pestaña 5 mostrando el fix verificado; la frase de cierre funciona igual.

## Mapa capacidad → momento

| Capacidad (brief ATEC §8) | Momento | Pantalla |
|---|---|---|
| Known software baselines | 0:00 | UI Devices |
| Secure and coordinated delivery | 1:05 | UI Releases + Create deployment |
| Controlled deployment and version management | 1:05, 2:50 | UI Create deployment (grupo, luego un device) |
| Recovery from an unsuccessful update | 1:35, 2:05 | Animación cap. 2 + UI deployment log |
| Continued availability of unaffected systems | 2:05, 3:35 | UI filtro `mission_status` + animación cap. 5 |
| Visibility and auditability | 2:05, 4:20 | UI deployment log + lista de deployments |
| Test-Fix-Test | 2:50–4:20 | UI fase 1 → fase 2 |
