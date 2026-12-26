#ifndef ZEPHYR_BT_SHIM_H_
#define ZEPHYR_BT_SHIM_H_
typedef void (*bt_ready_cb_t)(int err);
static inline int bt_enable(bt_ready_cb_t cb) { (void)cb; return 0; }
#endif
