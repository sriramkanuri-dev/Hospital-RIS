// Bounded, wrap-safe duplicate suppression for monotonically increasing uint32
// sensor sequence numbers.
//
// The historical receiver kept a std::set<uint32_t> and erased begin() when it
// exceeded 2048 entries. begin() is the numerically smallest sequence, not the
// oldest accepted one, so a delayed old copy could be re-admitted after
// eviction and a sequence wrap changed which entries were evicted.
//
// SequenceWindow tracks the highest accepted sequence with signed modular
// difference. Newer sequences enter the recent set and entries older than the
// configured window are pruned. Any sequence older than the window is rejected
// even though it is no longer stored, so a very delayed duplicate can never be
// counted as a fresh logical delivery.
#pragma once

#include <cstdint>
#include <limits>
#include <set>

class SequenceWindow
{
  public:
    explicit SequenceWindow(uint32_t width = 2048)
        : m_width(width == 0 ? 1 : width) {}

    // Return true the first time a sequence is accepted, false for duplicates
    // and stale copies outside the bounded window.
    bool insert(uint32_t sequence)
    {
        if (!m_hasHighest)
        {
            m_hasHighest = true;
            m_highest = sequence;
            m_recent.insert(sequence);
            return true;
        }
        const int32_t difference = static_cast<int32_t>(sequence - m_highest);
        if (difference > 0)
        {
            m_highest = sequence;
            m_recent.insert(sequence);
            const int32_t lowerBound = -static_cast<int32_t>(m_width) + 1;
            for (auto it = m_recent.begin(); it != m_recent.end();)
            {
                const int32_t offset = static_cast<int32_t>(*it - m_highest);
                if (offset < lowerBound)
                    it = m_recent.erase(it);
                else
                    ++it;
            }
            return true;
        }
        // difference <= 0: this is the highest sequence or an older one. A large
        // negative signed distance is a stale pre-eviction copy, not a new one.
        if (difference <= -static_cast<int32_t>(m_width) ||
            difference == std::numeric_limits<int32_t>::min())
            return false;
        return m_recent.insert(sequence).second;
    }

    bool contains(uint32_t sequence) const { return m_recent.contains(sequence); }
    std::size_t recentSize() const { return m_recent.size(); }
    uint32_t highest() const { return m_highest; }
    bool hasHighest() const { return m_hasHighest; }

  private:
    uint32_t m_width;
    bool m_hasHighest{false};
    uint32_t m_highest{0};
    std::set<uint32_t> m_recent;
};
