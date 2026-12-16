"""Create QTools menus when Nuke's graphical interface starts."""

import nuke

qtools_menu = nuke.menu("Nuke").addMenu("QTools")

groups_menu = qtools_menu.addMenu("Groups")

nodes_qtools_menu = nuke.menu("Nodes").addMenu("QTools", "qtools.svg")

from qtools import group_library

group_library.register_menus(groups_menu, nodes_qtools_menu)

from qtools import shot_notes
from qtools import node_alignment
from qtools import teleport_settings
from qtools import wired_copy


shot_notes.register_panel()
node_alignment.register_panel()

qtools_menu.addCommand(
    "Shot Notes",
    "from qtools import shot_notes; shot_notes.show_shot_notes()",
    "Ctrl+Alt+N",
)

qtools_menu.addCommand(
    "Postage Stamp Connector",
    "from qtools import postage_stamp_creator; "
    "postage_stamp_creator.create_or_retarget_postage_stamp()",
    "Alt+Y",
)

qtools_menu.addCommand(
    "Postage Stamp Setup",
    "from qtools import read_cleanup_ui; read_cleanup_ui.show_setup()",
    icon="postage_stamp_setup.svg",
)

qtools_menu.addCommand(
    "Create Backdrop",
    "from qtools import create_backdrop; create_backdrop.create_backdrop()",
    "Alt+Shift+B",
)

wired_copy_menu = qtools_menu.addMenu("Wired Copy")

wired_copy_menu.addCommand(
    "Copy with Inputs",
    "from qtools import wired_copy; wired_copy.copy_with_inputs()",
    "Ctrl+C",
)

wired_copy_menu.addCommand(
    "Paste with Inputs",
    "from qtools import wired_copy; wired_copy.paste_with_inputs()",
    "Ctrl+Shift+V",
)

wired_copy_menu.addCommand(
    "Duplicate with Inputs",
    "from qtools import wired_copy; wired_copy.duplicate_with_inputs()",
    "Ctrl+Shift+D",
)

teleport_menu = qtools_menu.addMenu("Teleport")

teleport_menu.addCommand(
    "Telecopy",
    "from qtools import teleport; teleport.telecopy()",
    teleport_settings.SHORTCUT_COPY,
)

teleport_menu.addCommand(
    "Telepaste",
    "from qtools import teleport; teleport.telepaste_ui()",
    teleport_settings.SHORTCUT_PASTE,
)

teleport_menu.addCommand(
    "Telepaste Latest",
    "from qtools import teleport; teleport.telepaste_ui(latest=True)",
    teleport_settings.SHORTCUT_PASTE_LATEST,
)

teleport_menu.addSeparator()

teleport_menu.addCommand(
    "Delete My Teleport",
    "from qtools import teleport; teleport.manage(own_only=True)",
)

teleport_menu.addCommand(
    "Manage All Teleports",
    "from qtools import teleport; teleport.manage()",
)

teleport_menu.addCommand(
    "Explore Shared Folder",
    "from qtools import teleport; teleport.explore()",
)

utilities_menu = qtools_menu.addMenu("Utilities")

utilities_menu.addCommand(
    "Channel Rules (Keep and Remove)",
    "from qtools import multi_layer_remove; multi_layer_remove.create_group()",
)

utilities_menu.addCommand(
    "Create AYON Writes",
    "from qtools import ayon_write_creator; "
    "ayon_write_creator.create_ayon_writes()",
)

utilities_menu.addCommand(
    "Create Blender AYON Writes",
    "from qtools import blender_ayon_writes; blender_ayon_writes.create_writes()",
)

utilities_menu.addCommand(
    "Switch EXR ↔ MOV (AYON)",
    "from qtools import ayon_read_swap; ayon_read_swap.show_dialog()",
)

utilities_menu.addCommand(
    "Create Layer Shuffles",
    "from qtools import layer_shuffles; "
    "layer_shuffles.create_layer_shuffles()",
)

utilities_menu.addCommand(
    "Copy Asset Report",
    "from qtools import asset_report; asset_report.show_asset_report()",
)

utilities_menu.addCommand(
    "Conform QuickTime FPS",
    "from qtools import quicktime_retime; quicktime_retime.show_dialog()",
)

utilities_menu.addCommand(
    "Apply TimeWarp to Camera",
    "from qtools import camera_timewarp; camera_timewarp.apply_selected()",
)

utilities_menu.addCommand(
    "Node Alignment",
    "from qtools import node_alignment; node_alignment.show_panel()",
    "Ctrl+Alt+A",
)

experiment_menu = qtools_menu.addMenu("Experiment")

experiment_menu.addCommand(
    "Stabilize Card / Axis",
    "from qtools import card_stabilizer; card_stabilizer.create_stabilizer()",
)

experiment_menu.addCommand(
    "Planar Projection (Vit Sedlacek / Jed Smith)",
    "from qtools import planar_projection; planar_projection.create_group()",
)

script_cleanup_menu = qtools_menu.addMenu("Script Cleanup")

script_cleanup_menu.addCommand(
    "Replace Labeled Dots with Sticky Notes",
    "from qtools import dot_note_cleanup; "
    "dot_note_cleanup.clean_up_selected_dots()",
)

script_cleanup_menu.addCommand(
    "Connector Label clean up",
    "from qtools import connector_label_cleanup; "
    "connector_label_cleanup.clean_up_connector_labels()",
)
