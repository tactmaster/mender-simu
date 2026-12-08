# Guion de la animación "Coordinated Updates for Autonomous Systems"

Guion para narrar y entender `docs/demo-atec-animation-v3.html` (demo ATEC,
3-dic-2026). La animación dura 66 s y cuenta una sola historia en cinco
capítulos: qué es un System, cómo se actualiza por componentes, qué pasa
cuando un componente falla, cómo se corrige (Test → Fix → Test) y cómo se
ve eso a escala de flota. Cada capítulo cierra con la capacidad del
documento ATEC (sección 8) que demuestra.

La animación está íntegramente en inglés (apta para clientes) y usa la paleta
y la tipografía del tema real de la GUI de Mender (`#337a87` primary,
`#5d0f43` secondary, Lato) y el logo oficial de Mender (`loginlogo.svg` de la GUI).
Versión en inglés de este guion: `docs/demo-atec-animation-script.md`.
Todo lo que aparece es lo que hace el simulador con
`config/config.atec-demo.yaml` contra Hosted Mender: mismos IDs, mismos
`component_type`, mismos manifests y el mismo fallo inyectado
(`fault_injection`: `UAS-0142`, `lidar-payload`, `uas-lidar-v2`).

## Cómo usar el reproductor

| Control | Qué hace |
|---|---|
| **Demo** | *Full story* o un capítulo suelto (*1 · Anatomy of a drone* … *5 · Fleet*). Al terminar la selección se detiene en el último frame (play la reproduce de nuevo). Teclas `1`–`5`; `0` vuelve a *Full story*. |
| **Drone** | LIDAR (`UAS-0142`), RADAR (`UAS-0162`) o EO/IR (`UAS-0182`). Cambia payload, system type, manifests y el grupo de flota afectado. |
| **UGV** | `light` (clase Lancer sobre Ranger XD 1500, 9 módulos, con lanzador) o `logistics` (kit retrofit LMTV, convoy, 7 módulos). |
| ⏮ · **Next chapter ⏭** | Capítulo anterior / siguiente (`↑` / `↓`). Con un capítulo seleccionado, la selección se mueve con él y sigue reproduciendo; el botón se pone verde cuando el capítulo actual llegó a su último frame. |
| −5s / +5s | Retroceder / adelantar (`←` / `→`). |
| ▶ / ⏸ | Play / pausa (`espacio`). |
| Barra | Arrastrar para ir a cualquier instante; las marcas amarillas son los capítulos. |
| Speed | 0.5× para narrar con calma, 2× para repasar. |
| ⛶ | Pantalla completa (`f`). |

Por URL: `?t=22` abre pausada en ese frame, `?demo=c2` abre en un capítulo
(`?demo=c1&t=0` = capítulo 1, pausada, lista para presentar), `?loop` repite
la selección en vez de detenerse al final (modo kiosco),
`?drone=radar&ugv=logistics` elige variantes, `?capture` oculta la barra
(para exportar video vía `window.renderAt(t)`).

## Qué hay en pantalla (todo el tiempo)

- **Izquierda:** el *Fleet Update Server* (Hosted Mender, plan enterprise)
  con el estado del deployment en curso debajo, y la **tarjeta del
  Manifest**: para cada `component_type`, la versión **actual** instalada
  en el vehículo (verde cuando ya coincide, ámbar mientras va por detrás),
  la versión objetivo (*target*) del manifest y el **orden** de
  actualización. La fila resaltada es el componente que se está actualizando
  en ese instante; CURRENT acompaña el update fila por fila y vuelve a v1
  con el rollback. En la consola real las dos columnas están en lugares
  distintos: CURRENT en el tab System del device, TARGET en la Release.
- **Centro/derecha, el System box:** un dispositivo tier *system*. La caja
  oscura es el **host** (mission computer en el dron, autonomy compute en
  el UGV): es el único con conectividad, corre mender-client +
  mender-orchestrator y tiene rootfs A/B. Las cajas blancas son los
  **componentes**, cada una con su bus (UART, CAN, Ethernet, SMBus, IPC,
  USB), su badge de orden y una *pill* con la versión instalada. Las líneas
  grises son los buses; la que se pone oscura con un paquete viajando es la
  que está en uso.
- **Encima del box:** `installed manifest` (la versión del conjunto) y
  `mission_status` (`mission-ready` / `updating`), los dos
  atributos de inventario que la consola usa para filtrar la flota.
- **Abajo:** la banda de captions con el mensaje de cada momento.

