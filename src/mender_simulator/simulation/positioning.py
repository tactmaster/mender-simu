"""Position models for moving simulated devices.

Mender inventory is not a real-time telemetry channel: devices report a
"last known position" on each check-in. These helpers produce plausible
positions for that model:

- :func:`drift_position` — bounded random walk around a home base, for
  drones and UGVs operating from a test range.
- :func:`random_orbit` / :func:`orbit_position` — circular-orbit
  propagation for satellites (sub-satellite point + altitude) around the
  Earth, the Moon or Mars (:data:`CELESTIAL_BODIES`).

The orbit model is deliberately simple (circular orbits, spherical body,
linear body rotation from a fixed epoch, no perturbations). It is not SGP4:
positions are realistic in shape (ground tracks, latitude bounded by the
inclination, GEO stays over one longitude) but do not match real satellites.

Positions are body-fixed planetocentric coordinates of the body being
orbited: for the Moon and Mars, ``geo-lat``/``geo-lon`` are lunar / Martian
latitude and longitude (IAU prime meridians) and the altitude is above the
body's mean radius.
"""

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

#: Earth equatorial radius (km), WGS-84
EARTH_RADIUS_KM = 6378.137
#: Earth gravitational parameter (km^3/s^2)
MU_EARTH_KM3_S2 = 398600.4418
#: Earth rotation rate (rad/s, sidereal)
EARTH_ROTATION_RAD_S = 7.2921159e-5
#: Reference epoch: J2000 (2000-01-01T12:00:00Z) as a unix timestamp
EPOCH_UNIX = 946728000.0
#: Greenwich sidereal angle at the epoch (degrees)
GMST_AT_EPOCH_DEG = 280.46061837

#: Representative circular orbits per class: (altitude_km, inclination_deg,
#: description). Altitudes are what make satellites "very high" devices:
#: from ~420 km (space-station LEO) up to 35,786 km (geostationary).
ORBIT_PRESETS: Dict[str, List[Tuple[float, float, str]]] = {
    "LEO": [
        (420.0, 51.6, "station-like LEO"),
        (550.0, 53.0, "broadband constellation LEO"),
        (705.0, 98.2, "sun-synchronous Earth observation"),
        (1200.0, 87.9, "polar broadband LEO"),
    ],
    "MEO": [
        (19130.0, 64.8, "GLONASS-like navigation MEO"),
        (20180.0, 55.0, "GPS-like navigation MEO"),
        (23222.0, 56.0, "Galileo-like navigation MEO"),
    ],
    "GEO": [
        (35786.0, 0.0, "geostationary"),
    ],
}

ORBIT_CLASS_NAMES = {
    "LEO": "Low Earth Orbit",
    "MEO": "Medium Earth Orbit",
    "GEO": "Geostationary Orbit",
}


@dataclass(frozen=True)
class CelestialBody:
    """A body satellites can orbit (spherical, uniformly rotating)."""

    key: str
    name: str
    #: Mean radius (km): the reference surface for ``geo-alt-m``
    radius_km: float
    #: Gravitational parameter GM (km^3/s^2)
    mu_km3_s2: float
    #: Sidereal rotation rate (rad/s)
    rotation_rad_s: float
    #: Angle of the prime meridian at the epoch (degrees, IAU W0)
    prime_meridian_at_epoch_deg: float
    orbit_presets: Dict[str, List[Tuple[float, float, str]]]
    orbit_class_names: Dict[str, str]
    #: Weighted pool used when the industry sets no ``orbit_classes``
    default_orbit_classes: Tuple[str, ...]


