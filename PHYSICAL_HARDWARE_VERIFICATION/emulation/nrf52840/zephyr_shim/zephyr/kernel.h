#ifndef ZEPHYR_KERNEL_SHIM_H_
#define ZEPHYR_KERNEL_SHIM_H_
#include <stdint.h>
typedef int64_t k_timeout_t;
#define K_MSEC(ms) ((k_timeout_t)(ms))
static inline int64_t k_uptime_get(void) { return 0; }
static inline int32_t k_sleep(k_timeout_t timeout) { (void)timeout; return 0; }
#endif
