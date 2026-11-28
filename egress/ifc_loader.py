"""Read the parts of an IFC model that the egress rules need.

Everything downstream works on plain dataclasses and shapely geometry in metres,
so the rules never touch IfcOpenShell directly and can be tested on hand-made data.
Plan geometry comes from each element's tessellated body projected onto XY, which
works for extrusions and B-reps alike.
"""

from __future__ import annotations

import multiprocessing
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as uel
import ifcopenshell.util.placement
import ifcopenshell.util.unit as uunit
import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

WALL_TYPES = ("IfcWall", "IfcCurtainWall")  # IfcWallStandardCase is a subtype of IfcWall in IFC2X3/IFC4
COUNTED_TYPES = ("IfcBuildingStorey", "IfcSpace", "IfcDoor", "IfcWall", "IfcOpeningElement", "IfcStair")
UNASSIGNED_STOREY_ID = "__unassigned__"
PlanMesh = tuple[BaseGeometry | None, float, float]


@dataclass
class Door:
    global_id: str
    name: str | None
    storey_id: str | None
    position: tuple[float, float] | None  # centre of the opening in plan
    line: list[tuple[float, float]] | None  # opening span along the wall
    depth_m: float | None  # door thickness across the wall
    width_mm: float | None  # from OverallWidth or Qto_DoorBaseQuantities.Width
    width_source: str | None
    geometry_width_mm: float | None  # long side of the plan footprint, for information only
    is_exit: bool
    exit_reason: str | None
    fire_rating: str | None = None  # Pset_DoorCommon.FireRating, if filled in
    host_wall_external: bool | None = None  # Pset_WallCommon.IsExternal of the wall the door sits in
    footprint: BaseGeometry | None = None  # the unbuffered body in plan
    host_wall_ids: tuple[str, ...] = ()  # walls reached through FillsVoids


@dataclass
class Space:
    global_id: str
    name: str | None
    long_name: str | None
    storey_id: str | None
    footprint: BaseGeometry | None  # Polygon or MultiPolygon: every part of the space is kept
    is_external: bool = False  # Pset_SpaceCommon.IsExternal
    area_m2: float | None = None  # from the footprint, else from Qto_SpaceBaseQuantities
    area_source: str | None = None
    z_min: float | None = None  # bottom of the space body in world metres


@dataclass
class Wall:
    global_id: str
    name: str | None
    storey_id: str | None
    footprint: BaseGeometry | None
    z_min: float | None = None  # world height range of the body, metres
    z_max: float | None = None
    parts: list[PlanMesh] = field(default_factory=list)
    voids: list[PlanMesh] = field(default_factory=list)  # unfilled, through-opening bodies


@dataclass
class Storey:
    global_id: str
    name: str | None
    elevation: float | None
    spaces: list[Space] = field(default_factory=list)
    doors: list[Door] = field(default_factory=list)
    walls: list[Wall] = field(default_factory=list)


@dataclass
class BuildingModel:
    file_name: str
    ifc_schema: str
    project_name: str | None
    storeys: list[Storey]
    element_counts: dict[str, int]
    load_warnings: list[str]
    ifc: ifcopenshell.file | None = None  # kept so the agent can write property fixes back


def _storey_of(element) -> ifcopenshell.entity_instance | None:
    """Walk up containment / aggregation until an IfcBuildingStorey is found."""
    current = element
    for _ in range(8):
        parent = uel.get_container(current) or uel.get_aggregate(current)
        if parent is None:
            return None
        if parent.is_a("IfcBuildingStorey"):
            return parent
        current = parent
    return None


