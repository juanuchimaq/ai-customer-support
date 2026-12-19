import logging
from email.utils import parseaddr

from app import db
from app.gmail import PROCESSED_LABEL, Gmail, get_body, get_headers

logger = logging.getLogger(__name__)


def handle_message(gmail: Gmail, message_id: str, *, reply_ticket_id: int | None = None) -> bool:
    event = db.start_event(message_id)
    if event is None:
        return False
    if event["status"] != "processing":
        gmail.add_label(message_id, PROCESSED_LABEL)
        return False
    try:
        if reply_ticket_id is None:
            status, result = process(gmail, message_id)
        else:
            save_sent_reply(gmail, message_id, reply_ticket_id)
            status, result = "processed", {"action": "saved", "direction": "out"}
        db.finish_event(event["id"], status, result)
    except Exception as error:
        db.fail_event(event["id"], str(error))
        raise
    logger.info("%s %s %s", message_id, status, result)
    gmail.add_label(message_id, PROCESSED_LABEL)
    return True


def process(gmail: Gmail, message_id: str) -> tuple[str, dict]:
    message = gmail.get_message(message_id)
    headers = get_headers(message)
    sender = parseaddr(headers.get("from", ""))[1]

    ticket_id = db.upsert_ticket(message["threadId"], sender, headers.get("subject", ""))
    db.save_message(ticket_id, message_id, "in", sender, get_body(message))
    return "processed", {"action": "saved"}


def save_sent_reply(gmail: Gmail, message_id: str, ticket_id: int) -> None:
    message = gmail.get_message(message_id)
    sender = parseaddr(get_headers(message).get("from", ""))[1] or gmail.address
    db.save_message(ticket_id, message_id, "out", sender, get_body(message))
