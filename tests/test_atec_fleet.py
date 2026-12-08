"""Tests for the ATEC demo fleet: shared profiles, drones, UGVs, fault
injection and mission_status (see docs/demo-atec-plan.md)."""

import os

import pytest

from mender_simulator.client.deployments import Deployment
from mender_simulator.db.models import Device
from mender_simulator.simulation.profiles import IndustryProfile
from mender_simulator.simulation.system_simulator import SystemDeviceSimulator
from mender_simulator.utils.config import (
    Config,
    IndustryConfig,
    ServerConfig,
    SimulatorConfig,
    _validate_config,
    load_config,
)

from tests.test_orchestrator import (
    FakeDB,
    FakeDeploymentsClient,
    FakeInventoryClient,
    build_manifest_artifact,
)

REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")

UAS_LIDAR_MANIFEST = """\
api_version: "mender/v1"
kind: "manifest"
name: "uas-lidar-v2"
system_types_compatible: ["uas-lidar"]
component_types:
  mission-computer:
    artifact_name: mc-os-v2
    update_strategy: { order: 10 }
  lidar-payload:
    artifact_name: uas-lidar-fw-v2
    update_strategy: { order: 60 }
"""


def uas_lidar_industry(**overrides):
    fields = dict(
        name="uas_lidar",
        enabled=True,
        count=3,
        bandwidth_kbps=400,
        id_prefix="UAS",
        id_format="UAS-{tail_number}",
        inventory={"device_type": "quad-x-lidar", "artifact_name": "uas-lidar-v1"},
        tier="system",
        system_type="uas-lidar",
        profile="uas_system",
        components=[
            {
                "component_type": "mission-computer",
                "id_format": "MC-{tail}",
                "initial_version": "mc-os-v1",
                "system_component": True,
            },
            {
                "component_type": "esc",
                "id_format": "ESC-{tail}-{n}",
                "count": 4,
                "initial_version": "esc-fw-v1",
            },
            {
                "component_type": "battery-mgmt",
                "id_format": "BMS-{tail}",
                "initial_version": "bms-fw-v1",
            },
            {
                "component_type": "lidar-payload",
                "id_format": "PL-{tail}",
                "initial_version": "uas-lidar-fw-v1",
            },
        ],
        extra_config={
            "site_number_start": 140,
            "site_token_width": 4,
            "payload_class": "lidar",
        },
    )
    fields.update(overrides)
    return IndustryConfig(**fields)


def ugv_industry(**overrides):
    fields = dict(
        name="ugv_logistics",
        enabled=True,
        count=2,
        bandwidth_kbps=800,
        id_prefix="UGV",
        id_format="UGV-{vehicle_id}",
        inventory={"device_type": "ugv-lmtv-kit", "artifact_name": "ugv-logistics-v1"},
        tier="system",
        system_type="ugv-logistics",
        profile="ugv_system",
        components=[
            {
                "component_type": "autonomy-compute",
                "id_format": "EC-{site_id}",
                "initial_version": "ec-os-v1",
                "attrs": {"vendor_ref": "FC180"},
            },
            {
                "component_type": "mesh-radio",
                "id_format": "MR-{site_id}",
                "initial_version": "mesh-fw-v1",
            },
            {
                "component_type": "lidar",
                "id_format": "LD-{site_id}",
                "initial_version": "ugv-lidar-fw-v1",
            },
        ],
        extra_config={
            "id_token_prefix": "UGV-C",
            "base_platform": "lmtv-retrofit-kit",
            "convoy": True,
            "comms_profiles": ["satcom"],
        },
    )
    fields.update(overrides)
    return IndustryConfig(**fields)


def make_config(industry, fault_injection=None, success_rate=1.0):
    return Config(
        server=ServerConfig(url="https://test.mender.io", tenant_token="t"),
        simulator=SimulatorConfig(
            success_rate=success_rate, fault_injection=fault_injection or []
        ),
        industries={industry.name: industry},
        error_messages=["boom"],
    )


