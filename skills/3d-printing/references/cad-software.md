# CAD Software for 3D Printing

How to drive each CAD program to make printable parts: the scripting route, units, export settings, the checks the program has, and the gotchas that break prints. Version-specific facts name the version they were checked on. Whatever the program, model closed solids in millimeters, export binary STL or 3MF, check the mesh (see `printers-and-slicers.md`), then slice.

| Program | Scripting route | Runs without a person | Tested here |
| --- | --- | --- | --- |
| FreeCAD | Python, `freecadcmd` | Yes | FreeCAD 1.1.0 |
| Blender | Python (bpy), `blender -b` | Yes | Blender 5.3.1 |
| Rhino | Python 3 and RhinoCommon in ScriptEditor | Yes, with `/runscript` | Rhino 8.38 |
| SketchUp | Ruby API inside the app | No | Not run |
| SOLIDWORKS | VBA macros or VSTA inside the app | No | Not run |
| Autodesk Inventor | iLogic rules (VB.NET) or the API | No | Not run |
| OpenSCAD | `.scad` code, `openscad` command line | Yes | Not run |
| CadQuery, build123d | Python libraries | Yes | Compiled only |

## FreeCAD

**Run a script.** `freecadcmd script.py` runs a Python file with no window and exits. Import `FreeCAD`, `Part`, `Mesh`, and `MeshPart`. FreeCAD works in millimeters. Version 1.1.0 is the one tested here; FreeCAD moved to calendar versions after it (26.3 in December 2026). For the API in depth, use the freecad-scripts skill.

**Exit code.** `freecadcmd` prints "Exception while processing file" and still exits with code 0 when the script raises. Run into a newly created, empty output directory and require all solid and mesh checks to complete successfully; file existence alone is not proof of success. Catch failures and end with `sys.exit(1)`, or write a success marker only after every validation and export completes. Output printed just before `sys.exit()` can be lost, so write results that matter to a file. Every mesh it writes also prints a run of progress percentages; filter them out or read the results from that file.

**Model.** Part workbench shapes (`Part.makeBox`, `Part.makeCylinder`, `fuse`, `cut`, `common`) suit generated parts. PartDesign (a Body with features) suits parts a person will edit later, and its Hole feature models standard holes and threads. FreeCAD 1.0 reduced, but did not solve, the topological naming problem: a sketch attached to a face by its name (`Face6`) can move to another face when the model changes. Attach to the body's origin planes with an offset instead.

**Check.** Every boolean result: `shape.isValid()` and `len(shape.Solids) == 1`. A boolean can fail at one exact size, when two edges meet exactly; change a dimension by 0.05 mm and try again. Every mesh: `mesh.isSolid()` (closed) and `not mesh.hasNonManifolds()`. Measure size on the mesh: `Shape.BoundBox` can be loose around swept surfaces (a swept bolt read 33.20 mm tall; its mesh, 32.50).

**Export.** `MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02, AngularDeflection=0.2, Relative=False)` meshes a shape (deflection in mm, angle in radians); `mesh.write("part.stl")` writes binary STL. `Mesh.export([obj1, obj2], "plate.3mf")` writes several placed parts into one 3MF.

**PartDesign gotchas (1.1.0).**

- Recompute after the base feature, before setting Hole options. The Hole reads the base shape when its options change, and otherwise raises "Base feature's TopoShape is invalid".
- A PartDesign primitive (`AdditiveBox`) that is not attached ignores `AttachmentOffset`; set its `Placement`.
- `ThreadSize` takes the full designation (`"M12x1.75"`); plain `"M12"` is refused. `ThreadFit` offers Medium, Fine, and Coarse. `CustomThreadClearance` is diametral.

A block with a modeled M12 internal thread, tested on FreeCAD 1.1.0 (40.00 x 40.00 x 15.00 mm, one valid solid, closed mesh):

