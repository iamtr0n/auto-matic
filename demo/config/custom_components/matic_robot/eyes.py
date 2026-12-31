"""Not an AI: looks for the drawn person's red shirt and the drawn dog's pink collar."""

from homeassistant.components.ai_task import AITaskEntity, AITaskEntityFeature, GenDataTaskResult
from PIL import Image


def color(path, spot):
    return Image.open(path).convert("RGB").resize((680, 560)).getpixel(spot)


def shirt(path) -> bool:
    red, green, blue = color(path, (364, 212))
    return red > 130 and green < 70 and blue < 60


def dog(path) -> bool:
    red, green, blue = color(path, (436, 276))
    return red > 130 and green < 70 and blue > 60


class Eyes(AITaskEntity):
    _attr_name, _attr_unique_id = "Demo eyes", "demo_eyes"
    _attr_supported_features = AITaskEntityFeature.GENERATE_DATA | AITaskEntityFeature.SUPPORT_ATTACHMENTS

    async def _async_generate_data(self, task, chat_log):
        person = await self.hass.async_add_executor_job(shirt, task.attachments[0].path)
        if "dog or cat" in task.instructions:
            pet = await self.hass.async_add_executor_job(dog, task.attachments[0].path)
            return GenDataTaskResult(conversation_id=chat_log.conversation_id, data={"person": person, "pet": pet, "note": "A dog asleep on the couch" if pet else "Nothing unusual"})
        return GenDataTaskResult(conversation_id=chat_log.conversation_id, data={"person": person, "note": "Someone in a red sweater by the oven" if person else "Nothing unusual"})
