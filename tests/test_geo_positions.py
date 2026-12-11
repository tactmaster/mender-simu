"""Tests for device positions: operating areas, drone/UGV movement, orbits."""

import math
import re
from pathlib import Path

import pytest

from mender_simulator.db.models import Device
from mender_simulator.simulation.geo_data import (
    OPERATING_AREAS,
    random_operating_area_location,
)
from mender_simulator.simulation.positioning import (
    CELESTIAL_BODIES,
    distance_km,
    drift_position,
    orbit_position,
    orbital_period_s,
    random_orbit,
)
from mender_simulator.simulation.profiles import IndustryProfile
from mender_simulator.simulation.system_simulator import SystemDeviceSimulator
from mender_simulator.utils.config import (
    Config,
    IndustryConfig,
    ServerConfig,
    SimulatorConfig,
    load_config,
)

REPO = Path(__file__).resolve().parent.parent
AREA_NAMES = {area[0] for area in OPERATING_AREAS}
T0 = 1_796_000_000.0  # fixed instant (late 2026) for deterministic orbits


def make_profile(name, profile="", tier="standard", **extra):
    return IndustryProfile(
        IndustryConfig(
            name=name,
            enabled=True,
            count=3,
            bandwidth_kbps=400,
            id_prefix="X",
            id_format="X-{serial}",
            inventory={"device_type": "dt", "artifact_name": "v1"},
            tier=tier,
            profile=profile,
            extra_config=extra,
        )
    )


class TestOrbitModel:
    def test_leo_period_matches_station_orbit(self):
        # ~92-93 min at station altitude
        assert 92 < orbital_period_s(420) / 60 < 94

    def test_gnss_meo_period_is_half_a_sidereal_day(self):
        assert orbital_period_s(20180) / 60 == pytest.approx(718, abs=2)

    def test_geo_period_is_a_sidereal_day(self):
        assert orbital_period_s(35786) == pytest.approx(86164, abs=10)

    def test_geo_satellite_stays_over_one_longitude(self):
        orbit = random_orbit("GEO")
        lat0, lon0 = orbit_position(orbit, T0)
        for hours in (1, 6, 12, 24 * 7):
            lat, lon = orbit_position(orbit, T0 + hours * 3600)
            assert lat == pytest.approx(0.0, abs=1e-6)
            assert lon == pytest.approx(lon0, abs=0.05)

    def test_latitude_bounded_by_inclination(self):
        orbit = {
            "orbit_altitude_km": 705,
            "orbit_inclination_deg": 98.2,  # retrograde SSO: |lat| <= 81.8
            "orbit_raan_deg": 40,
            "orbit_phase_deg": 10,
        }
        lats = [orbit_position(orbit, T0 + k * 60)[0] for k in range(200)]
        assert max(abs(lat) for lat in lats) <= 180 - 98.2 + 1e-6
        assert max(abs(lat) for lat in lats) > 75  # reaches high latitudes

    def test_leo_moves_far_between_polls(self):
        orbit = random_orbit("LEO")
        a = orbit_position(orbit, T0)
        b = orbit_position(orbit, T0 + 30)
        # ~7 km/s ground speed -> ~200 km between 30 s check-ins
        assert 150 < distance_km(*a, *b) < 260

    def test_longitude_normalized(self):
        orbit = random_orbit("MEO")
        for k in range(50):
            _, lon = orbit_position(orbit, T0 + k * 3000)
            assert -180 <= lon < 180

    def test_unknown_orbit_class_rejected(self):
        with pytest.raises(ValueError, match="Unknown orbit class"):
            random_orbit("HEO")


class TestDrift:
    def test_stays_within_radius(self):
        home = (32.86, -114.40)
        lat, lon = home
        for _ in range(2000):
            lat, lon, moved, heading = drift_position(lat, lon, *home, 1.0, 5.0)
            assert distance_km(*home, lat, lon) <= 5.0 + 0.05
            assert 0 <= moved <= 1.0 + 1e-9
            assert 0 <= heading < 360

    def test_pulled_back_when_outside_radius(self):
        home = (40.0, -112.0)
        # start 20 km north of home, radius 5 km
        lat, lon, _, _ = drift_position(40.18, -112.0, *home, 0.5, 5.0)
        assert distance_km(*home, lat, lon) <= 5.0 + 0.05


