# Changelog

Todos los cambios notables al Mender Fleet Simulator se documentan en este archivo.

El formato sigue [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto adhiere a [Semantic Versioning 2.0.0](https://semver.org/lang/es/).
La fuente de verdad de la versión es el archivo `VERSION` en la raíz.

## [Unreleased]

### Added

- Satélites alrededor de la Luna y Marte (#16): opción `celestial_body`
  (`earth` por defecto, `moon`, `mars`) en el perfil `satellite`, con la
  física de cada cuerpo (radio, GM, rotación, meridiano IAU) y sus órbitas
  (Luna: LLO 50-100 km / HLO 4.000 km; Marte: LMO 300-400 km /
  areoestacionaria 17.038 km). `geo-lat/lon` son coordenadas del cuerpo
  orbitado y `geo-alt-m` la altitud sobre su radio medio. Industrias de
  ejemplo `lunar_orbiter` y `mars_orbiter` (mismo bus `satellite-bus`: los
  manifests `satellite-v*` aplican). Todos los devices reportan
  `celestial_body` (`earth` salvo esos satélites), también los ya creados.
- Atributo de inventario `simulated: true` en todos los devices (#15), para
  distinguir la flota simulada del hardware real en Mender (filtro
  `simulated = true`). Se reenvía en cada poll, así que los devices ya
  creados también lo reportan sin recrearlos.
- Posiciones realistas para vehículos y satélites (#14): drones, UGVs y GCS
  operan desde campos de pruebas reales (`operating_areas`) en vez de
  ciudades; los drones despegan/aterrizan entre polls (`flight_state`,
  `geo-alt-m`, `ground_speed_kmh`, `heading_deg`) y los UGVs circulan
  (`drive_state`), siempre dentro de `max_radius_km` de su base y en tierra
  mientras aplican un manifest. Nueva industria `satellite` (System:
  OBC + ADCS + EPS + radio SDR + imager) con órbitas circulares LEO/MEO/GEO:
  `geo-lat/lon` es el punto subsatelital recalculado en cada poll y
  `geo-alt-m` la altitud (420 km a 35.786 km). Material:
  `create-orchestrator-material.sh satellite`.

### Changed

- Fork sincronizado con `estape11/mender-simu` `main` (#13): se integran el
  tier System (Orchestrator), la flota ATEC y fault injection con el
  `DeviceWorker` multi-thread, los reintentos por rate limit, `off_highway` y
  los hostnames cortos del fork. El self-preauth (`_trigger_preauth`) ahora
  envía el `tier` del device, y `HOSTNAME_PREFIXES` cubre las industrias nuevas
  (UAS, GCS, SYS, GRID, EV, HUB, UGV), resolviendo por nombre y luego por
  `profile_key`. `.gitignore` excluye `/keys` y los `config.*.yaml` por tamaño.
- `mission_status` de los systems ya no tiene el estado `grounded` (#57):
  tras un rollback el system vuelve a `mission-ready` en el manifest
  anterior, como un device real con Orchestrator; el resultado del update
  (failure + log con el componente) queda en el deployment. Un
  `mission_status: grounded` persistido por versiones anteriores se ignora.
  Runbook, plan, guiones y `CLAUDE.md` alineados.

- Animación ATEC (`demo-atec-animation-v3.html`): al terminar el capítulo o
  la historia se detiene en el último frame en vez de repetir en bucle
  (presentación en vivo) con botón **Next chapter** que sigue al siguiente;
  hélices y ruedas giran solo en `mission-ready` (quietas durante el update
  y en `grounded`) y no se congelan al pausar; tras el rollback el dron
  vuelve a operar en v1 (`mission-ready · rolled back`, payload "kept v1");
  columna CURRENT en la tarjeta del manifest (versión instalada por
  `component_type`, junto a TARGET y ORDER); `?loop` conserva el modo
  kiosco; docs del reproductor con
  `?demo=c1&t=0` para abrir pausada (#56).

### Added

- Flota de la demo ATEC como System devices (#55): campo `profile:` para
  que varias industrias compartan un perfil de código; perfiles
  `uas_system` (3 tipos de dron: LIDAR / RADAR / EO-IR, mission computer
  como system component, ESCs, GNSS/INS, datalink, BMS, sistema cinético)
  y `ugv_system` (2 tipos de UGV con kit de autonomía modular:
  compute, stack, drive-by-wire, lidar, radar 4D, EO/IR, comms, mesh, C2,
  lanzador); `site_token_width` y placeholder `{tail}`;
  `simulator.fault_injection` para fallos deterministas por device +
  componente (+ manifest, presupuesto `times`); atributo `mission_status`
  (`mission-ready` / `updating` / `grounded`) con push de inventario al
  iniciar el deployment; `create-orchestrator-material.sh` con perfiles
  `uas-*`/`ugv-*`, target `atec` y `VERSIONS` configurable;
  `config/config.atec-demo.yaml` (26 systems + 2 GCS, guion
  Test-Fix-Test); 25 tests nuevos. Animaciones de la demo en `docs/`
  (`demo-atec-animation-v3.html`: reproductor interactivo estilo video con
  tema y logo oficiales de Mender, variantes de dron y UGV; v1 consola, v2
  esquema) con guion en inglés (`demo-atec-animation-script.md`) y
  español (`demo-atec-animation-guion.md`); `ugv-light` alineado con la
  spec pública del Lancer de Forterra. Runbook `docs/demo-atec.md` (flujo
  validado contra Hosted Mender sin PAT: JWT de `mender-cli`, grupos
  dinámicos, deployments v2 con `filter_id`, reset entre ensayos, gotchas
  de la API) y guion de presentación de 5 minutos que alterna animación y
  UI (`docs/demo-atec-presentacion-5min.md`).

- Plan de nuevas simulaciones Orchestrator para la demo ATEC del 3-dic-2026
  (`docs/demo-atec-plan.md`): flota de 3 tipos de dron (LIDAR / RADAR /
  EO-IR + sistema cinético) y 2 tipos de UGV con kit de autonomía tipo
  Forterra, mapa capacidad → acción de demo, gaps del código actual
  (`profile:` compartido, fault injection determinista, `mission_status`,
  material con versiones configurables) y fases F1-F4 (#54).

### Fixed

- CI: job de tests fijado a `ubuntu-22.04` — `ubuntu-latest` (26.04) dejó
  de proveer Python 3.9, rompiendo el gate `test (3.9)` en todos los PRs.

- Robustez post-auditoría del tier System (#50): el reescalado de flota ya
  no reutiliza índices (numera desde el máximo+1) ni depende del orden del
  SELECT (ahora `ORDER BY device_id`); el backfill de componentes usa el
  índice real del `device_id`, no la posición en la lista; un manifest que
  baja pero no parsea reporta FAILURE (antes: SUCCESS con versión
  adelantada); validación rechaza `count > 1` sin `{n}` en `id_format`;
  `simulator_version` se lee de la versión del paquete, no hardcodeada.

### Added

- `CLAUDE.md` actualizado: dos clases de dispositivo (estándar y System),
  CI real (shellcheck/typecheck/audit, cobertura, branch protection), scripts
  de material, gotcha de PRs apilados y patrón de gitignore `*local*`.

- CI/CD endurecido (#36): branch protection en `main` (PR + checks
  requeridos), umbral de cobertura (`fail_under: 55`), cotas superiores en
  `requirements.txt` (un major nuevo de una dependencia no rompe CI sin PR), Dependabot (pip + actions), `pip-audit`
  informativo, shellcheck bloqueante para `scripts/`, smoke del wheel en
  el release y hardening de permisos del token de CI.

- Adopción del estándar de desarrollo CIRO: `VERSION` como fuente de verdad,
  `ROADMAP.md`, workflows de CI (`ci.yml`) y release (`release.yml`), plantillas
  de issues/PR, `CODEOWNERS` y taxonomía de labels (`.github/`) (#7).
- Configuración de herramientas (`pyproject.toml`): `black`, `flake8`, `mypy` y
  cobertura de `pytest`.
- Cobertura de tests de `client/` (auth, deployments, inventory, preauth, base):
  103 tests, 100% del módulo `client` (#14).
- `CLAUDE.md`: punto de entrada para agentes y devs nuevos (setup, comandos,
  convenciones, arquitectura, gotchas) (#23).
- Perfiles `uas_airframe` y `uas_gcs` para el demo de flota UAS: tail numbers
  `UAS-NNNN`, `flight-os`/`gcs-os` en versiones mixtas, atributos de TPM,
  partición A/B, componentes del sistema `uas-mk2`, configuración remota y
  tipo de enlace; incluye guía de screenshots (`docs/demo-uas-screenshots.md`)
  (#28).

- Dispositivos tier **System** (Mender Orchestrator): `tier: system` en la
  config convierte una industria en flota de systems que autentican con
  `tier`, reportan componentes (`mender-orchestrator-manifest.*`) y procesan
  deployments de Manifests con update ordenado por componente, skip de
  componentes en target y rollback coordinado ante fallo. Incluye perfiles
  `system_core` y `grid_site` (monitoreo de líneas de transmisión eléctrica,
  telemetría por componente), columna
  `components_data` con migración, tooling
  (`scripts/create-orchestrator-material.sh` + `mender-orchestrator-manifest-gen`
  vendored) y el diseño verificado en `docs/orchestrator-simulation.md` (#30).
- Documentación alineada con el tier System: sección Orchestrator en
  `README.md`/`README_en.md` (requisitos, config, unidad de deploy,
  updates por componente, material de demo), tablas de perfiles completas
  y gotcha en `CLAUDE.md` (#34).
- Use cases Orchestrator adicionales: `ev_vehicle` (vehículo eléctrico como
  System: VCU + BMS + 2 inversores + ADAS, identidad por VIN) y
  `charging_hub` (hub de carga EV: site controller + 4 charge points +
  gabinete de potencia), con telemetría non-realtime por componente y
  material de demo en el script (#32).

### Changed

- `setup.py` y `__init__.py` leen la versión desde `VERSION` (elimina el drift
  entre `1.2.0` en código y `1.2.2` en el changelog).
- Formato de código normalizado con `black` (line-length 88).

### Fixed

- `config/config.local.yaml` ya no está trackeado y `config/*.local.yaml` se
  agregó a `.gitignore`: es el archivo donde van credenciales reales (tenant
  token, PAT) y estaba commiteado (con placeholder) pese a que `CLAUDE.md` lo
  documenta como gitignoreado (#28).
- **Autenticación por lotes**: todos los dispositivos se autentican en paralelo
  antes de iniciar sus loops, reduciendo el arranque de flotas grandes.
- **Arranque escalonado + timeouts HTTP**: se escalona el inicio de dispositivos
  y se aumentan los timeouts para evitar saturar el servidor con flotas grandes.
- **Paginación en `cleanup-devices.sh`**: maneja flotas grandes sin truncar.
- **Preauth paralelo**: la pre-autorización corre en paralelo y la generación de
  llaves RSA se delega a un thread pool.

## [1.2.2] - 2026-02-24

### Nuevas Funcionalidades

#### SIGUSR1 para Poll Inmediato
- **Funcionalidad**: Enviar `kill -USR1 <pid>` fuerza un ciclo de inventario + verificación de updates
- **Uso**: Útil para testing sin esperar al `poll_interval`
- **Implementación**: Usa `asyncio.Event` para interrumpir el sleep del polling

---

## [1.2.1] - 2026-02-24

### Cambios

#### Inventario sin Telemetría en Tiempo Real
- **Cambio**: Eliminados atributos tipo telemetría (temperatura, voltaje, CPU, etc.)
- **Razón**: Mender NO es un sistema de telemetría en tiempo real
- **Resultado**: Solo atributos de estado del dispositivo que cambian infrecuentemente

#### Logs solo en Fallos
- **Cambio**: No se envían logs en deployments exitosos
- **Razón**: Solo es relevante registrar errores para diagnóstico

---

## [1.2.0] - 2026-02-24

### Correcciones

#### Formato de artifact_name y rootfs-image.version
- **Problema**: "Current software" y "Root filesystem version" se mostraban incorrectamente en Mender UI
- **Solución**: Ambos atributos ahora usan formato `{device_type}-{version}` (ej: `tcu-4g-lte-v1.0.0`)
- El config mantiene `artifact_name: "v1.0.0"` y el código genera el nombre completo

#### success_rate del Config
- **Problema**: El `success_rate` en config.yaml se ignoraba, usaba valores fijos por industria
- **Solución**: Ahora usa el valor del config (`success_rate: 1.0` = 100% éxito)

#### Timestamps RFC3339
- **Problema**: Mender rechazaba logs con error de parsing de timestamp
- **Solución**: Timestamps ahora incluyen `Z` al final (formato RFC3339)

#### Compatibilidad Bash 3.2
- **Problema**: `create-demo-artifacts.sh` fallaba en macOS (bash 3.2)
- **Solución**: Eliminado uso de arrays asociativos (`declare -A`)

### Mejoras

#### Tests para Scripts Bash
- Agregado `tests/test_scripts.py` con 16 tests para los scripts
- Cobertura de `cleanup-devices.sh` y `create-demo-artifacts.sh`

#### Inventario Inmediato Post-Update
- Después de un deployment exitoso, el inventario se envía inmediatamente
- Antes esperaba al siguiente ciclo de polling

---

## [1.1.0] - 2026-02-24

### Mejoras

#### Identity vs Inventory
- **Decisión**: Separar claramente identity (autenticación) de inventory (atributos)
- **Identity** solo contiene: `mac` + identificador único (serial_number, vin, pos_sn)
- **Inventory** contiene: device_type, firmware, y atributos dinámicos
- **Razón**: Sigue las mejores prácticas de Mender

#### Device Types Específicos
- Cambiado de nombres genéricos a específicos sin marcas:
  - `tcu-4g-lte` (Automotive)
  - `bms-controller-hvac` (Smart Buildings)
  - `patient-monitor-icu` (Medical)
  - `plc-gateway-modbus` (Industrial IoT)
  - `pos-terminal-emv` (Retail)

#### Re-autenticación Automática
- **Problema**: Dispositivos descomisionados quedaban en loop de errores 401
- **Solución**: `AuthenticationError` exception que invalida el token
- El dispositivo se re-autentica en el siguiente ciclo de polling

#### Script de Artefactos
- Agregado `scripts/create-demo-artifacts.sh`
- Genera artefactos de prueba por industria
- Versiones: v1.0.0, v1.1.0, v1.2.0, v2.0.0

---

## [1.0.0] - 2024-XX-XX

### Decisiones de Arquitectura

#### 1. Estructura del Proyecto
- **Decisión**: Organización modular con separación clara de responsabilidades
- **Razón**: Facilita testing, mantenimiento y extensibilidad
- **Estructura**:
  - `db/` - Capa de persistencia
  - `client/` - Comunicación con Mender API
  - `simulation/` - Lógica de negocio y perfiles
  - `utils/` - Funciones auxiliares

#### 2. Asyncio vs Threading
- **Decisión**: Usar `asyncio` para concurrencia
- **Razón**: Mejor rendimiento para operaciones I/O-bound (HTTP requests, DB)
- **Beneficio**: Un solo proceso puede manejar cientos de dispositivos

#### 3. SQLite con aiosqlite
- **Decisión**: SQLite para persistencia con wrapper async
- **Razón**:
  - Sin dependencias externas (no requiere servidor de BD)
  - Portable y fácil de respaldar
  - Suficiente para el caso de uso (cientos de dispositivos)
- **Alternativas consideradas**: PostgreSQL (descartado por complejidad)

#### 4. Perfiles de Industria
- **Decisión**: Configuración YAML con perfiles por vertical
- **Razón**: Flexibilidad para agregar nuevas industrias sin cambiar código
- **Implementación**: Clase `IndustryProfile` con generadores específicos

#### 5. Simulación de Bandwidth
- **Decisión**: Tiempo de descarga basado en Content-Length / bandwidth_kbps
- **Razón**: Realismo en la simulación de actualizaciones
- **Fórmula**: `download_time = artifact_size / (bandwidth_kbps * 1024)`

#### 6. Tasa de Éxito Probabilística
- **Decisión**: 80% éxito por defecto, configurable por industria
- **Razón**: Simular escenarios reales con fallos
- **Implementación**: `random.random() < success_rate`

#### 7. Mensajes de Error Realistas
- **Decisión**: Lista de errores típicos en config.yaml
- **Razón**: Logs útiles para testing de alertas y dashboards
- **Ejemplos**: Kernel panic, checksum mismatch, out of memory

### Implementación

#### Módulos Creados

1. **db/models.py**
   - `Device`: Dataclass con serialización JSON
   - `DeploymentStatus`: Seguimiento de actualizaciones

2. **db/database.py**
   - `DatabaseManager`: CRUD async para SQLite
   - Métodos para dispositivos y estados de deployment

3. **client/auth.py**
   - Autenticación con firma RSA
   - Manejo de tokens JWT

4. **client/inventory.py**
   - Actualización de atributos de inventario
   - Formato compatible con Mender API

5. **client/deployments.py**
   - Polling de deployments
   - Actualización de estados
   - Envío de logs

6. **simulation/profiles.py**
   - Generación de identidades por industria
   - Enriquecimiento de inventario
   - Cálculo de tiempos de descarga

7. **simulation/device_simulator.py**
   - Loop principal de cada dispositivo
   - Máquina de estados para actualizaciones
   - Generación de logs realistas

8. **main.py**
   - `FleetOrchestrator`: Coordina todos los dispositivos
   - Manejo de señales (SIGTERM, SIGINT)
   - Inicialización de base de datos

### Tests

- `test_crypto.py`: Generación y verificación de llaves RSA
- `test_config.py`: Carga y validación de configuración
- `test_database.py`: Operaciones CRUD async
- `test_profiles.py`: Generación de identidades e inventario

### Configuración

- **config.yaml**: Configuración principal con:
  - Credenciales del servidor Mender
  - Parámetros del simulador
  - Perfiles de industria
  - Mensajes de error

### Deployment

- **mender-simulator.service**: Unidad systemd con:
  - Hardening de seguridad
  - Restart automático
  - Logging a journal

