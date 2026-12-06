from pydantic import BaseModel, Field

from nika.generator.fault.injector_host import FaultInjectorHost
from nika.net_env.net_env_pool import get_net_env_instance
from nika.orchestrator.problems.problem_base import ProblemMeta, RootCauseCategory, TaskDescription, TaskLevel, build_verify_result
from nika.orchestrator.tasks.detection import DetectionTask
from nika.orchestrator.tasks.localization import LocalizationTask
from nika.orchestrator.tasks.rca import RCATask
from nika.service.kathara import KatharaBaseAPI
from nika.utils.logger import system_logger

# ==========================================
# Pair 6 — no handshake, endpoint silent.
# Copied from documents/handtests/pair-6/.
#
# Both halves end by removing and re-adding the client's peer on the server, as the
# hand tests did. That clears any endpoint the server learned for the client; no
# `wg set` option removes a learned endpoint.
# ==========================================

SYMPTOM_DESC = "Some hosts cannot reach services over the VPN."


def _reset_client_peer_on_server(kathara_api: KatharaBaseAPI, vpn_server: str, client_key: str, allowed_ips: str):
    kathara_api.exec_cmd(vpn_server, f"wg set wg0 peer {client_key} remove")
    kathara_api.exec_cmd(vpn_server, f"wg set wg0 peer {client_key} allowed-ips {allowed_ips}")


# ------------------------------------------
# 6a (overlay): pc1's wg config points at the wrong server endpoint.
# ------------------------------------------


class VPNClientWrongEndpointParams(BaseModel):
    """Parameters for pointing a client's server peer at a wrong endpoint."""

    client_host: str = Field(default="pc1", description="VPN client whose server endpoint is changed.")
    vpn_server: str = Field(default="vpn_server_1", description="VPN server the client peers with.")
    wrong_endpoint: str = Field(default="20.0.0.5:51820", description="Wrong endpoint set on the client.")
    correct_endpoint: str = Field(default="20.0.0.2:51820", description="Correct endpoint, used on recovery.")
    client_allowed_ips: str = Field(default="172.16.1.11/32", description="Client's allowed-ips on the server.")


class VPNClientWrongEndpointBase:
    root_cause_category: RootCauseCategory = RootCauseCategory.MISCONFIGURATION
    root_cause_name: str = "vpn_client_wrong_endpoint"
    TAGS: str = ["vpn"]

    Params = VPNClientWrongEndpointParams

    symptom_desc = SYMPTOM_DESC

    def __init__(self, scenario_name: str | None, **kwargs):
        super().__init__()
        self.logger = system_logger
        self.net_env = get_net_env_instance(scenario_name, **kwargs)
        self.kathara_api = KatharaBaseAPI(lab_name=self.net_env.lab.name)
        self.faulty_devices = [VPNClientWrongEndpointParams().client_host]

    def _pubkey(self, host: str) -> str:
        return self.kathara_api.exec_cmd(host, "wg show wg0 public-key").strip()

    def inject_fault(self, params: VPNClientWrongEndpointParams | None = None):
        if params is None:
            params = VPNClientWrongEndpointParams()
        server_key = self._pubkey(params.vpn_server)
        client_key = self._pubkey(params.client_host)
        self.kathara_api.exec_cmd(
            params.client_host,
            f"wg set wg0 peer {server_key} endpoint {params.wrong_endpoint}",
        )
        _reset_client_peer_on_server(self.kathara_api, params.vpn_server, client_key, params.client_allowed_ips)
        self.logger.info(f"Set {params.client_host}'s server endpoint to {params.wrong_endpoint}.")

    def verify_fault(self, params: VPNClientWrongEndpointParams | None = None) -> dict:
        """Verify the client's server peer endpoint is the wrong endpoint."""
        if params is None:
            params = VPNClientWrongEndpointParams()
        server_key = self._pubkey(params.vpn_server)
        endpoints = self.kathara_api.exec_cmd(params.client_host, "wg show wg0 endpoints").strip()
        server_endpoint = None
        for line in endpoints.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] == server_key:
                server_endpoint = parts[1]
        return build_verify_result(
            root_cause_name=self.root_cause_name,
            faulty_devices=self.faulty_devices,
            verified=server_endpoint == params.wrong_endpoint,
            details={
                "client_host": params.client_host,
                "server_pubkey": server_key,
                "server_endpoint_on_client": server_endpoint,
                "expected_endpoint": params.wrong_endpoint,
                "client_endpoints": endpoints,
            },
        )

    def recover_fault(self, params: VPNClientWrongEndpointParams | None = None):
        if params is None:
            params = VPNClientWrongEndpointParams()
        server_key = self._pubkey(params.vpn_server)
        self.kathara_api.exec_cmd(
            params.client_host,
            f"wg set wg0 peer {server_key} endpoint {params.correct_endpoint}",
        )
        self.logger.info(f"Restored {params.client_host}'s server endpoint to {params.correct_endpoint}.")


class VPNClientWrongEndpointDetection(VPNClientWrongEndpointBase, DetectionTask):
    META = ProblemMeta(
        root_cause_category=VPNClientWrongEndpointBase.root_cause_category,
        root_cause_name=VPNClientWrongEndpointBase.root_cause_name,
        task_level=TaskLevel.DETECTION,
        description=TaskDescription.DETECTION,
    )


class VPNClientWrongEndpointLocalization(VPNClientWrongEndpointBase, LocalizationTask):
    META = ProblemMeta(
        root_cause_category=VPNClientWrongEndpointBase.root_cause_category,
        root_cause_name=VPNClientWrongEndpointBase.root_cause_name,
        task_level=TaskLevel.LOCALIZATION,
        description=TaskDescription.LOCALIZATION,
    )


