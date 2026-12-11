"""Industry profiles for device identity and inventory generation."""

import random
import time
from typing import Dict, Any
from datetime import datetime

from .. import __version__
from ..utils.config import IndustryConfig
from .geo_data import (
    random_land_location,
    random_operating_area_location,
    random_remote_site_location,
)
from .positioning import drift_position, get_body, orbit_position, random_orbit

#: Inventory attribute flagging every simulated device (sent as "true")
SIMULATED_ATTR = "simulated"

#: Short, memorable hostname prefix per industry (matches the industry's
#: device_type acronym rather than its identity id_prefix, which can be
#: ambiguous — e.g. off_highway's id_prefix is "PIN", not "OHM").
HOSTNAME_PREFIXES = {
    "automotive": "TCU",
    "smart_buildings": "BMS",
    "medical": "MED",
    "industrial_iot": "PLC",
    "retail": "POS",
    "ev_charging": "EVC",
    "off_highway": "OHM",
    "uas_airframe": "UAS",
    "uas_gcs": "GCS",
    "system_core": "SYS",
    "grid_site": "GRID",
    "ev_vehicle": "EV",
    "charging_hub": "HUB",
    "uas_system": "UAS",
    "ugv_system": "UGV",
    "satellite": "SAT",
    "lunar_orbiter": "LUNA",
    "mars_orbiter": "MARS",
}

#: Code profiles that may run on a celestial body other than the Earth
#: (config ``celestial_body``). Everything else has Earth-only positions.
OFF_EARTH_PROFILES = {"satellite"}

#: Spacecraft bus and downlink band options per orbit class
SATELLITE_BUSES = {
    "LEO": (["6U-cubesat", "smallsat-150kg"], ["s-band"]),
    "MEO": (["navsat-1t"], ["l-band"]),
    "GEO": (["geo-comsat-3t"], ["ku-band", "ka-band"]),
    "LLO": (["lunar-orbiter-1t", "lunar-cubesat-12u"], ["s-band", "ka-band"]),
    "HLO": (["lunar-relay-smallsat"], ["s-band", "x-band"]),
    "LMO": (["mars-orbiter-2t"], ["x-band", "ka-band"]),
    "ASO": (["mars-relay-comsat"], ["ka-band"]),
}


