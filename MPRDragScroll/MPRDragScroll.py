import logging

import qt
import ctk
import slicer
from slicer.ScriptedLoadableModule import ScriptedLoadableModule, ScriptedLoadableModuleWidget


_LANGUAGE_MODES = ("auto", "en", "zh-CN")
_LANGUAGE_KEY = "MPRDragScroll/Language"


def _languageMode():
    mode = str(qt.QSettings().value(_LANGUAGE_KEY, "auto"))
    return mode if mode in _LANGUAGE_MODES else "auto"


def _usesChinese(mode):
    if mode != "auto":
        return mode == "zh-CN"
    locale = str(getattr(slicer.app, "applicationLocaleName", "en_US"))
    locale = locale.replace("-", "_").lower()
    return locale in ("zh", "zh_cn", "zh_sg", "zh_hans") or locale.startswith("zh_hans_")


def _moduleHelp(chinese):
    if chinese:
        return "在 MPR 视图中按住普通左键并上下拖动，可连续切换层面。带修饰键的左键操作仍由 Slicer 处理。"
    return (
        "Hold the unmodified left mouse button and drag vertically in an MPR view to browse slices. "
        "Slicer continues to handle modified left-button gestures."
    )


class MPRDragScroll(ScriptedLoadableModule):
    """Browse MPR slices by dragging with the left mouse button."""

    def __init__(self, parent):
        ScriptedLoadableModule.__init__(self, parent)
        self.parent.title = "MPR Drag Scroll"
        self.parent.categories = ["Utilities"]
        self.parent.dependencies = []
        self.parent.contributors = ["OpenAI / ChatGPT"]
        chinese = _usesChinese(_languageMode())
        self.parent.helpText = _moduleHelp(chinese)
        self.parent.acknowledgementText = (
            "为 3D Slicer 的交互式 MPR 浏览而开发。" if chinese
            else "Developed for interactive 3D Slicer MPR navigation."
        )
        try:
            import os
            iconPath = os.path.join(os.path.dirname(__file__), "Resources", "Icons", "MPRDragScroll.png")
            if os.path.exists(iconPath):
                self.parent.icon = qt.QIcon(iconPath)
        except Exception:
            logging.exception("MPR Drag Scroll: failed to load module icon")
        # Scripted widgets are lazy-created. Initialize ours after Slicer has
        # created its GUI, without selecting the module or changing the layout.
        slicer.app.connect("startupCompleted()", self.onStartupCompleted)

    def onStartupCompleted(self):
        try:
            slicer.app.disconnect("startupCompleted()", self.onStartupCompleted)
        except Exception:
            pass
        if slicer.app.layoutManager() is None:
            return  # No GUI (for example, a command-line Slicer process).
        try:
            slicer.modules.mprdragscroll.widgetRepresentation()
        except Exception:
            logging.exception("MPR Drag Scroll: startup initialization failed")


