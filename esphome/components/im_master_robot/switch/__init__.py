import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import switch
from esphome.const import CONF_ID

from .. import CONF_IM_MASTER_ROBOT_ID, im_master_ns, IMMasterRobot


DEPENDENCIES = ["im_master_robot"]

CONF_ACTION = "action"

IMMasterAction = im_master_ns.enum("IMMasterAction")
IMMasterRobotContinuousSwitch = im_master_ns.class_(
    "IMMasterRobotContinuousSwitch",
    switch.Switch,
)

ACTIONS = {
    "forward": IMMasterAction.IM_MASTER_ACTION_FORWARD,
    "backward": IMMasterAction.IM_MASTER_ACTION_BACKWARD,
    "left": IMMasterAction.IM_MASTER_ACTION_LEFT,
    "right": IMMasterAction.IM_MASTER_ACTION_RIGHT,
}

CONFIG_SCHEMA = switch.switch_schema(
    IMMasterRobotContinuousSwitch,
    block_inverted=True,
    default_restore_mode="ALWAYS_OFF",
).extend(
    {
        cv.GenerateID(CONF_IM_MASTER_ROBOT_ID): cv.use_id(IMMasterRobot),
        cv.Required(CONF_ACTION): cv.enum(ACTIONS, lower=True),
    }
)


async def to_code(config):
    var = await switch.new_switch(config)

    parent = await cg.get_variable(config[CONF_IM_MASTER_ROBOT_ID])
    cg.add(var.set_parent(parent))
    cg.add(var.set_action(config[CONF_ACTION]))
    cg.add(parent.register_continuous_switch(var))
