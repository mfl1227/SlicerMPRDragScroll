# MPRDragScroll

Browse 3D Slicer slice views by holding the left mouse button and dragging vertically. Axial dragging runs in the opposite direction from coronal and sagittal dragging by default.

## Interface language

Choose **Follow Slicer**, **English**, or **简体中文** in the module. The panel updates immediately and Slicer remembers your choice. In automatic mode, unsupported languages use English. Module metadata help follows your choice when Slicer starts.

![MPRDragScroll in Slicer with a synthetic MPR phantom](Screenshots/MPRDragScroll.png)

## Module

**MPR Drag Scroll** controls sensitivity, drag direction, volume bounds, and optional snapping on release. It starts automatically by default and takes over unmodified left-button dragging while enabled. Disable it in the module to restore normal left-button behavior.

## Local installation

Add the directory containing MPRDragScroll.py to **Edit → Application Settings → Modules → Additional module paths**, then restart Slicer. Load a volume and drag vertically in a slice view.

[中文使用说明](README_CN.md)

## License

[MIT](LICENSE.txt)
