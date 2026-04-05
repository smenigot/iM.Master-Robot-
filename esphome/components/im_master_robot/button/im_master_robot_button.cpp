#include "im_master_robot_button.h"

#ifdef USE_ESP32

#include "esphome/core/log.h"

namespace esphome {
namespace im_master_robot {

static const char *const TAG = "im_master_button";

void IMMasterRobotActionButton::press_action() {
  if (this->parent_ == nullptr) {
    ESP_LOGW(TAG, "Button pressed without robot parent");
    return;
  }

  const uint32_t duration_ms = this->has_duration_override_ ? this->duration_ms_ : this->parent_->get_drive_duration_ms();
  if (this->action_ == IM_MASTER_ACTION_DISCOVER) {
    this->parent_->start_discovery();
    return;
  }

  this->parent_->send_action(this->action_, duration_ms);
}

}  // namespace im_master_robot
}  // namespace esphome

#endif
