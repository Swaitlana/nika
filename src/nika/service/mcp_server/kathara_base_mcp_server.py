from mcp.server.fastmcp import FastMCP

from nika.service.kathara import KatharaAPIALL as KatharaAPI
from nika.service.mcp_server.mcp_session_context import get_lab_name
from nika.service.mcp_server.node_roles import discover_nodes
from nika.utils.errors import safe_tool

# Initialize FastMCP server
mcp = FastMCP(name="kathara_base_mcp_server", host="127.0.0.1", port=8000, log_level="INFO")

# Web service port for curl_web_test; must match the COARSE check_endpoint
# web test (kathara_coarse_mcp_server._WEB_PORT).
_WEB_PORT = 80

# Number of curls per curl_web_test call; must match the COARSE check_endpoint
# web test, which calls curl_web_test(..., times=3).
_CURL_TIMES = 3


def _endpoint_hosts(kathara_api) -> list[str]:
    """VPN server, clients and web servers: the hosts COARSE runs per-host
    overlay (wg show) and net-config checks on."""
    _, vpn_hosts, client_hosts, web_hosts = discover_nodes(kathara_api)
    return vpn_hosts + client_hosts + web_hosts


def _rejected(tool: str, field: str, allowed: list[str], received: str) -> str:
    return f"[REJECTED] {tool} {field} is restricted to: {', '.join(allowed)}. Received: {received!r}."


@safe_tool
@mcp.tool()
async def get_reachability() -> str:
    """Get the complete ping results from each host to all other hosts in the lab.
    Note that if there are too many hosts, only a subset of hosts will be tested to reduce time cost.

    Returns:
        str: The ping results from each host to all other hosts in the lab.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = await kathara_api.get_reachability()
    return result


@safe_tool
##@mcp.tool() Disabled for this study (no COARSE equivalent; free-text args/host_b reach bash)
def ping_pair(host_a: str, host_b: str, count: int = 4, args: str = "") -> str:
    """Ping from one host to another in the lab.

    Args:
        host_a (str): The name of the source host.
        host_b (str): The name of the destination host.
        count (int, optional): Number of ping packets to send. Defaults to 4.
        args (str, optional): Additional arguments for the ping command. Defaults to "".
    Returns:
        str: The ping result from host_a to host_b.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = kathara_api.ping_pair(host_a=host_a, host_b=host_b, count=count, args=args)
    return result


@safe_tool
##@mcp.tool() Disabled for this study (FINE-only false clue: WireGuard is not run under systemd)
def systemctl_ops(host_name: str, service_name: str, operation: str) -> str:
    """Perform systemctl operations (start, stop, restart, status) on a host.

    Args:
        host_name (str): The name of the host.
        service_name (str): The name of the service.
        operation (str): The operation to perform (start, stop, restart, status).

    Returns:
        str: The output of the systemctl command.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = kathara_api.systemctl_ops(host_name=host_name, service_name=service_name, operation=operation)
    return result


@safe_tool
@mcp.tool()
def get_host_net_config(host_name: str) -> dict:
    """Get the network configuration of an end host, including ifconfig, ip addr, and ip route.

    Only end hosts (VPN server, clients, web servers) are accepted; routers are rejected.

    Args:
        host_name (str): The name of the end host.

    Returns:
        dict: The network configuration of the host, or a rejection message.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    allowed = _endpoint_hosts(kathara_api)
    if host_name not in allowed:
        return _rejected("get_host_net_config", "host_name", allowed, host_name)
    config = kathara_api.get_host_net_config(host_name=host_name)
    return config


@safe_tool
##@mcp.tool() Disabled for this study
def get_tc_statistics(host_name: str, intf_name: str) -> str:
    """Get the traffic control (tc) statistics of a specific interface on a host.

    Args:
        host_name (str): The name of the host.
        intf_name (str): The name of the interface.

    Returns:
        str: The tc statistics of the specified interface.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    stats = kathara_api.tc_show_statistics(host_name=host_name, intf_name=intf_name)
    return stats


@safe_tool
@mcp.tool()
def netstat(host_name: str) -> str:
    """List listening TCP/UDP sockets on a host (`netstat -tuln`).

    Args:
        host_name (str): Name of the host.

    Returns:
        str: The output of `netstat -tuln`.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = kathara_api.netstat(host_name=host_name, args="-tuln")
    return result