class IndustryProfile:
    """Generates realistic device identities and inventory for each industry."""

    def __init__(self, config: IndustryConfig):
        self.config = config
        self.name = config.name
        # Several industries may share one code profile (config `profile:`)
        self.profile_key = config.profile_key
        # Body the devices live on/orbit (config `celestial_body`, default
        # earth); a typo or an unsupported profile is a config error.
        self.celestial_body = get_body(
            config.extra_config.get("celestial_body", "earth")
        )
        if (
            self.celestial_body.key != "earth"
            and self.profile_key not in OFF_EARTH_PROFILES
        ):
            raise ValueError(
                f"Industry {self.name!r}: celestial_body "
                f"{self.celestial_body.key!r} needs profile "
                f"{sorted(OFF_EARTH_PROFILES)}, not {self.profile_key!r}"
            )

    def generate_device_identity(self, index: int) -> Dict[str, str]:
        """
        Generate unique device identity based on industry.

        Args:
            index: Device index within this industry

        Returns:
            Identity data dictionary
        """
        generators = {
            "automotive": self._generate_automotive_identity,
            "smart_buildings": self._generate_smart_buildings_identity,
            "medical": self._generate_medical_identity,
            "industrial_iot": self._generate_industrial_identity,
            "retail": self._generate_retail_identity,
            "ev_charging": self._generate_ev_charging_identity,
            "off_highway": self._generate_off_highway_identity,
            "uas_airframe": self._generate_uas_airframe_identity,
            "uas_gcs": self._generate_uas_gcs_identity,
            "system_core": self._generate_system_core_identity,
            "grid_site": self._generate_grid_site_identity,
            "ev_vehicle": self._generate_ev_vehicle_identity,
            "charging_hub": self._generate_charging_hub_identity,
            "uas_system": self._generate_uas_system_identity,
            "ugv_system": self._generate_ugv_system_identity,
            "satellite": self._generate_satellite_identity,
        }

        generator = generators.get(self.profile_key, self._generate_generic_identity)
        return generator(index)

    def generate_static_inventory(
        self, device_id: str, poll_interval: int = 30
    ) -> Dict[str, Any]:
        """
        Generate static inventory attributes (called once at device creation).

        Args:
            device_id: The device identifier
            poll_interval: Polling interval in seconds

        Returns:
            Static inventory data dictionary
        """
        base_inventory = dict(self.config.inventory)

        # Add common static attributes
        base_inventory["device_id"] = device_id
        base_inventory["industry"] = self.name
        base_inventory["simulator_version"] = __version__
        # Marks the device as simulated, so it can be told apart from real
        # hardware in Mender (filter: simulated = true)
        base_inventory[SIMULATED_ATTR] = True
        # Which body the device is on (or orbits): earth unless configured
        base_inventory["celestial_body"] = self.celestial_body.key
        base_inventory["poll_interval_seconds"] = poll_interval

        # Assign a random real-world (land-based) location and a hostname,
        # matching the inventory attribute names real Mender devices report.
        base_inventory.update(random_land_location())
        # Look up by industry name first, then by the shared code profile
        # (e.g. ATEC's uas_lidar / uas_radar both use profile uas_system).
        prefix = HOSTNAME_PREFIXES.get(self.name) or HOSTNAME_PREFIXES.get(
            self.profile_key, self.name[:3].upper()
        )
        index = device_id.rsplit("-", 1)[-1]
        try:
            base_inventory["hostname"] = f"{prefix}-{int(index):03d}"
        except ValueError:
            base_inventory["hostname"] = f"{prefix}-{device_id[:8]}"

        # Overall simulated device health status, updated on each poll
        base_inventory["device_status"] = "Working"

        # Format artifact_name as {device_type}-{version} for Mender compatibility
        version = base_inventory.get("artifact_name", "unknown")
        device_type = base_inventory.get("device_type", "unknown")
        full_artifact_name = f"{device_type}-{version}"
        base_inventory["artifact_name"] = full_artifact_name
        base_inventory["rootfs-image.version"] = full_artifact_name

        # System tier (any industry, keyed on tier, not profile name):
        # the installed manifest name goes verbatim in artifact_name and
        # rootfs-image.version does not apply
        if self.config.tier == "system":
            self._enrich_system_static(base_inventory)

        # Add industry-specific static attributes
        enrichers = {
            "automotive": self._enrich_automotive_static,
            "smart_buildings": self._enrich_smart_buildings_static,
            "medical": self._enrich_medical_static,
            "industrial_iot": self._enrich_industrial_static,
            "retail": self._enrich_retail_static,
            "ev_charging": self._enrich_ev_charging_static,
            "off_highway": self._enrich_off_highway_static,
            "uas_airframe": self._enrich_uas_airframe_static,
            "uas_gcs": self._enrich_uas_gcs_static,
            "grid_site": self._enrich_grid_site_static,
            "ev_vehicle": self._enrich_ev_vehicle_static,
            "charging_hub": self._enrich_charging_hub_static,
            "uas_system": self._enrich_uas_system_static,
            "ugv_system": self._enrich_ugv_system_static,
            "satellite": self._enrich_satellite_static,
        }

        enricher = enrichers.get(self.profile_key)
        if enricher:
            enricher(base_inventory)

        return base_inventory

    def update_telemetry(self, inventory: Dict[str, Any]) -> Dict[str, Any]:
        """
        Update telemetry/dynamic attributes (called on each poll).

        Args:
            inventory: Existing inventory to update

        Returns:
            Updated inventory with new telemetry values
        """
        # Update common dynamic attributes
        inventory["last_seen"] = datetime.utcnow().isoformat()
        # Backfill for devices persisted before celestial bodies existed
        # (all of them on Earth); never overrides a satellite's stored body
        inventory.setdefault("celestial_body", self.celestial_body.key)

        # Overall simulated device health status — mostly healthy, with
        # occasional warnings and rare errors.
        inventory["device_status"] = random.choices(
            ["Working", "Warning", "Error"], weights=[85, 12, 3]
        )[0]

        # Add industry-specific telemetry
        updaters = {
            "automotive": self._update_automotive_telemetry,
            "smart_buildings": self._update_smart_buildings_telemetry,
            "medical": self._update_medical_telemetry,
            "industrial_iot": self._update_industrial_telemetry,
            "retail": self._update_retail_telemetry,
            "ev_charging": self._update_ev_charging_telemetry,
            "off_highway": self._update_off_highway_telemetry,
            "uas_airframe": self._update_uas_airframe_telemetry,
            "uas_gcs": self._update_uas_gcs_telemetry,
            "grid_site": self._update_grid_site_telemetry,
            "ev_vehicle": self._update_ev_vehicle_telemetry,
            "uas_system": self._update_uas_system_telemetry,
            "ugv_system": self._update_ugv_system_telemetry,
            "satellite": self._update_satellite_telemetry,
        }

        updater = updaters.get(self.profile_key)
        if updater:
            updater(inventory)

        return inventory

    def calculate_download_time(self, content_length_bytes: int) -> float:
        """
        Calculate simulated download time based on virtual bandwidth.

        Args:
            content_length_bytes: Size of artifact in bytes

        Returns:
            Download time in seconds
        """
        bandwidth_bytes_per_sec = self.config.bandwidth_kbps * 1024
        if bandwidth_bytes_per_sec <= 0:
            return 1.0

        base_time = content_length_bytes / bandwidth_bytes_per_sec

        # Add some jitter (±10%)
        jitter = random.uniform(0.9, 1.1)
        return base_time * jitter

    # Identity generators

    def _generate_automotive_identity(self, index: int) -> Dict[str, str]:
        """Generate VIN-based identity for automotive."""
        manufacturers = self.config.extra_config.get(
            "manufacturers", ["WVWZZZ", "3VWDP7"]
        )
        manufacturer = random.choice(manufacturers)
        year = random.choice("ABCDEFGHJKLMNPRSTVWXY")  # VIN year codes
        serial = f"{index:06d}"

        vin = f"{manufacturer}{year}{serial}"[:17].ljust(17, "0")

        return {
            "mac": self._generate_mac(),
            "vin": vin,
        }

    def _generate_smart_buildings_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for smart buildings."""
        oui_prefixes = self.config.extra_config.get(
            "oui_prefixes", ["00:1A:2B", "DC:A6:32"]
        )
        oui = random.choice(oui_prefixes)
        device_part = ":".join([f"{random.randint(0, 255):02X}" for _ in range(3)])
        mac = f"{oui}:{device_part}"
        serial_number = f"BMS{index:08d}"

        return {
            "mac": mac,
            "serial_number": serial_number,
        }

    def _generate_medical_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for medical devices."""
        serial_number = f"MED{index:08d}"

        return {
            "mac": self._generate_mac(),
            "serial_number": serial_number,
        }

    def _generate_industrial_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for industrial IoT."""
        serial_number = f"IND{index:08d}"

        return {
            "mac": self._generate_mac(),
            "serial_number": serial_number,
        }

    def _generate_retail_identity(self, index: int) -> Dict[str, str]:
        """Generate POS terminal identity for retail."""
        pos_sn = f"POS{index:08d}"

        return {
            "mac": self._generate_mac(),
            "pos_sn": pos_sn,
        }

    def _generate_ev_charging_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for EV charging stations."""
        networks = self.config.extra_config.get(
            "networks", ["NET-WEST", "NET-EAST", "NET-CENTRAL"]
        )
        network = random.choice(networks)
        station_id = f"ST{index // 4:05d}"  # 4 ports per station
        port_id = f"P{(index % 4) + 1}"
        evse_id = f"EVC-{network}-{station_id}-{port_id}"

        return {
            "mac": self._generate_mac(),
            "evse_id": evse_id,
        }

    def _generate_off_highway_identity(self, index: int) -> Dict[str, str]:
        """Generate PIN-based identity for off-highway machines.

        Uses a Product Identification Number (PIN), the ISO 10261 analogue
        of a VIN used by construction/agriculture/mining equipment
        telematics (e.g. CAT, John Deere, Komatsu).
        """
        manufacturers = self.config.extra_config.get(
            "manufacturers", ["CAT", "DEER", "KMTS", "VOLV"]
        )
        manufacturer = random.choice(manufacturers)
        serial = f"{index:08d}"
        pin = f"{manufacturer}{serial}"[:17].ljust(17, "0")

        return {
            "mac": self._generate_mac(),
            "pin": pin,
        }

    def _generate_uas_airframe_identity(self, index: int) -> Dict[str, str]:
        """Generate tail-number identity for UAS airframes."""
        start = self.config.extra_config.get("tail_number_start", 140)
        tail_number = f"UAS-{start + index:04d}"

        return {
            "mac": self._generate_mac(),
            "tail_number": tail_number,
        }

    def _generate_uas_gcs_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for ground control stations."""
        station_id = f"GCS-{index + 1:02d}"

        return {
            "mac": self._generate_mac(),
            "station_id": station_id,
        }

    def _generate_system_core_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for generic Orchestrator systems."""
        return {
            "mac": self._generate_mac(),
            "system_id": f"SYS-{self._site_token(index)}",
        }

    def _generate_grid_site_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for power-grid line monitoring sites."""
        return {
            "mac": self._generate_mac(),
            "site_id": f"GRID-SITE-{self._site_token(index)}",
        }

    def _generate_ev_vehicle_identity(self, index: int) -> Dict[str, str]:
        """Generate VIN-based identity for software-defined EVs."""
        manufacturers = self.config.extra_config.get("manufacturers", ["5YJEV1"])
        manufacturer = random.choice(manufacturers)
        year = random.choice("STVWXY")
        return {
            "mac": self._generate_mac(),
            "vin": f"{manufacturer}{year}{index:06d}"[:17].ljust(17, "0"),
        }

    def _generate_charging_hub_identity(self, index: int) -> Dict[str, str]:
        """Generate identity for EV charging hubs (whole-site systems)."""
        return {
            "mac": self._generate_mac(),
            "hub_id": f"HUB-{self._site_token(index)}",
        }

    def _generate_uas_system_identity(self, index: int) -> Dict[str, str]:
        """Tail-number identity for System-tier drones (ATEC demo).

        Uses the site token so component ids share the tail number
        (`site_number_start: 140`, `site_token_width: 4` -> UAS-0140).
        """
        return {
            "mac": self._generate_mac(),
            "tail_number": f"UAS-{self._site_token(index)}",
        }

    def _generate_ugv_system_identity(self, index: int) -> Dict[str, str]:
        """Vehicle-id identity for System-tier UGVs (ATEC demo)."""
        prefix = self.config.extra_config.get("id_token_prefix", "UGV")
        return {
            "mac": self._generate_mac(),
            "vehicle_id": f"{prefix}-{self._site_token(index)}",
        }

    def _generate_satellite_identity(self, index: int) -> Dict[str, str]:
        """Spacecraft-id identity for satellites (e.g. SAT-001)."""
        prefix = self.config.extra_config.get("id_token_prefix", "SAT")
        return {
            "mac": self._generate_mac(),
            "sat_id": f"{prefix}-{self._site_token(index)}",
        }

    def _generate_generic_identity(self, index: int) -> Dict[str, str]:
        """Generate generic device identity."""
        return {
            "mac": self._generate_mac(),
            "serial": f"DEV-{index:08d}",
        }

    # Inventory enrichers

    # Static inventory enrichers (called once at device creation)

    def _enrich_automotive_static(self, inventory: Dict[str, Any]) -> None:
        """Add static automotive attributes."""
        variants = self.config.inventory.get("oem_variant", ["standard"])
        inventory["oem_variant"] = random.choice(variants)
        # Initial odometer value (will increment in telemetry)
        inventory["odometer_km"] = random.randint(0, 200000)

    def _enrich_smart_buildings_static(self, inventory: Dict[str, Any]) -> None:
        """Add static smart building attributes."""
        zones = self.config.inventory.get("zone_types", ["hvac"])
        inventory["zone_type"] = random.choice(zones)
        inventory["floor"] = random.randint(1, 50)
        inventory["room_count"] = random.randint(1, 20)

    def _enrich_medical_static(self, inventory: Dict[str, Any]) -> None:
        """Add static medical device attributes."""
        device_classes = self.config.extra_config.get("device_classes", ["II", "III"])
        inventory["fda_device_class"] = random.choice(device_classes)
        compliance = self.config.inventory.get("compliance", ["FDA-510k"])
        inventory["compliance_standards"] = compliance
        inventory["calibration_due"] = "2025-06-15"
        inventory["software_validated"] = True

    def _enrich_industrial_static(self, inventory: Dict[str, Any]) -> None:
        """Add static industrial IoT attributes."""
        plants = self.config.extra_config.get("plants", ["PLANT-A", "PLANT-B"])
        inventory["plant_id"] = random.choice(plants)
        inventory["line"] = f"L{random.randint(1, 10):02d}"
        inventory["unit"] = f"U{random.randint(0, 99):03d}"
        protocols = self.config.inventory.get("protocols", ["modbus"])
        inventory["supported_protocols"] = protocols
        inventory["plc_connected"] = random.choice([True, False])

    def _enrich_retail_static(self, inventory: Dict[str, Any]) -> None:
        """Add static retail POS attributes."""
        regions = self.config.extra_config.get("regions", ["NA", "EU"])
        inventory["region"] = random.choice(regions)
        inventory["store_id"] = str(random.randint(1000, 9999))
        modules = self.config.inventory.get("payment_modules", ["chip"])
        inventory["payment_modules"] = modules
        inventory["receipt_printer"] = random.choice([True, False])

    def _enrich_ev_charging_static(self, inventory: Dict[str, Any]) -> None:
        """Add static EV charging station attributes."""
        charger_types = self.config.inventory.get(
            "charger_types", ["ac-level2-7kW", "dc-fast-50kW"]
        )
        inventory["charger_type"] = random.choice(charger_types)
        protocols = self.config.inventory.get("protocols", ["ocpp-2.0.1"])
        inventory["supported_protocols"] = protocols
        connectors = self.config.inventory.get("connector_types", ["ccs2", "type2"])
        inventory["connector_type"] = random.choice(connectors)
        inventory["max_power_kw"] = random.choice([3, 7, 11, 22, 50, 150])
        inventory["location_type"] = random.choice(
            ["highway", "urban", "shopping-center", "workplace", "residential"]
        )
        inventory["sessions_total"] = random.randint(0, 50000)

    def _enrich_off_highway_static(self, inventory: Dict[str, Any]) -> None:
        """Add static off-highway machine attributes."""
        equipment_types = self.config.inventory.get(
            "equipment_types",
            ["excavator", "bulldozer", "wheel_loader", "backhoe", "mining_truck"],
        )
        inventory["equipment_type"] = random.choice(equipment_types)
        protocols = self.config.inventory.get("protocols", ["j1939"])
        inventory["supported_protocols"] = protocols
        inventory["engine_hours"] = round(random.uniform(0, 15000), 1)
        inventory["fuel_capacity_liters"] = random.choice([200, 400, 600, 1000])
        inventory["fuel_level_percent"] = random.randint(40, 100)
        inventory["gps_enabled"] = True

        # Off-highway equipment operates at mine/quarry/farm sites, not
        # city centers — override the generic city-based geo location
        # already applied in generate_static_inventory().
        inventory.update(random_remote_site_location())

    def _enrich_uas_airframe_static(self, inventory: Dict[str, Any]) -> None:
        """Add static UAS airframe attributes (OTA UAS fleet demo)."""
        # Mixed-version fleet: each airframe boots a different flight-os
        # release, so a group-targeted deployment has real work to do.
        os_name = self.config.extra_config.get("os_name", "flight-os")
        versions = self.config.extra_config.get("os_versions", ["2.1", "2.2", "2.3"])
        artifact = f"{os_name}-{random.choice(versions)}"
        inventory["artifact_name"] = artifact
        inventory["rootfs-image.version"] = artifact
        # A/B dual-rootfs layout with an encrypted data partition.
        inventory["update_scheme"] = "dual-rootfs-ab"
        inventory["active_partition"] = random.choice(["A", "B"])
        inventory["data_partition"] = "luks-encrypted-key-sealed-in-tpm"
        # Identity key held in hardware; only signed artifacts are installed.
        inventory["tpm_version"] = "2.0"
        inventory["identity_key_storage"] = "tpm"
        inventory["artifact_verification"] = "signed-only"
        # System composition: one aircraft, per-component versions and buses.
        inventory["flight_controller_version"] = random.choice(["4.1", "4.2"])
        inventory["gnss_receiver_version"] = "2.0"
        inventory["eo_ir_payload_version"] = random.choice(["1.7", "1.8"])
        inventory["battery_mgmt_version"] = random.choice(["6.0", "6.1"])
        inventory["mission_computer_version"] = random.choice(["3.1", "3.2"])
        inventory["component_buses"] = ["can", "uart", "ethernet", "smbus"]
        # Where the airframe operates and the link it polls over (outbound
        # HTTPS only; the environment determines the link type).
        environment, link = random.choice(
            [
                ("depot-maintenance", "wired-lan"),
                ("forward-deployed", "tactical-lte"),
                ("remote-outpost", "satcom"),
            ]
        )
        inventory["network_environment"] = environment
        inventory["link_type"] = link
        # Remotely managed configuration (Configure add-on).
        inventory["telemetry_rate_hz"] = 10
        inventory["geofence_profile"] = "training"
        inventory["datalink_channel"] = 4
        inventory["log_level"] = "info"
        inventory["flight_hours"] = random.randint(50, 1200)
        self._assign_operating_area(inventory)
        self._park(inventory, flying=True)

    def _enrich_uas_gcs_static(self, inventory: Dict[str, Any]) -> None:
        """Add static ground control station attributes."""
        os_name = self.config.extra_config.get("os_name", "gcs-os")
        versions = self.config.extra_config.get("os_versions", ["4.8", "4.9", "5.0"])
        artifact = f"{os_name}-{random.choice(versions)}"
        inventory["artifact_name"] = artifact
        inventory["rootfs-image.version"] = artifact
        inventory["station_role"] = random.choice(["primary", "backup"])
        inventory["operator_seats"] = random.choice([1, 2])
        inventory["link_type"] = "wired-lan"
        # Ground stations sit at the range their aircraft fly from
        self._assign_operating_area(inventory)

    def _enrich_system_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for generic Orchestrator systems.

        System devices report the installed manifest name verbatim as
        artifact_name (no {device_type}-{version} formatting) and do not use
        rootfs-image.version.
        """
        inventory["artifact_name"] = self.config.inventory.get(
            "artifact_name", "unknown"
        )
        inventory.pop("rootfs-image.version", None)

    def _enrich_grid_site_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for power-grid line monitoring sites."""
        lines = self.config.extra_config.get(
            "line_ids", ["TL-115kV-North", "TL-230kV-East"]
        )
        inventory["line_id"] = random.choice(lines)
        inventory["span_id"] = f"SPAN-{random.randint(1, 60):03d}"
        inventory["backhaul"] = random.choice(["lte", "lte", "satellite"])

    def _enrich_ev_vehicle_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for software-defined EV systems."""
        platforms = self.config.extra_config.get("platform_revs", ["rev-b", "rev-c"])
        inventory["platform_rev"] = random.choice(platforms)
        inventory["odometer_km"] = random.randint(0, 120000)
        inventory["battery_soh_pct"] = random.randint(88, 100)

    def _enrich_charging_hub_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for EV charging hub systems."""
        inventory["location_type"] = random.choice(
            ["highway", "urban", "workplace", "fleet-depot"]
        )
        inventory["grid_connection_kw"] = random.choice([150, 300, 600])

    def _enrich_uas_system_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for System-tier drones (ATEC demo).

        The installed manifest is the artifact_name (set by the system
        enricher); this adds the airframe security posture, the payload
        class of this drone type and its operating environment.
        """
        extra = self.config.extra_config
        inventory["payload_class"] = extra.get("payload_class", "multi-sensor")
        inventory["airframe"] = extra.get("airframe", "quad-x")
        inventory["update_scheme"] = "dual-rootfs-ab"
        inventory["tpm_version"] = "2.0"
        inventory["identity_key_storage"] = "tpm"
        inventory["artifact_verification"] = "signed-only"
        environment, link = random.choice(
            [
                ("depot-maintenance", "wired-lan"),
                ("forward-deployed", "tactical-lte"),
                ("remote-outpost", "satcom"),
            ]
        )
        inventory["network_environment"] = environment
        inventory["link_type"] = link
        inventory["flight_hours"] = random.randint(50, 1200)
        inventory["mission_status"] = "mission-ready"
        self._assign_operating_area(inventory)
        self._park(inventory, flying=True)

    def _enrich_ugv_system_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for System-tier UGVs with a modular autonomy kit."""
        extra = self.config.extra_config
        inventory["base_platform"] = extra.get("base_platform", "unspecified")
        inventory["autonomy_kit"] = extra.get("autonomy_kit", "modular-kit")
        inventory["comms_profile"] = random.choice(
            extra.get("comms_profiles", ["mesh", "lte", "satcom"])
        )
        if extra.get("convoy", False):
            inventory["convoy_role"] = random.choice(["leader", "follower", "follower"])
        inventory["identity_key_storage"] = "tpm"
        inventory["artifact_verification"] = "signed-only"
        inventory["odometer_km"] = random.randint(100, 20000)
        inventory["mission_status"] = "mission-ready"
        self._assign_operating_area(inventory)
        self._park(inventory, flying=False)

    def _enrich_satellite_static(self, inventory: Dict[str, Any]) -> None:
        """Static attributes for satellites: an orbit and its spacecraft bus.

        ``celestial_body`` (config: earth / moon / mars) is the body
        orbited; ``orbit_classes`` is a weighted pool of that body's orbit
        classes (Earth LEO / MEO / GEO, Moon LLO / HLO, Mars LMO / ASO,
        default: the body's own pool). The chosen orbital elements are
        stored so every poll can recompute the sub-satellite point.
        """
        body = self.celestial_body
        classes = self.config.extra_config.get(
            "orbit_classes", list(body.default_orbit_classes)
        )
        orbit = random_orbit(random.choice(classes), body.key)
        inventory.update(orbit)
        buses, bands = SATELLITE_BUSES[orbit["orbit_class"]]
        inventory["bus_platform"] = random.choice(buses)
        inventory["downlink_band"] = random.choice(bands)
        inventory["geo-city"] = body.orbit_class_names[orbit["orbit_class"]]
        inventory["geo-country"] = "Space"
        inventory["geo-timezone"] = "UTC"
        self._update_satellite_position(inventory)

    # Dynamic attribute updaters (called on each poll)
    # Note: Mender is NOT a real-time telemetry system. These are device
    # status attributes that change infrequently, not sensor readings.

    def _update_automotive_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update automotive status attributes."""
        # Odometer only increments slowly (device status, not real-time)
        current_km = inventory.get("odometer_km", 0)
        inventory["odometer_km"] = current_km + random.randint(0, 10)

    def _update_smart_buildings_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update smart building status attributes."""
        # HVAC mode changes infrequently
        if random.random() < 0.1:  # 10% chance to change
            inventory["hvac_mode"] = random.choice(
                ["cooling", "heating", "idle", "auto"]
            )

    def _update_medical_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update medical device status attributes."""
        # Device operational status, not patient data
        pass  # Medical devices report static inventory only

    def _update_industrial_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update industrial IoT status attributes."""
        # Uptime increments (hours since last boot)
        current_uptime = inventory.get("uptime_hours", 0)
        inventory["uptime_hours"] = current_uptime + round(random.uniform(0.5, 1), 2)

    def _update_retail_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update retail POS status attributes."""
        # Device operational status only
        pass  # POS terminals report static inventory only

    def _update_ev_charging_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update EV charging station status attributes."""
        # Charging session counter increments slowly
        current_sessions = inventory.get("sessions_total", 0)
        if random.random() < 0.3:  # 30% chance of a new session since last poll
            inventory["sessions_total"] = current_sessions + 1
        # Charger availability status
        inventory["charger_status"] = random.choice(
            ["available", "charging", "available", "available", "faulted"]
        )

    def _update_off_highway_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update off-highway machine status attributes."""
        # Engine hours only increment while the machine is operating
        current_hours = inventory.get("engine_hours", 0)
        inventory["engine_hours"] = round(current_hours + random.uniform(0, 2), 1)

        # Fuel drains slowly, with occasional refuels back to near-full
        current_fuel = inventory.get("fuel_level_percent", 100)
        if random.random() < 0.1:  # 10% chance of a refuel since last poll
            inventory["fuel_level_percent"] = random.randint(90, 100)
        else:
            inventory["fuel_level_percent"] = max(
                0, current_fuel - random.uniform(0, 3)
            )

        if random.random() < 0.1:  # 10% chance to change
            inventory["machine_status"] = random.choice(
                ["idle", "operating", "maintenance"]
            )

    def _update_uas_airframe_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update UAS airframe status attributes."""
        # Flight hours accumulate slowly between check-ins.
        current_hours = inventory.get("flight_hours", 0)
        inventory["flight_hours"] = round(current_hours + random.uniform(0, 0.5), 1)
        self._move_drone(inventory)
        # Tactical and SATCOM links degrade now and then; wired stays nominal.
        if inventory.get("link_type") != "wired-lan" and random.random() < 0.15:
            inventory["link_status"] = "degraded"
        else:
            inventory["link_status"] = "nominal"

    def _update_uas_gcs_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update ground control station status attributes."""
        # Static, but backfill a range location for stations created before
        # operating areas existed
        self._ensure_home_base(inventory)

    def _update_ev_vehicle_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update vehicle-level status attributes (non-realtime)."""
        inventory["odometer_km"] = inventory.get("odometer_km", 0) + random.randint(
            0, 15
        )
        # Battery state of health degrades very rarely
        if random.random() < 0.01:
            inventory["battery_soh_pct"] = max(
                70, inventory.get("battery_soh_pct", 100) - 1
            )

    def _update_grid_site_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Update site-level grid monitoring status attributes.

        Mender inventory is not a real-time telemetry channel: these model
        slow-changing device status (hourly DLR rating, link quality class,
        battery health), initialized once and refreshed only occasionally.
        """
        if "ampacity_rating_a" not in inventory:
            inventory["ampacity_rating_a"] = random.randint(800, 1600)
            inventory["backhaul_rssi_dbm"] = random.randint(-110, -70)
            inventory["battery_health"] = "good"
            return
        # DLR rating is recomputed upstream about once an hour
        if random.random() < 0.1:
            inventory["ampacity_rating_a"] = random.randint(800, 1600)
        # Link quality drifts slowly
        if random.random() < 0.1:
            rssi = inventory.get("backhaul_rssi_dbm", -90)
            inventory["backhaul_rssi_dbm"] = max(
                -115, min(-65, rssi + random.randint(-4, 4))
            )
        # Battery health degrades rarely
        if random.random() < 0.02:
            inventory["battery_health"] = random.choice(["good", "good", "degraded"])

    def _update_uas_system_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Drone-level status (non-realtime): flight hours and link class."""
        hours = inventory.get("flight_hours", 0)
        inventory["flight_hours"] = round(hours + random.uniform(0, 0.5), 1)
        self._move_drone(inventory)
        if inventory.get("link_type") != "wired-lan" and random.random() < 0.15:
            inventory["link_status"] = "degraded"
        else:
            inventory["link_status"] = "nominal"

    def _update_ugv_system_telemetry(self, inventory: Dict[str, Any]) -> None:
        """UGV-level status (non-realtime): odometer and link class."""
        inventory["odometer_km"] = inventory.get("odometer_km", 0) + random.randint(
            0, 10
        )
        self._move_ugv(inventory)
        if inventory.get("comms_profile") != "mesh" and random.random() < 0.1:
            inventory["link_status"] = "degraded"
        else:
            inventory["link_status"] = "nominal"

    def _update_satellite_telemetry(self, inventory: Dict[str, Any]) -> None:
        """Satellites move fast: recompute the sub-satellite point each poll."""
        self._update_satellite_position(inventory)

    # Position models (see positioning.py)

    def _update_satellite_position(self, inventory: Dict[str, Any]) -> None:
        lat, lon = orbit_position(inventory, time.time())
        inventory["geo-lat"] = f"{lat:.4f}"
        inventory["geo-lon"] = f"{lon:.4f}"
        inventory["geo-alt-m"] = int(float(inventory["orbit_altitude_km"]) * 1000)

    def _assign_operating_area(self, inventory: Dict[str, Any]) -> None:
        """Base the device at a test range instead of a city (config
        ``operating_areas`` restricts which ranges)."""
        inventory.update(
            random_operating_area_location(
                self.config.extra_config.get("operating_areas")
            )
        )

    def _ensure_home_base(self, inventory: Dict[str, Any]) -> None:
        """Backfill a home base for devices persisted before positions existed."""
        if "home_base_lat" not in inventory:
            self._assign_operating_area(inventory)

    @staticmethod
    def _park(inventory: Dict[str, Any], flying: bool) -> None:
        """Stop the vehicle: drones land (altitude 0), UGVs park."""
        if flying:
            inventory["flight_state"] = "on-ground"
            inventory["geo-alt-m"] = 0
        else:
            inventory["drive_state"] = "parked"
        inventory["ground_speed_kmh"] = 0.0

    def _step(
        self, inventory: Dict[str, Any], max_step_km: float, max_radius_km: float
    ) -> None:
        """Move one random step around the home base; report speed/heading."""
        lat, lon, moved_km, heading = drift_position(
            float(inventory["geo-lat"]),
            float(inventory["geo-lon"]),
            float(inventory["home_base_lat"]),
            float(inventory["home_base_lon"]),
            max_step_km,
            max_radius_km,
        )
        inventory["geo-lat"] = f"{lat:.5f}"
        inventory["geo-lon"] = f"{lon:.5f}"
        inventory["heading_deg"] = round(heading)
        hours = float(inventory.get("poll_interval_seconds", 30)) / 3600
        inventory["ground_speed_kmh"] = round(moved_km / hours, 1) if hours else 0.0

    def _move_drone(self, inventory: Dict[str, Any]) -> None:
        """Take off / fly / land around the home base between check-ins.

        A drone applying an update stays on the ground (OTA happens parked,
        never mid-flight). Config: ``max_step_km`` (per poll, default 0.6 ≈
        72 km/h at 30 s polls) and ``max_radius_km`` (default 15).
        """
        self._ensure_home_base(inventory)
        extra = self.config.extra_config
        airborne = inventory.get("flight_state") == "airborne"
        if inventory.get("mission_status") == "updating":
            airborne = False
        elif airborne:
            airborne = random.random() >= 0.2  # 20% chance to land
        else:
            airborne = random.random() < 0.3  # 30% chance to take off

        if not airborne:
            self._park(inventory, flying=True)
            return
        self._step(
            inventory,
            extra.get("max_step_km", 0.6),
            extra.get("max_radius_km", 15.0),
        )
        altitude = float(inventory.get("geo-alt-m", 0)) or random.uniform(80, 400)
        altitude += random.uniform(-60, 60)
        inventory["geo-alt-m"] = int(min(1200, max(30, altitude)))
        inventory["flight_state"] = "airborne"

    def _move_ugv(self, inventory: Dict[str, Any]) -> None:
        """Drive around the home base, parked now and then (and while updating).

        Config: ``max_step_km`` (default 0.25 ≈ 30 km/h at 30 s polls) and
        ``max_radius_km`` (default 5).
        """
        self._ensure_home_base(inventory)
        if inventory.get("mission_status") == "updating" or random.random() < 0.3:
            self._park(inventory, flying=False)
            return
        extra = self.config.extra_config
        self._step(
            inventory,
            extra.get("max_step_km", 0.25),
            extra.get("max_radius_km", 5.0),
        )
        inventory["drive_state"] = "driving"

    # System tier: components

    def generate_components(self, index: int) -> Dict[str, Dict[str, Any]]:
        """Instantiate the components of one system from config.

        Each entry in config.components describes a component type:
        component_type, id_format (placeholders {site_id}, {tail} as an
        alias, {n}), count and initial_version, plus optional static attrs.
        """
        site_id = self._site_token(index)
        components: Dict[str, Dict[str, Any]] = {}
        # Exactly one component is the "system component" (the host running
        # the orchestrator, rootfs-image interface). Orchestrator >= 1.0.0
        # reports it in inventory and the GA server requires it; defaults to
        # the first component spec when none is marked in the config.
        specs = self.config.components
        has_marked = any(s.get("system_component") for s in specs)
        for i, spec in enumerate(specs):
            count = spec.get("count", 1)
            is_system = spec.get("system_component", i == 0 and not has_marked)
            for n in range(1, count + 1):
                comp_id = spec.get("id_format", "C-{site_id}-{n}").format(
                    site_id=site_id, tail=site_id, n=n
                )
                components[comp_id] = {
                    "component_type": spec.get("component_type", "component"),
                    "version": spec.get("initial_version", "v1"),
                    **spec.get("attrs", {}),
                }
                if is_system and n == 1:
                    components[comp_id]["system_component"] = "true"
        return components

    def update_component_telemetry(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        """Update per-component status attributes (called on each poll).

        Non-realtime by design (Mender inventory is not a telemetry channel):
        values model slowly-changing aggregates (e.g. the last hourly reading
        a sensor reported), set once and drifted occasionally, plus a health
        status per component.
        """
        updaters = {
            "grid_site": self._update_grid_site_components,
            "ev_vehicle": self._update_ev_vehicle_components,
            "charging_hub": self._update_charging_hub_components,
            "uas_system": self._update_uas_system_components,
            "ugv_system": self._update_ugv_system_components,
            "satellite": self._update_satellite_components,
        }
        updater = updaters.get(self.profile_key)
        if updater:
            updater(components_data)

    def _update_grid_site_components(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        for comp in components_data.values():
            if comp.get("component_type") != "line-sensor":
                continue
            if "conductor_temp_c" not in comp:
                comp["conductor_temp_c"] = round(random.uniform(25.0, 85.0), 1)
                comp["sag_m"] = round(random.uniform(6.0, 11.0), 2)
                comp["sensor_status"] = "ok"
                continue
            # Hourly aggregates drift a little between check-ins
            if random.random() < 0.15:
                temp = comp["conductor_temp_c"] + random.uniform(-3.0, 3.0)
                comp["conductor_temp_c"] = round(max(15.0, min(95.0, temp)), 1)
                sag = comp["sag_m"] + random.uniform(-0.2, 0.2)
                comp["sag_m"] = round(max(5.0, min(12.0, sag)), 2)
            if random.random() < 0.02:
                comp["sensor_status"] = random.choice(["ok", "ok", "needs-calibration"])

    def _update_ev_vehicle_components(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        for comp in components_data.values():
            ctype = comp.get("component_type")
            if ctype == "bms":
                if "cell_delta_mv" not in comp:
                    comp["cell_delta_mv"] = random.randint(5, 25)
                    comp["bms_status"] = "balanced"
                elif random.random() < 0.05:
                    comp["cell_delta_mv"] = max(
                        3, comp["cell_delta_mv"] + random.randint(-3, 3)
                    )
            elif ctype == "inverter":
                if "thermal_derate_events" not in comp:
                    comp["thermal_derate_events"] = 0
                elif random.random() < 0.03:
                    comp["thermal_derate_events"] += 1

    def _update_charging_hub_components(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        for comp in components_data.values():
            if comp.get("component_type") != "charge-point":
                continue
            if "sessions_total" not in comp:
                comp["sessions_total"] = random.randint(0, 8000)
                comp["connector_status"] = "available"
                continue
            # A couple of charging sessions between check-ins at most
            if random.random() < 0.3:
                comp["sessions_total"] += 1
            if random.random() < 0.1:
                comp["connector_status"] = random.choice(
                    ["available", "charging", "available", "faulted"]
                )

    def _update_uas_system_components(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        """Per-component status for drones: payload health, battery cycles."""
        for comp_id, comp in components_data.items():
            self._ensure_serial(comp_id, comp)
            ctype = comp.get("component_type", "")
            if ctype.endswith("-payload"):
                if "payload_status" not in comp:
                    comp["payload_status"] = "ok"
                elif random.random() < 0.02:
                    comp["payload_status"] = random.choice(
                        ["ok", "ok", "needs-calibration"]
                    )
            elif ctype == "battery-mgmt":
                if "cycle_count" not in comp:
                    comp["cycle_count"] = random.randint(20, 400)
                elif random.random() < 0.2:
                    comp["cycle_count"] += 1

    def _update_ugv_system_components(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        """Per-component status for UGV kits: link quality, calibration."""
        for comp_id, comp in components_data.items():
            self._ensure_serial(comp_id, comp)
            ctype = comp.get("component_type", "")
            if ctype in ("comms-module", "mesh-radio"):
                if "link_quality" not in comp:
                    comp["link_quality"] = "nominal"
                elif random.random() < 0.1:
                    comp["link_quality"] = random.choice(
                        ["nominal", "nominal", "degraded"]
                    )
            elif ctype in ("lidar", "radar-4d", "eo-ir"):
                if "calibration_status" not in comp:
                    comp["calibration_status"] = "ok"
                elif random.random() < 0.02:
                    comp["calibration_status"] = random.choice(
                        ["ok", "ok", "needs-calibration"]
                    )

    def _update_satellite_components(
        self, components_data: Dict[str, Dict[str, Any]]
    ) -> None:
        """Per-component status for satellites: battery charge, ADCS mode."""
        for comp_id, comp in components_data.items():
            self._ensure_serial(comp_id, comp)
            ctype = comp.get("component_type", "")
            if ctype == "eps":
                if "battery_soc_pct" not in comp:
                    comp["battery_soc_pct"] = random.randint(70, 100)
                else:
                    soc = comp["battery_soc_pct"] + random.randint(-5, 5)
                    comp["battery_soc_pct"] = max(35, min(100, soc))
            elif ctype == "adcs":
                if "adcs_mode" not in comp or random.random() < 0.1:
                    comp["adcs_mode"] = random.choice(
                        ["nadir-pointing", "sun-pointing", "target-tracking"]
                    )

    @staticmethod
    def _ensure_serial(comp_id: str, comp: Dict[str, Any]) -> None:
        """Assign a stable per-component serial number once."""
        if "serial_number" not in comp:
            comp["serial_number"] = f"SN-{comp_id}-{random.randint(1000, 9999)}"

    def _site_token(self, index: int) -> str:
        """Per-system site token used by identities and component ids."""
        start = self.config.extra_config.get("site_number_start", 1)
        default_width = 4 if self.profile_key == "grid_site" else 3
        width = self.config.extra_config.get("site_token_width", default_width)
        return f"{start + index:0{width}d}"

    # Helpers

    def _generate_mac(self) -> str:
        """Generate random MAC address."""
        return ":".join([f"{random.randint(0, 255):02X}" for _ in range(6)])

    def get_success_probability(self) -> float:
        """Get success probability for updates based on industry."""
        # Medical devices should have higher success rate (more stable)
        if self.name == "medical":
            return 0.95
        # Industrial devices may have more failures due to harsh environments
        if self.name == "industrial_iot":
            return 0.75
        # EV chargers in outdoor/public locations are prone to connectivity issues
        if self.name == "ev_charging":
            return 0.78
        # Off-highway machines (mines, farms, remote job sites) often have
        # poor connectivity
        if self.name == "off_highway":
            return 0.72
        # Default
        return 0.80
