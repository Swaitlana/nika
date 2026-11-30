"""node_roles.py

Lab node classification shared by the FINE (kathara_base_mcp_server) and
COARSE (kathara_coarse_mcp_server) tool conditions.

Both conditions build their per-node checks and their input allow-lists from
this one function, so they always cover exactly the same machines.
"""


def discover_nodes(kathara_api):
    """Classify lab nodes by role using image-based detection.

    Returns (routers, vpn_hosts, client_hosts, web_hosts).

    Uses load_machines() rather than get_hosts(): get_hosts() filters on
    'base' in image and would return an EMPTY list for this scenario, whose
    hosts use the kathara/nika-wireguard image. load_machines() classifies
    by image and name, so wireguard hosts land in .hosts / .servers correctly.
    """
    kathara_api.load_machines()
    routers = list(kathara_api.routers)
    client_hosts = list(kathara_api.hosts)
    vpn_hosts = list(kathara_api.servers.get("vpn", []))
    web_hosts = list(kathara_api.servers.get("web", []))
    return routers, vpn_hosts, client_hosts, web_hosts
