from email.utils import parseaddr

from azure.communication.email import EmailClient
from azure.core.exceptions import AzureError
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


def _addresses(addresses):
    recipients = []
    for value in addresses:
        name, address = parseaddr(value)
        recipient = {"address": address}
        if name:
            recipient["displayName"] = name
        recipients.append(recipient)
    return recipients


class AzureEmailBackend(BaseEmailBackend):
    """Deliver DocTrack's text account emails over Azure's HTTPS API."""

    def __init__(self, timeout=None, **kwargs):
        super().__init__(**kwargs)
        self.timeout = timeout if timeout is not None else 15

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        sent = 0
        try:
            with EmailClient.from_connection_string(
                settings.AZURE_EMAIL_CONNECTION_STRING,
                connection_timeout=self.timeout,
                read_timeout=self.timeout,
            ) as client:
                for message in email_messages:
                    if not message.recipients():
                        continue
                    if message.attachments or getattr(message, "alternatives", ()):
                        raise ValueError("The Azure account email backend accepts plain text only.")
                    payload = {
                        "senderAddress": parseaddr(message.from_email)[1],
                        "recipients": {
                            "to": _addresses(message.to),
                            "cc": _addresses(message.cc),
                            "bcc": _addresses(message.bcc),
                        },
                        "content": {"subject": message.subject, "plainText": message.body},
                    }
                    if message.reply_to:
                        payload["replyTo"] = _addresses(message.reply_to)
                    result = client.begin_send(payload).result(timeout=self.timeout)
                    if result and result.get("status") == "Succeeded":
                        sent += 1
                    elif not self.fail_silently:
                        raise RuntimeError("Azure did not accept the email for delivery.")
        except (AzureError, TimeoutError):
            if not self.fail_silently:
                raise RuntimeError("Azure email delivery failed.") from None
        return sent