class TestOperatingAreas:
    def test_areas_have_valid_coordinates(self):
        for name, country, lat, lon, tz in OPERATING_AREAS:
            assert -90 <= lat <= 90 and -180 <= lon <= 180, name
            assert len(country) == 2 and "/" in tz, name

    def test_location_has_home_base(self):
        loc = random_operating_area_location()
        assert loc["operating_area"] in AREA_NAMES
        assert loc["geo-city"] == loc["operating_area"]
        assert loc["home_base_lat"] == loc["geo-lat"]
        assert loc["home_base_lon"] == loc["geo-lon"]

    def test_restricted_to_configured_areas(self):
        names = ["Yuma Proving Ground", "Dugway Proving Ground"]
        for _ in range(50):
            assert random_operating_area_location(names)["operating_area"] in names

    def test_unknown_area_is_a_config_error(self):
        with pytest.raises(ValueError, match="Unknown operating_areas"):
            random_operating_area_location(["Area 51"])


class TestDroneAndUgvProfiles:
    def test_airframe_based_at_operating_area_on_ground(self):
        profile = make_profile("uas_airframe", tail_number_start=140)
        inv = profile.generate_static_inventory("UAS-uas_airframe-000001")
        assert inv["geo-city"] in AREA_NAMES
        assert inv["flight_state"] == "on-ground"
        assert inv["geo-alt-m"] == 0

    def test_drone_flies_within_radius(self):
        profile = make_profile(
            "uas_lidar", profile="uas_system", tier="system", max_radius_km=3.0
        )
        inv = profile.generate_static_inventory("UAS-uas_lidar-000000")
        home = (float(inv["home_base_lat"]), float(inv["home_base_lon"]))
        states = set()
        for _ in range(300):
            inv = profile.update_telemetry(inv)
            states.add(inv["flight_state"])
            assert (
                distance_km(*home, float(inv["geo-lat"]), float(inv["geo-lon"])) <= 3.05
            )
            if inv["flight_state"] == "airborne":
                assert 30 <= inv["geo-alt-m"] <= 1200
            else:
                assert inv["geo-alt-m"] == 0 and inv["ground_speed_kmh"] == 0.0
        assert states == {"airborne", "on-ground"}

    def test_drone_stays_grounded_while_updating(self):
        profile = make_profile("uas_lidar", profile="uas_system", tier="system")
        inv = profile.generate_static_inventory("UAS-uas_lidar-000000")
        inv["mission_status"] = "updating"
        for _ in range(50):
            inv = profile.update_telemetry(inv)
            assert inv["flight_state"] == "on-ground"

    def test_ugv_drives_and_parks(self):
        profile = make_profile("ugv_light", profile="ugv_system", tier="system")
        inv = profile.generate_static_inventory("UGV-ugv_light-000000")
        assert inv["drive_state"] == "parked"
        states = set()
        for _ in range(100):
            inv = profile.update_telemetry(inv)
            states.add(inv["drive_state"])
            assert "geo-alt-m" not in inv  # ground vehicle: no altitude
        assert states == {"driving", "parked"}

    def test_gcs_static_at_area(self):
        profile = make_profile("uas_gcs")
        inv = profile.generate_static_inventory("GCS-uas_gcs-000000")
        before = (inv["geo-lat"], inv["geo-lon"])
        inv = profile.update_telemetry(inv)
        assert inv["geo-city"] in AREA_NAMES
        assert (inv["geo-lat"], inv["geo-lon"]) == before

    def test_existing_drone_without_home_base_is_backfilled(self):
        """Devices persisted before this feature get a range on next poll."""
        profile = make_profile("uas_airframe")
        inv = {"geo-city": "Berlin", "geo-lat": "52.5", "geo-lon": "13.4"}
        inv = profile.update_telemetry(inv)
        assert inv["operating_area"] in AREA_NAMES
        assert inv["geo-city"] in AREA_NAMES


