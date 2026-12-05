from telalaki.core.config import Environment, Settings
from telalaki.integrations.sms.base import SmsConfigError, SmsSender
from telalaki.integrations.sms.local_mailpit import LocalMailpitSms

LOCAL_ONLY = (Environment.LOCAL, Environment.TEST)


def sms_sender_from_settings(settings: Settings) -> SmsSender:
    provider = settings.sms_provider
    if provider == "local_mailpit":
        if settings.telalaki_env not in LOCAL_ONLY:
            raise SmsConfigError("local_mailpit SMS is allowed only in local/test")
        return LocalMailpitSms(settings.local_smtp_host, settings.local_smtp_port)
    raise SmsConfigError(
        f"SMS provider {provider!r} is not available: the production provider (AfroMessage, "
        "DOC-17 §5) is integrated in Phase 6. Set SMS_PROVIDER=local_mailpit for local use."
    )
