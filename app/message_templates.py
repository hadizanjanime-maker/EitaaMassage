"""Small helpers for composing per-recipient message text."""


def personalize_message(template, recipient_name):
    """Replace the supported recipient-name token without retaining message content."""
    return str(template or "").replace("{name}", str(recipient_name or "").strip())
