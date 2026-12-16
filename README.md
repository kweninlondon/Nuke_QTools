# Nuke QTools

A collection of Python scripts, gizmos, and utilities for Foundry Nuke.

## Repository layout

- `init.py` adds the toolkit folders to Nuke's plug-in path.
- `menu.py` builds the QTools menu in Nuke.
- `python/qtools/` contains reusable Python modules.
- `gizmos/` contains reusable `.gizmo` files.
- `groups/` contains self-contained node groups pasted by QTools commands.
- `icons/` contains menu and toolbar artwork.

## Postage Stamp Setup

Open **QTools → Postage Stamp Setup** or click the branching icon beside
Cleanup in the Alt+Y source picker. Closing Setup returns to the picker
when launched from there. This version organises Reads.

- Check individual sources, prefixes or entire categories to include them.
  Choose **New sources** to organise Reads above the comp and **Reuse existing
  sources** to connect exact matches to existing From dots.
- Select a row to inspect its filename, label and variant settings. Pick a Read
  or its existing From dot in the node list and click **Frame Node** to locate it.
- Select several rows or a prefix to edit common settings. **Edit naming &
  colour rules** opens the same editor as Alt+Y.
- **Create backdrops by prefix** is optional. Setup uses the QTools Backdrop
  controls when available and offers appearance and margin controls otherwise.
  Turning backdrops off keeps the aligned Reads, dots and variant notes.
- **Apply Setup** changes the checked sources in a single Undo operation.

Setup counts the downstream tree in the current graph. A Read feeding a
Grade or Merge that continues into the comp qualifies. It skips disconnected
Reads, terminal Dot-only branches, unique Reads feeding one terminal node,
clones, and Reads referenced by expressions.
It compares saved knob values, including curves and expressions, ignoring
presentation settings. Same-file variants stay separate. Frame 1001 and ACEScg
take priority for the main Read. New sources are grouped by prefix, with
StickyNotes explaining variant settings. Existing From sources stay in place.

## Install in Nuke on macOS

Link the repository into your Nuke user folder, then install the bootstrap:

```shell
ln -s /path/to/Nuke_QTools ~/.nuke/QTools
ln -s ~/.nuke/QTools/setup/nuke_init.py ~/.nuke/init.py
```

Restart Nuke after changing startup files. A **QTools** menu will appear in the
main Nuke menu bar.

## Install on a new Windows machine

These steps install Git, create a new SSH key for GitHub, and install QTools in
your Nuke user folder. Run commands in **PowerShell** unless a step says to use
an Administrator window.

### 1. Install Git

Open PowerShell and run:

```powershell
winget install --id Git.Git -e --source winget
```

Close and reopen PowerShell, then check that Git is available:

```powershell
git --version
```