class _SliceDragEventFilter(qt.QObject):
    """Qt event filter installed on a qMRMLSliceView."""

    def __init__(self, sliceWidget, owner):
        qt.QObject.__init__(self)
        self.sliceWidget = sliceWidget
        self.sliceView = sliceWidget.sliceView()
        self.sliceLogic = sliceWidget.sliceLogic()
        self.owner = owner
        self.dragging = False
        self.lastY = 0.0

    @staticmethod
    def _eventY(event):
        # Qt5/PythonQt first; position() fallback keeps this usable with newer Qt wrappers.
        try:
            return float(event.pos().y())
        except Exception:
            try:
                return float(event.position().y())
            except Exception:
                return 0.0

    @staticmethod
    def _hasPlainLeftButton(event):
        try:
            button = event.button()
        except Exception:
            return False
        if button != qt.Qt.LeftButton:
            return False
        try:
            return event.modifiers() == qt.Qt.NoModifier
        except Exception:
            return True

    @staticmethod
    def _leftButtonStillDown(event):
        try:
            return bool(event.buttons() & qt.Qt.LeftButton)
        except Exception:
            return True

    def _sliceSpacing(self):
        """Return current lowest-volume slice spacing in mm along slice normal."""
        try:
            spacing = self.sliceLogic.GetLowestVolumeSliceSpacing()
            if spacing and len(spacing) >= 3:
                value = abs(float(spacing[2]))
                if value > 1e-6:
                    return value
        except Exception:
            pass
        return 1.0

    def _beginInteraction(self):
        try:
            self.sliceLogic.StartSliceOffsetInteraction()
        except Exception:
            pass
        try:
            self.sliceView.setCursor(qt.Qt.SizeVerCursor)
        except Exception:
            pass

    def _endInteraction(self):
        try:
            self.sliceLogic.EndSliceOffsetInteraction()
        except Exception:
            pass
        try:
            self.sliceView.unsetCursor()
        except Exception:
            pass

    def cancelDrag(self):
        if self.dragging:
            self.dragging = False
            self._endInteraction()

    def eventFilter(self, watched, event):
        if not self.owner.enabled:
            return False

        eventType = event.type()

        if eventType == qt.QEvent.MouseButtonPress:
            if self._hasPlainLeftButton(event):
                self.dragging = True
                self.lastY = self._eventY(event)
                self._beginInteraction()
                # Consume the press so Slicer's default left-drag window/level interaction
                # does not start at the same time.
                return True
            return False

        if eventType == qt.QEvent.MouseMove and self.dragging:
            if not self._leftButtonStillDown(event):
                self.cancelDrag()
                return True

            y = self._eventY(event)
            dy = y - self.lastY
            self.lastY = y
            if dy == 0:
                return True

            direction = -1.0 if self.owner.invertDirection else 1.0

            # Keep Coronal/Sagittal behavior unchanged, but reverse Axial drag
            # direction.  Slice orientation is preferred over layout name so
            # this also works if the standard Red slice view is renamed.
            try:
                sliceNode = self.sliceLogic.GetSliceNode()
                orientation = str(sliceNode.GetOrientation()).lower()
                layoutName = str(sliceNode.GetLayoutName()).lower()
                isAxial = (orientation == "axial") or (layoutName in ("red", "axial"))
            except Exception:
                isAxial = False
            if isAxial:
                direction *= -1.0

            spacing = self._sliceSpacing()
            # sensitivity is expressed as slices moved per pixel.
            deltaMm = dy * float(self.owner.sensitivity) * spacing * direction

            try:
                currentOffset = float(self.sliceLogic.GetSliceOffset())
            except Exception:
                try:
                    currentOffset = float(self.sliceLogic.GetSliceNode().GetSliceOffset())
                except Exception:
                    return True

            targetOffset = currentOffset + deltaMm

            if self.owner.clampToVolume:
                try:
                    bounds = [0.0] * 6
                    self.sliceLogic.GetLowestVolumeSliceBounds(bounds)
                    targetOffset = max(float(bounds[4]), min(float(bounds[5]), targetOffset))
                except Exception:
                    pass

            try:
                self.sliceLogic.SetSliceOffset(targetOffset)
            except Exception:
                try:
                    self.sliceLogic.GetSliceNode().SetSliceOffset(targetOffset)
                except Exception:
                    logging.exception("MPR Drag Scroll: failed to set slice offset")
            return True

        if eventType == qt.QEvent.MouseButtonRelease and self.dragging:
            try:
                isLeft = event.button() == qt.Qt.LeftButton
            except Exception:
                isLeft = True
            if isLeft:
                self.dragging = False
                self._endInteraction()
                if self.owner.snapOnRelease:
                    self.owner.snapSliceToNearestVoxel(self.sliceLogic)
                return True

        # Avoid a stuck drag if the widget loses focus while dragging.
        if eventType in (qt.QEvent.Leave, qt.QEvent.FocusOut) and self.dragging:
            self.cancelDrag()
            return False

        return False


