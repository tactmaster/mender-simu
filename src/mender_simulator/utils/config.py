"""Configuration loading and validation utilities."""

import copy
import json
import yaml
import logging
from pathlib import Path
from typing import Dict, Any
from dataclasses import dataclass, field

MENDER_CONF_PATH = "/etc/mender/mender.conf"

logger = logging.getLogger(__name__)


@dataclass
class ServerConfig:
    """Server configuration."""

    url: str
    tenant_token: str
    poll_interval: int = 30
    personal_access_token: str = ""


@dataclass
class SimulatorConfig:
    """Simulator settings."""

    success_rate: float = 0.8
    log_file: str = "simulator.log"
    log_level: str = "INFO"
    database_path: str = "devices.db"
    num_threads: int = 4
    connection_limit: int = 25
    # Deterministic failures for live demos (System tier): each entry is
    # {device_id, component_type, times=1, artifact_name=""}; see
    # docs/demo-atec-plan.md §4.3.
    fault_injection: list = field(default_factory=list)


VALID_TIERS = ("standard", "system", "micro")


@dataclass
class IndustryConfig:
    """Industry profile configuration."""

    name: str
    enabled: bool
    count: int
    bandwidth_kbps: int
    id_prefix: str
    id_format: str
    inventory: Dict[str, Any]
    preauth: bool = True
    tier: str = "standard"
    system_type: str = ""
    components: list = field(default_factory=list)
    # Code profile to use (identity, static attrs, telemetry). Defaults to
    # the industry name; lets several industries share one profile (e.g.
    # the three drone types of the ATEC demo all use "uas_system").
    profile: str = ""
    extra_config: Dict[str, Any] = field(default_factory=dict)

    @property
    def profile_key(self) -> str:
        """Name of the code profile that drives this industry."""
        return self.profile or self.name


@dataclass
class Config:
    """Main configuration container."""

    server: ServerConfig
    simulator: SimulatorConfig
    industries: Dict[str, IndustryConfig]
    error_messages: list