If `winget` is unavailable, download the installer from the
[official Git for Windows page](https://git-scm.com/install/windows).

### 2. Set your Git identity

Use the name and email associated with your GitHub account:

```powershell
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

### 3. Create an SSH key

Replace the example email, then accept the default file location when asked.
Adding a passphrase is recommended.

```powershell
ssh-keygen -t ed25519 -C "you@example.com"
```

Never share the private file `id_ed25519`. Only the `.pub` file is added to
GitHub.

### 4. Optional: start the Windows SSH agent

The SSH agent remembers a key's passphrase. You can skip this step and enter
the passphrase when Git asks for it.

Open **PowerShell as Administrator** and run:

```powershell
Get-Service -Name ssh-agent | Set-Service -StartupType Automatic
Start-Service ssh-agent
```

Close the Administrator window. In a normal PowerShell window, run:

```powershell
ssh-add "$env:USERPROFILE\.ssh\id_ed25519"
git config --global core.sshCommand "C:/Windows/System32/OpenSSH/ssh.exe"
```

The second command ensures Git for Windows uses the same SSH agent.

### 5. Add the public key to GitHub

Copy the public key:

```powershell
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub" | Set-Clipboard
```

In GitHub, open **Settings > SSH and GPG keys > New SSH key**, give the new
machine a descriptive title, keep **Authentication Key** selected, paste the
key, and click **Add SSH key**. See
[GitHub's SSH-key instructions](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/adding-a-new-ssh-key-to-your-github-account).

Test the connection:

```powershell
ssh -T git@github.com
```

Type `yes` if asked to trust GitHub's host key. A successful test says that
you authenticated successfully (GitHub does not provide shell access).

### 6. Clone and enable QTools in Nuke

Choose the exact folder where you want the repository. For a network location,
prefer its UNC path (for example `\\server\share`) because it does not depend on
a mapped drive letter. Replace the example path in this command with yours:

```powershell
git clone git@github.com:kweninlondon/Nuke_QTools.git "\\server\share\Nuke_QTools"
```

You can also use a mapped drive or a local folder, for example:

```powershell
git clone git@github.com:kweninlondon/Nuke_QTools.git "Q:\Tools\Nuke_QTools"
```

Create Nuke's user folder if necessary, then open its `init.py`:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.nuke"
notepad "$env:USERPROFILE\.nuke\init.py"
```

If Notepad asks to create the file, choose **Yes**. Add the following lines,
replacing the example with the same repository path used above. If `init.py`
already contains other setup, keep it and add these lines at the end:

```python
import nuke
nuke.pluginAddPath(r"\\server\share\Nuke_QTools")
```

For a mapped drive, use forward slashes, for example
`nuke.pluginAddPath("Q:/Tools/Nuke_QTools")`.

Restart Nuke. A **QTools** menu should appear in the main menu bar.

### Updating QTools later

```powershell
Set-Location "\\server\share\Nuke_QTools"
git pull
```

## Install CG To Film

CG To Film is bundled as `groups/CGTOFILM.nk`. Restart Nuke, then use either
**QTools > Groups > CG To Film** or **Nodes > QTools > CG To Film**.

The command pastes a Group node whose complete internal node graph is stored
in the current Nuke script. Scripts created this way do not require the
original QTools asset to reopen CG To Film correctly.

## Group libraries

Open **QTools > Groups > Group Settings…** to add multiple folders using **Add folder…**
or **Add path…** (also accepts environment variables and `~`). Click
**Reload list** to save your preferences and refresh both
**QTools > Groups** and the **Q-icon QTools toolbar** immediately. Use the same
button after adding, moving, or removing files on disk. Each path then shows
**(N nodes loaded)**, counting importable `.nk` files including subfolders.
Closing the window saves settings and offers to reload if you have not reloaded
the current settings. **Cancel** (or Escape) discards changes since the last
reload without saving.

Each configured folder has its own submenu; subfolders become nested submenus
and `.nk` files become import commands. Files are pasted into the current node
graph. CG To Film remains available. Unavailable folders are reported in the
settings window without blocking other libraries. Settings persist per user
across Nuke restarts.

Enable **delete viewers** to strip Viewer nodes, including those inside Groups,
from a temporary copy **before** Nuke imports it. Original library files and
Viewers already in your scene are untouched. This option also applies to the
bundled CG To Film menu command and defaults to off.

## Channel Rules (Keep and Remove)

Select a source and choose **QTools > Utilities > Channel Rules (Keep and Remove)**.
This creates a self-contained **Group** with two multiline text fields and an Apply/Update
button. With no source selected, connect the Group input before applying.

- **Remove**: comma- or newline-separated patterns for unwanted layers or individual channels.
  `*beauty` removes all channels in layers ending in `beauty`.
- **Keep**: defaults to `rgba`. When nonempty, only matching layers/channels are retained. Evaluated
  against the original input, so it overrides Remove. For example, Remove `*`
  and Keep `*_ENV*` retain the layers containing `_ENV`.
- Patterns are case-sensitive shell wildcards (`*`, `?`, `[abc]`), not regular
  expressions. `rgba.red` matches an individual channel; `rgba` matches its
  entire layer. Surrounding spaces and empty comma-separated entries are ignored.
- Prefix a pattern with `!` to exclude its matches **from that field's selection**.
  Positive patterns select matches, then negative patterns exclude matches, regardless
  of their order. Exclusions match both layer names and full component names, just
  like positive patterns. Keep still overrides Remove; a Keep exclusion does not
  fall back to the result of Remove.
  For example, Keep `Channel3*` followed by `!*Combine` retains matching Channel3
  Crypto/UV/Denoise layers but excludes Channel3 layers ending in `Combine`.
  Remove `Channel3*` followed by `!*Crypto` removes other Channel3 layers while
  sparing those ending in `Crypto` (with Keep blank).
- A field containing **only negative patterns implicitly starts from `*`**:
  Keep `!*Combine` keeps everything except layers/channels ending in `Combine`;
  Remove `!*Crypto` removes everything except layers/channels ending in `Crypto`.
  Commas and newlines work equally for positive and negative patterns. The `!`
  prefix must directly precede the wildcard pattern.
- Blank Keep retains everything not matched by Remove. Both fields blank pass
  everything through. A nonempty Keep with no matches removes everything.

**Apply** starts with orange text. After a successful apply it becomes **Update**
in the normal colour. Editing either rule or reconnecting the input turns it
orange again; clicking updates the graph and the read-only **Channels Removed**
list. Fully removed layers appear once (for example `Emission`); partial
removals show individual channels. Commas and line breaks can be mixed freely.
Until applied, the Group is a pass-through Input → Output.

Internally the tool computes the unwanted channels and creates only native
**Remove** nodes in remove mode, with up to four masks per node. Entire unwanted
layers use one mask; partially removed layers use individual channel masks.
For example, keeping six of 25 complete AOV layers requires five Remove nodes
for the other 19 layers (plus another mask if `rgba` is also unwanted). They are
all contained in one Group. Each update stages and checks the new chain before
replacing the previous one, and removes obsolete generated nodes. No Copy,
Merge, gizmo, or compiled plugin is used.

The Group embeds its update code and saves its native processing graph directly
in the script. **QTools is not required to reopen, render, or update an existing
Group on another machine.** Rendering evaluates the native graph; the Python
button only rebuilds it when clicked. Rules are resolved against the channels
present at that moment, rather than evaluated dynamically while rendering.
Click Update after upstream channel changes: newly arriving channels otherwise
pass through the baked removal chain, even if a Keep pattern would exclude them.
Avoid changing the generated nodes manually because Update replaces them.

**Existing Groups do not automatically receive runtime or UI changes when QTools
is upgraded.** Apply/Update executes the code embedded when that Group was created;
there is no migration or runtime refresh mechanism. To use negative patterns in an
older Group, create a new Channel Rules Group with the updated QTools, reconnect
its input, copy the rules, apply them, and replace the old Group in your graph.
Previously baked graphs continue to render as saved. New Groups retain negative
pattern support when saved and reopened without QTools.

### RemovePlus distribution review

Reviewed 3 October 2026: [RemovePlus on Nukepedia](https://www.nukepedia.com/tools/plugins/channel/removeplus/),
by Emanuele Comotti, links to [chou0528/RemovePlus](https://github.com/chou0528/RemovePlus).
At upstream commit `54a16673a3bff01f89f984ae282720eaa3751e1b`, the repository
contains compiled binaries and a short README, with **no licence file or source
code**. Redistribution permission could not be established, so no upstream
code or binaries are included in QTools.

Although the listing advertises Nuke 14–17 across platforms, the actual inventory
has Linux builds for 14.0, 14.1, 15.0, 15.1, 15.2, 16.0 and 17.0; Windows builds
for 14.0–15.2 only; and Mac builds for 15.0–16.1 only. In particular, it contains
no Windows Nuke 16 build or Mac Nuke 17 build. Binary architecture and ABI
compatibility were not verified. This repository documents Mac and Windows
installation but does not declare a supported Nuke version matrix.

The QTools Group is an original implementation. Unit tests cover wildcard
rules, keep precedence, mask batching, and failed-update recovery.
`tests/nuke/multi_layer_remove_smoke.py` checks native channel output, script
reopening, and embedded updates after removing QTools from Python's import path.
Run it in a fresh licensed Nuke session with `Nuke -t <path-to-test>`.
Local native validation was blocked by the absence of a Nuke render licence;
the button appearance and actual Nuke evaluation still require that check.

## Switch EXR ↔ MOV (AYON)

Launch Nuke through AYON, select one or more AYON-loaded Reads, then choose
**QTools > Utilities > Switch EXR ↔ MOV (AYON)**. One selected Read opens a
compact window with the product name, representation and loaded-format status.
It closes after a successful action and stays open if loading fails.
Multiple selected Reads use the same compact window. Reads with one target
are listed with their product name, source Read and representation. Choose
**Replace selected Reads** or **Load alongside** once for the whole selection.
If any Reads have multiple target representations, the window then steps
through only those Reads, one dropdown at a time. Back preserves choices and
lets you return to change the action. The last step applies the shared action
to all valid selected Reads; no scene changes happen during the choice steps.
With no ambiguous Reads, the chosen action runs immediately. One selected Read
with multiple targets has its dropdown directly in the initial window.

- **Replace selected Reads** loads through AYON's compatible **Load Clip**
  plugin, reconnects every downstream input (including Viewer inputs), and
  preserves the original Read's name and graph position before deleting it.
- **Load alongside** loads a separate Read directly above the original, with
  a clear gap. Further loads stack upward to avoid existing nodes.

The window closes after a successful operation. Failures and skipped Reads are
listed without stopping the other loads. Only failed Reads remain eligible
for retry, so completed Reads are not loaded again. The per-Read view shows
which EXR and MOV formats are already present in the scene for that version.

AYON supplies the file path, source frame range, slate handling, colorspace and
tracking metadata. The loader's start-at-workfile option follows the selected
Read's frame mode; custom timing edits are not copied between formats. Existing
downstream retime nodes are retained, and loading does not add another retime
chain. Reads inside Groups are supported. Untracked/manual Reads must first be
loaded through AYON. Missing formats, incompatible loaders and failed loads
leave the source Read in place; failed imports are cleaned up.

## QuickTime FPS Conform

Select one movie Read node and choose **QTools > Utilities > Conform QuickTime
FPS**. The tool reads the encoded `input/frame_rate` metadata, compares it with
the script FPS, and creates a Retime, OFlow, or Kronos node at the calculated
speed. The output start frame defaults to the Read node's first frame and can
be changed in the dialog. If a movie does not expose usable FPS metadata, enter
the source FPS manually in the dialog.

## Apply TimeWarp to Camera

Select exactly one Camera and one TimeWarp, then choose **QTools > Utilities >
Apply TimeWarp to Camera**. Each keyed TimeWarp lookup pair is interpreted as
`output frame <- source frame`. Camera keys found on those source frames are
copied to their corresponding output frames; every other animation key on the
Camera is removed. The confirmation dialog previews the mapping and the entire
operation can be reverted with one Undo.

Expression-driven Camera channels are rejected rather than silently baked.

## Stabilize Card / Axis

Select exactly one Camera and one classic Card2 or Axis, then choose
**QTools > Experiment > Stabilize Card / Axis**. Choose the reference frame,
**Stabilise** or **Match Move**, and whether the moving corners remain **Live**
or are baked over the project frame range. For a Card, QTools creates an
expression-linked transform Axis outside the helper Group and connects it to
the Group's Axis input; the Card remains connected as its geometry source.
**FOV** builds the same
camera-facing frame as Axis mode, centred on the Card, while **Card corners**
uses the Card's actual vertices. QTools creates a single helper Group
with Axis/Card and Camera inputs. Inside are four corner Axis nodes parented to
the selected Axis/Card, four Reconcile3D projections, and a project-format
Constant used only to establish pixel coordinates. Stabilise maps
the moving corners to their reference-frame positions; Match Move uses the same
data with CornerPin invert enabled. Connect the matching ScanlineRender/plate
image to the generated CornerPin2D.

The helper Group can be reused after creation. Change **Reference frame** and
click **Update** to reposition its corner Axes. The two create buttons make a
new Stabilise or Match Move CornerPin and automatically apply the displayed
reference frame first. **Create Match Card CornerPin** maps a normal full-frame
image into the projected Card corners. **Link expression** chooses live expressions or baked
animation for newly created CornerPins. **Apply expressions** converts every
CornerPin currently linked to that Group into animation over the project frame
range and removes the expressions.

The setup uses the project format, including pixel aspect, for its 2D
coordinates. Card2 image aspect and XY, YZ, and ZX orientations are supported.
For an Axis, its position defines depth: the tool creates a world-space plane
that exactly fills the reference Camera frustum at that depth. Its corners are
stored in Axis-local coordinates, so later Axis animation and parenting remain
live through the helper Group. Card deformation, Card lens distortion, and the
legacy Card `z` geometry control are not planar-transform cases and are rejected; use
the Card/Axis transform's translate Z for depth.

The experimental menu also includes **Planar Projection (Vit Sedlacek / Jed
Smith)**, bundled from Jed Smith's published PlanarProjection gist with its
original in-tool attribution intact.

## Postage stamp connector naming rules

With a **From** Dot selected, **Alt+Y** inserts a PostageStamp into its existing
branches. A single connection gets the stamp directly above its destination;
multiple connections share a stamp centered below the From Dot. Existing
PostageStamp and Viewer references remain connected to the From Dot. With no
eligible branches, the tool creates a separate connector as before. Insertion
is one undo step.

In the postage stamp tool's **Enter Dot name** dialog, choose **Edit rules...**
to configure filename searches, prefixes, removal masks, and colours.
To remove shared text such as a project code from every proposed name, add a
rule with **Name search** and **Prefix** empty and enter the code in **Remove**.
These global removals run first, before filename searches and the matched
rule's removals, regardless of their position in the table. Prefix and Colour
are ignored for global rules. Multiple global rows are applied top to bottom.

Separate removal masks with commas; each `#` matches one digit, and matching
ignores case. For example, a global Remove of `SHOW_, _v###` removes the project
code and version from both `SHOW_plate_main_v001` and
`SHOW_render_beauty_v002`, without repeating those masks in the plate and render
rules. Global removals also apply when no filename rule matches.

## Create AYON Writes

When Nuke is launched through AYON, select one or more native Read or Write
nodes and choose **QTools > Utilities > Create AYON Writes**. A selected Read is
used as the input of a new AYON Write. For a selected native Write, the AYON
Write is created alongside it using the same input; the original Write is kept.
QTools targets AYON's **Render (write)** creator (`create_write_render`), with
the older generic `create_write` identifier retained as a compatibility fallback.
Each preview row can instead target AYON's **Prerender (write)** creator and can
independently choose **ZIP1** or **DWAA** EXR compression, choose **all**, **rgba**,
or **rgb** channels, toggle **Autocrop** (enabled by default), and enable **Match
frame range**. These output choices are applied to the Write node inside the
created AYON group. Select multiple rows to edit any dropdown or checkbox across
the selection. Batch buttons set the type or range matching for all rows. Range
matching copies the nearest upstream Read's first and last frames to the created
group's internal Write, enables its range limit, and updates the group's exposed
range knobs when they are available.

The preview proposes a render variant from each selected node's filename.
Choose **Edit rules** to configure ordered filename searches, which part of the
name to keep, removable masks, and optional fixed variants. **Keep Left** and
**Keep Right** exclude the matched search text; **Keep All** preserves the full
name. In a removal mask, each `#` matches one digit. A fixed variant overrides
the derived text. **Remove _** controls whether underscores are removed from
the result for each rule. For example, a `roto_` rule with **Keep Right** that
removes `_v###` converts
`BD2_205_010_030_plateFG01_roto_character_v001` to `Character`.

## Straighten Chain

Select at least two nodes and choose **QTools > Utilities > Straighten Chain...**
or press **Ctrl+Alt+A**. Toggle **Vertical chain** or **Horizontal chain** to
preview the selected nodes on a shared centre line. Apply records one Nuke Undo
step; toggling off, cancelling, or discarding restores the original positions.

## Teleport

Teleport shares selected nodes between artists using a common folder. Its
commands are available under **QTools > Teleport**.

Before sharing across workstations, edit
`python/qtools/teleport_settings.py` and set `SHARED_PATH` to a folder every
participating artist can read and write. Alternatively, define the
`TELEPORT_SHARED_PATH` environment variable. The default
`~/teleport_shared` location is suitable for local testing only.

- **Telecopy** saves the selected non-Viewer nodes for the current artist.
- **Telepaste** selects an artist's stored nodes and pastes them.
- **Telepaste Latest** pastes the most recently updated teleport.

Teleport transfers node definitions only. Referenced media, gizmos, fonts,
and plug-ins must also be available to the receiving artist.

## Everyday Git workflow

1. Edit and test a tool.
2. Review changes in VS Code's Source Control panel.
3. Commit with a short description of the change.
4. Sync or push the commit to GitHub.

Do not add personal Nuke preferences, caches, renders, or sensitive production
data to this repository.

## Create Blender AYON Writes

Launch Nuke through AYON, select one Blender multilayer render source, and use
**QTools > Utilities > Create Blender AYON Writes**. Source layers should use
`ViewLayer_AOV` names, including a `Combined` (or `Combine`) pass for each view.
View names and passes may contain underscores. `Main` and `view_default` sort
first; backdrop labels preserve the original view-layer capitalization.

Each compact row provides an RGBA pass dropdown, a popup checklist for retained original AOVs,
and an editable, unique AYON variant. The **Global AYON Variant prefix** field
at the top left is prepended exactly as typed (include any separator yourself):
`Character_01_` + `Main` produces `Character_01_Main`. Final variants preview
below the table. The prefix and per-view variants are saved separately so reopening
the dialog never doubles the prefix; leaving it empty uses the per-view variants alone. Numbered CryptoMaterial, CryptoObject and
CryptoAsset passes are selected as families (the older `Cypto` spelling is also
recognized). Cryptomatte passes are excluded from the RGBA dropdown and remain available
in the AOV checklist. Choices
are saved per view layer in QTools Qt preferences when **Create writes** is
accepted; cancelled edits are discarded. The RGBA source pass starts unchecked
in the AOV list. Changing the RGBA dropdown rechecks the previous pass and
unticks the new one. The AOV column takes the remaining dialog width; the other
columns can be resized manually.
You can explicitly recheck it to also retain the original named pass.
Newly discovered passes start unchecked
for a previously saved view. Missing saved RGBA passes fall back to Combined.

The tool creates horizontally linked dots with a Shuffle2, an applied portable
Channel Rules group and an AYON Render Write below each view-layer backdrop.
Backdrops use Border appearance and contain the processing nodes; the AYON
Write sits below and outside the backdrop. RGBA is always retained; checked AOVs preserve their original names. Exact layer
allowlists isolate the view, including when view names overlap. Writes output
EXR with all retained channels. Without Cryptomatte, other AYON output defaults
are preserved. With Cryptomatte selected, writes use 32-bit float, all metadata,
full layer names, Standard layer name format and lossless ZIP1 compression. Source metadata flows through the
native processing nodes. This prepares publishable writes; publishing remains
an AYON action. Node creation is one undoable operation, and failures remove the
new graph and report the error.
