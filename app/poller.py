import logging
import time

from httplib2 import ServerNotFoundError

from app.config import settings
from app.db import is_dns_error, ticket_ids_by_thread
from app.gmail import Gmail
from app.pipeline import handle_message, save_sent_reply

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("poller")


def log_failure(error: Exception, context: str) -> None:
    if isinstance(error, ServerNotFoundError) or is_dns_error(error):
        logger.warning("%s: DNS lookup failed. %s", context, error)
    else:
        logger.exception("%s", context)


def poll_once() -> int:
    gmail = Gmail()
    message_ids = gmail.list_new_message_ids()
    handled = 0
    for message_id in message_ids:
        try:
            handle_message(gmail, message_id)
        except Exception as error:
            # One bad email must not stop the loop.
            log_failure(error, f"Failed to process {message_id}")
        else:
            handled += 1
    # Inbox processing can create the ticket for a reply that's already in Sent.
    tickets = ticket_ids_by_thread()
    if tickets:
        for message in gmail.list_pending_sent():
            ticket_id = tickets.get(message["threadId"])
            if ticket_id is None:
                continue
            try:
                save_sent_reply(gmail, message["id"], ticket_id)
            except Exception as error:
                log_failure(error, f"Failed to save outgoing message {message['id']}")
            else:
                handled += 1
    return handled


def main() -> None:
    logger.info("Polling every %s seconds", settings.poll_interval_seconds)
    while True:
        try:
            count = poll_once()
            if count:
                logger.info("Handled %s new messages", count)
        except Exception as error:
            log_failure(error, "Poll failed")
        time.sleep(settings.poll_interval_seconds)


if __name__ == "__main__":
    main()
