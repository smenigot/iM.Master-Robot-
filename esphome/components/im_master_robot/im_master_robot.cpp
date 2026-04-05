#include "im_master_robot.h"

#ifdef USE_ESP32

#include "switch/im_master_robot_switch.h"

#include "esphome/core/hal.h"
#include "esphome/core/log.h"

namespace esphome {
namespace im_master_robot {

static const char *const TAG = "im_master_robot";
static const uint16_t RESPONSE_MANUFACTURER_IDS[] = {0xF1FF, 0xFFF1};
static const uint32_t DISCOVERY_ROTATION_MS = 1000;

void IMMasterRobot::register_continuous_switch(IMMasterRobotContinuousSwitch *continuous_switch) {
  if (continuous_switch == nullptr) {
    return;
  }
  this->continuous_switches_.push_back(continuous_switch);
}

void IMMasterRobot::set_controller_id(uint8_t first, uint8_t second, uint8_t third) {
  this->controller_id_[0] = first;
  this->controller_id_[1] = second;
  this->controller_id_[2] = third;
}

void IMMasterRobot::set_robot_id(uint8_t first, uint8_t second, uint8_t third) {
  this->robot_id_[0] = first;
  this->robot_id_[1] = second;
  this->robot_id_[2] = third;
  this->has_robot_id_ = true;
}

void IMMasterRobot::set_control_type(uint8_t control_type) {
  this->configured_control_type_ = control_type;
  this->active_control_type_ = control_type;
  this->has_configured_control_type_ = true;
  this->has_active_control_type_ = true;
}

void IMMasterRobot::setup() {
  if (this->search_types_.empty()) {
    this->search_types_.push_back(0x99);
    this->search_types_.push_back(0x98);
  }

  if (this->ble_ != nullptr) {
    this->ble_->enable();
  }

  if (this->ready() && this->keep_alive_) {
    this->send_stop();
  } else if (this->auto_discover_ && !this->has_robot_id_) {
    this->start_discovery();
  }
}

void IMMasterRobot::loop() {
  const uint32_t now = millis();

  if (this->continuous_action_active_ && this->continuous_timeout_ms_ > 0 &&
      this->time_reached_(now, this->continuous_deadline_ms_)) {
    ESP_LOGW(TAG, "Continuous action timed out, sending stop");
    this->send_stop();
  }

  if (this->discovery_active_ && this->time_reached_(now, this->discovery_deadline_ms_)) {
    ESP_LOGW(TAG, "Discovery timed out");
    this->discovery_active_ = false;
    this->queued_action_pending_ = false;
    this->queued_action_continuous_ = false;
    this->stop_advertising_();
    if (this->ready() && this->keep_alive_) {
      this->send_stop();
    }
  } else if (this->discovery_active_ && this->time_reached_(now, this->next_discovery_frame_ms_)) {
    this->begin_discovery_cycle_(now);
  }

  if (this->stop_scheduled_ && this->time_reached_(now, this->stop_deadline_ms_)) {
    this->stop_scheduled_ = false;
    this->send_stop();
  }

  if (this->advertising_stop_scheduled_ && this->time_reached_(now, this->advertising_stop_deadline_ms_)) {
    this->advertising_stop_scheduled_ = false;
    this->stop_advertising_();
  }
}

void IMMasterRobot::dump_config() {
  ESP_LOGCONFIG(TAG, "iM.Master Robot");
  ESP_LOGCONFIG(TAG, "  Controller ID: %02X %02X %02X", this->controller_id_[0], this->controller_id_[1],
                this->controller_id_[2]);
  ESP_LOGCONFIG(TAG, "  Protocol: %s", this->protocol_ == IM_MASTER_PROTOCOL_99LIVE ? "99live" : "992");
  ESP_LOGCONFIG(TAG, "  Manufacturer ID: 0x%04X", this->manufacturer_id_());
  ESP_LOGCONFIG(TAG, "  Auto discover: %s", YESNO(this->auto_discover_));
  ESP_LOGCONFIG(TAG, "  Keep alive: %s", YESNO(this->keep_alive_));
  if (this->continuous_timeout_ms_ > 0) {
    ESP_LOGCONFIG(TAG, "  Continuous timeout: %u ms", this->continuous_timeout_ms_);
  } else {
    ESP_LOGCONFIG(TAG, "  Continuous timeout: disabled");
  }
  if (this->has_robot_id_) {
    ESP_LOGCONFIG(TAG, "  Robot ID: %02X %02X %02X", this->robot_id_[0], this->robot_id_[1], this->robot_id_[2]);
  } else {
    ESP_LOGCONFIG(TAG, "  Robot ID: not discovered yet");
  }
  if (this->has_active_control_type_) {
    ESP_LOGCONFIG(TAG, "  Control type: 0x%02X", this->active_control_type_);
  } else {
    ESP_LOGCONFIG(TAG, "  Control type: waiting for discovery");
  }
}

bool IMMasterRobot::parse_device(const esp32_ble_tracker::ESPBTDevice &device) {
  if (!this->discovery_active_) {
    return false;
  }

  const auto &manufacturer_datas = device.get_manufacturer_datas();
  for (const auto &manufacturer_data : manufacturer_datas) {
    bool manufacturer_match = false;
    for (uint16_t response_manufacturer_id : RESPONSE_MANUFACTURER_IDS) {
      if (manufacturer_data.uuid == esp32_ble_tracker::ESPBTUUID::from_uint16(response_manufacturer_id)) {
        manufacturer_match = true;
        break;
      }
    }
    if (!manufacturer_match) {
      continue;
    }
    if (manufacturer_data.data.size() != 14) {
      continue;
    }
    if (manufacturer_data.data[12] != 0xD2) {
      continue;
    }
    if (!this->has_search_type_(manufacturer_data.data[13])) {
      continue;
    }

    std::array<uint8_t, 3> discovered_robot_id{
        manufacturer_data.data[3],
        manufacturer_data.data[4],
        manufacturer_data.data[5],
    };
    this->finish_discovery_(discovered_robot_id, manufacturer_data.data[13]);
    return false;
  }

  return false;
}

void IMMasterRobot::start_discovery() {
  if (this->ble_ == nullptr || this->ble_tracker_ == nullptr) {
    ESP_LOGE(TAG, "BLE dependencies are not configured");
    return;
  }

  this->ble_->enable();
  this->ble_tracker_->start_scan();
  this->stop_scheduled_ = false;
  this->advertising_stop_scheduled_ = false;
  this->clear_continuous_action_state_();

  const uint32_t now = millis();
  this->discovery_active_ = true;
  this->discovery_deadline_ms_ = now + this->discovery_timeout_ms_;
  this->discovery_search_index_ = 0;
  this->begin_discovery_cycle_(now);
  ESP_LOGI(TAG, "Discovery started");
}

bool IMMasterRobot::send_action(IMMasterAction action, uint32_t duration_ms) {
  return this->send_action_(action, duration_ms, false);
}

bool IMMasterRobot::start_continuous_action(IMMasterAction action) {
  if (!this->is_movement_action_(action)) {
    ESP_LOGW(TAG, "Continuous control is only supported for movement actions");
    return false;
  }
  return this->send_action_(action, 0, true);
}

bool IMMasterRobot::stop_continuous_action(IMMasterAction action) {
  if (!this->continuous_action_active_ || this->continuous_action_ != action) {
    this->sync_continuous_switches_();
    return true;
  }
  return this->send_stop();
}

bool IMMasterRobot::send_action_(IMMasterAction action, uint32_t duration_ms, bool continuous) {
  if (action == IM_MASTER_ACTION_DISCOVER) {
    this->queued_action_pending_ = false;
    this->queued_action_continuous_ = false;
    this->clear_continuous_action_state_();
    this->start_discovery();
    return true;
  }

  if (!this->ready()) {
    if (action == IM_MASTER_ACTION_STOP) {
      this->queued_action_pending_ = false;
      ESP_LOGW(TAG, "Stop ignored because the robot identity is not known yet");
      return false;
    }
    if (this->auto_discover_ || !this->has_robot_id_) {
      ESP_LOGW(TAG, "Robot identity missing, starting discovery before action");
      this->queued_action_pending_ = true;
      this->queued_action_continuous_ = continuous;
      this->queued_action_ = action;
      this->queued_action_duration_ms_ = duration_ms;
      this->start_discovery();
    } else {
      ESP_LOGW(TAG, "Robot ID or control type missing");
    }
    return false;
  }

  const auto payload = this->build_action_payload_(action);
  this->start_advertising_payload_(payload);

  this->stop_scheduled_ = false;
  this->advertising_stop_scheduled_ = false;

  if (action == IM_MASTER_ACTION_STOP) {
    this->clear_continuous_action_state_();
    if (!this->keep_alive_) {
      this->advertising_stop_scheduled_ = true;
      this->advertising_stop_deadline_ms_ = millis() + this->stop_hold_time_ms_;
    }
    return true;
  }

  if (continuous) {
    this->set_continuous_action_state_(action);
    return true;
  }

  this->clear_continuous_action_state_();
  const uint32_t effective_duration = duration_ms == 0 ? this->drive_duration_ms_ : duration_ms;
  this->stop_scheduled_ = true;
  this->stop_deadline_ms_ = millis() + effective_duration;
  return true;
}

bool IMMasterRobot::send_stop() { return this->send_action(IM_MASTER_ACTION_STOP, 0); }

bool IMMasterRobot::is_continuous_action_active(IMMasterAction action) const {
  return this->continuous_action_active_ && this->continuous_action_ == action;
}

bool IMMasterRobot::is_movement_action_(IMMasterAction action) const {
  switch (action) {
    case IM_MASTER_ACTION_FORWARD:
    case IM_MASTER_ACTION_BACKWARD:
    case IM_MASTER_ACTION_LEFT:
    case IM_MASTER_ACTION_RIGHT:
      return true;
    default:
      return false;
  }
}

uint16_t IMMasterRobot::manufacturer_id_() const {
  return (static_cast<uint16_t>(this->controller_id_[1]) << 8) | this->controller_id_[0];
}

uint8_t IMMasterRobot::make_pwd_val_(uint8_t value, uint8_t apwd) const {
  int adjusted = value;
  if (adjusted < apwd) {
    adjusted += 0x100;
  }
  return static_cast<uint8_t>((adjusted - apwd) & 0xFF);
}

uint8_t IMMasterRobot::make_crc_(uint8_t command_byte, uint8_t apwd) const {
  int ones = __builtin_popcount(command_byte);
  if (ones < apwd) {
    ones += 0x100;
  }
  return static_cast<uint8_t>(ones - apwd);
}

uint8_t IMMasterRobot::make_991_nibble_(int move, int steer) const {
  if (this->change_l_) {
    if (this->change_r_) {
      if (move == 1) {
        if (steer == 1) {
          return 0x5;
        }
        if (steer == -1) {
          return 0x9;
        }
        return 0x1;
      }
      if (move == -1) {
        if (steer == 1) {
          return 0x6;
        }
        if (steer == -1) {
          return 0xA;
        }
        return 0x2;
      }
      if (steer == 1) {
        return 0x4;
      }
      if (steer == -1) {
        return 0x8;
      }
      return 0x0;
    }
    if (move == 1) {
      if (steer == 1) {
        return 0x9;
      }
      if (steer == -1) {
        return 0x5;
      }
      return 0x1;
    }
    if (move == -1) {
      if (steer == 1) {
        return 0xA;
      }
      if (steer == -1) {
        return 0x6;
      }
      return 0x2;
    }
    if (steer == 1) {
      return 0x8;
    }
    if (steer == -1) {
      return 0x4;
    }
    return 0x0;
  }

  if (this->change_r_) {
    if (move == 1) {
      if (steer == 1) {
        return 0x6;
      }
      if (steer == -1) {
        return 0xA;
      }
      return 0x2;
    }
    if (move == -1) {
      if (steer == 1) {
        return 0x5;
      }
      if (steer == -1) {
        return 0x9;
      }
      return 0x1;
    }
    if (steer == 1) {
      return 0x4;
    }
    if (steer == -1) {
      return 0x8;
    }
    return 0x0;
  }

  if (move == 1) {
    if (steer == 1) {
      return 0xA;
    }
    if (steer == -1) {
      return 0x6;
    }
    return 0x2;
  }
  if (move == -1) {
    if (steer == 1) {
      return 0x9;
    }
    if (steer == -1) {
      return 0x5;
    }
    return 0x1;
  }
  if (steer == 1) {
    return 0x8;
  }
  if (steer == -1) {
    return 0x4;
  }
  return 0x0;
}

uint8_t IMMasterRobot::control_nibble_(IMMasterAction action) const {
  switch (action) {
    case IM_MASTER_ACTION_STOP:
      return this->make_991_nibble_(0, 0);
    case IM_MASTER_ACTION_FORWARD:
      return this->make_991_nibble_(1, 0);
    case IM_MASTER_ACTION_BACKWARD:
      return this->make_991_nibble_(-1, 0);
    case IM_MASTER_ACTION_LEFT:
      return this->make_991_nibble_(1, 1);
    case IM_MASTER_ACTION_RIGHT:
      return this->make_991_nibble_(1, -1);
    default:
      return this->make_991_nibble_(0, 0);
  }
}

uint8_t IMMasterRobot::command_byte_(IMMasterAction action) const {
  if (this->protocol_ == IM_MASTER_PROTOCOL_99LIVE) {
    switch (action) {
      case IM_MASTER_ACTION_STOP:
        return 0xC0;
      case IM_MASTER_ACTION_FORWARD:
        return 0xCA;
      case IM_MASTER_ACTION_BACKWARD:
        return 0xC5;
      case IM_MASTER_ACTION_LEFT:
        return 0xC9;
      case IM_MASTER_ACTION_RIGHT:
        return 0xC6;
      default:
        return 0xC0;
    }
  }

  return static_cast<uint8_t>(0xC0 | this->control_nibble_(action));
}

bool IMMasterRobot::has_search_type_(uint8_t search_type) const {
  for (uint8_t configured_search_type : this->search_types_) {
    if (configured_search_type == search_type) {
      return true;
    }
  }
  return false;
}

bool IMMasterRobot::time_reached_(uint32_t now, uint32_t deadline) const {
  return static_cast<int32_t>(now - deadline) >= 0;
}

std::string IMMasterRobot::format_hex_(const std::vector<uint8_t> &data) const {
  static const char hex[] = "0123456789ABCDEF";
  std::string out;
  out.reserve(data.size() * 3);
  for (size_t i = 0; i < data.size(); i++) {
    if (i != 0) {
      out.push_back(' ');
    }
    out.push_back(hex[(data[i] >> 4) & 0x0F]);
    out.push_back(hex[data[i] & 0x0F]);
  }
  return out;
}

std::vector<uint8_t> IMMasterRobot::wrap_manufacturer_data_(const std::vector<uint8_t> &payload) const {
  std::vector<uint8_t> data;
  data.reserve(payload.size() + 2);
  const uint16_t manufacturer_id = this->manufacturer_id_();
  data.push_back(static_cast<uint8_t>(manufacturer_id & 0xFF));
  data.push_back(static_cast<uint8_t>((manufacturer_id >> 8) & 0xFF));
  data.insert(data.end(), payload.begin(), payload.end());
  return data;
}

std::vector<uint8_t> IMMasterRobot::build_search_payload_(uint8_t search_type) const {
  std::vector<uint8_t> payload;
  payload.reserve(14);
  payload.push_back(this->controller_id_[2]);
  for (size_t i = 0; i < 11; i++) {
    payload.push_back(0x00);
  }
  payload.push_back(0xE1);
  payload.push_back(search_type);
  return payload;
}

std::vector<uint8_t> IMMasterRobot::build_action_payload_(IMMasterAction action) const {
  const uint8_t command_byte = this->command_byte_(action);
  const uint8_t pwd = this->make_pwd_val_(command_byte, 0x00);
  const uint8_t crc = this->make_pwd_val_(this->make_crc_(command_byte, 0x00), 0x00);

  std::vector<uint8_t> payload;
  payload.reserve(14);
  payload.push_back(this->controller_id_[2]);
  payload.push_back(this->robot_id_[0]);
  payload.push_back(this->robot_id_[1]);
  payload.push_back(this->robot_id_[2]);
  payload.push_back(0x00);
  payload.push_back(0x00);
  payload.push_back(0x00);
  payload.push_back(pwd);
  payload.push_back(0x00);
  payload.push_back(0x00);
  payload.push_back(pwd);
  payload.push_back(crc);
  payload.push_back(0xC3);
  payload.push_back(this->active_control_type_);
  return payload;
}

void IMMasterRobot::set_continuous_action_state_(IMMasterAction action) {
  this->continuous_action_active_ = true;
  this->continuous_action_ = action;
  if (this->continuous_timeout_ms_ > 0) {
    this->continuous_deadline_ms_ = millis() + this->continuous_timeout_ms_;
  } else {
    this->continuous_deadline_ms_ = 0;
  }
  this->sync_continuous_switches_();
}

void IMMasterRobot::clear_continuous_action_state_() {
  this->continuous_action_active_ = false;
  this->continuous_action_ = IM_MASTER_ACTION_STOP;
  this->continuous_deadline_ms_ = 0;
  this->sync_continuous_switches_();
}

void IMMasterRobot::sync_continuous_switches_() {
  for (auto *continuous_switch : this->continuous_switches_) {
    continuous_switch->publish_active(this->is_continuous_action_active(continuous_switch->get_action()));
  }
}

void IMMasterRobot::start_advertising_payload_(const std::vector<uint8_t> &payload) {
  if (this->ble_ == nullptr) {
    ESP_LOGE(TAG, "BLE component is not available");
    return;
  }

  const auto manufacturer_data = this->wrap_manufacturer_data_(payload);
  this->ble_->advertising_set_manufacturer_data(manufacturer_data);
  this->ble_->advertising_start();
  ESP_LOGD(TAG, "Advertising payload: %s", this->format_hex_(manufacturer_data).c_str());
}

void IMMasterRobot::stop_advertising_() {
  const esp_err_t err = esp_ble_gap_stop_advertising();
  if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
    ESP_LOGW(TAG, "Failed to stop advertising: %s", esp_err_to_name(err));
  }
}

void IMMasterRobot::begin_discovery_cycle_(uint32_t now) {
  if (this->search_types_.empty()) {
    return;
  }

  const uint8_t search_type = this->search_types_[this->discovery_search_index_ % this->search_types_.size()];
  this->discovery_search_index_++;
  this->next_discovery_frame_ms_ = now + DISCOVERY_ROTATION_MS;
  this->start_advertising_payload_(this->build_search_payload_(search_type));
  ESP_LOGD(TAG, "Discovery frame sent for search_type=0x%02X", search_type);
}

void IMMasterRobot::finish_discovery_(const std::array<uint8_t, 3> &robot_id, uint8_t response_type) {
  this->robot_id_ = robot_id;
  this->has_robot_id_ = true;
  if (!this->has_configured_control_type_) {
    this->active_control_type_ = response_type;
    this->has_active_control_type_ = true;
  } else {
    this->active_control_type_ = this->configured_control_type_;
    this->has_active_control_type_ = true;
  }

  this->discovery_active_ = false;
  this->stop_advertising_();

  ESP_LOGI(TAG, "Discovered robot_id=%02X %02X %02X response_type=0x%02X", this->robot_id_[0], this->robot_id_[1],
           this->robot_id_[2], response_type);

  if (this->queued_action_pending_) {
    const IMMasterAction queued_action = this->queued_action_;
    const uint32_t queued_duration = this->queued_action_duration_ms_;
    const bool queued_continuous = this->queued_action_continuous_;
    this->queued_action_pending_ = false;
    this->queued_action_continuous_ = false;
    if (queued_continuous) {
      this->start_continuous_action(queued_action);
    } else {
      this->send_action(queued_action, queued_duration);
    }
  } else if (this->keep_alive_) {
    this->send_stop();
  }
}

}  // namespace im_master_robot
}  // namespace esphome

#endif
