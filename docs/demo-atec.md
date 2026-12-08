# Runbook · Demo ATEC (3-dic-2026)

Paso a paso para reproducir en un tenant de Hosted Mender la flota de la
demo ATEC (26 Systems + 2 GCS) y el guion Test → Fix → Test con el
simulador. Todo lo de abajo se validó el 1-dic-2026 contra
`hosted.mender.io` (ciclo completo, 3 deployments). Plan y contexto:
`docs/demo-atec-plan.md`; guion de 5 minutos para el día de la demo:
`docs/demo-atec-presentacion-5min.md`; animación: `docs/demo-atec-animation-v3.html`.

## 0. Requisitos

- Tenant **Enterprise con Orchestrator** y cupo de system devices libre
  (`max_system_devices` ≥ 26 + los que ya haya aceptados).
- Un usuario del tenant para `mender-cli` (no hace falta PAT: los devices se
  aceptan en la UI y el resto va con el JWT de `mender-cli`).
- Local: `mender-artifact` en el PATH, `venv` con `pip install -e .`.

```bash
mender-cli login --server https://hosted.mender.io --username <usuario>
TOKEN=$(cat ~/.cache/mender/authtoken)     # JWT de management, dura ~1 semana
URL=https://hosted.mender.io
curl -s -H "Authorization: Bearer $TOKEN" "$URL/api/management/v2/devauth/limits/max_system_devices"
# -> {"limit":1108}
```

## 1. Config local

```bash
cp config/config.atec-demo.yaml config/config.atec-demo.local.yaml   # gitignoreado
```

Rellenar `server.tenant_token` (Mender UI → Settings → Organization and
billing → *Organization token*). `personal_access_token` puede quedar vacío:
sin PAT el simulador no preautoriza y los 28 devices aparecen como
**Pending**; se aceptan en bloque desde la UI (paso 3). Con PAT se
preautorizan solos.

`fault_injection` ya está en la config: `UAS-0142` falla el commit de
`lidar-payload` con `uas-lidar-v2`, una sola vez (`times: 1`, el
presupuesto se resetea al reiniciar el simulador).

## 2. Material: manifests y artifacts de componentes

```bash
VERSIONS="v1 v2 v2.1" ./scripts/create-orchestrator-material.sh atec artifacts/atec
# -> 15 manifests (5 system_type × 3 versiones) + 60 artifacts de componentes
VERSIONS="v1 v2 v2.1" TOKEN="$TOKEN" ./scripts/create-orchestrator-material.sh atec artifacts/atec   # sube
```

El script acepta el JWT de `mender-cli` en `TOKEN` (mismos endpoints que un
PAT). Manifests → `POST /api/management/v1/deployments/manifests`;
artifacts → `/api/management/v1/deployments/artifacts`. `409` = ya existía.
Verificar en la UI: Releases → `uas-lidar-v2` muestra los `component_types`
y el orden del `update_strategy`.

## 3. Flota

```bash
venv/bin/python -m mender_simulator -c config/config.atec-demo.local.yaml &
# log diario: atec-demo_YYYY-MM-DD.log  (setup_logging agrega la fecha)
grep -c "Created device" atec-demo_$(date +%F).log     # 28
```

Sin PAT: UI → Devices → **Pending** → seleccionar todo → *Accept*. En el
siguiente poll (≤ `poll_interval`, 15 s) cada system hace auth con
`tier: system`, manda el inventario por PUT (0 fallbacks a PATCH en el log)
y aparece con el tab **System** poblado (11 componentes en un dron, 10/8 en
los UGV). Comprobar uno:

```bash
D142=$(curl -s -X POST "$URL/api/management/v2/inventory/filters/search" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"filters":[{"scope":"identity","attribute":"tail_number","type":"$eq","value":"UAS-0142"}]}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["id"])')
curl -s -H "Authorization: Bearer $TOKEN" "$URL/api/management/v2/inventory/devices/$D142/components" | python3 -m json.tool | head -30
```

## 4. Grupos dinámicos por `system_type`

Uno por tipo (`uas-lidar`, `uas-radar`, `uas-eo`, `ugv-light`,
`ugv-logistics`). En la UI: Devices → filtro `system_type = uas-lidar` →
*Create group* → dinámico. Por API:

```bash
for g in uas-lidar uas-radar uas-eo ugv-light ugv-logistics; do
  curl -s -D - -o /dev/null -X POST "$URL/api/management/v2/inventory/filters" \
    -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    -d "{\"name\":\"$g\",\"terms\":[{\"scope\":\"inventory\",\"attribute\":\"system_type\",\"type\":\"\$eq\",\"value\":\"$g\"}]}" \
    | grep -i '^location'      # .../filters/<filter_id>
done
```

Anotar el `filter_id` de `uas-lidar`: lo piden los deployments al grupo.

## 5. Guion Test → Fix → Test

Tres deployments. Desde la UI son *Create deployment* → release → target;
por API, así (ojo con las versiones de API, ver §7):