```python
# Block with a modeled M12 x 1.75 internal thread, FreeCAD 1.1 PartDesign, headless:
#   freecadcmd threaded_hole.py
import os

import FreeCAD as App
import MeshPart
import Part

OUT = os.environ.get("_FC_OUT", ".")
doc = App.newDocument("threaded_hole")
body = doc.addObject("PartDesign::Body", "Body")

block = body.newObject("PartDesign::AdditiveBox", "Block")
block.Length, block.Width, block.Height = 40, 40, 15
block.Placement = App.Placement(App.Vector(-20, -20, 0), App.Rotation())  # centered on the origin
doc.recompute()                         # the hole reads the block's shape when its options are set

# Sketch on the body's XY plane, lifted to the top face; no face names, so a remodel
# cannot reattach it to the wrong face
xy = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
sketch = body.newObject("Sketcher::SketchObject", "HoleCenter")
sketch.AttachmentSupport = [(xy, "")]
sketch.MapMode = "FlatFace"
sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, 15), App.Rotation())
sketch.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 6))

hole = body.newObject("PartDesign::Hole", "Hole")
hole.Profile = sketch
hole.Threaded = True
hole.ThreadType = "ISOMetricProfile"
hole.ThreadSize = "M12x1.75"            # plain "M12" is not accepted
hole.ModelThread = True                 # real thread geometry, not a cosmetic one
hole.UseCustomThreadClearance = True
hole.CustomThreadClearance = 0.3        # diametral, mm: the hole's share of the gap
hole.DepthType = "ThroughAll"
doc.recompute()

shape = body.Shape
if not shape.isValid() or len(shape.Solids) != 1:
    raise RuntimeError("the hole did not give one valid solid")
mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02,
                              AngularDeflection=0.2, Relative=False)
if not mesh.isSolid() or mesh.hasNonManifolds():
    raise RuntimeError("the mesh is not closed")
mesh.write(os.path.join(OUT, "threaded-block.stl"))
bb = mesh.BoundBox
print("facets", mesh.CountFacets, "volume %.1f" % shape.Volume,
      "size %.2f x %.2f x %.2f" % (bb.XLength, bb.YLength, bb.ZLength))
```

## Printed Bolt and Threaded Base (FreeCAD)

This script builds an M12 x 1.75 bolt and a base block with a matching threaded hole, places both on the plate 10 mm apart, checks every part, and writes `bolt.stl`, `base.stl`, and `plate.3mf`. It was tested on FreeCAD 1.1.0: the bolt measured 18.00 x 20.78 x 32.50 mm (15180 facets), the base 40.00 x 40.00 x 15.75 mm (5818 facets), both closed with no non-manifold edges, and two runs gave byte-identical files.

What makes it work, and what to keep when changing it:

- **Thread.** A 60-degree ridge swept along a helix and fused to a core cylinder. The ridge root is 0.40 x pitch on each side of the profile center, and the fuse uses a small tolerance (`core.fuse(ridge, 1e-4)`); a plain sweep and fuse gave an invalid bolt, and the same tap fused into 2 solids, so the cut left the block whole.
- **Whole turns.** `THREAD_L` and `BASE_Z` are whole numbers of pitches: 24.5 mm of thread (14 turns) under an 18 mm hex head 8 mm tall, and a 15.75 mm base (9 turns), so the whole base thread engages.
- **Clearance.** `CLEARANCE = 0.6` is diametral: the bolt's crest radius is 0.15 mm under nominal and the hole's 0.15 mm over, 0.3 mm on each diameter. Measured square to the 60-degree flanks, the gap is about 0.15 mm a side. It is a starting value for a fit test, in line with the FreeCAD Fasteners workbench's 3D-printer defaults (0.63 mm at M12).
- **Chamfer retry.** The tip chamfer cut gave an invalid bolt at one crest radius only (5.85 mm with a 1.0 mm chamfer; 5.80 and 5.90 were fine), because a thread edge met the cone exactly. `one_solid()` checks each part and nudges the chamfer by 0.05 mm, and stops with an error rather than export a broken part.
- **Placement.** The bolt stands on its head (round threads all around, for a fit test) and the base lies flat, both on z = 0 with `GAP` between them, so one slicer run puts both in one G-code file without rearranging them.
- **Other sizes.** Change `D` and `P` together (coarse pitch from `fasteners-and-threads.md`), keep the lengths whole turns, and rerun: the checks tell when a size needs another chamfer.

