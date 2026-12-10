"""Preference-driven font size for FreeCAD's Tasks panel.

FreeCAD does not expose a font-size setting for the task panel (the dock
that shows task dialogs such as sketch editing, Part primitives, etc.).
On macOS its default text is often uncomfortably small.

This module adds a page under Preferences/Settings > Display > Task panel and
stores the chosen size in the user parameters.

The size is applied to the ``Gui::TaskView::TaskView`` widget and to any child
that does not pick up the size through inheritance. Some task widgets (for
example the collapsible group headers) copy their font when created, so sizes
are checked when task widgets are built or shown, with a periodic fallback.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:  # PySide6 (FreeCAD 26.x)
    from shiboken6 import isValid as _is_alive
except ImportError:  # pragma: no cover - PySide2 fallback
    try:
        from shiboken2 import isValid as _is_alive
    except ImportError:

        def _is_alive(_widget):
            return True


PREF_GROUP = "User parameter:BaseApp/Preferences/Mod/TaskPanelFont"
PREF_ENABLED = "Enabled"
PREF_SIZE = "PointSize"

DEFAULT_SIZE = 16.0
MIN_SIZE = 6
MAX_SIZE = 96

TASK_VIEW_CLASS = "Gui::TaskView::TaskView"
REFRESH_INTERVAL_MS = 750

# id(widget) -> (widget, original QFont, original widget had explicit font)
_modified = {}
_timer = None
_watcher = None


def _prefs():
    return FreeCAD.ParamGet(PREF_GROUP)


def _app_font_size():
    """Return FreeCAD's normal UI font size in points."""
    app = QtWidgets.QApplication.instance()
    if app is None:
        return DEFAULT_SIZE
    size = app.font().pointSizeF()
    return size if size > 0 else DEFAULT_SIZE


def _default_size():
    """Default to 16 pt, but never shrink a larger system font."""
    return max(DEFAULT_SIZE, round(_app_font_size()))


def get_preferences():
    """Return ``(enabled, point_size)`` from the user parameters."""
    group = _prefs()
    enabled = group.GetBool(PREF_ENABLED, True)
    size = group.GetInt(PREF_SIZE, int(_default_size()))
    size = max(MIN_SIZE, min(MAX_SIZE, size))
    return enabled, float(size)


def set_preferences(enabled, size):
    """Persist the settings in the user parameters."""
    group = _prefs()
    group.SetBool(PREF_ENABLED, bool(enabled))
    group.SetInt(PREF_SIZE, int(round(size)))


def _task_views():
    """Return all task view widgets currently in the main window."""
    main_window = FreeCADGui.getMainWindow()
    if main_window is None:
        return []

    views = [
        widget
        for widget in main_window.findChildren(QtWidgets.QWidget)
        if widget.metaObject().className() == TASK_VIEW_CLASS
    ]
    if views:
        return views

    # Fallback for layouts/versions where the class name lookup fails.
    dock = main_window.findChild(QtWidgets.QDockWidget, "Tasks")
    content = dock.widget() if dock is not None else None
    return [content] if content is not None else []


def _iter_widget_tree(root):
    stack = [root]
    while stack:
        widget = stack.pop()
        yield widget
        stack.extend(
            child
            for child in widget.children()
            if isinstance(child, QtWidgets.QWidget)
        )


def _prune_dead_widgets():
    for key, entry in list(_modified.items()):
        if not _is_alive(entry[0]):
            del _modified[key]


def _apply_to_view(view, size):
    # Setting a parent's font can immediately change its children's resolved
    # fonts. Capture candidates before changing any fonts in this tree.
    pending = []
    widgets = set()
    for widget in _iter_widget_tree(view):
        widgets.add(widget)
        font = widget.font()
        if font.pointSizeF() != size:
            key = id(widget)
            original = None
            if key not in _modified:
                original = (
                    widget,
                    QtGui.QFont(font),
                    widget.testAttribute(QtCore.Qt.WA_SetFont),
                )
            pending.append((widget, key, original))

    changed = False
    for widget, key, original in pending:
        if not _is_alive(widget):
            continue
        font = widget.font()
        if font.pointSizeF() == size:
            continue  # The parent already supplied the requested size.
        font.setPointSizeF(size)
        if original is not None:
            _modified[key] = original
        widget.setFont(font)
        changed = True

    if changed and _is_alive(view):
        view.updateGeometry()
        view.update()
    return widgets


