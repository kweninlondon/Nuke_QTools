"""Check connector insertion and graph preservation without Nuke or Qt."""

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


class Node:
    def __init__(self, kind, x=100, y=100, width=80, height=20):
        self.kind = kind
        self.x, self.y, self.width, self.height = x, y, width, height
        self.links = {}

    def Class(self):
        return self.kind

    def __getitem__(self, key):
        return types.SimpleNamespace(value=lambda: "From PLATE")

    def xpos(self):
        return self.x

    def ypos(self):
        return self.y

    def screenWidth(self):
        return self.width

    def screenHeight(self):
        return self.height

    def setXYpos(self, x, y):
        self.x, self.y = x, y

    def setInput(self, index, node):
        self.links[index] = node


class PostageStampPlacementTests(unittest.TestCase):
    def setUp(self):
        qt = types.ModuleType("PySide6")
        qt.QtCore = qt.QtGui = types.SimpleNamespace()
        qt.QtWidgets = types.SimpleNamespace(QDialog=object)
        self.nuke = types.SimpleNamespace(
            Undo=Mock(), zoomToFitSelected=Mock(), delete=Mock(), message=Mock()
        )
        package = types.ModuleType("qtools")
        package.connector_rules = types.SimpleNamespace()
        spec = importlib.util.spec_from_file_location(
            "tested_postage_stamp_creator",
            Path(__file__).parents[1] / "python/qtools/postage_stamp_creator.py",
        )
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {
            "PySide6": qt, "nuke": self.nuke, "qtools": package,
        }):
            spec.loader.exec_module(self.module)
        self.source = Node("Dot", width=12, height=12)
        self.stamp = Node("PostageStamp", width=80, height=60)
        self.module._create_postage_stamp = Mock(return_value=self.stamp)

    def insert(self, connections):
        for destination, index in connections:
            destination.setInput(index, self.source)
        self.module._outgoing_connections = Mock(return_value=connections)
        return self.module._create_stamp_in_source_dot_tree(self.source)

    def test_name_source_toggle_loads_each_source_and_persists_choice(self):
        dialog = object.__new__(self.module.DotNameDialog)
        dialog._source = types.SimpleNamespace(name=lambda: "Read12")
        dialog._use_frame_name_selected = True
        text = {"value": ""}
        dialog.name_field = types.SimpleNamespace(
            setText=lambda value: text.update(value=value),
            text=lambda: text["value"],
        )
        dialog.frame_name_button = Mock()
        dialog._apply_rule_removals = Mock()
        settings = Mock()
        with patch.object(self.module, "_read_frame_name", return_value="plate"), \
                patch.object(self.module, "_settings", return_value=settings):
            dialog._load_name_source()
            self.assertEqual(text["value"], "plate")
            dialog.frame_name_button.setText.assert_called_with("Use node name")
            dialog._toggle_name_source()
            self.assertEqual(text["value"], "Read12")
            settings.setValue.assert_called_with(self.module.SETTING_USE_FRAME_NAME, False)
            dialog.frame_name_button.setText.assert_called_with("Use frame name")
            dialog._toggle_name_source()
            self.assertEqual(text["value"], "plate")
            settings.setValue.assert_called_with(self.module.SETTING_USE_FRAME_NAME, True)

    def test_single_destination_centers_stamp_above_its_original_input(self):
        destination = Node("Merge2", x=300, y=500)
        self.assertIs(self.insert([(destination, 1)]), self.stamp)
        self.assertIs(destination.links[1], self.stamp)
        self.assertEqual((self.stamp.x, self.stamp.y), (300, 428))
        self.nuke.Undo.return_value.end.assert_called_once()

    def test_multiple_branches_share_stamp_below_dot_but_references_stay(self):
        first, second = Node("Grade"), Node("Merge2")
        existing_stamp, viewer = Node("PostageStamp"), Node("Viewer")
        self.insert([(first, 0), (second, 1), (existing_stamp, 0), (viewer, 0)])
        self.assertIs(first.links[0], self.stamp)
        self.assertIs(second.links[1], self.stamp)
        self.assertIs(existing_stamp.links[0], self.source)
        self.assertIs(viewer.links[0], self.source)
        self.assertEqual((self.stamp.x, self.stamp.y), (66, 152))

    def test_no_branches_uses_existing_creation_behaviour(self):
        self.assertIs(self.insert([]), self.stamp)
        self.module._create_postage_stamp.assert_called_once_with(
            self.source, target_position=None, frame_new=True
        )
        self.nuke.Undo.assert_not_called()

    def test_new_named_dot_stamp_is_inserted_into_existing_tree(self):
        destination = Node("Grade", y=500)
        destination.setInput(0, self.source)
        self.module._reconnect_matching_disconnected_targets = Mock(return_value=0)
        self.module._has_file_path = Mock(return_value=True)
        self.module._setting_bool = Mock(return_value=True)
        self.module._nearby_from_dot = Mock(return_value=None)
        self.module._create_named_read_dot = Mock(return_value=(self.source, True))
        self.module._outgoing_connections = Mock(return_value=[(destination, 0)])
        result = self.module._create_from_chosen_source(Node("Write"))
        self.assertIs(result, self.stamp)
        self.assertIs(destination.links[0], self.stamp)
        self.nuke.zoomToFitSelected.assert_not_called()

    def test_new_named_dot_without_stamp_leaves_tree_alone(self):
        self.module._reconnect_matching_disconnected_targets = Mock(return_value=0)
        self.module._has_file_path = Mock(return_value=True)
        self.module._setting_bool = Mock(return_value=True)
        self.module._nearby_from_dot = Mock(return_value=None)
        self.module._create_named_read_dot = Mock(return_value=(self.source, False))
        result = self.module._create_from_chosen_source(Node("Write"))
        self.assertIs(result, self.source)
        self.module._create_postage_stamp.assert_not_called()

    def test_failed_rewire_restores_previous_branches_and_deletes_new_stamp(self):
        first, second = Node("Grade"), Node("Merge2")
        second.links[1] = self.source
        def set_input(index, node):
            if node is self.stamp:
                raise RuntimeError("Input rejected")
            second.links[index] = node
        second.setInput = set_input
        self.assertIsNone(self.insert([(first, 0), (second, 1)]))
        self.assertIs(first.links[0], self.source)
        self.assertIs(second.links[1], self.source)
        self.nuke.delete.assert_called_once_with(self.stamp)
        self.nuke.Undo.return_value.end.assert_called_once()



if __name__ == "__main__":
    unittest.main()