Código de colores de una pill: gris claro = versión actual sin tocar;
blanco con "…" = instalando; oscuro = actualizada; rojo con ✗ = falló el
commit; ámbar = restaurada por rollback. El icono del vehículo se tiñe del
mismo color que el resultado (ámbar en rollback, verde al converger).
Hélices y ruedas giran solo mientras el vehículo está `mission-ready`: se
detienen apenas empieza el update, siguen quietas durante el rollback y
vuelven a girar cuando el vehículo está en un manifest consistente. Siguen
girando aunque la animación
esté pausada.

## Capítulo 1 · Anatomía del dron (0:00–0:09)

**Qué se ve.** Aparece `UAS-0142`, tipo `quad-x-lidar`, con sus 8 tipos de
componente: mission computer (orden 10, host), flight controller (20), los
4 ESC (25, un solo `component_type` con cuatro instancias), GNSS/INS (30),
datalink (40), BMS (50), payload LIDAR (60) y sistema cinético (70). A los
4 s entra la tarjeta del manifest `uas-lidar-v2`. A los 7 s un paquete
viaja del server al mission computer.

**Qué decir.**
> "Para Mender, este dron no es un dispositivo: es un *System*. El mission
> computer es el único que habla con el server, y detrás tiene diez
> subcomponentes con firmware propio, cada uno en su bus. Hoy la flota
> entera está en una baseline conocida, `uas-lidar-v1`, y el server sabe la
> versión exacta de cada componente de cada dron."
>
> "Un Manifest declara el estado objetivo completo: qué versión debe tener
> cada tipo de componente y en qué orden se aplica. Es la unidad de deploy.
> El server solo lo sirve a los systems de ese `system_type`, y solo el
> host lo recibe, por HTTPS saliente."

**Capacidad ATEC:** *Establishment of known software baselines* y
*Secure and coordinated software delivery*.

## Capítulo 2 · Update con fallo y rollback (0:09–0:27)

**Qué se ve.** El orchestrator aplica el manifest en orden: primero el
mission computer (nuevo rootfs en la partición B), luego cada componente
por su bus, con la fila del manifest resaltada y el paquete recorriendo la
línea. A los 18 s el payload LIDAR (`PL-0142`) **falla el commit**: caja
roja, ✗. A los 20 s empieza el **rollback en orden inverso**: BMS, datalink,
GNSS, ESC, flight controller y mission computer vuelven a v1 en ámbar. El
server marca *failure*; terminado el rollback el dron vuelve a ser un dron
v1 normal: hélices girando, `mission_status: mission-ready · rolled back
to uas-lidar-v1`. Solo las pills ámbar quedan como rastro de lo restaurado.

**Qué decir.**
> "El orden no es cosmético: el host primero, porque es quien orquesta;
> después el resto, cada uno con su interface. Si todo hace commit, el
> conjunto queda en v2."
>
> "Acá el payload no hace commit. El orchestrator no deja el dron a medias:
> deshace, en orden inverso, todo lo que ya había actualizado. El dron
> vuelve exactamente a `uas-lidar-v1`, un estado conocido, y sigue operando
> como antes del update. Ningún dron queda con media actualización."
>
> "Y el server registra el fallo con el culpable: el componente, la versión
> que intentó y qué se restauró. Eso es lo que ve el auditor."

**Capacidad ATEC:** *Recovery from an unsuccessful software update* y
*Centralized deployment visibility and auditability*.

**Nota para el presentador.** En la demo real el fallo no es azar: lo
fuerza `fault_injection` en la config del simulador (`times: 1`). En este
capítulo el dron elegido en el selector es el que falla.

## Capítulo 3 · Fix: Test → Fix → Test (0:27–0:40)

**Qué se ve.** La tarjeta cambia a `uas-lidar-v2.1`, con la fila del
payload marcada en verde ("firmware fixed"). Nuevo paquete server → host y
el mismo proceso ordenado, más rápido; esta vez cada componente hace
commit. Checks verdes, dron verde, `installed manifest: uas-lidar-v2.1`,
`mission_status: mission-ready`.

**Qué decir.**
> "La corrección es un manifest nuevo, v2.1, con el firmware del payload
> arreglado. No se parchea nada a mano: se despliega primero al dron que
> falló, como fase de test. Mismo proceso, mismo orden, y esta vez converge.
> El dron está íntegro en v2.1 y vuelve a estar *mission-ready*."
>
> "Eso es Test-Fix-Test tal como ATEC lo define, pero con el ciclo cerrado
> en software: la evidencia del test fallido, el fix versionado y el
> re-test quedan en el historial del server."