def _restore_fonts():
    """Restore fonts changed by the add-on and return whether any were reset."""
    restored = False
    for widget, original, had_explicit_font in _modified.values():
        if not _is_alive(widget):
            continue
        try:
            widget.setFont(QtGui.QFont(original) if had_explicit_font else QtGui.QFont())
            restored = True
        except RuntimeError:
            pass
    _modified.clear()
    return restored


def apply_saved_font():
    """Apply the stored font size to every task view.

    Returns ``True`` when at least one task view was found.
    """
    global _watcher
    enabled, size = get_preferences()
    views = _task_views()

    if enabled:
        if _watcher is None:
            _watcher = _TaskWidgetWatcher()
        widgets = set()
        for view in views:
            widgets.update(_apply_to_view(view, size))
        _watcher.set_widgets(widgets, views, size)
        _prune_dead_widgets()
    else:
        if _watcher is not None:
            _watcher.set_widgets(set())
        if _restore_fonts():
            for view in views:
                if _is_alive(view):
                    view.updateGeometry()
                    view.update()

    return bool(views)


def _refresh():
    try:
        apply_saved_font()
    except Exception as exc:
        _stop_refreshing(exc)


def _stop_refreshing(exc):
    """Stop both refresh paths after an error so it is only reported once."""
    FreeCAD.Console.PrintWarning(f"FixTaskFont: could not apply font size: {exc}\n")
    if _timer is not None:
        _timer.stop()
    if _watcher is not None:
        _watcher.set_widgets(set())


class _TaskWidgetWatcher(QtCore.QObject):
    """Resize widgets before their first paint and queue a follow-up check."""

    def __init__(self):
        super().__init__()
        self._widgets = set()
        self._views = set()
        self._size = None
        self._queued = QtCore.QTimer(self)
        self._queued.setSingleShot(True)
        self._queued.timeout.connect(_refresh)

    def set_widgets(self, widgets, views=(), size=None):
        self._views = set(views)
        self._size = size
        for widget in self._widgets - widgets:
            if _is_alive(widget):
                widget.removeEventFilter(self)
        self._widgets.intersection_update(widgets)
        self._watch(widgets - self._widgets)
        if not self._widgets:
            self._queued.stop()

    def _watch(self, widgets):
        for widget in widgets:
            if widget not in self._widgets and _is_alive(widget):
                widget.installEventFilter(self)
                self._widgets.add(widget)

    def _resize_for_show(self, widget):
        # Start at the highest ancestor that needs resizing, and check that
        # the widget hasn't been moved out of the Tasks panel since discovery.
        root = widget
        while widget is not None:
            if widget.font().pointSizeF() != self._size:
                root = widget
            if widget in self._views:
                _apply_to_view(root, self._size)
                return
            widget = widget.parentWidget()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QtCore.QEvent.ChildPolished, QtCore.QEvent.Show):
            return False
        try:
            if kind == QtCore.QEvent.ChildPolished:
                child = event.child()
                if isinstance(child, QtWidgets.QWidget):
                    self._watch(_iter_widget_tree(child))
            elif self._size is not None and watched.font().pointSizeF() != self._size:
                # A queued refresh alone can run after the first paint.
                self._resize_for_show(watched)
            if not self._queued.isActive():
                # Catch any font changes FreeCAD makes while opening the dialog.
                self._queued.start(0)
        except Exception as exc:
            _stop_refreshing(exc)
        return False


def _ensure_timer():
    """Run the fallback refresh loop only while a custom size is enabled."""
    global _timer
    if _timer is None:
        _timer = QtCore.QTimer()
        _timer.setInterval(REFRESH_INTERVAL_MS)
        _timer.timeout.connect(_refresh)

    enabled, _size = get_preferences()
    if enabled:
        if not _timer.isActive():
            _timer.start()
    elif _timer.isActive():
        _timer.stop()


