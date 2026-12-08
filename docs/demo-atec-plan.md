# Plan: nuevas simulaciones Orchestrator para la Demo ATEC

> Plan de trabajo para extender el simulador con los use cases de la demo
> conceptual ante ATEC (U.S. Army Test and Evaluation Command) del
> **3 de diciembre de 2026**: flota de sistemas autónomos (drones y UGVs)
> gestionada con Mender Orchestrator. Fuente: brief "Demo ATEC" (2026-12-01).
> Construye sobre el tier System ya implementado
> (`docs/orchestrator-simulation.md`). Escrito 2026-12-01: la demo es en
> dos días, por eso el plan separa lo imprescindible (F1-F2) de lo deseable.
>
> **Estado 2026-12-01:** F1 y F2 (código) implementadas en la rama
> `feat/atec-fleet`: `profile:`, perfiles `uas_system`/`ugv_system`,
> `site_token_width` + `{tail}`, `fault_injection`, `mission_status`,
> script de material con `VERSIONS` y target `atec`, y
> `config/config.atec-demo.yaml`. **2026-12-02:** smoke completo contra el
> tenant de la demo (ciclo Test → Fix → Test, 3 deployments), runbook
> `docs/demo-atec.md` y guion de 5 minutos
> `docs/demo-atec-presentacion-5min.md`. Pendiente: F4.

## 1. Qué pide la demo

Del brief:

- **Drones, 3 tipos**: LIDAR, RADAR, CÁMARAS, "más componentes" y un
  "sistema cinético" (efector).
- **UGV, 2 tipos**: tomar como referencia los módulos de **Forterra**
  (forterra.com; `fronterra.com` del brief es un dominio parqueado). Forterra
  no fabrica vehículos: vende el kit de autonomía que se integra en ellos.
- **Capacidades a ilustrar** (sección 8 del documento de la demo):
  1. Establecimiento de baselines de software conocidas.
  2. Entrega segura y coordinada de software a una flota representativa de
     sistemas autónomos.
  3. Deployment controlado y gestión de versiones.
  4. Recuperación de un update fallido.
  5. Disponibilidad continua de los sistemas no afectados durante el
     deployment.
  6. Visibilidad y auditabilidad centralizadas.
  7. Alineación con la metodología **Test-Fix-Test** de ATEC.
- **Opcional**: simular un backend OTA subyacente (ostree, swupdate, rauc)
  que Mender envuelve, para mostrar que Orchestrator orquesta herramientas
  existentes.

### 1.1 Referencia Forterra (verificada en forterra.com el 2026-12-01)

| Módulo | Categoría | Rol en el kit |
|---|---|---|
| AutoDrive | Autonomía | Stack de conducción autónoma (percepción, planificación, control) |
| TerraLink | C2 | Comando y control: Remote (tablet en campo), Connect (API a TAK/WMI), Console |
| Vektor | Comunicaciones | Orquestación de transporte para entornos DDIL (mesh, LTE, SATCOM) |
| goTenna | Comunicaciones | Mesh de baja firma en el borde táctico (adquirida en 2025) |
| Vertex | Sensado | Inteligencia de espectro RF |
| Edge Compute FC180 / VC50 | Cómputo | FC180: nodo de cómputo de autonomía; VC50: cómputo + comms embebidos |
| OASIS | Integración | Interfaz abierta para sensores, efectores y payloads |
| Lancer | Vehículo | UGV sobre Polaris Ranger XD 1500: dual LiDAR, radar 4D, EO/IR, FC180, Vektor, TerraLink, lanzador de UAS de 10 rieles |

Los nombres de producto se usan en la demo solo como **referencia de
arquitectura**; en el simulador los `component_type` son genéricos
(`autonomy-compute`, `c2-agent`, `mesh-radio`...) y las marcas van, como
mucho, en atributos descriptivos (`vendor_ref`).

## 2. Estado actual y gaps