def load_config(config_path: str = "config/config.yaml") -> Config:
    """
    Load and validate configuration from YAML file.

    Args:
        config_path: Path to configuration file

    Returns:
        Validated Config object

    Raises:
        FileNotFoundError: If config file doesn't exist
        ValueError: If config is invalid
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(path, "r") as f:
        raw_config = yaml.safe_load(f)

    # Parse server config, falling back to /etc/mender/mender.conf
    server_data = raw_config.get("server", {})
    mender_conf = _load_mender_conf()
    server = ServerConfig(
        url=server_data.get("url")
        or mender_conf.get("ServerURL", "https://hosted.mender.io"),
        tenant_token=server_data.get("tenant_token")
        or mender_conf.get("TenantToken", ""),
        poll_interval=server_data.get("poll_interval", 30),
        personal_access_token=server_data.get("personal_access_token", ""),
    )

    # Parse simulator config
    sim_data = raw_config.get("simulator", {})
    simulator = SimulatorConfig(
        success_rate=sim_data.get("success_rate", 0.8),
        log_file=sim_data.get("log_file", "simulator.log"),
        log_level=sim_data.get("log_level", "INFO"),
        database_path=sim_data.get("database_path", "devices.db"),
        num_threads=sim_data.get("num_threads", 4),
        connection_limit=sim_data.get("connection_limit", 25),
        fault_injection=sim_data.get("fault_injection") or [],
    )

    # Parse industry profiles
    industries = {}
    for name, data in raw_config.get("industries", {}).items():
        # Extract known fields
        known_fields = {
            "enabled",
            "preauth",
            "count",
            "bandwidth_kbps",
            "id_prefix",
            "id_format",
            "inventory",
            "tier",
            "system_type",
            "components",
            "profile",
        }
        extra = {k: v for k, v in data.items() if k not in known_fields}

        industries[name] = IndustryConfig(
            name=name,
            enabled=data.get("enabled", False),
            count=data.get("count", 10),
            bandwidth_kbps=data.get("bandwidth_kbps", 500),
            id_prefix=data.get("id_prefix", "DEV"),
            id_format=data.get("id_format", "DEV-{serial}"),
            # Deep copies: YAML aliases (e.g. the orbiters reusing the
            # satellite's components) must not share mutable objects
            inventory=copy.deepcopy(data.get("inventory", {})),
            preauth=data.get("preauth", True),
            tier=data.get("tier", "standard"),
            system_type=data.get("system_type", ""),
            components=copy.deepcopy(data.get("components", [])),
            profile=data.get("profile", ""),
            extra_config=extra,
        )

    # Error messages
    error_messages = raw_config.get("error_messages", ["Unknown error during update"])

    config = Config(
        server=server,
        simulator=simulator,
        industries=industries,
        error_messages=error_messages,
    )

    _validate_config(config)
    logger.info(f"Configuration loaded from {config_path}")

    return config


def _load_mender_conf() -> Dict[str, Any]:
    """Load fallback values from /etc/mender/mender.conf if it exists."""
    path = Path(MENDER_CONF_PATH)
    if not path.exists():
        return {}
    try:
        with open(path, "r") as f:
            data = json.load(f)
        logger.info(f"Loaded fallback config from {MENDER_CONF_PATH}")
        return data
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"Failed to read {MENDER_CONF_PATH}: {e}")
        return {}


def _validate_config(config: Config) -> None:
    """Validate configuration values."""
    if not config.server.url:
        raise ValueError("Server URL is required")

    if (
        not config.server.tenant_token
        or config.server.tenant_token == "YOUR_TENANT_TOKEN_HERE"
    ):
        logger.warning("Tenant token not configured - authentication will fail")

    if not config.server.personal_access_token:
        logger.warning(
            "personal_access_token not configured - device preauthorization "
            "is disabled. New devices will require manual acceptance in the "
            "Mender UI."
        )

    if config.server.poll_interval < 5:
        raise ValueError("Poll interval must be at least 5 seconds")

    if not 0 <= config.simulator.success_rate <= 1:
        raise ValueError("Success rate must be between 0 and 1")

    _validate_fault_injection(config.simulator.fault_injection)

    for industry in config.industries.values():
        if industry.tier not in VALID_TIERS:
            raise ValueError(
                f"Industry '{industry.name}': invalid tier '{industry.tier}' "
                f"(valid: {', '.join(VALID_TIERS)})"
            )
        if industry.tier == "system" and not industry.system_type:
            raise ValueError(
                f"Industry '{industry.name}': tier 'system' requires system_type"
            )
        if industry.tier == "system":
            if not industry.components:
                raise ValueError(
                    f"Industry '{industry.name}': tier 'system' requires at "
                    "least one component"
                )
            marked = sum(1 for c in industry.components if c.get("system_component"))
            if marked > 1:
                raise ValueError(
                    f"Industry '{industry.name}': at most one component may be "
                    "system_component (orchestrator >= 1.0.0 requires exactly "
                    "one rootfs-image component per topology)"
                )
            # count > 1 without {n} in id_format produces colliding component
            # ids that silently overwrite each other — require the placeholder.
            for c in industry.components:
                if c.get("count", 1) > 1 and "{n}" not in c.get("id_format", ""):
                    raise ValueError(
                        f"Industry '{industry.name}': component "
                        f"'{c.get('component_type')}' has count > 1 but its "
                        "id_format has no '{n}' placeholder (ids would collide)"
                    )
            # Without an explicit mark the first component is the default
            # system component — unless it explicitly opts out, which would
            # leave the topology without one (the GA server rejects that
            # inventory with a 500).
            if marked == 0 and industry.components[0].get("system_component") is False:
                raise ValueError(
                    f"Industry '{industry.name}': exactly one component must "
                    "be the system_component"
                )

    enabled_industries = [i for i in config.industries.values() if i.enabled]
    if not enabled_industries:
        logger.warning("No industries are enabled")


def _validate_fault_injection(entries: list) -> None:
    """Validate the simulator.fault_injection list (System tier demos)."""
    if not isinstance(entries, list):
        raise ValueError("simulator.fault_injection must be a list")
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"fault_injection[{i}]: each entry must be a mapping")
        if not entry.get("device_id"):
            raise ValueError(f"fault_injection[{i}]: device_id is required")
        if not entry.get("component_type"):
            raise ValueError(f"fault_injection[{i}]: component_type is required")
        times = entry.get("times", 1)
        if not isinstance(times, int) or isinstance(times, bool) or times < 1:
            raise ValueError(
                f"fault_injection[{i}]: times must be an integer >= 1 "
                f"(got {times!r})"
            )


def get_enabled_industries(config: Config) -> Dict[str, IndustryConfig]:
    """Get only enabled industry profiles."""
    return {
        name: industry
        for name, industry in config.industries.items()
        if industry.enabled
    }
