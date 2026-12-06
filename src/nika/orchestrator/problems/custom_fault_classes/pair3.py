from pydantic import BaseModel, Field

from nika.net_env.net_env_pool import get_net_env_instance
from nika.orchestrator.problems.problem_base import ProblemMeta, RootCauseCategory, TaskDescription, TaskLevel, build_verify_result
from nika.orchestrator.tasks.detection import DetectionTask
from nika.orchestrator.tasks.localization import LocalizationTask
from nika.orchestrator.tasks.rca import RCATask
from nika.service.kathara import KatharaBaseAPI
from nika.utils.logger import system_logger

# ==========================================
# Pair 3 — handshake sent, never answered.
# Copied from documents/handtests/pair-3/.
# ==========================================

SYMPTOM_DESC = "Some hosts cannot reach services over the VPN."


# ------------------------------------------
# 3a (overlay): vpn_server_1 holds a wrong public key for pc1's peer.
# ------------------------------------------


class VPNPeerKeyMismatchParams(BaseModel):
    """Parameters for replacing a client's peer key on the VPN server with a fake key."""

    client_host: str = Field(default="pc1", description="VPN client whose peer key is replaced on the server.")
    vpn_server: str = Field(default="vpn_server_1", description="VPN server holding the peer.")
    fake_key: str = Field(
        default="aVG5zRDhyQnRHjIsOJUQHkwystRcaFY3urjYySSUizY=",
        description="Wrong public key installed for the client (from documents/handtests/pair-3/pair-3a-fakekey.txt).",
    )
    client_allowed_ips: str = Field(default="172.16.1.11/32", description="Client's allowed-ips.")


class VPNPeerKeyMismatchBase:
    root_cause_category: RootCauseCategory = RootCauseCategory.MISCONFIGURATION
    root_cause_name: str = "vpn_peer_key_mismatch"
    TAGS: str = ["vpn"]

    Params = VPNPeerKeyMismatchParams

    symptom_desc = SYMPTOM_DESC

    def __init__(self, scenario_name: str | None, **kwargs):
        super().__init__()
        self.logger = system_logger
        self.net_env = get_net_env_instance(scenario_name, **kwargs)
        self.kathara_api = KatharaBaseAPI(lab_name=self.net_env.lab.name)
        self.faulty_devices = [VPNPeerKeyMismatchParams().vpn_server]

    def _client_pubkey(self, client_host: str) -> str:
        return self.kathara_api.exec_cmd(client_host, "wg show wg0 public-key").strip()

    def inject_fault(self, params: VPNPeerKeyMismatchParams | None = None):
        if params is None:
            params = VPNPeerKeyMismatchParams()
        client_key = self._client_pubkey(params.client_host)
        # A peer's key cannot be changed in place: remove the real peer, then add the fake one.
        self.kathara_api.exec_cmd(params.vpn_server, f"wg set wg0 peer {client_key} remove")
        self.kathara_api.exec_cmd(
            params.vpn_server,
            f"wg set wg0 peer {params.fake_key} allowed-ips {params.client_allowed_ips}",
        )
        self.logger.info(f"Replaced peer key of {params.client_host} on {params.vpn_server} with {params.fake_key}.")

    def verify_fault(self, params: VPNPeerKeyMismatchParams | None = None) -> dict:
        """Verify the fake key is among the server's peers and the client's real key is not."""
        if params is None:
            params = VPNPeerKeyMismatchParams()
        client_key = self._client_pubkey(params.client_host)
        server_peers = self.kathara_api.exec_cmd(params.vpn_server, "wg show wg0 peers").strip()
        peer_list = server_peers.split()
        fake_present = params.fake_key in peer_list
        real_absent = bool(client_key) and client_key not in peer_list
        return build_verify_result(
            root_cause_name=self.root_cause_name,
            faulty_devices=self.faulty_devices,
            verified=fake_present and real_absent,
            details={
                "vpn_server": params.vpn_server,
                "client_host": params.client_host,
                "client_pubkey": client_key,
                "fake_key": params.fake_key,
                "fake_key_present": fake_present,
                "client_pubkey_absent": real_absent,
                "server_peers": server_peers,
            },
        )

    def recover_fault(self, params: VPNPeerKeyMismatchParams | None = None):
        if params is None:
            params = VPNPeerKeyMismatchParams()
        client_key = self._client_pubkey(params.client_host)
        self.kathara_api.exec_cmd(params.vpn_server, f"wg set wg0 peer {params.fake_key} remove")
        self.kathara_api.exec_cmd(
            params.vpn_server,
            f"wg set wg0 peer {client_key} allowed-ips {params.client_allowed_ips}",
        )
        self.logger.info(f"Restored peer key of {params.client_host} on {params.vpn_server}.")


class VPNPeerKeyMismatchDetection(VPNPeerKeyMismatchBase, DetectionTask):
    META = ProblemMeta(
        root_cause_category=VPNPeerKeyMismatchBase.root_cause_category,
        root_cause_name=VPNPeerKeyMismatchBase.root_cause_name,
        task_level=TaskLevel.DETECTION,
        description=TaskDescription.DETECTION,
    )


