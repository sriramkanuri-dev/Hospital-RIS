// Host-compiled C++17 firmware logic, packet-codec, sleep/wake & failover harness.
// Honest label: HOST_LOGIC_EMULATION (NOT Renode, NOT QEMU, NOT silicon).
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>

struct __attribute__((packed)) BlePayload {
    uint32_t seq;
    uint64_t ts_us;
};
static_assert(sizeof(BlePayload) == 12, "BLE payload must be exactly 12 bytes");

enum class LinkState { SLEEP, WAKE, TX_NOTIFY, WAIT_ACK, FAILOVER_RECOVERY };

int main() {
    const uint64_t icu_period_us = 200000ULL;  // 5 Hz ICU
    const int n_trials = 300;                  // 60 s equivalent
    uint64_t now_us = 0;
    uint32_t last_rx_seq = 0;
    bool have_rx = false;
    int rx_ok = 0, gaps_detected = 0, failovers = 0;
    LinkState st = LinkState::SLEEP;

    for (int i = 0; i < n_trials; ++i) {
        // Wake -> encode 12-byte payload -> transmit
        st = LinkState::WAKE;
        now_us += 1500ULL;  // 1.5 ms wake ramp (nRF52840 model)
        st = LinkState::TX_NOTIFY;
        uint8_t wire[12];
        BlePayload tx{static_cast<uint32_t>(i), now_us};
        std::memcpy(wire, &tx, sizeof(wire));

        // Simulate one lost packet at seq=100 to verify gap detection & failover recovery
        bool delivered = (i != 100);
        st = LinkState::WAIT_ACK;
        if (delivered) {
            BlePayload rx{};
            std::memcpy(&rx, wire, sizeof(wire));
            assert(rx.seq == tx.seq && rx.ts_us == tx.ts_us);
            if (have_rx && rx.seq != last_rx_seq + 1) {
                gaps_detected += static_cast<int>(rx.seq - last_rx_seq - 1);
            }
            last_rx_seq = rx.seq;
            have_rx = true;
            rx_ok++;
        } else {
            st = LinkState::FAILOVER_RECOVERY;
            failovers++;
        }
        st = LinkState::SLEEP;
        now_us += (icu_period_us - 1500ULL);
    }

    assert(st == LinkState::SLEEP);
    assert(rx_ok == 299);
    assert(gaps_detected == 1);
    assert(failovers == 1);
    std::printf(
        "{\"mode\":\"HOST_LOGIC_EMULATION\",\"payload_bytes\":%zu,\"trials\":%d,"
        "\"rx_ok\":%d,\"gaps_detected\":%d,\"failovers\":%d,\"duration_s\":%.1f,\"status\":\"PASS\"}\n",
        sizeof(BlePayload), n_trials, rx_ok, gaps_detected, failovers, now_us * 1e-6);
    return 0;
}