#: Bodies satellites can orbit (config ``celestial_body``). Physical
#: constants: WGS-84 / IAU WGCCRE (Moon mean-Earth frame, Mars
#: planetocentric). Orbit presets model real mission classes.
CELESTIAL_BODIES: Dict[str, CelestialBody] = {
    "earth": CelestialBody(
        key="earth",
        name="Earth",
        radius_km=EARTH_RADIUS_KM,
        mu_km3_s2=MU_EARTH_KM3_S2,
        rotation_rad_s=EARTH_ROTATION_RAD_S,
        prime_meridian_at_epoch_deg=GMST_AT_EPOCH_DEG,
        orbit_presets=ORBIT_PRESETS,
        orbit_class_names=ORBIT_CLASS_NAMES,
        default_orbit_classes=("LEO", "LEO", "LEO", "MEO", "GEO"),
    ),
    "moon": CelestialBody(
        key="moon",
        name="Moon",
        radius_km=1737.4,
        mu_km3_s2=4902.800066,
        # 13.176358 deg/day: the Moon is tidally locked (27.32-day rotation)
        rotation_rad_s=math.radians(13.17635815) / 86400,
        prime_meridian_at_epoch_deg=38.3213,
        orbit_presets={
            # ~2 h periods, e.g. LRO's polar mapping orbit
            "LLO": [
                (50.0, 90.0, "polar mapping orbit"),
                (100.0, 90.0, "polar science orbit"),
                (100.0, 86.0, "frozen polar orbit"),
                (100.0, 27.0, "frozen low-inclination orbit"),
            ],
            # Lunar comms relays (circularised elliptical frozen orbit)
            "HLO": [
                (4000.0, 57.7, "lunar comms relay"),
            ],
        },
        orbit_class_names={
            "LLO": "Low Lunar Orbit",
            "HLO": "High Lunar Orbit",
        },
        default_orbit_classes=("LLO", "LLO", "HLO"),
    ),
    "mars": CelestialBody(
        key="mars",
        name="Mars",
        radius_km=3389.5,
        mu_km3_s2=42828.37,
        # 350.891982 deg/day: a 24 h 37 min sidereal day
        rotation_rad_s=math.radians(350.89198226) / 86400,
        prime_meridian_at_epoch_deg=176.630,
        orbit_presets={
            # Sun-synchronous science / relay orbiters (MRO, Mars Odyssey)
            "LMO": [
                (300.0, 92.6, "sun-synchronous reconnaissance orbit"),
                (400.0, 93.1, "sun-synchronous relay orbit"),
            ],
            # Stays over one Martian longitude (period = one sol, sidereal)
            "ASO": [
                (17038.0, 0.0, "areostationary relay"),
            ],
        },
        orbit_class_names={
            "LMO": "Low Mars Orbit",
            "ASO": "Areostationary Orbit",
        },
        default_orbit_classes=("LMO", "LMO", "ASO"),
    ),
}


def get_body(key: str) -> CelestialBody:
    """Look up a celestial body by config key (case-insensitive)."""
    body = CELESTIAL_BODIES.get(str(key).lower())
    if body is None:
        raise ValueError(
            f"Unknown celestial_body {key!r}; valid: {sorted(CELESTIAL_BODIES)}"
        )
    return body


def orbital_period_s(altitude_km: float, body: str = "earth") -> float:
    """Period (s) of a circular orbit at ``altitude_km`` (Kepler's third law)."""
    b = get_body(body)
    a = b.radius_km + altitude_km
    return 2 * math.pi * math.sqrt(a**3 / b.mu_km3_s2)


