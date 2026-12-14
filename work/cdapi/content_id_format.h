#pragma once

namespace cdapi_detail {
constexpr bool IsIdLetterOrDigit(char c) {
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
}

inline bool ValidContentId(const char* id, unsigned length) {
    if (!id || length < 3 || length >= CDAPI_CONTENT_ID_CAPACITY_V1) return false;
    bool colon = false;
    bool first = true;
    for (unsigned i = 0; i < length; ++i) {
        const char c = id[i];
        if (IsIdLetterOrDigit(c)) {
            first = false;
        } else if (c == ':' && !first && !colon) {
            colon = true;
            first = true;
        } else if (first || (c != '.' && c != '_' && c != '-')) {
            return false;
        }
    }
    return colon && !first;
}

template <unsigned N>
unsigned IdLength(const char (&id)[N]) {
    unsigned length = 0;
    while (length < N && id[length]) ++length;
    return length;
}

template <unsigned N>
bool SameText(const char (&value)[N], const char* other, unsigned length) {
    if (length >= N || value[length]) return false;
    for (unsigned i = 0; i < length; ++i)
        if (value[i] != other[i]) return false;
    return true;
}
}