class TestSharedProfile:
    """`profile:` lets several industries share one code profile."""

    def test_profile_key_defaults_to_name(self):
        industry = uas_lidar_industry(profile="")
        assert industry.profile_key == "uas_lidar"

    def test_profile_key_overrides_dispatch(self):
        industry = uas_lidar_industry(name="uas_radar", system_type="uas-radar")
        profile = IndustryProfile(industry)

        assert profile.profile_key == "uas_system"
        # the drone identity generator is used even though the industry
        # name ("uas_radar") has no dispatch entry of its own
        assert profile.generate_device_identity(0)["tail_number"] == "UAS-0140"

    def test_profile_loaded_from_yaml(self, temp_dir):
        path = temp_dir / "c.yaml"
        path.write_text("""
server: { url: "https://t", tenant_token: "t", poll_interval: 10 }
simulator:
  fault_injection:
    - { device_id: "UAS-0142", component_type: "lidar-payload" }
industries:
  uas_radar:
    enabled: true
    profile: uas_system
    tier: system
    system_type: uas-radar
    count: 1
    inventory: { device_type: quad-x-radar, artifact_name: uas-radar-v1 }
    components:
      - { component_type: mission-computer, id_format: "MC-{tail}" }
""")
        config = load_config(str(path))

        assert config.industries["uas_radar"].profile == "uas_system"
        assert config.industries["uas_radar"].profile_key == "uas_system"
        assert "profile" not in config.industries["uas_radar"].extra_config
        assert config.simulator.fault_injection[0]["device_id"] == "UAS-0142"


class TestUasSystemProfile:
    def test_identity_and_component_ids_share_tail(self):
        profile = IndustryProfile(uas_lidar_industry())

        assert profile.generate_device_identity(2)["tail_number"] == "UAS-0142"
        components = profile.generate_components(2)
        assert set(components) == {
            "MC-0142",
            "ESC-0142-1",
            "ESC-0142-2",
            "ESC-0142-3",
            "ESC-0142-4",
            "BMS-0142",
            "PL-0142",
        }
        assert components["MC-0142"]["system_component"] == "true"
        assert components["PL-0142"]["version"] == "uas-lidar-fw-v1"

    def test_static_inventory(self):
        profile = IndustryProfile(uas_lidar_industry())

        inventory = profile.generate_static_inventory("UAS-uas_lidar-000000")

        assert inventory["artifact_name"] == "uas-lidar-v1"  # manifest verbatim
        assert "rootfs-image.version" not in inventory
        assert inventory["payload_class"] == "lidar"
        assert inventory["artifact_verification"] == "signed-only"
        assert inventory["mission_status"] == "mission-ready"

    def test_telemetry_and_component_status(self):
        profile = IndustryProfile(uas_lidar_industry())
        inventory = profile.generate_static_inventory("UAS-uas_lidar-000000")
        hours = inventory["flight_hours"]

        profile.update_telemetry(inventory)
        assert inventory["flight_hours"] >= hours
        assert inventory["link_status"] in ("nominal", "degraded")

        components = profile.generate_components(0)
        profile.update_component_telemetry(components)
        assert components["PL-0140"]["payload_status"] == "ok"
        assert "cycle_count" in components["BMS-0140"]
        assert all("serial_number" in c for c in components.values())
        # serials are stable across polls
        serial = components["MC-0140"]["serial_number"]
        profile.update_component_telemetry(components)
        assert components["MC-0140"]["serial_number"] == serial


class TestUgvSystemProfile:
    def test_identity_uses_token_prefix(self):
        profile = IndustryProfile(ugv_industry())

        assert profile.generate_device_identity(0)["vehicle_id"] == "UGV-C-001"
        components = profile.generate_components(0)
        assert set(components) == {"EC-001", "MR-001", "LD-001"}
        assert components["EC-001"]["vendor_ref"] == "FC180"

    def test_static_inventory_and_telemetry(self):
        profile = IndustryProfile(ugv_industry())

        inventory = profile.generate_static_inventory("UGV-ugv_logistics-000000")
        assert inventory["artifact_name"] == "ugv-logistics-v1"
        assert inventory["base_platform"] == "lmtv-retrofit-kit"
        assert inventory["convoy_role"] in ("leader", "follower")
        assert inventory["comms_profile"] == "satcom"

        km = inventory["odometer_km"]
        profile.update_telemetry(inventory)
        assert inventory["odometer_km"] >= km

        components = profile.generate_components(0)
        profile.update_component_telemetry(components)
        assert components["MR-001"]["link_quality"] == "nominal"
        assert components["LD-001"]["calibration_status"] == "ok"

    def test_no_convoy_role_without_convoy_flag(self):
        industry = ugv_industry(
            extra_config={"id_token_prefix": "UGV-L", "comms_profiles": ["mesh"]}
        )
        inventory = IndustryProfile(industry).generate_static_inventory("x")
        assert "convoy_role" not in inventory