def random_orbit(orbit_class: str = "LEO", body: str = "earth") -> Dict[str, Any]:
    """Pick a circular orbit of the given class with a random plane and phase.

    Returns static orbital elements, stored in the device inventory so the
    position can be recomputed on every poll. ``celestial_body`` records
    which body is orbited.
    """
    b = get_body(body)
    orbit_class = orbit_class.upper()
    if orbit_class not in b.orbit_presets:
        raise ValueError(
            f"Unknown orbit class {orbit_class!r} for {b.name}; "
            f"valid: {sorted(b.orbit_presets)}"
        )
    altitude_km, inclination_deg, description = random.choice(
        b.orbit_presets[orbit_class]
    )
    return {
        "celestial_body": b.key,
        "orbit_class": orbit_class,
        "orbit_description": description,
        "orbit_altitude_km": altitude_km,
        "orbit_inclination_deg": inclination_deg,
        # Right ascension of the ascending node and argument of latitude at
        # the epoch: together they place the satellite in its orbit (for
        # stationary orbits they pick the longitude slot).
        "orbit_raan_deg": round(random.uniform(0, 360), 3),
        "orbit_phase_deg": round(random.uniform(0, 360), 3),
        "orbital_period_min": round(orbital_period_s(altitude_km, b.key) / 60, 1),
    }


def orbit_position(orbit: Dict[str, Any], unix_time: float) -> Tuple[float, float]:
    """Sub-satellite point (lat, lon in degrees) of ``orbit`` at ``unix_time``.

    Coordinates are body-fixed on the orbited body (``celestial_body``,
    Earth when absent — satellites persisted before bodies existed).
    """
    body = get_body(orbit.get("celestial_body", "earth"))
    altitude_km = float(orbit["orbit_altitude_km"])
    inclination = math.radians(float(orbit["orbit_inclination_deg"]))
    raan = math.radians(float(orbit["orbit_raan_deg"]))
    phase = math.radians(float(orbit["orbit_phase_deg"]))

    dt = unix_time - EPOCH_UNIX
    mean_motion = 2 * math.pi / orbital_period_s(altitude_km, body.key)
    # Argument of latitude (circular orbit: angle from the ascending node)
    u = phase + mean_motion * dt

    lat = math.asin(math.sin(inclination) * math.sin(u))
    lon_inertial = raan + math.atan2(math.cos(inclination) * math.sin(u), math.cos(u))
    # Rotation angle of the body's prime meridian (GMST for the Earth)
    meridian = math.radians(body.prime_meridian_at_epoch_deg) + body.rotation_rad_s * dt
    lon = (math.degrees(lon_inertial - meridian) + 180.0) % 360.0 - 180.0
    return math.degrees(lat), lon


def _km_per_deg_lon(lat_deg: float) -> float:
    return 111.32 * max(0.01, math.cos(math.radians(lat_deg)))


def distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    radius_km: float = EARTH_RADIUS_KM,
) -> float:
    """Great-circle distance (km) between two points (haversine) on a sphere
    of ``radius_km`` (the Earth by default)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius_km * math.asin(min(1.0, math.sqrt(h)))


def drift_position(
    lat: float,
    lon: float,
    home_lat: float,
    home_lon: float,
    max_step_km: float,
    max_radius_km: float,
) -> Tuple[float, float, float, float]:
    """Move a ground/air vehicle one random step, staying near its home base.

    Takes a random step of up to ``max_step_km`` in a random direction; if
    that would leave the ``max_radius_km`` circle around home, the position
    is pulled back onto the circle's edge. Works in a local flat-Earth
    frame, which is accurate at the few-km scales involved.

    Returns:
        (lat, lon, step_km, heading_deg) — new position, the distance
        actually moved and the compass heading of the move.
    """
    km_lat = 110.574
    km_lon = _km_per_deg_lon(home_lat)
    # Current offset from home, in km (x = east, y = north)
    x = (lon - home_lon) * km_lon
    y = (lat - home_lat) * km_lat

    bearing = random.uniform(0, 2 * math.pi)
    step = random.uniform(0, max_step_km)
    nx = x + step * math.sin(bearing)
    ny = y + step * math.cos(bearing)

    radius = math.hypot(nx, ny)
    if radius > max_radius_km:
        scale = max_radius_km / radius
        nx, ny = nx * scale, ny * scale

    dx, dy = nx - x, ny - y
    moved = math.hypot(dx, dy)
    heading = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
    return home_lat + ny / km_lat, home_lon + nx / km_lon, moved, heading