```python
# Printed bolt and threaded base, FreeCAD 1.1 headless:
#   freecadcmd fastener-test.py
# Units are millimeters. Output: bolt.stl, base.stl, plate.3mf (both parts placed).
import math
import os

import FreeCAD as App
import Mesh
import MeshPart
import Part

OUT = os.environ.get("_FC_OUT", ".")

D, P = 12.0, 1.75        # ISO M12 coarse
CLEARANCE = 0.6          # diametral gap: half comes off the bolt, half goes on the hole
THREAD_L = 24.5          # whole turns (14 x 1.75)
HEAD_AF, HEAD_H = 18.0, 8.0
BASE_X, BASE_Y, BASE_Z = 40.0, 40.0, 15.75   # 9 turns
CHAMFER = 1.0
GAP = 10.0               # space between parts on the plate


def threaded_rod(crest_r, pitch, length):
    """Core cylinder plus a 60-degree ridge swept on a helix.
    length should be a whole number of pitches."""
    depth = 5.0 / 8.0 * 0.8660254 * pitch
    r_root = crest_r - depth
    overlap = 0.1
    root_half, crest_half = 0.40 * pitch, pitch / 16.0
    pts = [App.Vector(r_root - overlap, 0, -root_half),
           App.Vector(crest_r, 0, -crest_half),
           App.Vector(crest_r, 0, crest_half),
           App.Vector(r_root - overlap, 0, root_half)]
    ridge = Part.Wire(Part.makeHelix(pitch, length, r_root)).makePipeShell(
        [Part.makePolygon(pts + [pts[0]])], True, True)
    core = Part.makeCylinder(r_root, length + 2 * pitch, App.Vector(0, 0, -pitch))
    rod = core.fuse(ridge, 1e-4).removeSplitter()          # fuzzy fuse
    return rod.common(Part.makeCylinder(crest_r + 1, length))


def bolt(chamfer):
    r = D / 2 - CLEARANCE / 4
    a = HEAD_AF / math.sqrt(3)
    hexagon = [App.Vector(a * math.cos(math.radians(30 + 60 * i)),
                          a * math.sin(math.radians(30 + 60 * i)), 0) for i in range(6)]
    head = Part.Face(Part.makePolygon(hexagon + [hexagon[0]])).extrude(App.Vector(0, 0, HEAD_H))
    shank = threaded_rod(r, P, THREAD_L).translated(App.Vector(0, 0, HEAD_H))
    top = HEAD_H + THREAD_L
    # 45-degree lead-in chamfer at the tip: cut a ring that is a cylinder minus a cone;
    # the cone starts 0.5 outside the crest and ends 0.5 past the tip, so no faces coincide
    z0 = top - chamfer - 0.5
    tip_cone = Part.makeCone(r + 0.5, r - chamfer - 0.5, chamfer + 1.0, App.Vector(0, 0, z0))
    ring = Part.makeCylinder(r + 2, chamfer + 1.0, App.Vector(0, 0, z0)).cut(tip_cone)
    return head.fuse(shank).removeSplitter().cut(ring).removeSplitter()


def base(chamfer):
    r = D / 2 + CLEARANCE / 4
    block = Part.makeBox(BASE_X, BASE_Y, BASE_Z, App.Vector(-BASE_X / 2, -BASE_Y / 2, 0))
    tap = threaded_rod(r, P, BASE_Z + 4 * P).translated(App.Vector(0, 0, -2 * P))
    shape = block.cut(tap)
    # countersink both ends: clears elephant's foot on the bed side and guides the bolt in
    for z0, direction in ((0.0, 1), (BASE_Z, -1)):
        shape = shape.cut(Part.makeCone(r + chamfer, r - 0.5, chamfer + 0.5,
                                        App.Vector(0, 0, z0), App.Vector(0, 0, direction)))
    return shape.removeSplitter()


def one_solid(make, chamfers=(CHAMFER, CHAMFER + 0.05, CHAMFER - 0.05, CHAMFER + 0.1)):
    """A boolean can fail when an edge of the thread meets the chamfer cone exactly, at
    one size only (bolt crest radius 5.85 with a 1.0 chamfer did). Nudge the chamfer."""
    for chamfer in chamfers:
        shape = make(chamfer)
        if shape.isValid() and len(shape.Solids) == 1:
            print(make.__name__, "chamfer", chamfer)
            return shape
    raise RuntimeError("%s: no valid single solid for chamfers %s" % (make.__name__, chamfers))


def export(shape, name):
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02,
                                  AngularDeflection=0.2, Relative=False)
    if not mesh.isSolid() or mesh.hasNonManifolds():
        raise RuntimeError(name + ": mesh is not closed or has non-manifold edges")
    mesh.write(os.path.join(OUT, name + ".stl"))
    return mesh


# Place for printing: the bolt stands on its head, the base lies flat, GAP apart, both at z = 0.
b = one_solid(bolt).translated(App.Vector(HEAD_AF / 2 + GAP / 2, 0, 0))  # flats face +x and -x
s = one_solid(base).translated(App.Vector(-(BASE_X / 2 + GAP / 2), 0, 0))
doc = App.newDocument("plate")
parts = []
for tag, shp in (("base", s), ("bolt", b)):
    m = export(shp, tag)
    bb = m.BoundBox  # exact; Shape.BoundBox can be loose around swept surfaces
    print(tag, "valid", shp.isValid(), "solids", len(shp.Solids), "facets", m.CountFacets,
          "closed", m.isSolid(), "nonManifold", m.hasNonManifolds(),
          "size %.2f x %.2f x %.2f" % (bb.XLength, bb.YLength, bb.ZLength))
    if not m.isSolid() or m.hasNonManifolds():
        raise RuntimeError(tag + ": mesh is not closed or has non-manifold edges")
    obj = doc.addObject("Mesh::Feature", tag)
    obj.Mesh = m
    parts.append(obj)
Mesh.export(parts, os.path.join(OUT, "plate.3mf"))  # one plate file holding both parts
for filename in ("base.stl", "bolt.stl", "plate.3mf"):
    path = os.path.join(OUT, filename)
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError(filename + ": export is missing or empty")
with open(os.path.join(OUT, "done.txt"), "w", encoding="ascii") as marker:
    marker.write("ok\n")
# Before slicing, require the new, non-empty exports and done.txt containing ok
# in this run's fresh output directory; exit code 0 alone is not proof of success.
```

