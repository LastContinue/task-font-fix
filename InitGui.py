"""FreeCAD GUI entry point for the Task panel font-size addon.

FreeCAD 26.x executes this file with ``exec`` in the scope of
``FreeCADGuiInit.py``.  Names imported here are therefore not visible inside
functions defined here, so all work is delegated to ``TaskPanelFont.start()``.
"""

import FreeCAD

if getattr(FreeCAD, "GuiUp", False):
    try:
        import TaskPanelFont
    except Exception as exc:  # Do not break FreeCAD startup because of an addon.
        FreeCAD.Console.PrintWarning(f"FixTaskFont: could not load module: {exc}\n")
    else:
        TaskPanelFont.start()
