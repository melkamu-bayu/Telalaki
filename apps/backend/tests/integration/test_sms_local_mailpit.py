"""The local SMS sender really delivers to Mailpit (local development only)."""

import os
import uuid

import httpx
import pytest

from telalaki.core.config import Settings
from telalaki.integrations.sms import sms_sender_from_settings

pytestmark = pytest.mark.integration


async def test_local_sms_reaches_mailpit() -> None:
    settings = Settings(sms_provider="local_mailpit")  # type: ignore[call-arg]
    sender = sms_sender_from_settings(settings)
    marker = f"code-check-{uuid.uuid4()}"
    message_id = await sender.send("+251911000000", f"Your Telalaki code is 123456. {marker}")
    assert message_id.startswith("local-")
    api = os.environ["MAILPIT_API_URL"]
    async with httpx.AsyncClient(base_url=api) as client:
        r = await client.get("/api/v1/search", params={"query": marker})
    r.raise_for_status()
    messages = r.json()["messages"]
    assert len(messages) == 1
    assert messages[0]["Subject"] == "[LOCAL SMS] to +251911000000"