Create a new, empty output folder for each run, then set `_FC_OUT` to it (`set "_FC_OUT=C:\Users\<user>\Documents\Prints\run-1"` in CMD, `export _FC_OUT=./out/run-1` in a POSIX shell) before running `freecadcmd fastener-test.py`. Because `freecadcmd` exits with 0 even after an error, inspect the complete output for exceptions and require `valid True`, `solids 1`, `closed True`, and `nonManifold False` for both parts, plus all three newly written files, before slicing.

## Blender

**Run a script.** `blender -b --factory-startup --python-exit-code 1 -P script.py -- <args>` runs headless with factory settings (no user add-ons or preferences) and exits with code 1 when the script raises. Arguments after `--` reach the script in `sys.argv`.

**Units.** Blender is a mesh modeler with no real units by default. Set `scene.unit_settings.system = "METRIC"`, `scale_length = 0.001`, and `length_unit = "MILLIMETERS"`, so one Blender unit is one millimeter.

**Export.** `bpy.ops.wm.stl_export(filepath=..., ascii_format=False, export_selected_objects=True, global_scale=1.0, use_scene_unit=False, apply_modifiers=True)`, available since 4.1, when the Python STL add-on was marked legacy. Keep `use_scene_unit=False`: with `True`, the export is multiplied by `scale_length`, and a 40 mm plate came out 0.04 mm long in Blender 5.3.1.

**Check.** The 3D Print Toolbox extension (`print3d_toolbox`) checks Solid, Intersections, Shells, Degenerate, Non-Planar, Thickness, Sharp, and Overhang in the app; it exports STL, PLY, and OBJ only. In a script, count non-manifold edges with bmesh, as below.

**Gotchas.** Booleans work on meshes (the Boolean modifier, `EXACT` solver). Apply the modifier before checking: a bmesh check reads the mesh data, not the modifier's result.

Tested on Blender 5.3.1 (closed 40.00 x 20.00 x 5.00 mm STL, 272 facets). It deletes every object in the scene first, which is right for a factory-startup background run; do not paste it into a session with the user's work open:

