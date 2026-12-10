# FixTaskFont — Code Walkthrough

FixTaskFont changes the point size inside FreeCAD’s Tasks panel without
changing the application-wide font. Most task widgets can inherit the size;
the add-on only sets a font on widgets that don’t. The main complication is
doing that early enough for newly opened dialogs, without making the change
permanent when the override is turned off.

## 1. Startup and preferences

[`InitGui.py`](InitGui.py) is the entry point FreeCAD runs at GUI startup. It
imports [`TaskPanelFont.py`](TaskPanelFont.py) and calls `start()`. Keeping the
work in an imported module avoids the namespace quirks of FreeCAD executing
`InitGui.py` with `exec()`.

`start()` registers the preference page once per session with
`addPreferencePage(..., "Display")`, so it appears as **Display → Task panel**
alongside FreeCAD’s own UI settings. The API accepts only a group name, so the
page cannot be nested inside the existing **UI** page. It then schedules the
first application of the saved size with `QTimer.singleShot(0, ...)`. That
defers the lookup until control returns to the GUI event loop. If the Tasks
view still isn’t available, the recurring fallback can find it later.

`TaskPanelFontPage` exposes a `.form` widget and the `loadSettings()` and
`saveSettings()` methods FreeCAD calls. Changing the checkbox or spin box
updates the preview only. **Apply** or **OK** saves the settings, updates
open task dialogs, and starts or stops the fallback timer as needed.

FreeCAD stores `Enabled` and `PointSize` under
`BaseApp/Preferences/Mod/TaskPanelFont`. The override starts enabled by
default. The initial size is 16 pt or the rounded application font size,
whichever is larger; the accepted range is 6–96 pt.

## 2. Finding exactly what to resize

`_task_views()` looks through the main window for Qt widgets whose C++ class
name is `Gui::TaskView::TaskView`. Only when there are no exact matches does
it try the contents of a dock named `Tasks`. Doing the lookup in this order
avoids restyling a wider dock wrapper or visiting the same view twice.

`_iter_widget_tree()` walks each selected widget tree, parent before child.
It visits only `QWidget` objects. Neither font changes nor the event filters
are installed application-wide.

## 3. Applying the size without breaking inheritance

`_apply_to_view()` scans the tree once, then revisits only the candidates:

1. **Collect before changing anything.** Find the widgets whose current point
   size differs from the requested size. For candidates not already tracked,
   capture their current `QFont` and whether `WA_SetFont` is set, which tells
   us whether the widget has an explicit font.
2. **Apply parents first and check again.** A child that now inherits the
   requested size is left alone. If its size still differs, change the point
   size on a copy of its current font, keeping attributes such as bold and
   italic. Save the first snapshot in `_modified` only when the add-on is
   actually going to call `setFont()` on that widget.

The order matters. A bold label can specify its weight but still inherit its
size. If its parent is enlarged before the label’s original font is captured,
the snapshot may already contain the enlarged size. Restoring that snapshot
would then leave the label bigger than it was before.

A pass with no font changes doesn’t request a layout update or repaint.
`_apply_to_view()` also returns the widgets it visited, so the caller can
update the event filters without walking the same tree again.

## 4. Opening a new sketch without a flash

A newly built task dialog can contain a header with its own small font. If
the add-on relies on the 750 ms timer, the header can paint at that size and
visibly jump when the timer runs. Even a zero-delay refresh queued while the
dialog is being built can run *after* the first paint.

`_TaskWidgetWatcher` handles this through Qt event filters scoped to the Tasks
widget trees:

| When | What the watcher does |
| --- | --- |
| Qt sends `ChildPolished` to a watched widget | Starts watching the new child and its existing descendants. It does not resize the child while it is still being set up. |
| Qt sends `Show` to a watched widget whose size doesn’t match | Checks that the widget is still inside a known Tasks view, then resizes synchronously, before the widget paints. It starts at the highest ancestor that needs resizing, so children can inherit where possible. |
| Either event occurs | Queues one zero-delay refresh for the burst of events, to catch font changes FreeCAD makes during dialog setup. The filter does not consume the events. |

The **750 ms timer** is still a fallback, for example when FreeCAD creates a
new Tasks view outside the currently watched tree. Both the queued refresh
and the fallback call `apply_saved_font()`, which rediscovers the views,
applies the current setting, and updates the set of watched widgets. That
keeps the timer independent of how each workbench builds its dialogs.

## 5. Turning the override off

When the user unchecks the option and applies the change, the add-on removes
the event filters, cancels any queued follow-up, and restores the fonts it
changed. It puts back the saved `QFont` for widgets that had an explicit font.
For widgets that were inheriting, it assigns an empty `QFont()` so they inherit
again instead of being pinned to an old size. The preferences handler stops
the recurring timer as well.

FreeCAD owns the underlying C++ widgets. A Python wrapper can outlive a closed
dialog, so the add-on uses Shiboken’s `isValid()` when available and drops
invalid widget references during refresh. If an automatic refresh fails, the
add-on logs a warning and stops both refresh paths rather than repeating it.

**Known limit:** a widget created while the override is enabled can copy the
already-enlarged font into its own explicit font. The add-on has no snapshot
from before that copy existed. If the widget stays enlarged after disabling,
reopen the dialog so FreeCAD constructs it with the normal font.

## 6. Checking changes in FreeCAD

- Change the size with a task dialog already open; it should update on
  **Apply** without changing the rest of FreeCAD’s interface.
- Open a new sketch with the override enabled; the text should appear at the
  chosen size without briefly showing the smaller default.
- Disable the override and check that the open dialog returns to its ordinary
  size. Reopen it if it contains a header that copied the enlarged font.

If a widget still looks wrong, `TaskPanelFont.debug_report()` in FreeCAD’s
Python console lists the discovered views and each widget’s class, point
size, explicit-font flag, and text or title when available.
