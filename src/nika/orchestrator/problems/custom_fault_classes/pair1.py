import time

from pydantic import BaseModel, Field

from nika.net_env.net_env_pool import get_net_env_instance
from nika.orchestrator.problems.problem_base import ProblemMeta, RootCauseCategory, TaskDescription, TaskLevel, build_verify_result
from nika.orchestrator.tasks.detection import DetectionTask
from nika.orchestrator.tasks.localization import LocalizationTask
from nika.orchestrator.tasks.rca import RCATask
from nika.service.kathara import KatharaBaseAPI
from nika.utils.logger import system_logger

# ==========================================
# Pair 1 — tunnel dead, no handshake.
# Copied from documents/handtests/pair-1/.
# ==========================================

SYMPTOM_DESC = "Some hosts cannot reach services over the VPN."


# ------------------------------------------
# 1a (overlay): pc1's peer removed from vpn_server_1's wg0.
# ------------------------------------------


class VPNServerPeerRemovedParams(BaseModel):
    """Parameters for removing a client's peer from the VPN server's wg0."""

    client_host: str = Field(default="pc1", description="VPN client whose peer is removed on the server.")
    vpn_server: str = Field(default="vpn_server_1", description="VPN server holding the peer.")
    client_allowed_ips: str = Field(default="172.16.1.11/32", description="Client's allowed-ips, used on recovery.")
    restore_endpoint: str = Field(
        default="10.0.0.2:51803",
        description="Endpoint used on recovery (as typed in the hand test; WireGuard roams it on pc1's next handshake).",
    )


class VPNServerPeerRemovedBase:
    root_cause_category: RootCauseCategory = RootCauseCategory.MISCONFIGURATION
    root_cause_name: str = "vpn_server_peer_removed"
    TAGS: str = ["vpn"]

    Params = VPNServerPeerRemovedParams

    symptom_desc = SYMPTOM_DESC

    def __init__(self, scenario_name: str | None, **kwargs):
        super().__init__()
        self.logger = system_logger
        self.net_env = get_net_env_instance(scenario_name, **kwargs)
        self.kathara_api = KatharaBaseAPI(lab_name=self.net_env.lab.name)
        self.faulty_devices = [VPNServerPeerRemovedParams().vpn_server]

    def _client_pubkey(self, client_host: str) -> str:
        return self.kathara_api.exec_cmd(client_host, "wg show wg0 public-key").strip()

    def inject_fault(self, params: VPNServerPeerRemovedParams | None = None):
        if params is None:
            params = VPNServerPeerRemovedParams()
        client_key = self._client_pubkey(params.client_host)
        self.kathara_api.exec_cmd(params.vpn_server, f"wg set wg0 peer {client_key} remove")
        self.logger.info(f"Removed peer {params.client_host} ({client_key}) from {params.vpn_server} wg0.")

    def verify_fault(self, params: VPNServerPeerRemovedParams | None = None) -> dict:
        """Verify the client's public key is not among the server's wg0 peers."""
        if params is None:
            params = VPNServerPeerRemovedParams()
        client_key = self._client_pubkey(params.client_host)
        server_peers = self.kathara_api.exec_cmd(params.vpn_server, "wg show wg0 peers").strip()
        verified = bool(client_key) and client_key not in server_peers.split()
        return build_verify_result(
            root_cause_name=self.root_cause_name,
            faulty_devices=self.faulty_devices,
            verified=verified,
            details={
                "vpn_server": params.vpn_server,
                "client_host": params.client_host,
                "client_pubkey": client_key,
                "server_peers": server_peers,
            },
        )

    def recover_fault(self, params: VPNServerPeerRemovedParams | None = None):
        if params is None:
            params = VPNServerPeerRemovedParams()
        client_key = self._client_pubkey(params.client_host)
        self.kathara_api.exec_cmd(
            params.vpn_server,
            f"wg set wg0 peer {client_key} allowed-ips {params.client_allowed_ips} endpoint {params.restore_endpoint}",
        )
        self.logger.info(f"Re-added peer {params.client_host} ({client_key}) on {params.vpn_server} wg0.")


class VPNServerPeerRemovedDetection(VPNServerPeerRemovedBase, DetectionTask):
    META = ProblemMeta(
        root_cause_category=VPNServerPeerRemovedBase.root_cause_category,
        root_cause_name=VPNServerPeerRemovedBase.root_cause_name,
        task_level=TaskLevel.DETECTION,
        description=TaskDescription.DETECTION,
    )


class VPNServerPeerRemovedLocalization(VPNServerPeerRemovedBase, LocalizationTask):
    META = ProblemMeta(
        root_cause_category=VPNServerPeerRemovedBase.root_cause_category,
        root_cause_name=VPNServerPeerRemovedBase.root_cause_name,
        task_level=TaskLevel.LOCALIZATION,
        description=TaskDescription.LOCALIZATION,
    )


class VPNServerPeerRemovedRCA(VPNServerPeerRemovedBase, RCATask):
    META = ProblemMeta(
        root_cause_category=VPNServerPeerRemovedBase.root_cause_category,
        root_cause_name=VPNServerPeerRemovedBase.root_cause_name,
        task_level=TaskLevel.RCA,
        description=TaskDescription.RCA,
    )


