#pragma once

#ifdef USE_ESP32

#include "esphome/components/button/button.h"
#include "../im_master_robot.h"

namespace esphome {
namespace im_master_robot {

class IMMasterRobotActionButton : public button::Button {
 public:
  void set_parent(IMMasterRobot *parent) { this->parent_ = parent; }
  void set_action(IMMasterAction action) { this->action_ = action; }
  void set_duration_ms(uint32_t duration_ms) {
    this->duration_ms_ = duration_ms;
    this->has_duration_override_ = true;
  }

 protected:
  void press_action() override;

  IMMasterRobot *parent_{nullptr};
  IMMasterAction action_{IM_MASTER_ACTION_STOP};
  uint32_t duration_ms_{0};
  bool has_duration_override_{false};
};

}  // namespace im_master_robot
}  // namespace esphome

#endif