class TestFaultInjectionConfig:
    def test_valid_entries_pass(self):
        config = make_config(
            uas_lidar_industry(),
            fault_injection=[
                {"device_id": "UAS-0142", "component_type": "lidar-payload"},
                {"device_id": "x", "component_type": "esc", "times": 3},
            ],
        )
        _validate_config(config)

    @pytest.mark.parametrize(
        "entry, match",
        [
            ({"component_type": "esc"}, "device_id is required"),
            ({"device_id": "x"}, "component_type is required"),
            ({"device_id": "x", "component_type": "esc", "times": 0}, "times"),
            ({"device_id": "x", "component_type": "esc", "times": "1"}, "times"),
            ("UAS-0142", "mapping"),
        ],
    )
    def test_invalid_entries_rejected(self, entry, match):
        config = make_config(uas_lidar_industry(), fault_injection=[entry])
        with pytest.raises(ValueError, match=match):
            _validate_config(config)

    def test_not_a_list_rejected(self):
        config = make_config(uas_lidar_industry())
        config.simulator.fault_injection = {"device_id": "x"}
        with pytest.raises(ValueError, match="must be a list"):
            _validate_config(config)


class TestFaultInjectionAndMissionStatus:
    """Deterministic failures + operational status, with fake clients."""

    @pytest.fixture(autouse=True)
    def fast_sleep(self, monkeypatch):
        import mender_simulator.simulation.system_simulator as mod

        async def no_sleep(_):
            pass

        monkeypatch.setattr(mod.asyncio, "sleep", no_sleep)

    def make_simulator(self, fault_injection=None, index=2):
        industry = uas_lidar_industry()
        config = make_config(industry, fault_injection=fault_injection)
        profile = IndustryProfile(industry)
        device = Device(
            device_id=f"UAS-uas_lidar-{index:06d}",
            identity_data=profile.generate_device_identity(index),
            rsa_private_key="priv",
            rsa_public_key="pub",
            industry_profile="uas_lidar",
            inventory_data={"artifact_name": "uas-lidar-v1"},
            components_data=profile.generate_components(index),
        )
        device.auth_token = "jwt"
        simulator = SystemDeviceSimulator(device, profile, config, db=FakeDB())
        simulator.deployments_client = FakeDeploymentsClient(
            build_manifest_artifact(UAS_LIDAR_MANIFEST)
        )
        simulator.inventory_client = FakeInventoryClient()
        return simulator

    def deployment(self, name="uas-lidar-v2"):
        return Deployment(
            id="dep-" + name,
            artifact_name=name,
            artifact_uri="https://artifacts/x",
            artifact_size=2048,
        )

    def test_fault_matched_by_identity_value(self):
        simulator = self.make_simulator(
            [{"device_id": "UAS-0142", "component_type": "lidar-payload"}]
        )
        assert len(simulator._faults) == 1

        other = self.make_simulator(
            [{"device_id": "UAS-0142", "component_type": "lidar-payload"}], index=0
        )
        assert other._faults == []

    def test_fault_matched_by_device_id(self):
        simulator = self.make_simulator(
            [{"device_id": "UAS-uas_lidar-000002", "component_type": "esc"}]
        )
        assert len(simulator._faults) == 1

    async def test_forced_failure_then_recovery(self):
        simulator = self.make_simulator(
            [
                {
                    "device_id": "UAS-0142",
                    "component_type": "lidar-payload",
                    "artifact_name": "uas-lidar-v2",
                    "times": 1,
                }
            ]
        )
        assert simulator.mission_status == "mission-ready"

        # Test: v2 fails on the LIDAR payload, after the mission computer
        # was already updated -> coordinated rollback; the system is back on
        # v1 and operational (the failure lives in the deployment, not here)
        await simulator._process_deployment(self.deployment("uas-lidar-v2"))

        components = simulator.device.components_data
        assert simulator.deployments_client.statuses[-1] == "failure"
        assert components["MC-0142"]["version"] == "mc-os-v1"
        assert components["PL-0142"]["version"] == "uas-lidar-fw-v1"
        assert simulator.device.inventory_data["artifact_name"] == "uas-lidar-v1"
        assert simulator.mission_status == "mission-ready"
        messages = [log["message"] for log in simulator.deployments_client.logs]
        assert any("PL-0142" in m and "lidar-payload" in m for m in messages)
        assert any("Rollback: component MC-0142" in m for m in messages)

        # Fix + Test: the budget is spent, the redeploy succeeds
        await simulator._process_deployment(self.deployment("uas-lidar-v2"))

        assert simulator.deployments_client.statuses[-1] == "success"
        assert components["PL-0142"]["version"] == "uas-lidar-fw-v2"
        assert simulator.mission_status == "mission-ready"
        pushed = simulator.inventory_client.last_inventory
        assert pushed["mission_status"] == "mission-ready"

    async def test_fault_scoped_to_artifact_name(self):
        simulator = self.make_simulator(
            [
                {
                    "device_id": "UAS-0142",
                    "component_type": "lidar-payload",
                    "artifact_name": "uas-lidar-v9",
                }
            ]
        )
        await simulator._process_deployment(self.deployment("uas-lidar-v2"))

        assert simulator.deployments_client.statuses[-1] == "success"
        assert simulator._faults[0]["remaining"] == 1  # untouched

    async def test_mission_status_updating_pushed_before_install(self):
        simulator = self.make_simulator()
        seen = []
        original = simulator.inventory_client.replace_inventory

        async def spy(token, inventory):
            seen.append(inventory["mission_status"])
            return await original(token, inventory)

        simulator.inventory_client.replace_inventory = spy
        await simulator._process_deployment(self.deployment())

        assert seen[0] == "updating"
        assert seen[-1] == "mission-ready"

    def test_stale_grounded_status_in_db_is_ignored(self):
        # Databases written before #57 may carry mission_status=grounded.
        simulator = self.make_simulator()
        simulator.device.inventory_data["mission_status"] = "grounded"
        restored = SystemDeviceSimulator(
            simulator.device, simulator.profile, simulator.config, db=FakeDB()
        )
        assert restored.mission_status == "mission-ready"
        assert "mission_status" not in restored.device.inventory_data


