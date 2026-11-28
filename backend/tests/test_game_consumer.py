# mypy: disable-error-code="no-untyped-call"
import asyncio
import json

from asgiref.testing import ApplicationCommunicator
from django.test import override_settings

from game_server.consumer import GameConsumer


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
def test_game_websocket() -> None:
    async def run() -> None:
        consumer = GameConsumer()

        communicator = ApplicationCommunicator(
            consumer,
            {
                "type": "websocket",
                "path": "/ws/game/",
                "headers": [],
            },
        )

        await communicator.send_input(
            {
                "type": "websocket.connect",
            }
        )

        response = await communicator.receive_output()
        assert response["type"] == "websocket.accept"

        await communicator.send_input(
            {
                "type": "websocket.receive",
                "text": json.dumps(
                    {
                        "type": "join",
                        "mode": "local",
                    }
                ),
            }
        )

        response = await communicator.receive_output()
        message = json.loads(response["text"])

        assert message["type"] == "state"
        assert consumer.room.has_players()

        task = consumer.room.loop_task
        assert task is not None
        assert not task.done()

        await communicator.send_input(
            {
                "type": "websocket.disconnect",
                "code": 1000,
            }
        )

        await communicator.wait()

        assert not consumer.room.has_players()
        assert consumer.room.loop_task is None
        assert task.done()

    asyncio.run(run())
