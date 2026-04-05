import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import button
from esphome.const import CONF_ID

from .. import CONF_IM_MASTER_ROBOT_ID, im_master_ns, IMMasterRobot


DEPENDENCIES = ["im_master_robot"]

CONF_ACTION = "action"
CONF_DURATION = "duration"

IMMasterAction = im_master_ns.enum("IMMasterAction")
IMMasterRobotActionButton = im_master_ns.class_(
    "IMMasterRobotActionButton",
    button.Button,
)

ACTIONS = {
    "discover": IMMasterAction.IM_MASTER_ACTION_DISCOVER,
    "stop": IMMasterAction.IM_MASTER_ACTION_STOP,
    "forward": IMMasterAction.IM_MASTER_ACTION_FORWARD,
    "backward": IMMasterAction.IM_MASTER_ACTION_BACKWARD,
    "left": IMMasterAction.IM_MASTER_ACTION_LEFT,
    "right": IMMasterAction.IM_MASTER_ACTION_RIGHT,
}

CONFIG_SCHEMA = button.button_schema(IMMasterRobotActionButton).extend(
    {
        cv.GenerateID(CONF_IM_MASTER_ROBOT_ID): cv.use_id(IMMasterRobot),
        cv.Required(CONF_ACTION): cv.enum(ACTIONS, lower=True),
        cv.Optional(CONF_DURATION): cv.positive_time_period_milliseconds,
    }
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await button.register_button(var, config)

    parent = await cg.get_variable(config[CONF_IM_MASTER_ROBOT_ID])
    cg.add(var.set_parent(parent))
    cg.add(var.set_action(config[CONF_ACTION]))

    if CONF_DURATION in config:
        cg.add(var.set_duration_ms(config[CONF_DURATION].total_milliseconds))