class TestAtecDemoConfig:
    """The committed demo config must load and describe the planned fleet."""

    def test_config_loads(self):
        config = load_config(os.path.join(REPO_ROOT, "config", "config.atec-demo.yaml"))

        systems = {
            name: ind
            for name, ind in config.industries.items()
            if ind.enabled and ind.tier == "system"
        }
        assert set(systems) == {
            "uas_lidar",
            "uas_radar",
            "uas_eo",
            "ugv_light",
            "ugv_logistics",
        }
        assert sum(i.count for i in systems.values()) == 26
        assert {i.profile_key for i in systems.values()} == {
            "uas_system",
            "ugv_system",
        }
        assert config.industries["uas_gcs"].enabled
        assert config.simulator.fault_injection[0]["device_id"] == "UAS-0142"

    def test_component_ids_unique_per_system(self):
        config = load_config(os.path.join(REPO_ROOT, "config", "config.atec-demo.yaml"))
        for name, industry in config.industries.items():
            if industry.tier != "system":
                continue
            profile = IndustryProfile(industry)
            components = profile.generate_components(0)
            specs_total = sum(c.get("count", 1) for c in industry.components)
            assert len(components) == specs_total, name
            assert (
                sum(1 for c in components.values() if c.get("system_component")) == 1
            ), name


class TestMaterialScript:
    def test_usage_lists_atec_profiles(self):
        import subprocess

        script = os.path.join(REPO_ROOT, "scripts", "create-orchestrator-material.sh")
        result = subprocess.run([script], capture_output=True, text=True)

        assert result.returncode == 1
        for profile in ("uas-lidar", "uas-radar", "uas-eo", "ugv-light", "atec"):
            assert profile in result.stdout, profile
        assert "VERSIONS" in result.stdout