def _footprint(verts: np.ndarray, faces: np.ndarray) -> BaseGeometry | None:
    """Union of the mesh triangles projected onto XY."""
    if len(faces) == 0:
        return None
    tri = verts[faces][:, :, :2]  # (n, 3, 2)
    area2 = np.abs((tri[:, 1, 0] - tri[:, 0, 0]) * (tri[:, 2, 1] - tri[:, 0, 1])
                   - (tri[:, 2, 0] - tri[:, 0, 0]) * (tri[:, 1, 1] - tri[:, 0, 1]))
    tri = tri[area2 > 1e-8]  # vertical faces project to slivers
    if len(tri) == 0:
        return None
    polys = shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1))
    geom = shapely.union_all(polys).buffer(0.001).buffer(-0.001)  # close hairline gaps between triangles
    return None if geom.is_empty else geom


def polygon_parts(geom: BaseGeometry | None) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [part for child in getattr(geom, "geoms", ()) for part in polygon_parts(child)]


def _polygonal(geom: BaseGeometry | None) -> BaseGeometry | None:
    """Keep every polygon part of a space, including parts smaller than a grid cell."""
    parts = polygon_parts(geom)
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else MultiPolygon(parts)


def largest_polygon(geom: BaseGeometry | None) -> Polygon | None:
    """The biggest part, for drawing a label or a single outline."""
    return max(polygon_parts(geom), key=lambda g: g.area, default=None)


_SI_PREFIX = {None: 1.0, "MILLI": 1e-3, "CENTI": 1e-2, "DECI": 1e-1, "KILO": 1e3}


def _unit_factor(unit, default: float) -> float:
    """Factor to SI base units for an explicit IfcNamedUnit; the project default if none."""
    if unit is None:
        return default
    if unit.is_a("IfcSIUnit"):
        return _SI_PREFIX.get(unit.Prefix, 1.0)
    if unit.is_a("IfcConversionBasedUnit"):
        factor = unit.ConversionFactor
        return float(factor.ValueComponent.wrappedValue) * _unit_factor(factor.UnitComponent, 1.0)
    return default


def _quantity(el, qto_name: str, names: tuple[str, ...], default_factor: float) -> tuple[float, str] | None:
    """A length or area quantity in SI units, honouring the quantity's own Unit when it has one."""
    for rel in getattr(el, "IsDefinedBy", None) or []:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        qto = rel.RelatingPropertyDefinition
        if not qto.is_a("IfcElementQuantity") or qto.Name != qto_name:
            continue
        for name in names:
            for q in qto.Quantities:
                if q.Name == name and q.is_a() in ("IfcQuantityLength", "IfcQuantityArea"):
                    value = q[3]  # LengthValue / AreaValue
                    if value:
                        return float(value) * _unit_factor(q.Unit, default_factor), f"{qto_name}.{name}"
    return None