class TestSatelliteProfile:
    def test_identity_and_hostname(self):
        profile = make_profile("satellite", tier="system")
        assert profile.generate_device_identity(0)["sat_id"] == "SAT-001"
        inv = profile.generate_static_inventory("SAT-satellite-000004")
        assert inv["hostname"] == "SAT-004"

    @pytest.mark.parametrize(
        "orbit_class,min_alt_m,max_alt_m",
        [
            ("LEO", 400_000, 1_200_000),
            ("MEO", 19_000_000, 23_300_000),
            ("GEO", 35_786_000, 35_786_000),
        ],
    )
    def test_very_high_altitudes(self, orbit_class, min_alt_m, max_alt_m):
        profile = make_profile("satellite", orbit_classes=[orbit_class])
        inv = profile.generate_static_inventory("SAT-satellite-000000")
        assert inv["orbit_class"] == orbit_class
        assert min_alt_m <= inv["geo-alt-m"] <= max_alt_m
        assert inv["geo-country"] == "Space"
        assert inv["geo-city"].endswith("Orbit")

    def test_position_recomputed_each_poll(self, monkeypatch):
        profile = make_profile("satellite", orbit_classes=["LEO"])
        clock = {"t": T0}
        monkeypatch.setattr(
            "mender_simulator.simulation.profiles.time.time", lambda: clock["t"]
        )
        inv = profile.generate_static_inventory("SAT-satellite-000000")
        first = (float(inv["geo-lat"]), float(inv["geo-lon"]))
        clock["t"] += 30
        inv = profile.update_telemetry(inv)
        second = (float(inv["geo-lat"]), float(inv["geo-lon"]))
        assert 150 < distance_km(*first, *second) < 260

    def test_satellite_components(self):
        profile = IndustryProfile(
            load_config(str(REPO / "config" / "config.yaml")).industries["satellite"]
        )
        components = profile.generate_components(0)
        types = {c["component_type"] for c in components.values()}
        assert types == {"obc", "adcs", "eps", "sdr-radio", "imager-payload"}
        assert components["OBC-001"]["system_component"] == "true"
        profile.update_component_telemetry(components)
        assert 35 <= components["EPS-001"]["battery_soc_pct"] <= 100
        assert components["ADCS-001"]["adcs_mode"]