```python
# Plate with an M3 clearance hole, exported as binary STL in millimeters.
# Blender 5.3 headless:
#   blender -b --factory-startup --python-exit-code 1 -P plate_with_hole.py -- plate.stl
import sys

import bmesh
import bpy

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "plate.stl"

units = bpy.context.scene.unit_settings
units.system = "METRIC"
units.scale_length = 0.001          # 1 Blender unit = 1 mm
units.length_unit = "MILLIMETERS"

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()             # the factory scene has a cube, a camera, and a light

# 40 x 20 x 5 mm plate with its bottom face on z = 0
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 2.5))
plate = bpy.context.active_object
plate.scale = (40, 20, 5)
bpy.ops.object.transform_apply(scale=True)

# 3.4 mm through hole (ISO 273 medium series for M3); the cutter is longer than the plate
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.7, depth=10, location=(10, 0, 2.5))
cutter = bpy.context.active_object
hole = plate.modifiers.new("hole", "BOOLEAN")
hole.operation = "DIFFERENCE"
hole.solver = "EXACT"
hole.object = cutter
bpy.context.view_layer.objects.active = plate
bpy.ops.object.modifier_apply(modifier=hole.name)
bpy.data.objects.remove(cutter)

# Check: every edge is shared by exactly two faces
bm = bmesh.new()
bm.from_mesh(plate.data)
open_edges = sum(1 for e in bm.edges if not e.is_manifold)
bm.free()
if open_edges:
    raise RuntimeError("mesh is not closed: %d non-manifold edges" % open_edges)

bpy.ops.object.select_all(action="DESELECT")
plate.select_set(True)
bpy.ops.wm.stl_export(filepath=out, ascii_format=False, export_selected_objects=True,
                      global_scale=1.0, use_scene_unit=False, apply_modifiers=True)
print("exported", out, "size", tuple(round(d, 3) for d in plate.dimensions))
```

## SketchUp

**Run a script.** Ruby API scripts run inside SketchUp, with the app open, from the Ruby Console or an extension. Wrap changes in `model.start_operation` and `model.commit_operation`, so one Undo removes them.

**Units.** SketchUp stores every length in inches. Write millimeters with `.mm` (`25.4.mm` is one inch). SketchUp fails to form faces when edge segments get down to about 1/1000 inch, so fine features (small holes, thin walls, round ends) can be left open. The common workaround: make the part a component, scale up a copy of it, edit the large copy (the edits appear in the original), then delete the copy, so nothing has to be scaled back down.

**Export.** STL export is built into the desktop app; it defaults to binary and to the model's units. From Ruby, `model.export(path, options)` takes `:units` (`"model"`, `"inch"`, `"feet"`, `"mm"`, `"cm"`, `"m"`; STL spells it `"feet"`, other exporters `"foot"`), `:format` (`"ascii"` or `"binary"`), `:selectionset_only`, `:swap_yz`, and `:show_summary`. SketchUp silently ignores an option it does not know, so a misspelled key exports with defaults.

**Check.** `ComponentDefinition#manifold?` (SketchUp 2026.2 and later) is true when every edge is shared by exactly two faces. `ComponentInstance#volume` is negative when the instance is not manifold. Keep each part in its own group or component.

Not run here (SketchUp is not installed); the API names come from the SketchUp Ruby API reference, and `ruby -c` checks the syntax:

```ruby
# Plate with an M3 clearance hole, exported as binary STL in millimeters.
# SketchUp 2026.2 or later; run in the Ruby Console or from an extension.
model = Sketchup.active_model
model.start_operation("Plate with hole", true)
group = model.active_entities.add_group
ents = group.entities

# A face on the ground plane is created facing down; turn it up so push/pull builds upward.
plate = ents.add_face([0, 0, 0], [40.mm, 0, 0], [40.mm, 20.mm, 0], [0, 20.mm, 0])
plate.reverse! if plate.normal.z < 0
plate.pushpull(5.mm)

# 3.4 mm hole (ISO 273 medium series for M3): a circle on the top face makes a disc,
# and pushing the disc through the plate leaves a hole.
ents.add_circle(Geom::Point3d.new(30.mm, 10.mm, 5.mm), Z_AXIS, 1.7.mm, 64)
disc = ents.grep(Sketchup::Face).min_by(&:area)
disc.reverse! if disc.normal.z < 0
disc.pushpull(-5.mm)                      # against its upward normal: down through the plate
model.commit_operation

raise "the plate is not a closed solid" unless group.definition.manifold?

model.selection.clear
model.selection.add(group)
model.export("C:/Users/<user>/Documents/Prints/plate.stl",
             { units: "mm", format: "binary", selectionset_only: true, show_summary: false })
```

## SOLIDWORKS

**Run a script.** Macros in VBA (`.swp`), VSTA (.NET), or SWBasic run inside SOLIDWORKS. `IModelDocExtension.SaveAs` with an `.stl` name exports the active document.

**Export.** STL binary or ASCII, with resolution set by deviation and angle tolerance; 3MF keeps color. The STL options are app-wide user preferences, not document settings, so a macro that changes them should put the user's values back. By default SOLIDWORKS moves STL output into positive space; turn on "do not translate to positive space" (`swSTLDontTranslateToPositive`) to keep parts where they were modeled, for example to slice several exported parts without rearranging them.