@safe_tool
@mcp.tool()
def ip_addr_statistics(host_name: str) -> str:
    """Get IP address statistics of a host.

    Args:
        host_name (str): Name of the host.

    Returns:
        str: The IP address statistics of the host.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = kathara_api.ip_addr_statistics(host_name=host_name)
    return result


@safe_tool
##@mcp.tool() Disabled for this study 
def ethtool(host_name: str, interface: str, args: str) -> str:
    """Run ethtool command on a host's interface with given arguments.

    Args:
        host_name (str): Name of the host.
        interface (str): Name of the interface.
        args (str): Arguments for the ethtool command.

    Returns:
        str: The output of the ethtool command.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = kathara_api.ethtool(host_name=host_name, interface=interface, args=args)
    return result


@safe_tool
@mcp.tool()
def curl_web_test(host_name: str, url: str) -> str:
    """Curl a web service from a client host 3 times and return timing statistics.

    host_name must be a client host, and url must be http://<web server wg0 IP>:80
    for one of the web servers. Anything else is rejected.

    Args:
        host_name (str): Name of the client host.
        url (str): URL of a web service, e.g. http://<web server wg0 IP>:80.

    Returns:
        str: The timing statistics of the curl command, including name lookup time, connect time, TTFB, and total time.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    _, _, client_hosts, web_hosts = discover_nodes(kathara_api)
    if host_name not in client_hosts:
        return _rejected("curl_web_test", "host_name", client_hosts, host_name)
    allowed_urls = []
    for web in web_hosts:
        # Same URL construction as COARSE check_endpoint, which skips a web
        # server whose wg0 IP cannot be resolved.
        try:
            web_ip = kathara_api.get_host_ip(web, iface="wg0")
        except Exception:  # noqa: BLE001
            continue
        if web_ip:
            allowed_urls.append(f"http://{web_ip}:{_WEB_PORT}")
    if url not in allowed_urls:
        return _rejected("curl_web_test", "url", allowed_urls, url)
    result = kathara_api.curl_web_test(host_name=host_name, url=url, times=_CURL_TIMES)
    return result


@safe_tool
##@mcp.tool() - ##unregistered for this study
def iperf_test(
    client_host_name: str,
    server_host_name: str,
    duration: int = 10,
    client_args: str = "",
    server_args: str = "",
) -> str:
    """Run an iperf test between two hosts in the lab.

    Args:
        client_host_name (str): Name of the client host.
        server_host_name (str): Name of the server host.
        duration (int, optional): Duration of the test in seconds. Defaults to 10.
        client_args (str, optional): Additional arguments for the client. Defaults to "".
        server_args (str, optional): Additional arguments for the server. Defaults to "".

    Returns:
        str: The output of the iperf test.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    result = kathara_api.iperf_test(
        client_host_name=client_host_name,
        server_host_name=server_host_name,
        duration=duration,
        client_args=client_args,
        server_args=server_args,
    )
    return result


@safe_tool
@mcp.tool()
def get_tunnel_status(host_name: str) -> str:
    """Get the WireGuard tunnel status on a host.

    Runs 'wg show' on the specified host and returns the output,
    including peer public keys, handshake recency, and transfer counters.
    Only end hosts (VPN server, clients, web servers) are accepted; routers are rejected.

    Args:
        host_name (str): The name of the host (e.g. 'vpn_server_1', 'pc1').

    Returns:
        str: The output of 'wg show' on the host, or a rejection message.
    """
    kathara_api = KatharaAPI(lab_name=get_lab_name())
    allowed = _endpoint_hosts(kathara_api)
    if host_name not in allowed:
        return _rejected("get_tunnel_status", "host_name", allowed, host_name)
    result = kathara_api.exec_cmd(host_name=host_name, command="wg show")
    return result


if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport="stdio")

    # print(get_net_env_info())
    # res = asyncio.run(get_reachability())
    # print(res)
    # res = exec_shell(host_name="pc1", command="ping -c 400 10.0.0.2")
    # print(res)
    # res = get_host_net_config("pc_2_1_1_1")
    # print(res)