class TaskPanelFontPage:
    """Preference page shown under Display > Task panel."""

    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle("Task panel")
        self.form.setObjectName("TaskPanelFontPage")

        layout = QtWidgets.QVBoxLayout(self.form)

        description = QtWidgets.QLabel(
            "Change the text size used inside FreeCAD's Tasks panel. This only "
            "affects task dialogs, not the rest of the interface."
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        self.use_custom = QtWidgets.QCheckBox(
            "Use a custom font size for the Tasks panel"
        )
        layout.addWidget(self.use_custom)

        size_row = QtWidgets.QHBoxLayout()
        size_row.addSpacing(24)
        size_row.addWidget(QtWidgets.QLabel("Font size:"))
        self.size_spin = QtWidgets.QSpinBox()
        self.size_spin.setRange(MIN_SIZE, MAX_SIZE)
        self.size_spin.setSingleStep(1)
        self.size_spin.setSuffix(" pt")
        self.size_spin.setToolTip("Point size used by the Tasks panel")
        size_row.addWidget(self.size_spin)
        size_row.addStretch(1)
        layout.addLayout(size_row)

        layout.addWidget(QtWidgets.QLabel("Preview:"))
        self.preview = QtWidgets.QLabel()
        self.preview.setWordWrap(True)
        self.preview.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.preview.setMargin(8)
        layout.addWidget(self.preview)

        hint = QtWidgets.QLabel(
            "Uncheck the box to use FreeCAD's normal UI font. Click Apply or OK "
            "to update task panels that are already open."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)

        self.use_custom.toggled.connect(self._update_state)
        self.size_spin.valueChanged.connect(self._update_preview)
        self._load_values()

    def _load_values(self):
        enabled, size = get_preferences()
        self.use_custom.setChecked(enabled)
        self.size_spin.setValue(int(round(size)))
        self._update_state(enabled)

    def _update_state(self, enabled=None):
        if enabled is None:
            enabled = self.use_custom.isChecked()
        self.size_spin.setEnabled(enabled)
        self._update_preview()

    def _update_preview(self, *_args):
        if self.use_custom.isChecked():
            size = float(self.size_spin.value())
            label = f"Example task panel text — {size:g} pt"
        else:
            size = _app_font_size()
            label = f"Example task panel text — FreeCAD default ({size:g} pt)"

        font = QtGui.QFont(QtWidgets.QApplication.font())
        font.setPointSizeF(size)
        self.preview.setFont(font)
        self.preview.setText(label)

    def loadSettings(self):
        self._load_values()

    def saveSettings(self):
        set_preferences(self.use_custom.isChecked(), self.size_spin.value())
        try:
            apply_saved_font()
        finally:
            _ensure_timer()


def register():
    """Add the preference page once per FreeCAD session."""
    if getattr(FreeCADGui, "_TaskPanelFontPageRegistered", False):
        return
    FreeCADGui.addPreferencePage(TaskPanelFontPage, "Display")
    setattr(FreeCADGui, "_TaskPanelFontPageRegistered", True)


def _startup_apply():
    try:
        apply_saved_font()
    except Exception as exc:  # Do not break FreeCAD startup because of an addon.
        FreeCAD.Console.PrintWarning(f"FixTaskFont: could not apply font size: {exc}\n")
    _ensure_timer()


def start():
    """Called once from InitGui.py when the GUI is loading."""
    try:
        register()
    except Exception as exc:
        FreeCAD.Console.PrintWarning(f"FixTaskFont: could not add preference page: {exc}\n")
    QtCore.QTimer.singleShot(0, _startup_apply)


def debug_report():
    """Print the fonts of the Tasks panel widgets (for troubleshooting)."""
    enabled, size = get_preferences()
    print(f"FixTaskFont: enabled={enabled} size={size}")
    for view in _task_views():
        print(f"view {view.objectName()!r} font={view.font().pointSizeF()}")
        for widget in _iter_widget_tree(view):
            text = ""
            for attr in ("text", "title"):
                try:
                    value = getattr(widget, attr)()
                except Exception:
                    continue
                if value:
                    text = f" {attr}={value!r}"
                    break
            print(
                f"  {widget.metaObject().className()} "
                f"font={widget.font().pointSizeF()} "
                f"explicit={widget.testAttribute(QtCore.Qt.WA_SetFont)}{text}"
            )
