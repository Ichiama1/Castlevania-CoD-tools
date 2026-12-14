#ifndef CDAPI_EXTENSIONS_H
#define CDAPI_EXTENSIONS_H
#include "cdapi.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CDAPI_EXTENSION_ABI 1u
#define CDAPI_MAX_FILE_BYTES (16u * 1024u * 1024u)
enum CdApiExtensionResult {
    CDAPI_IO_ERROR = 7, CDAPI_VERSION_MISMATCH = 8, CDAPI_PROVIDER_ERROR = 9
};

typedef struct CdApiHostV1 {
    uint32_t size, abi;
    uint32_t (*service_version)(const char* provider, uint32_t* version);
    uint32_t (*call)(const char* provider, uint32_t version, const char* operation,
                     const void* input, uint32_t input_size, void* output,
                     uint32_t capacity, uint32_t* written);
    uint32_t (*read_resource)(const char* name, void* output, uint32_t capacity, uint32_t* size);
    uint32_t (*read_data)(const char* key, void* output, uint32_t capacity, uint32_t* size);
    uint32_t (*write_data)(const char* key, const void* bytes, uint32_t size);
    uint32_t (*log)(uint32_t level, const char* message);
} CdApiHostV1;

typedef struct CdApiExtensionV1 {
    uint32_t size, abi;
    const char* id;
    uint32_t service_version;
    /* Called once per process after discovery; frame follows all ready callbacks. */
    uint32_t (*ready)(const CdApiHostV1*);
    uint32_t (*invoke)(const CdApiHostV1*, const char* sender, const char* operation,
                       const void* input, uint32_t input_size, void* output,
                       uint32_t capacity, uint32_t* written);
    void (*frame)(const CdApiHostV1*, const CdApiSnapshotV1*);
} CdApiExtensionV1;

/* Export CdApiDescribeV1 from module.dll. Descriptor and strings must live until exit. */
typedef const CdApiExtensionV1* (*CdApiDescribeFnV1)(void);
#ifdef __cplusplus
}
#endif
#endif