class VPNPeerKeyMismatchLocalization(VPNPeerKeyMismatchBase, LocalizationTask):
    META = ProblemMeta(
        root_cause_category=VPNPeerKeyMismatchBase.root_cause_category,
        root_cause_name=VPNPeerKeyMismatchBase.root_cause_name,
        task_level=TaskLevel.LOCALIZATION,
        description=TaskDescription.LOCALIZATION,
    )


class VPNPeerKeyMismatchRCA(VPNPeerKeyMismatchBase, RCATask):
    META = ProblemMeta(
        root_cause_category=VPNPeerKeyMismatchBase.root_cause_category,
        root_cause_name=VPNPeerKeyMismatchBase.root_cause_name,
        task_level=TaskLevel.RCA,
        description=TaskDescription.RCA,
    )


# ------------------------------------------
# 3b (underlay): a transit router silently drops WireGuard's UDP port.
# ------------------------------------------


class VPNPortBlockedInTransitParams(BaseModel):
    """Parameters for dropping the VPN server's WireGuard UDP traffic on a transit router."""

    router_name: str = Field(default="gateway_router", description="Transit router that drops the traffic.")
    server_ip: str = Field(default="20.0.0.2", description="VPN server's public (underlay) IP.")
    wg_port: int = Field(default=51820, description="VPN server's WireGuard UDP port.")


class VPNPortBlockedInTransitBase:
    root_cause_category: RootCauseCategory = RootCauseCategory.MISCONFIGURATION
    root_cause_name: str = "vpn_port_blocked_in_transit"
    TAGS: str = ["vpn"]

    Params = VPNPortBlockedInTransitParams

    symptom_desc = SYMPTOM_DESC

    def __init__(self, scenario_name: str | None, **kwargs):
        super().__init__()
        self.logger = system_logger
        self.net_env = get_net_env_instance(scenario_name, **kwargs)
        self.kathara_api = KatharaBaseAPI(lab_name=self.net_env.lab.name)
        self.faulty_devices = [VPNPortBlockedInTransitParams().router_name]

    @staticmethod
    def _drop_rules(params: VPNPortBlockedInTransitParams) -> list[str]:
        # Both directions: one rule alone leaks return-path packets (see pair-3-process.txt).
        return [
            f"FORWARD -p udp -d {params.server_ip} --dport {params.wg_port} -j DROP",
            f"FORWARD -p udp -s {params.server_ip} --sport {params.wg_port} -j DROP",
        ]

    def inject_fault(self, params: VPNPortBlockedInTransitParams | None = None):
        if params is None:
            params = VPNPortBlockedInTransitParams()
        for rule in self._drop_rules(params):
            self.kathara_api.exec_cmd(params.router_name, f"iptables -A {rule}")
        self.logger.info(
            f"Dropping UDP {params.server_ip}:{params.wg_port} in both directions on {params.router_name}."
        )

    def verify_fault(self, params: VPNPortBlockedInTransitParams | None = None) -> dict:
        """Verify both DROP rules are present."""
        if params is None:
            params = VPNPortBlockedInTransitParams()
        checks = {}
        for rule in self._drop_rules(params):
            checks[f"-A {rule}"] = self.kathara_api.exec_cmd(
                params.router_name,
                f"iptables -C {rule} >/dev/null 2>&1 && echo present || echo absent",
            ).strip()
        iptables_output = self.kathara_api.exec_cmd(params.router_name, "iptables -S FORWARD").strip()
        return build_verify_result(
            root_cause_name=self.root_cause_name,
            faulty_devices=self.faulty_devices,
            verified=all(v == "present" for v in checks.values()),
            details={"router": params.router_name, "rule_checks": checks, "iptables_output": iptables_output},
        )

    def recover_fault(self, params: VPNPortBlockedInTransitParams | None = None):
        if params is None:
            params = VPNPortBlockedInTransitParams()
        for rule in self._drop_rules(params):
            self.kathara_api.exec_cmd(params.router_name, f"iptables -D {rule}")
        self.logger.info(f"Removed UDP {params.server_ip}:{params.wg_port} DROP rules on {params.router_name}.")


class VPNPortBlockedInTransitDetection(VPNPortBlockedInTransitBase, DetectionTask):
    META = ProblemMeta(
        root_cause_category=VPNPortBlockedInTransitBase.root_cause_category,
        root_cause_name=VPNPortBlockedInTransitBase.root_cause_name,
        task_level=TaskLevel.DETECTION,
        description=TaskDescription.DETECTION,
    )


class VPNPortBlockedInTransitLocalization(VPNPortBlockedInTransitBase, LocalizationTask):
    META = ProblemMeta(
        root_cause_category=VPNPortBlockedInTransitBase.root_cause_category,
        root_cause_name=VPNPortBlockedInTransitBase.root_cause_name,
        task_level=TaskLevel.LOCALIZATION,
        description=TaskDescription.LOCALIZATION,
    )


class VPNPortBlockedInTransitRCA(VPNPortBlockedInTransitBase, RCATask):
    META = ProblemMeta(
        root_cause_category=VPNPortBlockedInTransitBase.root_cause_category,
        root_cause_name=VPNPortBlockedInTransitBase.root_cause_name,
        task_level=TaskLevel.RCA,
        description=TaskDescription.RCA,
    )
