#include "cdapi.h"
#include "content_id_format.h"

namespace {
bool SupportedContentKind(uint32_t kind) {
    return kind == CDAPI_CONTENT_WEAPON || kind == CDAPI_CONTENT_ENEMY || kind == CDAPI_CONTENT_BOSS ||
           kind == CDAPI_CONTENT_INNOCENT_DEVIL;
}

struct ContentBinding {
    uint32_t kind, nativeId;
    CdApiContentIdV1 id;
};

ContentBinding contentBindings[32]{};
unsigned contentBindingCount = 0;
uint32_t contentBindingLock = 0;

struct ContentBindingGuard {
    bool acquired = !__atomic_exchange_n(&contentBindingLock, 1u, __ATOMIC_ACQUIRE);
    ~ContentBindingGuard() {
        if (acquired) __atomic_store_n(&contentBindingLock, 0u, __ATOMIC_RELEASE);
    }
};
}

extern "C" __declspec(dllexport) uint32_t CdApiRegisterContentIdV1(
    uint32_t kind, const char* id, uint32_t length, uint32_t nativeId) {
    if (!SupportedContentKind(kind) || !nativeId || !cdapi_detail::ValidContentId(id, length))
        return CDAPI_INVALID_ARGUMENT;
    const ContentBindingGuard lock;
    if (!lock.acquired) return CDAPI_BUSY;
    for (unsigned i = 0; i < contentBindingCount; ++i) {
        const auto& binding = contentBindings[i];
        const bool sameId = cdapi_detail::SameText(binding.id.value, id, length);
        const bool sameNative = binding.kind == kind && binding.nativeId == nativeId;
        if (sameId || sameNative) return sameId && sameNative ? CDAPI_OK : CDAPI_CONFLICT;
    }
    if (contentBindingCount == sizeof(contentBindings) / sizeof(*contentBindings))
        return CDAPI_CAPACITY_EXCEEDED;
    auto& binding = contentBindings[contentBindingCount++];
    binding.kind = kind;
    binding.nativeId = nativeId;
    for (unsigned i = 0; i < length; ++i) binding.id.value[i] = id[i];
    return CDAPI_OK;
}

extern "C" __declspec(dllexport) uint32_t CdApiResolveContentIdV1(
    uint32_t kind, const char* id, uint32_t length, uint32_t* nativeId) {
    if (!SupportedContentKind(kind) || !nativeId || !cdapi_detail::ValidContentId(id, length))
        return CDAPI_INVALID_ARGUMENT;
    const ContentBindingGuard lock;
    if (!lock.acquired) return CDAPI_BUSY;
    for (unsigned i = 0; i < contentBindingCount; ++i) {
        const auto& binding = contentBindings[i];
        if (binding.kind == kind && cdapi_detail::SameText(binding.id.value, id, length)) {
            *nativeId = binding.nativeId;
            return CDAPI_OK;
        }
    }
    return CDAPI_NOT_FOUND;
}

extern "C" __declspec(dllexport) uint32_t CdApiReadContentIdV1(
    uint32_t kind, uint32_t nativeId, CdApiContentIdV1* output) {
    if (!SupportedContentKind(kind) || !nativeId || !output) return CDAPI_INVALID_ARGUMENT;
    const ContentBindingGuard lock;
    if (!lock.acquired) return CDAPI_BUSY;
    for (unsigned i = 0; i < contentBindingCount; ++i) {
        const auto& binding = contentBindings[i];
        if (binding.kind == kind && binding.nativeId == nativeId) {
            *output = binding.id;
            return CDAPI_OK;
        }
    }
    return CDAPI_NOT_FOUND;
}