class VPNClientWrongEndpointRCA(VPNClientWrongEndpointBase, RCATask):
    META = ProblemMeta(
        root_cause_category=VPNClientWrongEndpointBase.root_cause_category,
        root_cause_name=VPNClientWrongEndpointBase.root_cause_name,
        task_level=TaskLevel.RCA,
        description=TaskDescription.RCA,
    )


# ------------------------------------------
# 6b (underlay): vpn_server_1's public interface moved to a different IP.
# ------------------------------------------


class VPNServerPublicIPChangedParams(BaseModel):
    """Parameters for moving the VPN server's public interface to a different IP."""

    vpn_server: str = Field(default="vpn_server_1", description="VPN server whose public IP is changed.")
    client_host: str = Field(default="pc1", description="VPN client whose peer is reset on the server.")
    intf_name: str = Field(default="eth0", description="Server's public interface.")
    old_ip: str = Field(default="20.0.0.2/24", description="Server's correct public IP.")
    new_ip: str = Field(default="20.0.0.5/24", description="Wrong public IP set on the server.")
    gateway: str = Field(default="20.0.0.1", description="Default gateway, re-added after the address change.")
    client_allowed_ips: str = Field(default="172.16.1.11/32", description="Client's allowed-ips on the server.")


class VPNServerPublicIPChangedBase:
    root_cause_category: RootCauseCategory = RootCauseCategory.MISCONFIGURATION
    root_cause_name: str = "vpn_server_public_ip_changed"
    TAGS: str = ["vpn"]

    Params = VPNServerPublicIPChangedParams

    symptom_desc = SYMPTOM_DESC

    def __init__(self, scenario_name: str | None, **kwargs):
        super().__init__()
        self.logger = system_logger
        self.net_env = get_net_env_instance(scenario_name, **kwargs)
        self.kathara_api = KatharaBaseAPI(lab_name=self.net_env.lab.name)
        self.injector = FaultInjectorHost(lab_name=self.net_env.lab.name)
        self.faulty_devices = [VPNServerPublicIPChangedParams().vpn_server]

    def inject_fault(self, params: VPNServerPublicIPChangedParams | None = None):
        if params is None:
            params = VPNServerPublicIPChangedParams()
        client_key = self.kathara_api.exec_cmd(params.client_host, "wg show wg0 public-key").strip()
        # Deleting the primary address also drops the default route, so inject_ip_change re-adds it.
        self.injector.inject_ip_change(
            host_name=params.vpn_server,
            old_ip=params.old_ip,
            new_ip=params.new_ip,
            intf_name=params.intf_name,
            new_gateway=params.gateway,
        )
        _reset_client_peer_on_server(self.kathara_api, params.vpn_server, client_key, params.client_allowed_ips)
        self.logger.info(f"Moved {params.vpn_server}:{params.intf_name} from {params.old_ip} to {params.new_ip}.")

    def verify_fault(self, params: VPNServerPublicIPChangedParams | None = None) -> dict:
        """Verify the interface holds new_ip and not old_ip, and the default route is via the gateway."""
        if params is None:
            params = VPNServerPublicIPChangedParams()
        addrs = self.kathara_api.exec_cmd(params.vpn_server, f"ip -4 -o addr show dev {params.intf_name}").strip()
        default_route = self.kathara_api.exec_cmd(params.vpn_server, "ip route show default").strip()
        has_new = f"inet {params.new_ip} " in addrs
        has_old = f"inet {params.old_ip} " in addrs
        route_ok = f"default via {params.gateway} " in f"{default_route} "
        return build_verify_result(
            root_cause_name=self.root_cause_name,
            faulty_devices=self.faulty_devices,
            verified=has_new and not has_old and route_ok,
            details={
                "vpn_server": params.vpn_server,
                "intf_addrs": addrs,
                "default_route": default_route,
                "has_new_ip": has_new,
                "has_old_ip": has_old,
                "default_via_gateway": route_ok,
            },
        )

    def recover_fault(self, params: VPNServerPublicIPChangedParams | None = None):
        if params is None:
            params = VPNServerPublicIPChangedParams()
        self.injector.recover_ip_change(
            host_name=params.vpn_server,
            old_ip=params.old_ip,
            new_ip=params.new_ip,
            intf_name=params.intf_name,
            old_gateway=params.gateway,
        )
        self.logger.info(f"Moved {params.vpn_server}:{params.intf_name} back to {params.old_ip}.")


class VPNServerPublicIPChangedDetection(VPNServerPublicIPChangedBase, DetectionTask):
    META = ProblemMeta(
        root_cause_category=VPNServerPublicIPChangedBase.root_cause_category,
        root_cause_name=VPNServerPublicIPChangedBase.root_cause_name,
        task_level=TaskLevel.DETECTION,
        description=TaskDescription.DETECTION,
    )


class VPNServerPublicIPChangedLocalization(VPNServerPublicIPChangedBase, LocalizationTask):
    META = ProblemMeta(
        root_cause_category=VPNServerPublicIPChangedBase.root_cause_category,
        root_cause_name=VPNServerPublicIPChangedBase.root_cause_name,
        task_level=TaskLevel.LOCALIZATION,
        description=TaskDescription.LOCALIZATION,
    )


class VPNServerPublicIPChangedRCA(VPNServerPublicIPChangedBase, RCATask):
    META = ProblemMeta(
        root_cause_category=VPNServerPublicIPChangedBase.root_cause_category,
        root_cause_name=VPNServerPublicIPChangedBase.root_cause_name,
        task_level=TaskLevel.RCA,
        description=TaskDescription.RCA,
    )