def _door_span(footprint: BaseGeometry | None):
    """Centre, opening line and depth of a door from its plan footprint."""
    if footprint is None:
        return None, None, None, None
    rect = footprint.minimum_rotated_rectangle
    if rect.geom_type != "Polygon":
        return None, None, None, None
    pts = np.array(rect.exterior.coords[:4])
    edges = [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    lengths = [np.linalg.norm(b - a) for a, b in edges]
    i_long = int(np.argmax(lengths))
    a, b = edges[i_long]
    across = edges[(i_long + 1) % 4]
    depth = float(np.linalg.norm(across[1] - across[0]))
    mid_shift = (across[1] - across[0]) / 2  # move the long edge to the rectangle's centre line
    p1, p2 = a + mid_shift, b + mid_shift
    centre = (p1 + p2) / 2
    return (float(centre[0]), float(centre[1])), [tuple(map(float, p1)), tuple(map(float, p2))], depth, float(lengths[i_long])


def _door_width_mm(door, scale_to_m: float) -> tuple[float | None, str | None]:
    if getattr(door, "OverallWidth", None):
        return float(door.OverallWidth) * scale_to_m * 1000, "OverallWidth"
    q = _quantity(door, "Qto_DoorBaseQuantities", ("Width",), scale_to_m)
    if q:
        return q[0] * 1000, q[1]
    return None, None


def _fire_rating(door) -> str | None:
    value = (uel.get_pset(door, "Pset_DoorCommon") or {}).get("FireRating")
    value = str(value).strip() if value is not None else ""
    return value if value and value.lower() not in ("fire rating", "none", "-", "0") else None


def _door_hosts(door):
    for fill in getattr(door, "FillsVoids", None) or []:
        for void in fill.RelatingOpeningElement.VoidsElements or []:
            host = void.RelatingBuildingElement
            while host is not None:
                if any(host.is_a(t) for t in WALL_TYPES):
                    yield host
                    break
                host = uel.get_aggregate(host)


def _host_wall_external(hosts) -> bool | None:
    for host in hosts:
        value = (uel.get_pset(host, "Pset_WallCommon") or {}).get("IsExternal")
        if value is not None:
            return bool(value)
    return None


def _exit_reason(door) -> str | None:
    common = uel.get_pset(door, "Pset_DoorCommon") or {}
    if common.get("FireExit") is True:
        return "Pset_DoorCommon.FireExit"
    if common.get("IsExternal") is True:
        return "Pset_DoorCommon.IsExternal"
    return None


def _mesh_footprints(model: ifcopenshell.file, elements: list) -> dict[int, PlanMesh]:
    """Plan footprint and height range for many elements at once, keyed by entity id."""
    out: dict[int, PlanMesh] = {}
    if not elements:
        return out
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", True)  # walls stay whole; door openings are added back explicitly
    it = ifcopenshell.geom.iterator(settings, model, max(1, multiprocessing.cpu_count() - 1), include=elements)
    if it.initialize():
        while True:
            shape = it.get()
            g = shape.geometry
            verts = np.asarray(g.verts, dtype=float).reshape(-1, 3)
            faces = np.asarray(g.faces, dtype=int).reshape(-1, 3)
            if len(verts):
                out[shape.id] = (_footprint(verts, faces), float(verts[:, 2].min()), float(verts[:, 2].max()))
            if not it.next():
                break
    return out


def _wall_parts(wall):
    """Walk a wall's assembly without treating its doors or voids as solid parts."""
    for part in uel.get_parts(wall):
        if not (part.is_a("IfcDoor") or part.is_a("IfcFeatureElement")):
            yield part
            yield from _wall_parts(part)


def _unfilled_openings(wall):
    for rel in wall.HasOpenings:
        opening = rel.RelatedOpeningElement
        if (opening.is_a("IfcOpeningElement") and not opening.HasFillings
                and getattr(opening, "PredefinedType", None) != "RECESS"):
            yield opening


def load_model(path: str | Path) -> BuildingModel:
    path = Path(path)
    model = ifcopenshell.open(str(path))
    scale = uunit.calculate_unit_scale(model)  # model length unit -> metres
    warnings: list[str] = []

    counts = Counter()
    for t in COUNTED_TYPES:
        try:
            counts[t] = len(model.by_type(t))
        except RuntimeError:  # type not in this schema
            counts[t] = 0

    area_scale = uunit.calculate_unit_scale(model, "AREAUNIT")

    def world_z(s) -> float | None:
        if s.ObjectPlacement is not None:
            return float(ifcopenshell.util.placement.get_local_placement(s.ObjectPlacement)[2][3]) * scale
        return None

    storeys = {s.GlobalId: Storey(s.GlobalId, s.Name, world_z(s)) for s in model.by_type("IfcBuildingStorey")}
    if not storeys:
        warnings.append("The model has no IfcBuildingStorey; all elements are placed on one unnamed storey.")
        storeys["__none__"] = Storey("__none__", None, None)

    spaces, doors = list(model.by_type("IfcSpace")), list(model.by_type("IfcDoor"))
    walls = [w for t in WALL_TYPES for w in model.by_type(t)]
    meshes = _mesh_footprints(model, spaces + doors + walls)

    def plan(el) -> BaseGeometry | None:
        return meshes.get(el.id(), (None, 0.0, 0.0))[0]

    parts_by_wall = {w.id(): list(_wall_parts(w)) for w in walls if plan(w) is None}
    voids_by_wall = {w.id(): list(_unfilled_openings(w)) for w in walls}
    extra = {element.id(): element for groups in (parts_by_wall, voids_by_wall)
             for elements in groups.values() for element in elements}
    meshes.update(_mesh_footprints(model, list(extra.values())))

    unassigned: list[str] = []

    def storey_for(el) -> Storey:
        s = _storey_of(el)
        if s is not None and s.GlobalId in storeys:
            return storeys[s.GlobalId]
        if len(storeys) == 1:
            return next(iter(storeys.values()))
        # Never guess a storey: an upper-floor door placed on the ground floor could become its exit.
        unassigned.append(f"{el.is_a()} {el.Name or el.GlobalId}")
        return storeys.setdefault(UNASSIGNED_STOREY_ID, Storey(UNASSIGNED_STOREY_ID, "Not assigned to a storey", None))

    for sp in spaces:
        st = storey_for(sp)
        external = (uel.get_pset(sp, "Pset_SpaceCommon") or {}).get("IsExternal") is True
        fp = _polygonal(plan(sp))
        if fp is not None:
            area, src = fp.area, "geometry"
        else:
            q = _quantity(sp, "Qto_SpaceBaseQuantities", ("NetFloorArea", "GrossFloorArea"), area_scale)
            area, src = (q[0], q[1]) if q else (None, None)
        st.spaces.append(Space(sp.GlobalId, sp.Name, getattr(sp, "LongName", None), st.global_id,
                               fp, external, area, src, meshes[sp.id()][1] if fp is not None else None))
    for st in storeys.values():
        if st.elevation is None:
            # Elevation can be relative to the building. Use the space bodies' world
            # heights so the floor and the walls are compared in the same frame.
            st.elevation = min((s.z_min for s in st.spaces if s.z_min is not None), default=None)
    for w in walls:
        st = storey_for(w)
        fp, z0, z1 = meshes.get(w.id(), (None, None, None))
        parts = []
        for part in parts_by_wall.get(w.id(), []):
            mesh = meshes.get(part.id())
            if mesh and mesh[0] is not None:
                parts.append(mesh)
        if parts:
            fp = shapely.union_all([part[0] for part in parts])
            z0, z1 = min(part[1] for part in parts), max(part[2] for part in parts)
        voids = [meshes[o.id()] for o in voids_by_wall[w.id()] if plan(o) is not None]
        st.walls.append(Wall(w.GlobalId, w.Name, st.global_id, fp, z0, z1, parts, voids))
    for d in doors:
        st = storey_for(d)
        footprint = plan(d)
        centre, line, depth, geom_w = _door_span(footprint)
        if centre is None and d.ObjectPlacement is not None:  # no body: fall back to the placement point
            m = ifcopenshell.util.placement.get_local_placement(d.ObjectPlacement)
            centre = (float(m[0][3]) * scale, float(m[1][3]) * scale)
        width, source = _door_width_mm(d, scale)
        reason = _exit_reason(d)
        hosts = list(_door_hosts(d))
        st.doors.append(Door(d.GlobalId, d.Name, st.global_id, centre, line, depth, width, source,
                             geom_w * 1000 if geom_w else None, reason is not None, reason,
                             _fire_rating(d), _host_wall_external(hosts), footprint, tuple(w.GlobalId for w in hosts)))

    if unassigned:
        warnings.append(f"{len(unassigned)} elements are not in any storey: "
                        + ", ".join(unassigned[:5]) + ("..." if len(unassigned) > 5 else ""))
    project = (model.by_type("IfcProject") or [None])[0]
    return BuildingModel(path.name, model.schema, getattr(project, "Name", None),
                         [s for s in storeys.values() if s.spaces or s.doors or s.walls],
                         dict(counts), warnings, model)
