from PySide6.QtWidgets import QDialog


def fit_dialog_height(dialog: QDialog) -> None:
    """Grow a dialog so word-wrapped labels shown at runtime are not clipped.

    The generated UI files set an explicit minimum size, which overrides the
    layout minimum, so a label that becomes visible (or gets longer text) would
    be squeezed over its neighbours. The base minimum height is remembered and
    restored when the extra content is hidden again.
    """
    layout = dialog.layout()
    if layout is None:
        return
    base = dialog.property("_base_min_height")
    if base is None:
        base = dialog.minimumHeight()
        dialog.setProperty("_base_min_height", base)
    layout.activate()
    needed = layout.totalHeightForWidth(dialog.width())
    if needed < 0:
        needed = layout.sizeHint().height()
    dialog.setMinimumHeight(max(int(base), needed))
    if dialog.height() < dialog.minimumHeight():
        dialog.resize(dialog.width(), dialog.minimumHeight())
    elif dialog.height() > needed and dialog.height() > base:
        dialog.resize(dialog.width(), max(int(base), needed))