**Capacidad ATEC:** *Controlled software deployment and version
management* y *Potential alignment with ATEC's Test-Fix-Test methodology*.

## Capítulo 4 · UGV con kit modular (0:40–0:54)

**Qué se ve.** El System box cambia a `UGV-L-001` (o `UGV-C-001` si se
eligió *logistics*). El host es el autonomy compute (clase FC180); los
módulos son el stack de autonomía (clase AutoDrive), drive-by-wire, lidar,
radar 4D, cámara EO/IR, comms (clase Vektor, con mesh / LTE / SATCOM), C2
(clase TerraLink) y, en el light, el lanzador de UAS de 10 rieles; el
logistics suma un mesh radio clase goTenna. El light sigue la spec pública
del Lancer (forterra.com/lancer). Manifest
`ugv-light-v2` aplicado en orden, sin fallo, hasta converger en verde.

**Qué decir.**
> "El mismo modelo sirve en tierra. Este UGV lleva un kit de autonomía
> modular como el de Forterra: módulos independientes de proveedores
> distintos, cada uno con su software. Para Mender es un System con un
> compute como host y cada módulo como componente."
>
> "Un solo manifest mantiene coherente el kit entero: autonomía,
> drive-by-wire, percepción, comunicaciones, C2 y efector, en el orden que
> el integrador definió. Y con la misma garantía de rollback si algo
> falla."

**Capacidad ATEC:** *Secure and coordinated delivery across a
representative fleet of autonomous systems* (heterogénea: aire y tierra).

## Capítulo 5 · Flota (0:54–1:06)

**Qué se ve.** Debajo del UGV aparece la tira de flota: 26 systems en 5
grupos dinámicos por `system_type` (6 LIDAR, 6 RADAR, 6 EO/IR, 4 UGV
light, 4 UGV logistics). El dron del capítulo 3 ya está en v2.1 con check;
la fase 2 lleva v2.1 a los otros cinco de su grupo, y `ugv-light-v2` a los
otros tres UGV light. Los demás grupos siguen en v1, verdes, con los
rotores girando. A la izquierda, el contador "Systems on target: 26/26" y
el resumen de audit.

**Qué decir.**
> "Ahora la misma historia a escala. El deployment fue solo al grupo LIDAR
> y solo al grupo UGV light: los RADAR, los EO/IR y los de logística no se
> enteraron. Siguieron polleando, reportando inventario y disponibles para
> misión durante todo el rollout."
>
> "Al final, 26 de 26 en su manifest objetivo, con cuatro deployments en el
> audit log, un rollback documentado y cero sistemas a medias."

**Capacidad ATEC:** *Continued availability of unaffected systems during
deployment activities*, y el cierre con las siete capacidades en un solo
caption.

## Mapa capacidad → momento de la animación

| Capacidad (doc ATEC §8) | Dónde se ve | Tiempo |
|---|---|---|
| Baselines conocidas | Tarjeta de manifest v1 + versión por componente | 0:00–0:07 |
| Entrega segura y coordinada | Paquete server → host; HTTPS saliente, artifacts firmados | 0:07–0:09 y 0:40–0:54 |
| Deployment controlado y gestión de versiones | Manifest v2 → v2.1, fase de test antes del grupo | 0:27–0:40 |
| Recuperación de un update fallido | Fallo del payload y rollback inverso | 0:18–0:27 |
| Disponibilidad continua de sistemas no afectados | Tira de flota: grupos que no reciben el deployment | 0:54–1:06 |
| Visibilidad y auditabilidad | Estado del server, culpable reportado, contador de audit | 0:24–0:27 y 1:01–1:06 |
| Test-Fix-Test | Capítulos 2 → 3 → 5 (fase 1, fase 2) | 0:09–0:40, 0:57–1:02 |

## Qué es real y qué es ilustrativo

- **Real** (verificado contra Hosted Mender y reproducido por el
  simulador): tier *system*, `system_type`, manifests con
  `component_types` y `update_strategy.order`, actualización en orden,
  rollback coordinado con logs que nombran el componente, inventario con
  versión por componente, grupos dinámicos por atributo, deployments por
  grupo y en fases, `mission_status` como atributo de inventario.
- **Ilustrativo:** los nombres de los módulos del UGV ("clase AutoDrive",
  "clase Vektor") son referencias de arquitectura, no integraciones; los
  tiempos están comprimidos (un update real tarda minutos, no segundos); el
  "paquete" que viaja por el bus representa la interface del orchestrator
  instalando el artifact del componente.
