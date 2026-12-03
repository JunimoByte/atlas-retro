"""Unit tests for the UiDialog class in atlas.ui.interface.

Verifies that setup_ui correctly creates and exposes all required widget
attributes on the dialog.
"""

# =============================================================================
# IMPORTS
# =============================================================================

import sys
from typing import Any, Generator

import pytest

from atlas.compatibility.qt import QtWidgets
from atlas.ui.interface import UiDialog

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture(scope="session")
def app() -> Generator[QtWidgets.QApplication, None, None]:
    """Provide session-scoped QApplication instance for Qt widgets."""
    app_instance = QtWidgets.QApplication.instance()
    if app_instance is None:
        app_instance = QtWidgets.QApplication([])
    return app_instance


@pytest.fixture
def ui_dialog(app: QtWidgets.QApplication) -> UiDialog:
    """Provide a fresh UiDialog instance for each test."""
    return UiDialog()


@pytest.fixture
def mock_window(app: QtWidgets.QApplication) -> QtWidgets.QWidget:
    """Provide a real QtWidgets.QWidget to act as parent for UI creation."""
    return QtWidgets.QWidget()


# =============================================================================
# TESTS
# =============================================================================


def test_setup_ui_creates_all_elements(
    ui_dialog: UiDialog, mock_window: QtWidgets.QWidget
) -> None:
    """setup_ui should create all expected widget attributes on dialog.

    Checks that every label, button box, progress bar, and backdrop
    element is present and accessible after calling setup_ui.
    """
    ui_dialog.setup_ui(mock_window)

    required_attributes = [
        "title",
        "description",
        "progress_description",
        "completed_description",
        "cancel_description",
        "time_elapsed",
        "selection",
        "progress_bar",
        "backdrop",
    ]

    for attr in required_attributes:
        assert hasattr(
            ui_dialog, attr
        ), "UiDialog missing attribute: {}".format(attr)

    assert ui_dialog.backdrop.objectName() == "Backdrop"


def test_retranslate_ui_sets_texts(
    ui_dialog: UiDialog, mock_window: QtWidgets.QWidget
) -> None:
    """retranslate_ui should set text on window title and all labels."""
    from atlas.args import get_version

    ui_dialog.setup_ui(mock_window)
    ui_dialog.retranslate_ui(mock_window)
    assert "Atlas" in mock_window.windowTitle()
    assert "Atlas" in ui_dialog.title.text()
    assert get_version() in ui_dialog.title.text()
    assert "16pt" not in ui_dialog.title.text()
    assert "Atlas" in ui_dialog.description.text()


def test_setup_ui_allows_layout_growth_without_pyqt4_kwargs(
    ui_dialog: UiDialog, mock_window: QtWidgets.QWidget, monkeypatch: Any
) -> None:
    """Ensure setup_ui never uses setFixedSize or addWidget(stretch=)."""
    orig_add = QtWidgets.QVBoxLayout.addWidget

    # Reject 'stretch' passed as keyword argument just like real PyQt4 SIP
    def no_kwarg_add(self, *args):
        return orig_add(self, *args)

    monkeypatch.setattr(QtWidgets.QVBoxLayout, "addWidget", no_kwarg_add)
    ui_dialog.setup_ui(mock_window)
    assert mock_window.minimumWidth() >= 407
    assert mock_window.maximumWidth() > 407


# =============================================================================
# TEST EXECUTION
# =============================================================================

if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
