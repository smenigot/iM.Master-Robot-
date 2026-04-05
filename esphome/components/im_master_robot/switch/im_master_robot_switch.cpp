#include "im_master_robot_switch.h"

#ifdef USE_ESP32

#include "esphome/core/log.h"

namespace esphome {
namespace im_master_robot {

static const char *const TAG = "im_master_switch";

void IMMasterRobotContinuousSwitch::write_state(bool state) {
  if (this->parent_ == nullptr) {
    ESP_LOGW(TAG, "Switch toggled without robot parent");
    this->publish_state(false);
    return;
  }

  bool success = false;
  if (state) {
    success = this->parent_->start_continuous_action(this->action_);
  } else {
    success = this->parent_->stop_continuous_action(this->action_);
  }

  if (!success) {
    this->publish_state(this->parent_->is_continuous_action_active(this->action_));
  }
}

}  // namespace im_master_robot
}  // namespace esphome

#endif