class MPRDragScrollWidget(ScriptedLoadableModuleWidget):

    SETTINGS_PREFIX = "MPRDragScroll/"

    def __init__(self, parent=None):
        ScriptedLoadableModuleWidget.__init__(self, parent)
        self.enabled = False
        self.autoStart = True
        self.sensitivity = 0.25  # slices / pixel; 4 px ~= one source slice
        self.invertDirection = False
        self.clampToVolume = True
        self.snapOnRelease = False
        self._filters = {}
        self._layoutManager = None
        self._layoutConnected = False

    def setup(self):
        ScriptedLoadableModuleWidget.setup(self)

        self._loadSettings()

        self.languageMode = _languageMode()
        self.introLabel = qt.QLabel()
        self.introLabel.wordWrap = True
        self.layout.addWidget(self.introLabel)

        self.controlBox = ctk.ctkCollapsibleButton()
        self.layout.addWidget(self.controlBox)
        form = qt.QFormLayout(self.controlBox)

        self.languageLabel = qt.QLabel()
        self.languageSelector = qt.QComboBox()
        self.languageSelector.addItems(["Follow Slicer / 跟随 Slicer", "English", "简体中文"])
        self.languageSelector.currentIndex = _LANGUAGE_MODES.index(self.languageMode)
        self.languageLabel.setBuddy(self.languageSelector)
        form.addRow(self.languageLabel, self.languageSelector)

        self.enableButton = qt.QPushButton()
        self.enableButton.checkable = True
        self.enableButton.checked = False
        form.addRow(self.enableButton)

        self.autoStartCheckBox = qt.QCheckBox()
        self.autoStartCheckBox.checked = self.autoStart
        form.addRow(self.autoStartCheckBox)

        self.sensitivityLabel = qt.QLabel()
        self.sensitivitySlider = ctk.ctkSliderWidget()
        self.sensitivitySlider.minimum = 0.02
        self.sensitivitySlider.maximum = 2.0
        self.sensitivitySlider.singleStep = 0.01
        self.sensitivitySlider.pageStep = 0.10
        self.sensitivitySlider.decimals = 2
        self.sensitivitySlider.value = self.sensitivity
        form.addRow(self.sensitivityLabel, self.sensitivitySlider)

        self.invertCheckBox = qt.QCheckBox()
        self.invertCheckBox.checked = self.invertDirection
        form.addRow(self.invertCheckBox)

        self.clampCheckBox = qt.QCheckBox()
        self.clampCheckBox.checked = self.clampToVolume
        form.addRow(self.clampCheckBox)

        self.snapCheckBox = qt.QCheckBox()
        self.snapCheckBox.checked = self.snapOnRelease
        form.addRow(self.snapCheckBox)

        self.statusLabel = qt.QLabel()
        self.statusLabel.wordWrap = True
        form.addRow(self.statusLabel)

        self.hintLabel = qt.QLabel()
        self.hintLabel.wordWrap = True
        self.layout.addWidget(self.hintLabel)
        self.layout.addStretch(1)

        self._updateLanguage()
        self.languageSelector.connect("currentIndexChanged(int)", self.onLanguageChanged)
        self.autoStartCheckBox.connect("toggled(bool)", self.onAutoStartChanged)
        self.enableButton.connect("toggled(bool)", self.onEnableToggled)
        self.sensitivitySlider.connect("valueChanged(double)", self.onSensitivityChanged)
        self.invertCheckBox.connect("toggled(bool)", self.onInvertChanged)
        self.clampCheckBox.connect("toggled(bool)", self.onClampChanged)
        self.snapCheckBox.connect("toggled(bool)", self.onSnapChanged)

        self._layoutManager = slicer.app.layoutManager()
        self._connectLayoutManager()
        self.setEnabled(self.autoStart)

    def onLanguageChanged(self, index):
        if 0 <= index < len(_LANGUAGE_MODES):
            self.languageMode = _LANGUAGE_MODES[index]
            qt.QSettings().setValue(_LANGUAGE_KEY, self.languageMode)
            self._updateLanguage()

    def _updateLanguage(self):
        chinese = _usesChinese(self.languageMode)

        def text(english, simplifiedChinese):
            return simplifiedChinese if chinese else english

        self.introLabel.text = _moduleHelp(chinese)
        self.controlBox.text = text("MPR drag scrolling", "MPR 左键拖动切层")
        self.languageLabel.text = text("Language", "界面语言")
        self.enableButton.toolTip = text(
            "Enable to browse slices by dragging. Disable to restore Slicer's default left-button behavior.",
            "启用后可拖动切层，关闭后恢复 Slicer 默认左键行为。",
        )
        self.autoStartCheckBox.text = text("Enable automatically when Slicer starts", "随 Slicer 启动自动启用")
        self.autoStartCheckBox.toolTip = text(
            "Applies on the next startup. The button above controls the current session.",
            "下次启动时生效。上方按钮仅控制本次运行。",
        )
        self.sensitivityLabel.text = text("Sensitivity (slices/pixel)", "灵敏度（层/像素）")
        self.sensitivitySlider.toolTip = text(
            "Source slices moved per pixel. At the default 0.25, four pixels move one slice.",
            "每像素移动的原始层数。默认 0.25，即拖动约 4 像素移动 1 层。",
        )
        self.invertCheckBox.text = text("Reverse drag direction", "反转拖动方向")
        self.clampCheckBox.text = text("Stay within the current volume", "限制在当前体数据范围内")
        self.snapCheckBox.text = text("Snap to the nearest source slice on release", "松开鼠标时吸附到最近原始层")
        self.snapCheckBox.toolTip = text(
            "Turn snapping off to stop between source slices.",
            "关闭吸附后可停留在原始层之间的插值位置。",
        )
        self.hintLabel.text = text(
            "For CT and CTA, start at 0.25 or try 0.5–1.0 for faster browsing. While enabled, "
            "unmodified left drag replaces window/level dragging. Right-click, middle-click, "
            "and left-button gestures with Shift, Ctrl, or Alt keep their usual behavior.",
            "CT 和 CTA 浏览可先用 0.25，快速扫查时可试用 0.5–1.0。启用期间，普通左键拖动用于切层，"
            "右键、中键以及带 Shift、Ctrl 或 Alt 的左键操作保持原行为。",
        )
        self._updateEnabledLabels()

    def _updateEnabledLabels(self):
        if not hasattr(self, "statusLabel"):
            return
        chinese = _usesChinese(self.languageMode)
        if self.enabled:
            self.enableButton.text = "关闭左键拖动切层" if chinese else "Disable drag scrolling"
            self.statusLabel.text = (
                "状态：已启用。按住普通左键上下拖动即可切层。" if chinese
                else "Enabled. Drag up or down with the unmodified left mouse button."
            )
        else:
            self.enableButton.text = "启用左键拖动切层" if chinese else "Enable drag scrolling"
            self.statusLabel.text = "状态：未启用" if chinese else "Disabled"

    def cleanup(self):
        self.setEnabled(False)
        self._disconnectLayoutManager()

    def _loadSettings(self):
        settings = qt.QSettings()
        self.autoStart = str(settings.value(self.SETTINGS_PREFIX + "AutoStart", "true")).lower() in ("true", "1")
        try:
            self.sensitivity = float(settings.value(self.SETTINGS_PREFIX + "Sensitivity", 0.25))
        except Exception:
            self.sensitivity = 0.25
        self.invertDirection = str(settings.value(self.SETTINGS_PREFIX + "Invert", "false")).lower() == "true"
        self.clampToVolume = str(settings.value(self.SETTINGS_PREFIX + "Clamp", "true")).lower() != "false"
        self.snapOnRelease = str(settings.value(self.SETTINGS_PREFIX + "Snap", "false")).lower() == "true"

    def _saveSetting(self, name, value):
        qt.QSettings().setValue(self.SETTINGS_PREFIX + name, value)

    def _connectLayoutManager(self):
        if not self._layoutManager or self._layoutConnected:
            return
        try:
            self._layoutManager.connect("layoutChanged(int)", self.onLayoutChanged)
            self._layoutConnected = True
        except Exception:
            try:
                self._layoutManager.layoutChanged.connect(self.onLayoutChanged)
                self._layoutConnected = True
            except Exception:
                logging.warning("MPR Drag Scroll: could not observe layout changes")

    def _disconnectLayoutManager(self):
        if not self._layoutManager or not self._layoutConnected:
            return
        try:
            self._layoutManager.disconnect("layoutChanged(int)", self.onLayoutChanged)
        except Exception:
            try:
                self._layoutManager.layoutChanged.disconnect(self.onLayoutChanged)
            except Exception:
                pass
        self._layoutConnected = False

    def onLayoutChanged(self, *args):
        if self.enabled:
            # Slice widgets may be recreated during layout switch.
            qt.QTimer.singleShot(0, self.refreshSliceViews)

    def onAutoStartChanged(self, checked):
        self.autoStart = bool(checked)
        self._saveSetting("AutoStart", self.autoStart)

    def onEnableToggled(self, checked):
        self.setEnabled(bool(checked))

    def onSensitivityChanged(self, value):
        self.sensitivity = max(0.001, float(value))
        self._saveSetting("Sensitivity", self.sensitivity)

    def onInvertChanged(self, checked):
        self.invertDirection = bool(checked)
        self._saveSetting("Invert", self.invertDirection)

    def onClampChanged(self, checked):
        self.clampToVolume = bool(checked)
        self._saveSetting("Clamp", self.clampToVolume)

    def onSnapChanged(self, checked):
        self.snapOnRelease = bool(checked)
        self._saveSetting("Snap", self.snapOnRelease)

    def setEnabled(self, enabled):
        self.enabled = bool(enabled)
        if self.enabled:
            self.refreshSliceViews()
        else:
            self.removeSliceViewFilters()
        self._updateEnabledLabels()
        if hasattr(self, "enableButton") and self.enableButton.checked != self.enabled:
            self.enableButton.blockSignals(True)
            self.enableButton.checked = self.enabled
            self.enableButton.blockSignals(False)

    def refreshSliceViews(self):
        if not self.enabled:
            return
        layoutManager = slicer.app.layoutManager()
        if not layoutManager:
            return

        currentViews = set()
        try:
            names = list(layoutManager.sliceViewNames())
        except Exception:
            # Standard views fallback.
            names = ["Red", "Yellow", "Green"]

        for name in names:
            try:
                sliceWidget = layoutManager.sliceWidget(name)
            except Exception:
                sliceWidget = None
            if not sliceWidget:
                continue
            sliceView = sliceWidget.sliceView()
            if not sliceView:
                continue
            key = id(sliceView)
            currentViews.add(key)
            if key not in self._filters:
                eventFilter = _SliceDragEventFilter(sliceWidget, self)
                sliceView.installEventFilter(eventFilter)
                self._filters[key] = (sliceView, eventFilter)

        # Remove filters belonging to slice widgets destroyed by a layout change.
        stale = [key for key in self._filters.keys() if key not in currentViews]
        for key in stale:
            sliceView, eventFilter = self._filters.pop(key)
            try:
                eventFilter.cancelDrag()
                sliceView.removeEventFilter(eventFilter)
            except Exception:
                pass

    def removeSliceViewFilters(self):
        for key, (sliceView, eventFilter) in list(self._filters.items()):
            try:
                eventFilter.cancelDrag()
                sliceView.removeEventFilter(eventFilter)
            except Exception:
                pass
        self._filters = {}

    def snapSliceToNearestVoxel(self, sliceLogic):
        try:
            spacing = sliceLogic.GetLowestVolumeSliceSpacing()
            step = abs(float(spacing[2]))
            if step <= 1e-6:
                return
            offset = float(sliceLogic.GetSliceOffset())
            bounds = [0.0] * 6
            sliceLogic.GetLowestVolumeSliceBounds(bounds)
            origin = float(bounds[4])
            snapped = origin + round((offset - origin) / step) * step
            if self.clampToVolume:
                snapped = max(float(bounds[4]), min(float(bounds[5]), snapped))
            sliceLogic.SetSliceOffset(snapped)
        except Exception:
            logging.exception("MPR Drag Scroll: failed to snap slice offset")