Lo que ya existe (tier System, PR #30/#50):

- Auth con `tier: system`, inventario de componentes vía PUT, deployments
  de Manifests con update ordenado, skip, rollback coordinado y logs por
  componente. Topología **data-driven** por `components:` en la config.
- Perfiles system: `system_core`, `grid_site`, `ev_vehicle`, `charging_hub`.
- Material: `scripts/create-orchestrator-material.sh <perfil>` genera
  artifacts de componentes + manifests `v1`/`v2` y los sube con `TOKEN`.

Gaps para la demo:

| # | Gap | Dónde | Impacto en la demo |
|---|---|---|---|
| G1 | Identidad, atributos estáticos y telemetría por componente se despachan por **nombre de industria** (`profiles.py`, dicts `generators`/`enrichers`/`updaters`). Tres tipos de dron = tres industrias = tres entradas en cada dict. | `simulation/profiles.py` | Sin esto, un dron se identifica como `DEV-00000003` |
| G2 | `_site_token` tiene el ancho hardcodeado por nombre (`grid_site` = 4). | `profiles.py:647` | IDs feos (`UAS-L-001` vs `UAS-0142`) |
| G3 | El script de material tiene los perfiles **hardcodeados** y solo genera `v1`/`v2`. | `scripts/create-orchestrator-material.sh` | Test-Fix-Test necesita `v2` (rota) y `v2.1` (arreglada) |
| G4 | El fallo es **aleatorio** (`success_rate` por componente). | `system_simulator.py:_stage_install_components` | Una demo en vivo necesita que falle **el dron que uno dice, en el componente que uno dice** |
| G5 | Un System no reporta estado operacional; durante un update no se distingue "en mantenimiento" de "disponible". | `system_simulator.py` | Capacidad 5 (disponibilidad continua) se ve solo por omisión |
| G6 | Los logs de fallo son genéricos de orchestrator; no mencionan el backend (ostree/swupdate) que ejecutó el update. | `_generate_orchestrator_logs` | Historia "Mender envuelve tu OTA existente" (opcional) |
| G7 | Todos los systems de una industria arrancan en la **misma** versión. | `generate_components` | Capacidad 1 (baselines): es más convincente partir de una flota heterogénea y **converger** |

## 3. Modelo de flota propuesto

Unidad de deploy: el **Manifest** por `system_type`. Cada tipo de dron y
cada tipo de UGV es su propio `system_type` para poder (a) crear un grupo
dinámico por tipo, (b) desplegar a un tipo y mostrar los otros intactos
(capacidad 5), y (c) tener manifests independientes.

### 3.1 Drones (3 tipos)

Identidad: `tail_number` (`UAS-0140`...), rangos por tipo para que se lean
de un vistazo. El **mission computer** es el system component (rootfs-image,
host del orchestrator). Los demás componentes son `module-image` con su
propia interface.

| Componente (id) | `component_type` | Versión inicial | Orden | LIDAR | RADAR | EO/IR |
|---|---|---|---|---|---|---|
| `MC-{tail}` | `mission-computer` (system) | `mc-os-v1` | 10 | ✓ | ✓ | ✓ |
| `FC-{tail}` | `flight-controller` | `fc-fw-v1` | 20 | ✓ | ✓ | ✓ |
| `ESC-{tail}-{n}` ×4 | `esc` (controladores de motor) | `esc-fw-v1` | 25 | ✓ | ✓ | ✓ |
| `NAV-{tail}` | `gnss-ins` | `nav-fw-v1` | 30 | ✓ | ✓ | ✓ |
| `DL-{tail}` | `datalink-radio` | `dl-fw-v1` | 40 | ✓ | ✓ | ✓ |
| `BMS-{tail}` | `battery-mgmt` | `bms-fw-v1` | 50 | ✓ | ✓ | ✓ |
| `PL-{tail}` | `lidar-payload` / `radar-payload` / `eo-ir-payload` | `lidar-fw-v1` / `radar-fw-v1` / `eoir-fw-v1` | 60 | L | R | E |
| `KIN-{tail}` | `kinetic-system` (efector / release) | `kin-fw-v1` | 70 | ✓ | ✓ | ✓ |

| Industria (YAML) | `system_type` | `device_type` | Tails | Count sugerido |
|---|---|---|---|---|
| `uas_lidar` | `uas-lidar` | `quad-x-lidar` | `UAS-0140..` | 6 |
| `uas_radar` | `uas-radar` | `quad-x-radar` | `UAS-0160..` | 6 |
| `uas_eo` | `uas-eo` | `quad-x-eo` | `UAS-0180..` | 6 |

Manifests: `uas-lidar-v1`, `uas-lidar-v2` (rota en la demo), `uas-lidar-v2.1`
(fix); idem para `uas-radar` y `uas-eo`. Las tres industrias comparten
**un** perfil de código (`profile: uas_system`, ver §4.1); lo que cambia es
la config.

Atributos (no-realtime, ver `mender-inventory-not-realtime`): a nivel system
`flight_hours`, `network_environment`/`link_type` (reutilizar lo de
`uas_airframe`), `mission_status` (`mission-ready` / `updating`),
`tpm_version`, `artifact_verification: signed-only`; por
componente `serial_number`, `fw_build`, `payload_status` (`ok` /
`needs-calibration`) en el payload, `cycle_count` en `battery-mgmt`.

### 3.2 UGV (2 tipos), kit tipo Forterra

El **autonomy compute** (FC180-like) es el system component. El kit se modela
como módulos independientes, igual que Forterra vende sus "mission modules".

| Componente (id) | `component_type` | Versión inicial | Orden | Light | Logistics |
|---|---|---|---|---|---|
| `EC-{id}` | `autonomy-compute` (system; `vendor_ref: FC180`) | `ec-os-v1` | 10 | ✓ | ✓ |
| `AD-{id}` | `autonomy-stack` (`vendor_ref: AutoDrive`) | `autodrive-v1` | 20 | ✓ | ✓ |
| `DBW-{id}` | `drive-by-wire` | `dbw-fw-v1` | 30 | ✓ | ✓ |
| `LD-{id}-{n}` | `lidar` | `lidar-fw-v1` | 40 | ×2 | ×1 |
| `RD-{id}` | `radar-4d` | `radar-fw-v1` | 41 | ✓ | ✓ |
| `CAM-{id}` | `eo-ir` | `eoir-fw-v1` | 42 | ✓ | – |
| `CM-{id}` | `comms-module` (`vendor_ref: Vektor`, mesh · LTE · SATCOM) | `vektor-v1` | 50 | ✓ | ✓ |
| `MR-{id}` | `mesh-radio` (`vendor_ref: goTenna`) | `mesh-fw-v1` | 51 | – | ✓ |
| `C2-{id}` | `c2-agent` (`vendor_ref: TerraLink`) | `terralink-v1` | 60 | ✓ | ✓ |
| `LCH-{id}` | `uas-launcher` (efector, payload cinético) | `launcher-fw-v1` | 70 | ✓ | – |

| Industria (YAML) | `system_type` | `device_type` | IDs | Vehículo base (atributo) | Count |
|---|---|---|---|---|---|
| `ugv_light` | `ugv-light` | `ugv-ranger-xd` | `UGV-L-001..` | Polaris Ranger XD 1500 (spec pública del Lancer: FC180, AutoDrive, Vektor con mesh/LTE/SATCOM, TerraLink, dual LiDAR, radar 4D, EO/IR, lanzador de 10 rieles) | 4 |
| `ugv_logistics` | `ugv-logistics` | `ugv-lmtv-kit` | `UGV-C-001..` | camión logístico con kit retrofit, convoy leader-follower | 4 |

Manifests: `ugv-light-v1/v2/v2.1`, `ugv-logistics-v1/v2/v2.1`.

Atributos: a nivel system `base_platform`, `odometer_km`, `convoy_role`
(logistics: `leader`/`follower`), `comms_profile` (`mesh` / `lte` /
`satcom`), `mission_status`; por componente `vendor_ref`, `serial_number`,
`link_quality` (`nominal`/`degraded`) en comms/mesh.

### 3.3 Dispositivos estándar de contraste

Reutilizar `uas_gcs` (estaciones de control, tier estándar, `gcs-os`) con
count 2: muestra que la misma consola gestiona devices estándar y Systems,
y que un manifest **no** se sirve a un device estándar (`noartifact`).

Tamaño total: 18 drones + 8 UGVs = **26 System devices** + 2 estándar. El
tenant necesita `max_system_devices >= 26`. Verificar el límite antes
(`GET /api/management/v2/devauth/limits/max_system_devices`) y, en
staging, marcar `test_device` para esquivar el rate limit.

## 4. Cambios de código

### 4.1 Config: campo `profile` (G1)

Hoy `IndustryProfile` despacha por `config.name` (la clave YAML). Agregar un
campo opcional `profile:` en `IndustryConfig` (default: el nombre) y usar
`self.profile_key = config.profile or config.name` en los tres dicts de
despacho de `profiles.py`. Permite:

```yaml
uas_lidar:
  profile: uas_system          # código compartido por los 3 tipos de dron
  tier: system
  system_type: uas-lidar
  tail_number_start: 140
  ...
```

Tocar: `utils/config.py` (campo + `known_fields`), `profiles.py` (3 dicts +
`_site_token`), `main.py` no cambia (ya instancia por `tier`).

### 4.2 Perfiles nuevos en `profiles.py` (G1, G2)

- `uas_system`: identidad `tail_number` (reusar `_generate_uas_airframe_identity`),
  estáticos (reusar `_enrich_uas_airframe_static` menos las versiones de
  rootfs, que en System las lleva el manifest), telemetría de system
  (`flight_hours`, `link_status`) y de componentes (`payload_status`,
  `cycle_count`).
- `ugv_system`: identidad `vehicle_id` con prefijo configurable
  (`id_token_prefix: "UGV-L"`), estáticos (`base_platform`, `convoy_role`,
  `comms_profile`), telemetría (`odometer_km`, `link_quality`).
- `_site_token`: ancho desde `extra_config.get("site_token_width", 3)` en
  vez de `if self.name == "grid_site"`. Mantener el default de `grid_site`
  (4) para no romper IDs existentes en DBs de demos anteriores.
- `generate_components`: los placeholders de `id_format` deben incluir
  `{tail}` (alias de `{site_id}` para legibilidad); hoy solo hay `{site_id}`
  y `{n}`.

### 4.3 Fault injection determinista (G4)

Una demo en vivo no puede depender de `random`. Agregar a `simulator:`:

```yaml
simulator:
  success_rate: 1.0                # la flota converge limpia...
  fault_injection:                 # ...salvo lo que se declare acá
    - device_id: "UAS-0142"
      component_type: "lidar-payload"
      artifact_name: "uas-lidar-v2"   # opcional: solo ese manifest (Test-Fix-Test)
      times: 1                        # falla una vez; el redeploy (v2.1) pasa
```

En `SystemDeviceSimulator._stage_install_components`, antes del tiro de
`random`, consultar `self._fault_for(step, deployment)`; si matchea, forzar
el rollback y descontar `times`. Contador en memoria (un reinicio del
simulador lo resetea, que es lo que uno quiere al ensayar). Validación en
`_validate_config`: `times >= 1`, `component_type` no vacío.

Con `times: 1` + manifests `v2` y `v2.1` se obtiene el ciclo
**Test → Fix → Test** completo sin tocar nada a mano.

### 4.4 Estado operacional (G5)

`SystemDeviceSimulator` publica `mission_status` en `_inventory_extras`:
`updating` mientras `_current_deployment` no es `None`, `mission-ready` en
reposo. *(Revisado 2-dic: el estado `grounded` tras rollback se descartó;
un rollback deja el system operativo en el manifest anterior y el fallo
queda en el deployment, como en Mender real.)* Empujar inventario al **inicio** de `_process_deployment` (además
del push al final que ya existe) para que el cambio se vea en la UI durante
el update. Con el filtro `mission_status = mission-ready` en la UI se
demuestra la capacidad 5 en vivo: los otros dos tipos de dron siguen
`mission-ready` mientras `uas-lidar` se actualiza.

### 4.5 Baselines heterogéneas (G7)

`initial_version` acepta lista: `initial_version: ["fc-fw-v1", "fc-fw-v1.1"]`
elige al azar por componente. Así la flota arranca "como llega del campo"
y el primer manifest `v1` la lleva a la baseline conocida (capacidad 1).
Nota: el `artifact_name` del system (manifest instalado) también debería
poder ser lista para el mismo efecto (`unknown`/`uas-lidar-v0`).

### 4.6 Material (G3)

`create-orchestrator-material.sh`:

- Nuevos perfiles: `uas-lidar`, `uas-radar`, `uas-eo`, `ugv-light`,
  `ugv-logistics` con sus triplets `component_type:prefijo:orden`.
- `VERSIONS="v1 v2 v2.1"` por entorno (default `v1 v2`) en vez del loop
  fijo `for v in v1 v2`.
- Un target `atec` que genera los 5 perfiles de una vez.
- Test en `tests/test_scripts.py`: el usage lista los perfiles nuevos.

### 4.7 Backend OTA envuelto (G6, opcional, post-demo salvo que sobre tiempo)

Por componente, `attrs: { update_backend: ostree }` (o `swupdate`, `rauc`,
`fwupd`, `can-bootloader`). Efectos:

- `update_modules` del inventario del system incluye la unión de backends
  (`["mender-orchestrator-manifest", "rootfs-image", "ostree", "swupdate", ...]`).
- Los logs de éxito y de fallo llevan una línea por componente con el
  comando del backend (`ostree admin deploy mc-os-v2`, `swupdate -i
  fc-fw-v2.swu`, `rauc install ...`), y el fallo cita el backend
  (`swupdate: ERROR : Image fc-fw-v2.swu: hash mismatch`).

Es solo narrativa en logs e inventario; el protocolo con el server no
cambia. Esfuerzo S, pero no bloquea nada de la demo.

### 4.8 Config y runbook

- `config/config.atec-demo.yaml` (sin credenciales; va al repo) con las 5
  industrias System + `uas_gcs`, `poll_interval: 15`, `success_rate: 1.0`
  y el bloque `fault_injection` del guion. Las credenciales van en
  `config/config.atec-demo.local.yaml` (gitignoreado).
- `docs/demo-atec.md`: runbook paso a paso (setup del tenant, material,
  grupos, guion por capacidad, qué screenshot tomar), al estilo de
  `docs/demo-uas-screenshots.md`.

## 5. Guion de la demo (mapa capacidad → acción)

| Capacidad | Acción en la demo | Qué se ve | Depende de |
|---|---|---|---|
| 1. Baselines conocidas | Flota arranca heterogénea; deployment de `*-v1` a cada tipo | Tab System de cada dron/UGV con versiones por componente; filtro por `mender-orchestrator-manifest.version` | 4.5 (o, sin 4.5, mostrar la baseline estática) |
| 2. Entrega segura y coordinada | Grupos dinámicos por `system_type`; deployment `uas-lidar-v2` al grupo | Rollout ordenado por componente; `artifact_verification: signed-only`, `tpm_version` en inventario | base |
| 3. Deployment controlado | Phased rollout de Mender (p. ej. 1 dron, luego el resto) + retries | Fases en la UI de deployments | Mender (nada nuevo) |
| 4. Recuperación de update fallido | `UAS-0142` falla `lidar-payload` en `v2` → rollback coordinado | Logs nombran componente y versión restaurada; `mission_status: grounded` | 4.3, 4.4 |
| 5. Disponibilidad continua | Durante el rollout a `uas-lidar`, filtrar `mission_status = mission-ready` | RADAR, EO y UGVs siguen operativos y reportando | 4.4 |
| 6. Visibilidad y auditabilidad | Audit log del tenant + logs del deployment fallido | Quién desplegó qué, cuándo, y por qué falló | Mender (nada nuevo) |
| 7. Test-Fix-Test | Deployment `v2` a grupo de prueba (1 dron) → falla → deployment `v2.1` → pasa → rollout al resto | Dos deployments encadenados, el segundo limpio | 4.3, 4.6 |
| Opcional: OTA envuelto | Abrir los logs de un UGV: `ostree`/`swupdate` por componente | Mender orquesta herramientas existentes | 4.7 |

## 6. Fases y cronograma

| Fase | Contenido | Esfuerzo | Cuándo |
|---|---|---|---|
| **F1 — Flota ATEC** | 4.1 `profile:`, 4.2 perfiles `uas_system`/`ugv_system`, 4.6 material, `config.atec-demo.yaml`, tests (profiles, config, scripts) | M (1 día) | 1-dic |
| **F2 — Guion reproducible** | 4.3 fault injection, 4.4 `mission_status`, smoke contra el tenant de la demo, `docs/demo-atec.md` | S-M (½-1 día) | 2-dic |
| **F3 — Ensayo** | Correr el guion completo de punta a punta, ajustar counts/tiempos, screenshots de respaldo | S | 2-dic (tarde) |
| **F4 — Post-demo** | 4.5 baselines heterogéneas, 4.7 backend envuelto, refactor de los dicts de despacho (#17) | S-M | después del 3-dic |

PRs propuestos (uno por fase, apilados sobre `main`, mergear la punta):

1. `feat(simulation): perfiles uas_system y ugv_system para demo ATEC` (F1,
   cierra el issue épico parcialmente).
2. `feat(simulation): fault injection y mission_status para systems` (F2).
3. `docs: runbook demo ATEC` (F2/F3).
4. `feat(simulation): baselines heterogéneas y backend OTA envuelto` (F4).

Definition of Done de F1+F2 (lo que hace falta para el 3-dic):

- [ ] `pytest` verde con tests nuevos para `profile:`, los dos perfiles,
  `fault_injection` (fuerza fallo + descuenta `times`) y `mission_status`.
- [ ] `TOKEN=<PAT> ./scripts/create-orchestrator-material.sh atec` sube
  15 manifests (5 tipos × v1/v2/v2.1) y sus artifacts de componentes.
- [ ] 26 systems + 2 GCS autenticados y con tab System poblado en el tenant.
- [ ] Guion de §5 ejecutado una vez de punta a punta sin intervención
  manual más allá de crear los deployments.

## 7. Riesgos y decisiones abiertas

- **Tenant**: enterprise con `max_system_devices >= 26`. Si el límite es
  menor, bajar counts (3 drones por tipo + 2 UGV por tipo = 13). Decidir
  el 1-dic.
- **Rate limit en staging** (ver `orchestrator-simulation.md` §2.4): con 28
  devices a `poll_interval: 15` hay ~112 req/min. Usar prod o marcar
  `test_device` y, si se ve 429, subir el intervalo a 30 s.
- **Marcas**: los nombres de Forterra aparecen solo como `vendor_ref`
  informativo. Confirmar con quien presenta si prefieren omitirlos.
- **"Kinetic system"**: interpretado como componente efector presente en
  los 3 tipos de dron (`kinetic-system`). Alternativa: cuarto tipo de dron.
  Es un `count: 0/1` en la config; no cambia el código.
- **Servidor**: el GA 1.0.0 exige `system_component` y `manifest_name` en el
  inventario (ya emitidos); cualquier atributo por componente nuevo
  (`vendor_ref`, `payload_status`) sigue el formato `<id>/<valor>` y se
  ingiere sin cambios de server (verificado en octubre con `serial_number`).
- **Deuda que este plan toca de paso**: el despacho por nombre en
  `profiles.py` (#17) se vuelve más pesado con 2 perfiles más. `profile:`
  lo alivia; el refactor declarativo queda para F4 / v1.4.0.