# ------------------------------------------
# 1b (underlay): external_router_1 stops advertising the server subnet in RIP.
# ------------------------------------------


class RIPMissingRouteAdvertisementParams(BaseModel):
    """Parameters for withdrawing a network statement from a router's RIP config."""

    router_name: str = Field(default="external_router_1", description="Router whose RIP network statement is removed.")
    network: str = Field(default="20.0.0.0/24", description="RIP network statement to remove.")
    observer_router: str = Field(default="gateway_router", description="Router whose route table must lose the network.")
    wait_seconds: int = Field(default=180, description="How long verify/recovery checks wait for RIP to converge.")
    poll_seconds: int = Field(default=10, description="Poll interval while waiting for RIP to converge.")


class RIPMissingRouteAdvertisementBase:
    root_cause_category: RootCauseCategory = RootCauseCategory.MISCONFIGURATION
    root_cause_name: str = "rip_missing_route_advertisement"
    TAGS: str = ["vpn"]

    Params = RIPMissingRouteAdvertisementParams

    symptom_desc = SYMPTOM_DESC

    def __init__(self, scenario_name: str | None, **kwargs):
        super().__init__()
        self.logger = system_logger
        self.net_env = get_net_env_instance(scenario_name, **kwargs)
        self.kathara_api = KatharaBaseAPI(lab_name=self.net_env.lab.name)
        self.faulty_devices = [RIPMissingRouteAdvertisementParams().router_name]

    def inject_fault(self, params: RIPMissingRouteAdvertisementParams | None = None):
        if params is None:
            params = RIPMissingRouteAdvertisementParams()
        self.kathara_api.exec_cmd(
            params.router_name,
            f"vtysh -c 'configure terminal' -c 'router rip' -c 'no network {params.network}'",
        )
        self.logger.info(f"Removed RIP network {params.network} on {params.router_name}.")

    def _network_in_running_config(self, params: RIPMissingRouteAdvertisementParams) -> tuple[bool, str]:
        running = self.kathara_api.exec_cmd(params.router_name, "vtysh -c 'show running-config'")
        present = any(line.strip() == f"network {params.network}" for line in running.splitlines())
        return present, running

    def _network_in_observer_routes(self, params: RIPMissingRouteAdvertisementParams) -> tuple[bool, str]:
        routes = self.kathara_api.exec_cmd(params.observer_router, "vtysh -c 'show ip route'")
        return params.network in routes, routes

    def verify_fault(self, params: RIPMissingRouteAdvertisementParams | None = None) -> dict:
        """Verify the network statement is gone and the observer router has dropped the route.

        RIP takes about 2-3 minutes to age the route out, so poll the observer's route table.
        """
        if params is None:
            params = RIPMissingRouteAdvertisementParams()
        in_config, running = self._network_in_running_config(params)

        start = time.monotonic()
        in_routes, routes = self._network_in_observer_routes(params)
        while in_routes and time.monotonic() - start < params.wait_seconds:
            time.sleep(params.poll_seconds)
            in_routes, routes = self._network_in_observer_routes(params)
        waited = round(time.monotonic() - start)

        return build_verify_result(
            root_cause_name=self.root_cause_name,
            faulty_devices=self.faulty_devices,
            verified=not in_config and not in_routes,
            details={
                "router": params.router_name,
                "network": params.network,
                "network_in_running_config": in_config,
                "observer_router": params.observer_router,
                "network_in_observer_routes": in_routes,
                "seconds_waited_for_route_drop": waited,
                "running_config": running.strip(),
                "observer_routes": routes.strip(),
            },
        )

    def recover_fault(self, params: RIPMissingRouteAdvertisementParams | None = None):
        if params is None:
            params = RIPMissingRouteAdvertisementParams()
        self.kathara_api.exec_cmd(
            params.router_name,
            f"vtysh -c 'configure terminal' -c 'router rip' -c 'network {params.network}'",
        )
        self.logger.info(f"Restored RIP network {params.network} on {params.router_name}.")


class RIPMissingRouteAdvertisementDetection(RIPMissingRouteAdvertisementBase, DetectionTask):
    META = ProblemMeta(
        root_cause_category=RIPMissingRouteAdvertisementBase.root_cause_category,
        root_cause_name=RIPMissingRouteAdvertisementBase.root_cause_name,
        task_level=TaskLevel.DETECTION,
        description=TaskDescription.DETECTION,
    )


class RIPMissingRouteAdvertisementLocalization(RIPMissingRouteAdvertisementBase, LocalizationTask):
    META = ProblemMeta(
        root_cause_category=RIPMissingRouteAdvertisementBase.root_cause_category,
        root_cause_name=RIPMissingRouteAdvertisementBase.root_cause_name,
        task_level=TaskLevel.LOCALIZATION,
        description=TaskDescription.LOCALIZATION,
    )


class RIPMissingRouteAdvertisementRCA(RIPMissingRouteAdvertisementBase, RCATask):
    META = ProblemMeta(
        root_cause_category=RIPMissingRouteAdvertisementBase.root_cause_category,
        root_cause_name=RIPMissingRouteAdvertisementBase.root_cause_name,
        task_level=TaskLevel.RCA,
        description=TaskDescription.RCA,
    )
