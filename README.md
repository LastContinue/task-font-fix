# fix-task-font

A small FreeCAD add-on that adds a **Task panel** font-size setting under
**Preferences/Settings → Display → Task panel**.

FreeCAD has no built-in setting for the text inside the Tasks dock (the panel
used by sketch editing, Part primitives, and other task dialogs). On macOS the
default is often uncomfortably small. This add-on changes the font size inside
the task view without changing the rest of the FreeCAD interface.

While the target audience is macOS user, this plugin should work on other systems as well.

## Usage

1. Copy the `fix-task-font` folder into FreeCAD's user `Mod` folder. Create the
   folder if it does not exist yet.

   - **macOS:** `~/Library/Application Support/FreeCAD/v26-3/Mod/`
   - **Linux:** `~/.local/share/FreeCAD/v26-3/Mod/`
   - **Windows:** `%APPDATA%\FreeCAD\v26-3\Mod\`

   The `v26-3` part matches your FreeCAD version, so it may differ on other
   releases (for example `v1-1`). To print the exact path, run this in
   FreeCAD's Python console:

   ```python
   import os
   os.path.join(FreeCAD.getUserAppDataDir(), "Mod")
   ```

2. Restart FreeCAD.
3. Open **Preferences/Settings → Display → Task panel**.
4. Keep **Use a custom font size for the Tasks panel** checked and pick a size,
   or uncheck it to follow FreeCAD's normal UI font.
5. Click **Apply** or **OK**. Task panels that are already open update
   immediately.

The default is **16 pt** (or your system font size if it is larger than 16 pt).
The setting is stored in FreeCAD's parameter system under
`BaseApp/Preferences/Mod/TaskPanelFont`. On macOS that lives in:

```
~/Library/Preferences/FreeCAD/v26-3/user.cfg
```

## Notes

- Only the Tasks dock is affected. The Model/Property panels, the Python
  console, and the rest of the UI keep their normal font.
- If part of a dialog that was opened while the override was on still looks enlarged
  after you turn it off, close and reopen that dialog. Some widgets copy the
  enlarged font when they are created rather than inheriting it.

See [Code Walkthrough](CODE_WALKTHROUGH.md) for how the add-on applies the
font, handles newly opened dialogs, and restores the original fonts.

## Troubleshooting

If the Tasks dock still looks wrong, run this in FreeCAD's Python console and
include the output in a bug report:

```python
import TaskPanelFont
TaskPanelFont.debug_report()
```
