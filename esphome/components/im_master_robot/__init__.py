import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import esp32_ble, esp32_ble_tracker
from esphome.const import CONF_ID, CONF_PROTOCOL


AUTO_LOAD = ["button", "switch"]
DEPENDENCIES = ["esp32_ble", "esp32_ble_tracker"]
MULTI_CONF = True

CONF_AUTO_DISCOVER = "auto_discover"
CONF_BLE_ID = "ble_id"
CONF_BLE_TRACKER_ID = "ble_tracker_id"
CONF_CHANGE_L = "change_l"
CONF_CHANGE_R = "change_r"
CONF_CONTROL_TYPE = "control_type"
CONF_CONTINUOUS_TIMEOUT = "continuous_timeout"
CONF_CONTROLLER_ID = "controller_id"
CONF_DISCOVERY_TIMEOUT = "discovery_timeout"
CONF_DRIVE_DURATION = "drive_duration"
CONF_IM_MASTER_ROBOT_ID = "im_master_robot_id"
CONF_KEEP_ALIVE = "keep_alive"
CONF_ROBOT_ID = "robot_id"
CONF_SEARCH_TYPES = "search_types"
CONF_STOP_HOLD_TIME = "stop_hold_time"

im_master_ns = cg.esphome_ns.namespace("im_master_robot")
IMMasterProtocol = im_master_ns.enum("IMMasterProtocol")
IMMasterRobot = im_master_ns.class_(
    "IMMasterRobot",
    cg.Component,
)

PROTOCOLS = {
    "99live": IMMasterProtocol.IM_MASTER_PROTOCOL_99LIVE,
    "992": IMMasterProtocol.IM_MASTER_PROTOCOL_992,
}


def _validate_byte_list(length):
    def validator(value):
        value = cv.ensure_list(cv.hex_uint8_t)(value)
        return cv.Length(min=length, max=length)(value)

    return validator


CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(IMMasterRobot),
        cv.GenerateID(CONF_BLE_ID): cv.use_id(esp32_ble.ESP32BLE),
        cv.GenerateID(CONF_BLE_TRACKER_ID): cv.use_id(esp32_ble_tracker.ESP32BLETracker),
        cv.Required(CONF_CONTROLLER_ID): _validate_byte_list(3),
        cv.Optional(CONF_ROBOT_ID): _validate_byte_list(3),
        cv.Optional(CONF_CONTROL_TYPE): cv.hex_uint8_t,
        cv.Optional(CONF_SEARCH_TYPES, default=[0x99, 0x98]): cv.All(
            cv.ensure_list(cv.hex_uint8_t),
            cv.Length(min=1),
        ),
        cv.Optional(CONF_PROTOCOL, default="99live"): cv.enum(PROTOCOLS, lower=True),
        cv.Optional(CONF_CHANGE_L, default=False): cv.boolean,
        cv.Optional(CONF_CHANGE_R, default=False): cv.boolean,
        cv.Optional(CONF_AUTO_DISCOVER, default=False): cv.boolean,
        cv.Optional(CONF_KEEP_ALIVE, default=True): cv.boolean,
        cv.Optional(CONF_DRIVE_DURATION, default="800ms"): cv.positive_time_period_milliseconds,
        cv.Optional(CONF_STOP_HOLD_TIME, default="500ms"): cv.positive_time_period_milliseconds,
        cv.Optional(CONF_CONTINUOUS_TIMEOUT): cv.positive_time_period_milliseconds,
        cv.Optional(CONF_DISCOVERY_TIMEOUT, default="15s"): cv.positive_time_period_milliseconds,
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)

    cg.add_define("USE_ESP32_BLE_ADVERTISING")
    cg.add_define("USE_ESP32_BLE_UUID")

    ble = await cg.get_variable(config[CONF_BLE_ID])
    cg.add(var.set_ble(ble))

    ble_tracker = await cg.get_variable(config[CONF_BLE_TRACKER_ID])
    cg.add(var.set_ble_tracker(ble_tracker))
    await esp32_ble_tracker.register_ble_device(
        var, {esp32_ble_tracker.CONF_ESP32_BLE_ID: config[CONF_BLE_TRACKER_ID]}
    )

    controller_id = config[CONF_CONTROLLER_ID]
    cg.add(var.set_controller_id(controller_id[0], controller_id[1], controller_id[2]))

    if CONF_ROBOT_ID in config:
        robot_id = config[CONF_ROBOT_ID]
        cg.add(var.set_robot_id(robot_id[0], robot_id[1], robot_id[2]))

    if CONF_CONTROL_TYPE in config:
        cg.add(var.set_control_type(config[CONF_CONTROL_TYPE]))

    for search_type in config[CONF_SEARCH_TYPES]:
        cg.add(var.add_search_type(search_type))

    cg.add(var.set_protocol(config[CONF_PROTOCOL]))
    cg.add(var.set_change_l(config[CONF_CHANGE_L]))
    cg.add(var.set_change_r(config[CONF_CHANGE_R]))
    cg.add(var.set_auto_discover(config[CONF_AUTO_DISCOVER]))
    cg.add(var.set_keep_alive(config[CONF_KEEP_ALIVE]))
    cg.add(var.set_drive_duration_ms(config[CONF_DRIVE_DURATION].total_milliseconds))
    cg.add(var.set_stop_hold_time_ms(config[CONF_STOP_HOLD_TIME].total_milliseconds))
    if CONF_CONTINUOUS_TIMEOUT in config:
        cg.add(var.set_continuous_timeout_ms(config[CONF_CONTINUOUS_TIMEOUT].total_milliseconds))
    cg.add(var.set_discovery_timeout_ms(config[CONF_DISCOVERY_TIMEOUT].total_milliseconds))
