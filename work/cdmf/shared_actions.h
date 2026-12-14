namespace AureaActions {
constexpr uint32_t kOriginalActions = 0x151;
constexpr uint32_t kFirstSwordAttack = 0xA5;
constexpr uint32_t kNextSwordAttack = kOriginalActions;
constexpr unsigned kStrikes = 8;
constexpr unsigned kActionBytes = 48 * 33;
constexpr uint32_t kAttackButton = 0x400;

// The Y press is an edge in the second word of the native input history.
constexpr uint32_t kStrongButton = 0x10010;
constexpr uint32_t kStockFinisherButton = 0x2000;
constexpr uint16_t kNormalFollowup[kStrikes] = {0x151, 0x152, 0x153, 0x157, 0, 0, 0, 0};
constexpr uint16_t kStrongFollowup[kStrikes] = {0, 0, 0, 0, 0x155, 0x156, 0, 0};
constexpr uint16_t kGroundActions[] = {0xD, 0x10, 0x11, 0x12, 0x13, 0x15, 0x16, 0x17,
                                       0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x7F};

void SetFollowup(uint8_t* base, uint32_t entry, uint16_t next, uint16_t impact, uint16_t duration) {
    X86_MEM16(entry) = next ? impact : 32767;
    X86_MEM16(entry + 2) = next ? duration - 2 : 32767;
    if (next) {
        X86_MEM16(entry + 16) = next;
        X86_MEMF32(entry + 36) = .07f;
    }
}

uint32_t GroundActionsBytes(uint8_t* base, uint32_t table) {
    uint32_t bytes = 0;
    for (const auto index : kGroundActions) {
        const auto action = X86_MEM32(table + index * 4);
        if (!action || X86_MEM32(action) > 64) return 0;
        bytes += (X86_MEM32(action) + 2) * 48;
    }
    return bytes;
}

void AddGroundStrongAttacks(uint8_t* base, uint32_t original, uint32_t modified, uint32_t storage) {
    for (const auto index : kGroundActions) {
        const auto action = X86_MEM32(original + index * 4);
        const auto count = X86_MEM32(action);
        const auto bytes = (count + 2) * 48;
        for (unsigned w = 0; w < 48; w += 4) X86_MEM32(storage + w) = X86_MEM32(action + w);
        auto destination = storage + 48;
        bool added = false;
        for (unsigned i = 0; i < count; ++i) {
            const auto event = action + 48 + i * 48;
            for (unsigned w = 0; w < 48; w += 4) X86_MEM32(destination + w) = X86_MEM32(event + w);
            if (!added && X86_MEM32(event + 8) == kAttackButton && X86_MEM16(event + 16) == 0x79) {
                X86_MEM32(destination + 8) = kStrongButton;
                X86_MEM16(destination + 16) = kNextSwordAttack + 3;
                destination += 48;
                for (unsigned w = 0; w < 48; w += 4) X86_MEM32(destination + w) = X86_MEM32(event + w);
                added = true;
            }
            destination += 48;
        }
        X86_MEM32(storage) = count + (added ? 1u : 0u);
        X86_MEM32(modified + index * 4) = storage;
        storage += bytes;
    }
}

void ReplaceAttackEvents(uint8_t* base, uint32_t action, unsigned strike, uint16_t impact,
                         uint16_t duration, uint32_t motionFirst) {
    const auto event = action + 48;
    const auto delay = impact - 9;
    bool chained = false;
    for (unsigned index = 0; index < 32; ++index) {
        const auto entry = event + index * 48;
        const auto button = X86_MEM32(entry + 8);
        const auto next = uint16_t(X86_MEM16(entry + 16));
        const auto flag = X86_MEM32(entry + 28);
        const auto opcode = X86_MEM16(entry + 18);
        if (button == kAttackButton && next == 0xA7) {
            SetFollowup(base, entry, kNormalFollowup[strike], impact, duration);
            chained = true;
        } else if (button == kStockFinisherButton && next == 0xA6) {
            X86_MEM32(entry + 8) = kStrongButton;
            SetFollowup(base, entry, kStrongFollowup[strike], impact, duration);
        } else if (opcode == 0x10 && flag != 0x40080) {
            const auto start = int16_t(X86_MEM16(entry));
            const auto end = int16_t(X86_MEM16(entry + 2));
            if (start > 0) {
                const auto shifted = start + delay;
                X86_MEM16(entry) = shifted < duration ? shifted : duration - 1;
            }
            if (end > 0) {
                const auto shifted = end + delay;
                X86_MEM16(entry + 2) = shifted < duration ? shifted : duration - 1;
            }
        } else if (index == 29) {
            // The revised clips already contain their recovery pose.
            X86_MEM16(entry) = 32767;
            X86_MEM16(entry + 2) = 32767;
        } else if (index >= 30) {
            X86_MEM16(entry) = duration - (32 - index);
        }
    }
    if (chained) X86_MEM32(action + 4) = motionFirst + strike;
}
}