**Threads.** A Hole Wizard tapped hole carries at most a cosmetic thread (a checkbox), which is drawn, not modeled. A printed thread needs real geometry: the Thread feature (SOLIDWORKS 2016 and later) makes helical physical threads from a profile library.

Not run here (SOLIDWORKS is not installed); the preference names come from open-source SOLIDWORKS exporters:

```vb
' Save the active part as binary STL in millimeters (SOLIDWORKS VBA macro).
' STL options are app-wide user preferences, so the user's values are restored after.
Option Explicit

Sub main()
    Dim swApp As SldWorks.SldWorks
    Dim doc As SldWorks.ModelDoc2
    Set swApp = Application.SldWorks
    Set doc = swApp.ActiveDoc
    If doc Is Nothing Then Exit Sub

    Dim oldBinary As Boolean, oldKeep As Boolean, oldUnits As Long, oldQuality As Long
    oldBinary = swApp.GetUserPreferenceToggle(swSTLBinaryFormat)
    oldKeep = swApp.GetUserPreferenceToggle(swSTLDontTranslateToPositive)
    oldUnits = swApp.GetUserPreferenceIntegerValue(swExportStlUnits)
    oldQuality = swApp.GetUserPreferenceIntegerValue(swSTLQuality)

    swApp.SetUserPreferenceToggle swSTLBinaryFormat, True
    swApp.SetUserPreferenceToggle swSTLDontTranslateToPositive, True  ' keep model coordinates
    swApp.SetUserPreferenceIntegerValue swExportStlUnits, swMM
    swApp.SetUserPreferenceIntegerValue swSTLQuality, swSTLQuality_Fine

    Dim errs As Long, warns As Long
    doc.Extension.SaveAs "C:\Users\<user>\Documents\Prints\part.stl", swSaveAsCurrentVersion, _
        swSaveAsOptions_Silent + swSaveAsOptions_Copy, Nothing, errs, warns

    swApp.SetUserPreferenceToggle swSTLBinaryFormat, oldBinary
    swApp.SetUserPreferenceToggle swSTLDontTranslateToPositive, oldKeep
    swApp.SetUserPreferenceIntegerValue swExportStlUnits, oldUnits
    swApp.SetUserPreferenceIntegerValue swSTLQuality, oldQuality
End Sub
```

## Autodesk Inventor

**Run a script.** iLogic rules (VB.NET) run inside Inventor; add-ins and outside programs use the same API over COM.

**Export.** STL with resolution and deviation settings, or the 3D Print environment for parts (orientation and mesh export). Its help lists no 3MF export. From the API, use the STL translator add-in and set its options, because a plain `SaveAs` to `.stl` reuses whatever units the translator last used. Activate the translator first: an inactive one accepts `SaveCopyAs` and writes no file, with no error.

**Threads.** The Thread feature is cosmetic only, so a printed thread must be modeled as geometry, such as a thread profile swept along a helix.

Not run here (Inventor is not installed); the add-in ID and option names come from open-source Inventor exporters:

```vb
' Save the active document as binary STL in millimeters (Inventor iLogic rule).
Dim stl As TranslatorAddIn = ThisApplication.ApplicationAddIns.ItemById("{533E9A98-FC3B-11D4-8E7E-0010B541CD80}")
If Not stl.Activated Then stl.Activate()  ' an inactive translator writes nothing, with no error
Dim doc As Document = ThisApplication.ActiveDocument
Dim ctx As TranslationContext = ThisApplication.TransientObjects.CreateTranslationContext()
ctx.Type = IOMechanismEnum.kFileBrowseIOMechanism
Dim opts As NameValueMap = ThisApplication.TransientObjects.CreateNameValueMap()
If stl.HasSaveCopyAsOptions(doc, ctx, opts) Then
    opts.Value("ExportUnits") = 5     ' 2 inch, 3 foot, 4 cm, 5 mm, 6 m
    opts.Value("OutputFileType") = 0  ' 0 binary
End If
Dim medium As DataMedium = ThisApplication.TransientObjects.CreateDataMedium()
medium.FileName = System.IO.Path.ChangeExtension(doc.FullFileName, "stl")
stl.SaveCopyAs(doc, ctx, opts, medium)
```

## Rhino

