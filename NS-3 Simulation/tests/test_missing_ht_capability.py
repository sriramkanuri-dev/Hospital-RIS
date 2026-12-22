"""An expired peer capability record disables aggregation, not the process."""
import os
from pathlib import Path
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_missing_peer_ht_capability_disables_ampdu(tmp_path):
    build = ROOT/'vendor/ns-3.44-src/build'
    if not (build/'lib/libns3.44-wifi-optimized.so').exists():
        pytest.skip('build vendored ns-3 first')
    source = tmp_path/'probe.cc'
    source.write_text('''
#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/wifi-module.h"
using namespace ns3;
int main() {
    NodeContainer nodes; nodes.Create(1);
    YansWifiChannelHelper channel = YansWifiChannelHelper::Default();
    YansWifiPhyHelper phy; phy.SetChannel(channel.Create());
    WifiHelper wifi; wifi.SetStandard(WIFI_STANDARD_80211n);
    WifiMacHelper mac; mac.SetType("ns3::StaWifiMac", "Ssid", SsidValue(Ssid("probe")));
    auto devices = wifi.Install(phy, mac, nodes);
    auto device = DynamicCast<WifiNetDevice>(devices.Get(0));
    auto aggregator = CreateObject<MpduAggregator>();
    aggregator->SetWifiMac(device->GetMac()); aggregator->SetLinkId(0);
    auto limit = aggregator->GetMaxAmpduSize(Mac48Address("00:00:00:00:00:99"), 0, WIFI_MOD_CLASS_HT);
    Simulator::Destroy();
    return limit == 0 ? 0 : 1;
}
''')
    binary = tmp_path/'probe'
    subprocess.run(['g++','-std=c++20',str(source),'-I'+str(build/'include'),'-L'+str(build/'lib'),
                    '-Wl,-rpath,'+str(build/'lib'),'-Wl,-rpath-link,'+str(build/'lib'),
                    '-lns3.44-wifi-optimized','-lns3.44-network-optimized','-lns3.44-core-optimized',
                    '-o',str(binary)],check=True,capture_output=True,text=True)
    env = dict(os.environ)
    if os.environ.get('HOSPITAL_HT_TEST_LIBRARY'):
        env['LD_LIBRARY_PATH'] = os.environ['HOSPITAL_HT_TEST_LIBRARY']
    run = subprocess.run([str(binary)],env=env,capture_output=True,text=True)
    assert run.returncode == 0, run.stderr
