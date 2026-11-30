from enum import Enum


class ActivityStatus(str, Enum):
    """Live activity this computer observes, as the backend's ``ComputingActivityStatus``.

    The backend also has ``maintaining``. The agent never reports it: maintenance is a Downtime window
    that people schedule in the lab app, and the backend shows ``maintaining`` from that window.
    """

    OFFLINE = "offline"
    FREE = "free"
    ACTIVE = "active"
    INACTIVE = "inactive"
