#pragma once

#ifdef USE_ESP32

#include <array>
#include <string>
#include <vector>

#include <esp_gap_ble_api.h>

#include "esphome/components/esp32_ble/ble.h"
#include "esphome/components/esp32_ble_tracker/esp32_ble_tracker.h"
#include "esphome/core/component.h"

namespace esphome {
namespace im_master_robot {

class IMMasterRobotContinuousSwitch;

enum IMMasterProtocol : uint8_t {
  IM_MASTER_PROTOCOL_99LIVE = 0,
  IM_MASTER_PROTOCOL_992 = 1,
};

enum IMMasterAction : uint8_t {
  IM_MASTER_ACTION_DISCOVER = 0,
  IM_MASTER_ACTION_STOP = 1,
  IM_MASTER_ACTION_FORWARD = 2,
  IM_MASTER_ACTION_BACKWARD = 3,
  IM_MASTER_ACTION_LEFT = 4,
  IM_MASTER_ACTION_RIGHT = 5,
};

class IMMasterRobot : public Component, public esp32_ble_tracker::ESPBTDeviceListener {
 public:
  void set_ble(esp32_ble::ESP32BLE *ble) { this->ble_ = ble; }
  void set_ble_tracker(esp32_ble_tracker::ESP32BLETracker *ble_tracker) { this->ble_tracker_ = ble_tracker; }
  void set_controller_id(uint8_t first, uint8_t second, uint8_t third);
  void set_robot_id(uint8_t first, uint8_t second, uint8_t third);
  void set_control_type(uint8_t control_type);
  void add_search_type(uint8_t search_type) { this->search_types_.push_back(search_type); }
  void set_protocol(IMMasterProtocol protocol) { this->protocol_ = protocol; }
  void set_change_l(bool change_l) { this->change_l_ = change_l; }
  void set_change_r(bool change_r) { this->change_r_ = change_r; }
  void set_auto_discover(bool auto_discover) { this->auto_discover_ = auto_discover; }
  void set_keep_alive(bool keep_alive) { this->keep_alive_ = keep_alive; }
  void set_drive_duration_ms(uint32_t drive_duration_ms) { this->drive_duration_ms_ = drive_duration_ms; }
  void set_stop_hold_time_ms(uint32_t stop_hold_time_ms) { this->stop_hold_time_ms_ = stop_hold_time_ms; }
  void set_continuous_timeout_ms(uint32_t continuous_timeout_ms) { this->continuous_timeout_ms_ = continuous_timeout_ms; }
  void set_discovery_timeout_ms(uint32_t discovery_timeout_ms) { this->discovery_timeout_ms_ = discovery_timeout_ms; }

  void setup() override;
  void loop() override;
  void dump_config() override;
  bool parse_device(const esp32_ble_tracker::ESPBTDevice &device) override;

  void register_continuous_switch(IMMasterRobotContinuousSwitch *continuous_switch);
  void start_discovery();
  bool send_action(IMMasterAction action, uint32_t duration_ms = 0);
  bool start_continuous_action(IMMasterAction action);
  bool stop_continuous_action(IMMasterAction action);
  bool send_stop();
  bool ready() const { return this->has_robot_id_ && this->has_active_control_type_; }
  uint32_t get_drive_duration_ms() const { return this->drive_duration_ms_; }
  bool is_continuous_action_active(IMMasterAction action) const;

 protected:
  bool is_movement_action_(IMMasterAction action) const;
  uint16_t manufacturer_id_() const;
  uint8_t make_pwd_val_(uint8_t value, uint8_t apwd = 0) const;
  uint8_t make_crc_(uint8_t command_byte, uint8_t apwd = 0) const;
  uint8_t make_991_nibble_(int move, int steer) const;
  uint8_t control_nibble_(IMMasterAction action) const;
  uint8_t command_byte_(IMMasterAction action) const;
  bool send_action_(IMMasterAction action, uint32_t duration_ms, bool continuous);
  bool has_search_type_(uint8_t search_type) const;
  bool time_reached_(uint32_t now, uint32_t deadline) const;
  std::string format_hex_(const std::vector<uint8_t> &data) const;
  std::vector<uint8_t> wrap_manufacturer_data_(const std::vector<uint8_t> &payload) const;
  std::vector<uint8_t> build_search_payload_(uint8_t search_type) const;
  std::vector<uint8_t> build_action_payload_(IMMasterAction action) const;
  void set_continuous_action_state_(IMMasterAction action);
  void clear_continuous_action_state_();
  void sync_continuous_switches_();
  void start_advertising_payload_(const std::vector<uint8_t> &payload);
  void stop_advertising_();
  void begin_discovery_cycle_(uint32_t now);
  void finish_discovery_(const std::array<uint8_t, 3> &robot_id, uint8_t response_type);

  esp32_ble::ESP32BLE *ble_{nullptr};
  esp32_ble_tracker::ESP32BLETracker *ble_tracker_{nullptr};
  std::array<uint8_t, 3> controller_id_{0x00, 0x00, 0x00};
  std::array<uint8_t, 3> robot_id_{0x00, 0x00, 0x00};
  std::vector<uint8_t> search_types_{};
  std::vector<IMMasterRobotContinuousSwitch *> continuous_switches_{};
  IMMasterProtocol protocol_{IM_MASTER_PROTOCOL_99LIVE};
  IMMasterAction queued_action_{IM_MASTER_ACTION_STOP};
  IMMasterAction continuous_action_{IM_MASTER_ACTION_STOP};

  uint32_t drive_duration_ms_{800};
  uint32_t stop_hold_time_ms_{500};
  uint32_t continuous_timeout_ms_{0};
  uint32_t continuous_deadline_ms_{0};
  uint32_t discovery_timeout_ms_{15000};
  uint32_t discovery_deadline_ms_{0};
  uint32_t next_discovery_frame_ms_{0};
  uint32_t stop_deadline_ms_{0};
  uint32_t advertising_stop_deadline_ms_{0};
  uint32_t queued_action_duration_ms_{0};

  uint8_t configured_control_type_{0x00};
  uint8_t active_control_type_{0x00};
  size_t discovery_search_index_{0};

  bool change_l_{false};
  bool change_r_{false};
  bool auto_discover_{false};
  bool has_robot_id_{false};
  bool has_configured_control_type_{false};
  bool has_active_control_type_{false};
  bool discovery_active_{false};
  bool stop_scheduled_{false};
  bool advertising_stop_scheduled_{false};
  bool queued_action_pending_{false};
  bool queued_action_continuous_{false};
  bool continuous_action_active_{false};
  bool keep_alive_{true};
};

}  // namespace im_master_robot
}  // namespace esphome

#endif
