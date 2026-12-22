// SPDX-License-Identifier: GPL-2.0-only
// Local ns-3.44 correction: releasing a unicast BA agreement must also release
// the queue block created while waiting for its ADDBA response. This definition
// interposes the vendored method in this executable; the shared library stays
// unchanged. Original method: vendor/ns-3.44-src/src/wifi/model/block-ack-manager.cc.
#include "ns3/wifi-module.h"
#include "ns3/simulator.h"
#include <fstream>
#include <iomanip>
#include <cstdlib>
#include <unistd.h>
namespace ns3 {
static uint64_t g_pendingBaUnblocks = 0;
uint64_t HospitalBaTeardownUnblocks() { return g_pendingBaUnblocks; }
void BlockAckManager::DestroyOriginatorAgreement(const Mac48Address& recipient,
                                                uint8_t tid,
                                                std::optional<Mac48Address> gcrGroupAddr)
{
    auto it = GetOriginatorBaAgreement(recipient, tid, gcrGroupAddr);
    const bool pending = it != m_originatorAgreements.end() && it->second.first.IsPending();
    if (it != m_originatorAgreements.end()) m_originatorAgreements.erase(it);
    // Use the existing callback: it clears WAITING_ADDBA_RESP and restarts
    // access when queued frames become eligible. Preserve GCR behavior.
    if (!gcrGroupAddr.has_value() && !m_unblockPackets.IsNull()) {
        m_unblockPackets(recipient, tid);
        if (pending) ++g_pendingBaUnblocks;
    }
    if (const char* dir = std::getenv("HOSPITAL_BA_DESTROY_TRACE_DIR")) {
        static std::ofstream out(std::string(dir)+"/destroy-"+std::to_string(getpid())+".csv");
        out<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<','<<recipient<<','<<unsigned(tid)<<','<<pending<<'\n';out.flush();
    }
}
}
