#pragma once

#ifdef USE_ESP32

#include "esphome/components/switch/switch.h"
#include "../im_master_robot.h"

namespace esphome {
namespace im_master_robot {

class IMMasterRobotContinuousSwitch : public switch_::Switch {
 public:
  void set_parent(IMMasterRobot *parent) { this->parent_ = parent; }
  void set_action(IMMasterAction action) { this->action_ = action; }
  IMMasterAction get_action() const { return this->action_; }
  void publish_active(bool active) { this->publish_state(active); }

 protected:
  void write_state(bool state) override;

  IMMasterRobot *parent_{nullptr};
  IMMasterAction action_{IM_MASTER_ACTION_STOP};
};

}  // namespace im_master_robot
}  // namespace esphome

#endif
