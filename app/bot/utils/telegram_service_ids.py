from typing import Final

# Sender of channel posts forwarded to the linked discussion group
CHANNEL_POST_USER_ID: Final[int] = 777000
# `@GroupAnonymousBot`: sender of messages of anonymous group admins
ANONYMOUS_ADMIN_USER_ID: Final[int] = 1087968824

SERVICE_IDS: Final[frozenset[int]] = frozenset({CHANNEL_POST_USER_ID, ANONYMOUS_ADMIN_USER_ID})