class TestCelestialBodies:
    """Orbits around the Moon and Mars use each body's own physics."""

    @pytest.mark.parametrize(
        "body,altitude_km,minutes",
        [
            ("moon", 100, 117.8),  # LRO-class low lunar orbit, ~2 h
            ("mars", 300, 113.4),  # MRO-class low Mars orbit
        ],
    )
    def test_periods_match_real_missions(self, body, altitude_km, minutes):
        period_min = orbital_period_s(altitude_km, body) / 60
        assert period_min == pytest.approx(minutes, abs=0.5)

    def test_body_rotation_rates(self):
        def sidereal_day_s(body):
            return 2 * math.pi / CELESTIAL_BODIES[body].rotation_rad_s

        assert sidereal_day_s("moon") / 86400 == pytest.approx(27.32, abs=0.01)
        assert sidereal_day_s("mars") / 3600 == pytest.approx(24.623, abs=0.001)

    def test_areostationary_stays_over_one_martian_longitude(self):
        orbit = random_orbit("ASO", "mars")
        _, lon0 = orbit_position(orbit, T0)
        for hours in (1, 12, 24 * 7):
            lat, lon = orbit_position(orbit, T0 + hours * 3600)
            assert lat == pytest.approx(0.0, abs=1e-6)
            assert lon == pytest.approx(lon0, abs=0.1)

    def test_low_lunar_orbit_moves_between_polls(self):
        orbit = random_orbit("LLO", "moon")
        a = orbit_position(orbit, T0)
        b = orbit_position(orbit, T0 + 30)
        # ~1.6 km/s -> ~45 km of lunar surface between 30 s check-ins
        moon_radius = CELESTIAL_BODIES["moon"].radius_km
        assert 40 < distance_km(*a, *b, radius_km=moon_radius) < 50

    @pytest.mark.parametrize("body", ["moon", "mars"])
    def test_latitude_bounded_by_inclination(self, body):
        for orbit_class in CELESTIAL_BODIES[body].orbit_presets:
            orbit = random_orbit(orbit_class, body)
            inc = orbit["orbit_inclination_deg"]
            lats = [orbit_position(orbit, T0 + k * 120)[0] for k in range(300)]
            assert max(abs(lat) for lat in lats) <= min(inc, 180 - inc) + 1e-6

    def test_body_changes_position_and_defaults_to_earth(self):
        orbit = random_orbit("LEO")
        earth = orbit_position(orbit, T0)
        legacy = {k: v for k, v in orbit.items() if k != "celestial_body"}
        assert orbit_position(legacy, T0) == earth
        assert orbit_position({**orbit, "celestial_body": "mars"}, T0) != earth

    def test_orbit_classes_are_per_body(self):
        with pytest.raises(ValueError, match="for Mars"):
            random_orbit("GEO", "mars")

    def test_unknown_body_rejected(self):
        with pytest.raises(ValueError, match="Unknown celestial_body"):
            random_orbit("LEO", "venus")


class TestOffEarthSatellites:
    @pytest.mark.parametrize(
        "name,body,classes,min_alt_m,max_alt_m",
        [
            ("lunar_orbiter", "moon", {"LLO", "HLO"}, 50_000, 4_000_000),
            ("mars_orbiter", "mars", {"LMO", "ASO"}, 300_000, 17_038_000),
        ],
    )
    def test_orbiter_reports_position_on_its_body(
        self, name, body, classes, min_alt_m, max_alt_m
    ):
        industry = load_config(str(REPO / "config" / "config.yaml")).industries[name]
        profile = IndustryProfile(industry)
        prefix = industry.extra_config["id_token_prefix"]
        assert profile.generate_device_identity(0)["sat_id"] == f"{prefix}-001"

        inv = profile.generate_static_inventory(f"{prefix}-{name}-000000")
        assert inv["hostname"] == f"{prefix}-000"
        assert inv["celestial_body"] == body
        assert inv["orbit_class"] in classes
        assert min_alt_m <= inv["geo-alt-m"] <= max_alt_m
        assert -90 <= float(inv["geo-lat"]) <= 90
        assert -180 <= float(inv["geo-lon"]) < 180
        assert inv["geo-city"] in CELESTIAL_BODIES[body].orbit_class_names.values()

    def test_defaults_to_the_bodys_orbit_classes(self):
        profile = make_profile("satellite", celestial_body="mars")
        inv = profile.generate_static_inventory("SAT-satellite-000000")
        assert inv["orbit_class"] in {"LMO", "ASO"}

    def test_earth_orbit_class_around_mars_is_config_error(self):
        profile = make_profile(
            "satellite", celestial_body="mars", orbit_classes=["GEO"]
        )
        with pytest.raises(ValueError, match="for Mars"):
            profile.generate_static_inventory("SAT-satellite-000000")

    def test_off_earth_needs_the_satellite_profile(self):
        with pytest.raises(ValueError, match="celestial_body 'moon' needs profile"):
            make_profile("smart_buildings", celestial_body="moon")

    def test_unknown_body_is_config_error(self):
        with pytest.raises(ValueError, match="Unknown celestial_body"):
            make_profile("satellite", celestial_body="venus")

    def test_every_device_reports_earth_and_is_backfilled(self):
        profile = make_profile("smart_buildings")
        inv = profile.generate_static_inventory("X-smart_buildings-000000")
        assert inv["celestial_body"] == "earth"
        del inv["celestial_body"]  # device persisted before the attribute
        assert profile.update_telemetry(inv)["celestial_body"] == "earth"

    def test_existing_satellite_backfilled_as_earth(self):
        profile = make_profile("satellite", orbit_classes=["LEO"])
        inv = profile.generate_static_inventory("SAT-satellite-000000")
        del inv["celestial_body"]
        inv = profile.update_telemetry(inv)
        assert inv["celestial_body"] == "earth"

    def test_orbiters_share_the_satellite_bus(self):
        """Same System type and components: the satellite manifests apply."""
        industries = load_config(str(REPO / "config" / "config.yaml")).industries
        sat = industries["satellite"]
        for name in ("lunar_orbiter", "mars_orbiter"):
            orbiter = industries[name]
            assert orbiter.profile_key == "satellite"
            assert orbiter.system_type == sat.system_type
            assert orbiter.inventory == sat.inventory
            assert orbiter.components == sat.components
            # YAML aliases are deep-copied, not shared
            assert orbiter.components is not sat.components


