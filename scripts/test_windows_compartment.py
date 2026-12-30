"""Non-runtime source controls; only the Windows job may establish live support."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
class WindowsCompartmentContract(unittest.TestCase):
    def setUp(self):
        self.p = (ROOT / 'scripts/probe_windows_compartment.ps1').read_text()
        self.w = (ROOT / '.github/workflows/windows-compartment-lab.yml').read_text()
    def test_only_bounded_project_private_job(self):
        for v in ['windows-2022','contents: read','persist-credentials: false','timeout-minutes: 8', 'github.run_attempt == 1']:
            self.assertIn(v,self.w)
        for v in ['upload-artifact','docker/login','secrets.','id-token: write','self-hosted']:
            self.assertNotIn(v,self.w)
    def test_pinned_offline_image_no_host_network_or_mount(self):
        for v in ['bd297a590b34334c6985e02727de43f3bdb9b7e4b0eed94c847321424f7f849a','--pull never --network none --isolation process --user ContainerUser','RepoDigests','PortBindings','Mounts','Networks','Privileged','PublishAllPorts','NetworkMode']:
            self.assertIn(v,self.p)
        for v in ['docker pull','docker run','docker network create','New-NetFirewallRule','--volume','--privileged','--publish','--net host','--network host','Invoke-WebRequest','docker system prune']:
            self.assertNotIn(v,self.p)
    def test_examine_both_route_families_before_first_loopback_socket(self):
        for v in ["'print','-4'","'print','-6'","GetAllNetworkInterfaces","IsLoopback","GetIPProperties","GatewayAddresses","IsInRole","Contains('COMPARTMENT_LOOPBACK_DATAGRAM_AND_STREAM_PASS')"]:
            self.assertIn(v,self.p)
        self.assertLess(self.p.index("GetAllNetworkInterfaces"),self.p.index("[Net.Sockets.UdpClient]::new"))
        self.assertLess(self.p.index("GatewayAddresses"),self.p.index("[Net.Sockets.TcpListener]::new"))
        for v in ['IPAddress]::Any','IPAddress]::IPv6Any','0.0.0.0:', 'host.docker.internal']:
            self.assertNotIn(v,self.p)