**Run a script.** Rhino 8 runs Python 3.9 and IronPython in ScriptEditor; Rhino 9 moves to CPython 3.13. `_-ScriptEditor _R "<path>"` runs a script file from the command line or a macro. A separate Rhino started with `Rhino.exe /nosplash /runscript="_-ScriptEditor _R ""<path>"" _-Exit _No"` runs the script and closes, with no person needed (tested on Rhino 8.38). For scripting in depth, use the rhino3d-scripts skill.

**Units.** Build parts for export in a separate headless document set to millimeters (`Rhino.RhinoDoc.CreateHeadless(None)`, then `ModelUnitSystem = Rhino.UnitSystem.Millimeters`). Changing the units of the user's open model, for example with `AdjustModelUnitSystem(..., False)`, rescales the meaning of everything already in it.

**Export.** `Rhino.FileIO.FileStl.Write(path, doc, options)` with `FileStlWriteOptions` (`BinaryFile`, `MeshingParameters`, `ExportOpenObjects`) writes every object in the document it is given; selecting objects first does not limit it (tested on Rhino 8.38). Hand it a headless document that holds only the part. `Rhino.FileIO.File3mf.Write` for 3MF, whose options include `MoveOutputToPositiveXYZOctant`. The mesh settings decide how round a hole comes out; the default render mesh is coarse.

**Check.** `brep.IsSolid` in a script; `_Check`, `_ShowEdges` (naked edges), and `_MeshRepair` in the app. The `_Print3D` command was in Rhino 5 only.

Tested on Rhino 8.38 with another object in the open model (closed 40.00 x 20.00 x 5.00 mm STL, 164 facets; the open model kept its units and its one object):

```python
#! python3
# Plate with an M3 clearance hole, written as binary STL in millimeters.
# Rhino 8: _-ScriptEditor _R "plate_with_hole_rhino.py"
import os

import Rhino
import Rhino.Geometry as rg

OUT = os.path.join(os.environ.get("_RHINO_OUT", "."), "plate.stl")
# FileStl.Write exports every object in the document it gets, selected or not, so build the
# part in a separate document in millimeters; the open model and its units stay untouched.
doc = Rhino.RhinoDoc.CreateHeadless(None)
doc.ModelUnitSystem = Rhino.UnitSystem.Millimeters
tol = doc.ModelAbsoluteTolerance

# 40 x 20 x 5 mm plate with its bottom face on z = 0
plate = rg.Box(rg.Plane.WorldXY, rg.Interval(-20, 20), rg.Interval(-10, 10),
               rg.Interval(0, 5)).ToBrep()
# 3.4 mm through hole (ISO 273 medium series for M3); the cutter is longer than the plate
axis = rg.Plane(rg.Point3d(10, 0, -1), rg.Vector3d.ZAxis)
cutter = rg.Cylinder(rg.Circle(axis, 1.7), 7).ToBrep(True, True)
parts = rg.Brep.CreateBooleanDifference(plate, cutter, tol)
if not parts or len(parts) != 1 or not parts[0].IsSolid:
    raise RuntimeError("the boolean did not give one closed solid")

doc.Objects.AddBrep(parts[0])
options = Rhino.FileIO.FileStlWriteOptions()
options.BinaryFile = True
options.MeshingParameters = rg.MeshingParameters.QualityRenderMesh  # finer than the default
written = Rhino.FileIO.FileStl.Write(OUT, doc, options)
doc.Dispose()
if not written:
    raise RuntimeError("STL export failed")
print("wrote", OUT)
```

## OpenSCAD and Code-CAD

**OpenSCAD.** A `.scad` file describes the part as code; OpenSCAD has no units, and slicers read its output as millimeters. `$fn` sets the number of segments per circle; at its default of 0, `$fa` (12 degrees) and `$fs` (2 mm) decide, which makes small holes visibly polygonal. The manual advises against `$fn` over 128.

```openscad
// Plate with two M3 clearance holes (ISO 273 medium series, 3.4 mm)
plate = [40, 20, 5];
hole_d = 3.4;
$fn = 64;  // segments per circle

difference() {
    cube(plate);
    for (x = [8, 32])
        translate([x, plate[1] / 2, -1]) cylinder(d = hole_d, h = plate[2] + 2);
}
```

Export from the command line, overriding a variable with `-D` (one assignment per `-D`). The command line writes ASCII STL unless told otherwise, and 2026.11 builds default to the faster Manifold backend (`--backend`):

