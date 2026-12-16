"""Run directly with PySide6 and QT_QPA_PLATFORM=offscreen. No Nuke session required."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from PySide6 import QtCore, QtWidgets
from test_read_cleanup import Graph

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
graph = Graph()
graph.__name__ = "nuke"
graph.zoomToFitSelected = Mock()
graph.message = Mock()
graph.Undo = Mock()
# Keep the double installed for lazy imports when the picker opens Setup.
sys.modules["nuke"] = graph
from qtools import read_cleanup_ui as ui, postage_stamp_creator as stamps

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
with TemporaryDirectory() as folder:
    settings = QtCore.QSettings(folder + "/prefs.ini", QtCore.QSettings.IniFormat)
    stamps._settings = ui.rules._settings = ui.reads.create_backdrop._settings = lambda: settings
    original = graph.read(file="other.exr")
    dot = graph.add("Dot", inputs=[original], label="From CG Other")
    for read in [graph.read(), graph.read(), graph.read(raw=True), graph.read(file="other.exr")]:
        graph.add("Grade", inputs=[read])

    picker = stamps._choose_source()
    assert not picker.setup_button.icon().pixmap(20, 20).isNull()
    picker.setup_button.click()
    app.processEvents()
    dialog = ui._ACTIVE
    assert dialog and not picker.isVisible()
    assert dialog.style_panel.isHidden()
    dialog.settings.click()
    assert dialog.style_panel.isVisible()
    assert not graph.allNodes("BackdropNode")
    dialog.settings.click()
    root = dialog.tree.topLevelItem(0)
    root.setCheckState(0, ui.Qt.Unchecked)
    assert len(dialog.plans) == 1
    main, variant, reuse = dialog.rows
    main.item.setCheckState(0, ui.Qt.Checked)
    assert root.checkState(0) == ui.Qt.PartiallyChecked
    root.setCheckState(0, ui.Qt.Checked)
    dialog.tree.setCurrentItem(main.item)
    dialog.nodes.setCurrentIndex(1)
    dialog.frame.click()
    graph.zoomToFitSelected.assert_called_once()
    assert graph.selectedNodes() == [main.source.reads[1]]
    dialog.tree.setCurrentItem(reuse.item)
    dialog.nodes.setCurrentIndex(1)
    dialog.frame.click()
    assert graph.selectedNodes() == [dot]
    dialog.tree.setCurrentItem(main.item)
    dialog.editor.name_field.textEdited.emit("Manual")
    dialog.tree.setCurrentItem(main.item.parent())
    dialog.editor.prefix_field.setCurrentText("CG")
    dialog.editor.prefix_field.activated.emit(0)
    assert main.prefix == variant.prefix == "CG"
    with patch.object(ui.rules, "edit_rules", return_value=QtWidgets.QDialog.Accepted):
        dialog.edit_rules()
    assert main.override == "Manual" and len(dialog.plans) == 3
    dialog.back.setChecked(False)
    dialog.apply_button.click()
    app.processEvents()
    assert len(graph.allNodes("PostageStamp")) == 4
    assert not graph.allNodes("BackdropNode")
    assert stamps._source_dialog.isVisible()
    stamps._source_dialog.reject()
    with patch.object(ui.reads, "create_backdrop", None):
        simple = ui.SetupDialog()
        assert not simple.back.isChecked()
        simple.back.setChecked(True)
        assert simple.backdrop_options()["appearance"] == "Border"
        simple.reject()
print("Postage Stamp Setup Qt checks passed")
