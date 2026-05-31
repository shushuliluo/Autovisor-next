"""Reusable behavior modules for building course plugins.

**Concrete behaviours** (stateless DOM helpers)::

    from autovisor.core.behaviors import (
        VideoBehavior,
        NavigationBehavior,
        PopupHandler,
    )

**Abstract contracts** (define *what* a plugin must do)::

    from autovisor.core.behaviors import (
        LessonProgressContract,
        CatalogContract,
        VideoPlaybackContract,
        LoginContract,
        ProgressInfo,
    )

**Template methods** (concrete loops that use contracts)::

    from autovisor.core.behaviors import (
        LessonPoller,
        CatalogParser,
    )
"""

from .video import VideoBehavior
from .navigation import NavigationBehavior
from .popups import PopupHandler
from .contracts import (
    ProgressInfo,
    LessonProgressContract,
    CatalogContract,
    VideoPlaybackContract,
    LoginContract,
    LessonPoller,
    CatalogParser,
)

__all__ = [
    # Concrete behaviours
    "VideoBehavior",
    "NavigationBehavior",
    "PopupHandler",
    # Abstract contracts
    "ProgressInfo",
    "LessonProgressContract",
    "CatalogContract",
    "VideoPlaybackContract",
    "LoginContract",
    "LessonPoller",
    "CatalogParser",
]