```text
openscad -o plate.stl --export-format binstl -D 'hole_d=3.6' plate.scad
```

On Windows the command-line program is `openscad.com`, and CMD needs double quotes: `-D "hole_d=3.6"`.

**CadQuery** (2.8) and **build123d** (0.14) are Python libraries on the same geometry kernel as FreeCAD. Both run in a plain Python environment. Lower the export tolerance for small round features (CadQuery's default is 0.1, build123d's 0.001):

```python
import cadquery as cq

# 40 x 20 x 5 mm plate, bottom face on z = 0, two 3.4 mm holes (ISO 273 medium for M3)
plate = (
    cq.Workplane("XY")
    .box(40, 20, 5, centered=(True, True, False))
    .faces(">Z").workplane()
    .pushPoints([(-12, 0), (12, 0)])
    .hole(3.4)
)
cq.exporters.export(plate, "plate.stl", tolerance=0.01, angularTolerance=0.1)
```

```python
from build123d import Align, Box, Cylinder, Pos, export_stl

# The same plate in build123d
plate = Box(40, 20, 5, align=(Align.CENTER, Align.CENTER, Align.MIN))
for x in (-12, 12):
    plate -= Pos(x, 0, 2.5) * Cylinder(1.7, 10)
export_stl(plate, "plate.stl", tolerance=0.01)
```

## Other Programs

For a program not covered here, find in its own documentation how to script or record actions, how to set millimeters, and how to export binary STL or 3MF with a fine mesh. Then check the exported mesh the same way: closed, normals outward, one shell per part, the expected size. Lists of programs: [List of 3D modeling software](https://en.wikipedia.org/wiki/List_of_3D_modeling_software) and [Comparison of computer-aided design software](https://en.wikipedia.org/wiki/Comparison_of_computer-aided_design_software).

## Sources

Read on 2026-12-17.

- FreeCAD: <https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Mesh_Export.md>, <https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Release_notes_1.0.md>, <https://github.com/FreeCAD/FreeCAD/releases/tag/26.3>
- Blender: <https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/4.1/pipeline_assets_io.md>, <https://github.com/blender/blender/blob/blender-v5.3-release/source/blender/io/stl/exporter/stl_export.cc>, <https://projects.blender.org/extensions/print3d_toolbox/raw/branch/main/source/blender_manifest.toml>
- SketchUp: <https://ruby.sketchup.com/file.exporter_options.html>, <https://ruby.sketchup.com/Sketchup/ComponentDefinition.html>, <https://ruby.sketchup.com/Length.html>, <https://help.sketchup.com/en/sketchup/importing-and-exporting-stl-files-3d-printing>, <https://forums.sketchup.com/t/the-dave-method/49720>, <https://github.com/SketchUp/ruby-api-stubs/tree/main/lib/sketchup-api-stubs/stubs/Sketchup>
- SOLIDWORKS: <https://www.codestack.net/solidworks-api/import-export/>, <https://github.com/ros/solidworks_urdf_exporter/blob/master/SW2URDF/URDFExport/ExportHelper.cs>, <https://www.goengineer.com/blog/solidworks-performance-physical-cosmetic-threads>
- Autodesk Inventor: <https://help.autodesk.com/cloudhelp/2027/ENU/Inventor-Help/files/GUID-C0848D58-12CB-4605-8165-0836232927F0.htm>, <https://github.com/InventorCode/InventorShims/blob/master/src/InventorShims/TranslatorShim/StlExporter.cs>, <https://github.com/beeekey/InventorTools/blob/master/exportSTL.iLogicVb>, <https://github.com/coolOrangeSamples/sample-workflows/blob/main/Publishing/Create%20STL%20from%20Inventor%20Model/powerJobs/Jobs/COOLORANGE.CreateSTL.ps1>
- Rhino: <https://developer.rhino3d.com/en/guides/scripting/advanced-scripteditor-macros/>, <https://www.rhino3d.com/9/new/>
- OpenSCAD and code-CAD: <https://en.wikibooks.org/wiki/OpenSCAD_User_Manual/Using_OpenSCAD_in_a_command_line_environment>, <https://en.wikibooks.org/wiki/OpenSCAD_User_Manual/Other_Language_Features>, <https://github.com/CadQuery/cadquery/blob/master/cadquery/occ_impl/exporters/__init__.py>, <https://github.com/gumyr/build123d/blob/main/src/build123d/exporters3d.py>