class TestParkedWhileApplyingManifest:
    @pytest.fixture
    def drone(self):
        industry = IndustryConfig(
            name="uas_lidar",
            enabled=True,
            count=1,
            bandwidth_kbps=400,
            id_prefix="UAS",
            id_format="UAS-{tail_number}",
            inventory={
                "device_type": "mission-computer",
                "artifact_name": "uas-lidar-v1",
            },
            tier="system",
            system_type="uas-lidar",
            profile="uas_system",
            components=[
                {
                    "component_type": "mission-computer",
                    "id_format": "MC-{site_id}",
                    "initial_version": "mc-os-v1",
                }
            ],
        )
        config = Config(
            server=ServerConfig(url="https://test.mender.io", tenant_token="t"),
            simulator=SimulatorConfig(),
            industries={"uas_lidar": industry},
            error_messages=["boom"],
        )
        profile = IndustryProfile(industry)
        inv = profile.generate_static_inventory("UAS-uas_lidar-000000")
        inv["flight_state"] = "airborne"
        inv["geo-alt-m"] = 300
        device = Device(
            device_id="UAS-uas_lidar-000000",
            identity_data={"mac": "AA:BB", "tail_number": "UAS-001"},
            rsa_private_key="priv",
            rsa_public_key="pub",
            industry_profile="uas_lidar",
            inventory_data=inv,
            components_data=profile.generate_components(0),
        )
        return SystemDeviceSimulator(device, profile, config, db=None)

    def test_reports_on_ground_while_updating(self, drone):
        drone._current_deployment = object()  # a manifest is being applied
        extras = drone._inventory_extras()
        assert extras["mission_status"] == "updating"
        assert extras["flight_state"] == "on-ground"
        assert extras["geo-alt-m"] == 0
        assert extras["ground_speed_kmh"] == 0.0

    def test_no_override_when_idle(self, drone):
        extras = drone._inventory_extras()
        assert "flight_state" not in extras


class TestSatelliteMaterialMatchesConfig:
    """The manifest material must match what the simulated satellites report."""

    def test_script_profile_matches_config(self):
        script = (REPO / "scripts" / "create-orchestrator-material.sh").read_text()
        block = re.search(
            r"^    satellite\)\n(.*?)^        ;;", script, re.S | re.M
        ).group(1)
        system_type = re.search(r'SYSTEM_TYPE="([^"]+)"', block).group(1)
        specs = re.search(r'COMPONENTS="([^"]+)"', block).group(1).split()

        industry = load_config(str(REPO / "config" / "config.yaml")).industries[
            "satellite"
        ]
        assert system_type == industry.system_type
        # manifest names are "<profile>-<version>" -> installed artifact_name
        assert industry.inventory["artifact_name"] == "satellite-v1"
        script_components = {s.split(":")[0]: s.split(":")[1] + "-v1" for s in specs}
        config_components = {
            c["component_type"]: c["initial_version"] for c in industry.components
        }
        assert script_components == config_components