```bash
# Test: uas-lidar-v2 al grupo dinámico uas-lidar  (API v2 + filter_id)
curl -s -D - -o /dev/null -X POST "$URL/api/management/v2/deployments/deployments" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"uas-lidar-v2 → uas-lidar (test)","artifact_name":"uas-lidar-v2","filter_id":"<FILTER_ID>"}' | grep -i '^location'

# Fix, fase 1: uas-lidar-v2.1 solo al dron que falló  (API v1 + lista de devices)
curl -s -D - -o /dev/null -X POST "$URL/api/management/v1/deployments/deployments" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"name\":\"uas-lidar-v2.1 → UAS-0142 (phase 1 · test)\",\"artifact_name\":\"uas-lidar-v2.1\",\"devices\":[\"$D142\"]}" | grep -i '^location'

# Fix, fase 2: uas-lidar-v2.1 al grupo  (API v2 + filter_id)
curl -s -D - -o /dev/null -X POST "$URL/api/management/v2/deployments/deployments" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"uas-lidar-v2.1 → uas-lidar (phase 2 · fleet)","artifact_name":"uas-lidar-v2.1","filter_id":"<FILTER_ID>"}' | grep -i '^location'
```

Resultado esperado (validado):

| Deployment | Por device | Inventario después |
|---|---|---|
| `uas-lidar-v2` → grupo | 5 `success` · `UAS-0142` `failure` | `UAS-0142`: `artifact_name: uas-lidar-v1`, `mission_status: mission-ready` (operativo en v1), componentes en v1; los otros 5 en v2 |
| `uas-lidar-v2.1` → `UAS-0142` | `success` | v2.1, `mission-ready`, 11 componentes en v2.1 |
| `uas-lidar-v2.1` → grupo | 5 `success` · `UAS-0142` `already-installed` | los 6 en v2.1, `mission-ready` |

RADAR, EO/IR, UGV y GCS no reciben nada y siguen `mission-ready` en v1.

Dónde está la evidencia de cada capacidad:

- **Fallo con culpable** (recuperación + auditabilidad): Deployments →
  `uas-lidar-v2 …` → `UAS-0142` → *View log*. El log dice
  `Update failed: component PL-0142 (lidar-payload) did not commit
  uas-lidar-fw-v2` y una línea `Rollback: component … restored to …-v1`
  por cada componente ya actualizado, en orden inverso. Por API:
  `GET /api/management/v1/deployments/deployments/<DEP>/devices/$D142/log`.
- **Sistemas no afectados**: Devices → filtro `mission_status = mission-ready`
  durante el rollout (los 20 que no reciben el deployment) y, al terminar,
  26 de 26: el que hizo rollback vuelve a `mission-ready` en v1. Para ver
  solo al que falló, Deployments → el deployment → lista por device
  (`failure`), que es donde Mender registra el resultado.
- **Baselines / versiones**: tab System del device (versión por componente)
  y filtro `mender-orchestrator-manifest.version` / `artifact_name`.
- **Test-Fix-Test**: la lista de Deployments con los tres encadenados.

Para no esperar al poll: `kill -USR1 <pid del simulador>` fuerza un poll
inmediato de toda la flota.

## 6. Reset entre ensayos

- **Rápido** (vuelve la flota a v1 y rearma el fallo): deployment
  `uas-lidar-v1` al grupo `uas-lidar` (el manifest v1 está subido), esperar
  los 6 `success`, y reiniciar el simulador (resetea el presupuesto `times`
  de `fault_injection`). Los deployments viejos quedan en el historial; si
  molestan en la lista, usar nombres con fecha.
- **Completo** (tenant como nuevo): parar el simulador, decomisionar los 28
  devices (UI → Devices → seleccionar → *Decommission*, o
  `scripts/cleanup-devices.sh decommission-accepted` con PAT), borrar
  `atec-demo.db` y volver al paso 3. Los grupos dinámicos y las releases
  quedan y se reutilizan.

## 7. Gotchas de la API de management (aprendidos en el smoke)

- **Deployment a grupo dinámico = API v2.** `POST
  /api/management/v2/deployments/deployments` con `filter_id`. La v1 con
  `filter_id` responde `400 provide list of devices or set all_devices
  flag`. Para una lista de devices sirve la v1 (`devices: [...]`).
- **Un deployment a grupo dinámico nunca pasa a `finished`**: queda
  `inprogress` indefinidamente (el filtro puede seguir captando devices
  nuevos). Para saber si terminó, mirar los estados por device:
  `GET /api/management/v1/deployments/deployments/<DEP>/devices` (cada
  item trae `id`, `status`, `log`). El de un device concreto sí pasa a
  `finished`.
- **Manifests solo por `/deployments/manifests`**; subir un manifest por
  `/deployments/artifacts` falla. Los artifacts de componentes van por el
  endpoint clásico.
- **Grupos dinámicos** = filtros: `POST /api/management/v2/inventory/filters`
  con `terms: [{scope: inventory, attribute, type: "$eq", value}]`; la
  `Location` de la respuesta trae el `filter_id`.
- **Inventario de systems por PUT**: con PATCH el server dropea los
  atributos `mender-orchestrator-manifest.*`. El simulador ya lo hace; en el
  log, `PUT→PATCH fallback` debería contar 0.
- **JWT de `mender-cli`** en `~/.cache/mender/authtoken`; sirve para todo
  lo de arriba. Nunca pegarlo en configs del repo ni en issues.
- El log del simulador no es `atec-demo.log` sino
  `atec-demo_YYYY-MM-DD.log` (rotación diaria, 10 días).
