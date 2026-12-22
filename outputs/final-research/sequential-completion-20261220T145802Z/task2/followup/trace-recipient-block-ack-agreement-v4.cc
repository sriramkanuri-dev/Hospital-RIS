/*
 * Copyright (c) 2020 Universita' degli Studi di Napoli Federico II
 *
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Author: Stefano Avallone <stavallo@unina.it>
 */

#include "recipient-block-ack-agreement.h"

#include "ctrl-headers.h"
#include "mac-rx-middle.h"
#include "wifi-mpdu.h"
#include "wifi-utils.h"

#include "ns3/log.h"
#include "ns3/packet.h"

#include <algorithm>


#include <fstream>
#include <cstdlib>
#include <unistd.h>
#include <iomanip>
static std::ofstream* HospitalBaFile() {
 static std::ofstream* f=[]()->std::ofstream* {const char* d=std::getenv("HOSPITAL_BA_TRACE_DIR");if(!d)return nullptr;
 auto* o=new std::ofstream(std::string(d)+"/ba-recipient-"+std::to_string(getpid())+".csv");*o<<std::unitbuf;*o<<"time_s,event,from,to,tid,seq,win,buffered,detail\n";return o;}();return f;
}

namespace ns3 {
NS_LOG_COMPONENT_DEFINE("HospitalInterposerecipient-block-ack-agreement");
void
RecipientBlockAckAgreement::NotifyReceivedMpdu(Ptr<const WifiMpdu> mpdu)
{
    NS_LOG_FUNCTION(this << *mpdu);

    if(auto* f=HospitalBaFile()) *f<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<",rx_before,"<<mpdu->GetHeader().GetAddr2()<<','<<mpdu->GetHeader().GetAddr1()<<','<<unsigned(GetTid())<<','<<mpdu->GetHeader().GetSequenceNumber()<<','<<m_winStartB<<','<<m_bufferedMpdus.size()<<",\n";
    uint16_t mpduSeqNumber = mpdu->GetHeader().GetSequenceNumber();
    uint16_t distance = GetDistance(mpduSeqNumber, m_scoreboard.GetWinStart());

    /* Update the scoreboard (see Section 10.24.7.3 of 802.11-2016) */
    if (distance < m_scoreboard.GetWinSize())
    {
        // set to 1 the bit in position SN within the bitmap
        m_scoreboard.At(distance) = true;
    }
    else if (distance < SEQNO_SPACE_HALF_SIZE)
    {
        m_scoreboard.Advance(distance - m_scoreboard.GetWinSize() + 1);
        m_scoreboard.At(m_scoreboard.GetWinSize() - 1) = true;
    }

    distance = GetDistance(mpduSeqNumber, m_winStartB);

    /* Update the receive reordering buffer (see Section 10.24.7.6.2 of 802.11-2016) */
    if (distance < m_winSizeB)
    {
        // 1. Store the received MPDU in the buffer, if no MSDU with the same sequence
        // number is already present
        m_bufferedMpdus.insert({{mpdu->GetHeader().GetSequenceNumber(), &m_winStartB}, mpdu});

        // 2. Pass MSDUs or A-MSDUs up to the next MAC process if they are stored in
        // the buffer in order of increasing value of the Sequence Number subfield
        // starting with the MSDU or A-MSDU that has SN=WinStartB
        // 3. Set WinStartB to the value of the Sequence Number subfield of the last
        // MSDU or A-MSDU that was passed up to the next MAC process plus one.
        PassBufferedMpdusUntilFirstLost();
    }
    else if (distance < SEQNO_SPACE_HALF_SIZE)
    {
        // 1. Store the received MPDU in the buffer, if no MSDU with the same sequence
        // number is already present
        m_bufferedMpdus.insert({{mpdu->GetHeader().GetSequenceNumber(), &m_winStartB}, mpdu});

        // 2. Set WinEndB = SN
        // 3. Set WinStartB = WinEndB – WinSizeB + 1
        // 4. Pass any complete MSDUs or A-MSDUs stored in the buffer with Sequence Number
        // subfield values that are lower than the new value of WinStartB up to the next
        // MAC process in order of increasing Sequence Number subfield value. Gaps may
        // exist in the Sequence Number subfield values of the MSDUs or A-MSDUs that are
        // passed up to the next MAC process.
        const uint16_t newWinStartB =
            (mpdu->GetHeader().GetSequenceNumber() - m_winSizeB + 1 + SEQNO_SPACE_SIZE) %
            SEQNO_SPACE_SIZE;
        PassBufferedMpdusWithSeqNumberLessThan(newWinStartB);

        // 5. Pass MSDUs or A-MSDUs stored in the buffer up to the next MAC process in
        // order of increasing value of the Sequence Number subfield starting with
        // WinStartB and proceeding sequentially until there is no buffered MSDU or
        // A-MSDU for the next sequential Sequence Number subfield value
        PassBufferedMpdusUntilFirstLost();
    }
    if(auto* f=HospitalBaFile()) *f<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<",rx_after,"<<mpdu->GetHeader().GetAddr2()<<','<<mpdu->GetHeader().GetAddr1()<<','<<unsigned(GetTid())<<','<<mpdu->GetHeader().GetSequenceNumber()<<','<<m_winStartB<<','<<m_bufferedMpdus.size()<<",\n";

}
void
RecipientBlockAckAgreement::NotifyReceivedBar(uint16_t startingSequenceNumber)
{
    NS_LOG_FUNCTION(this << startingSequenceNumber);

    if(auto* f=HospitalBaFile()) *f<<std::setprecision(12)<<Simulator::Now().GetSeconds()<<",rx_bar,,"<<GetPeer()<<','<<unsigned(GetTid())<<','<<startingSequenceNumber<<','<<m_winStartB<<','<<m_bufferedMpdus.size()<<",\n";
    uint16_t distance = GetDistance(startingSequenceNumber, m_scoreboard.GetWinStart());

    /* Update the scoreboard (see Section 10.24.7.3 of 802.11-2016) */
    if (distance > 0 && distance < m_scoreboard.GetWinSize())
    {
        // advance by SSN - WinStartR, so that WinStartR becomes equal to SSN
        m_scoreboard.Advance(distance);
        NS_ASSERT(m_scoreboard.GetWinStart() == startingSequenceNumber);
    }
    else if (distance > 0 && distance < SEQNO_SPACE_HALF_SIZE)
    {
        // reset the window and set WinStartR to SSN
        m_scoreboard.Reset(startingSequenceNumber);
    }

    distance = GetDistance(startingSequenceNumber, m_winStartB);

    /* Update the receive reordering buffer (see Section 10.24.7.6.2 of 802.11-2016) */
    if (distance > 0 && distance < SEQNO_SPACE_HALF_SIZE)
    {
        // 1. set WinStartB = SSN
        // 3. Pass any complete MSDUs or A-MSDUs stored in the buffer with Sequence
        // Number subfield values that are lower than the new value of WinStartB up to
        // the next MAC process in order of increasing Sequence Number subfield value
        PassBufferedMpdusWithSeqNumberLessThan(startingSequenceNumber);

        // 4. Pass MSDUs or A-MSDUs stored in the buffer up to the next MAC process
        // in order of increasing Sequence Number subfield value starting with
        // SN=WinStartB and proceeding sequentially until there is no buffered MSDU
        // or A-MSDU for the next sequential Sequence Number subfield value
        PassBufferedMpdusUntilFirstLost();
    }
}
}
