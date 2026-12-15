"""Build and solve each component once per mesh and persist inspectable output."""

import json
from pathlib import Path

import numpy as np

from .cases import LEVELS, MATERIALS, REFINE, SIZES, components
from .mesh import build
from .sensitivity import write_case
from .solver import solve, surface_weights


def run(out: Path, codes=tuple(SIZES)):
    out.mkdir(parents=True, exist_ok=True)
    for code, component in components(codes).items():
        part = component.part
        material = MATERIALS[part.material]
        records = []
        levels = list(LEVELS) if code in REFINE else ["coarse", "medium", "fine"]
        for level in levels:
            model = build(part, level)
            basis = model.basis
            print(code, level, basis.nelems, "elements", 3 * basis.N, "DOFs", flush=True)
            fields = solve(model, material, component.loads)
            area = surface_weights(basis, model.surface)[:, 0].sum()
            records.append(
                {
                    "level": level,
                    "size_mm": model.size,
                    "elements": basis.nelems,
                    "nodes": int(basis.N),
                    "fixed": len(model.fixed),
                    "loaded_mm2": float(area),
                    "min_sicn": model.quality,
                    "volume_error": model.volume_error,
                    "results": [field.metrics for field in fields],
                }
            )
            if level == levels[-1]:
                arrays = {
                    "xyz": basis.doflocs.T,
                    "tet": basis.element_dofs.T,
                    "fixed": model.fixed,
                    "loaded": basis.get_dofs(facets=model.surface).all(),
                }
                for field in fields:
                    for name in ("forces", "displacement", "reaction", "mises", "peak"):
                        arrays[f"{field.load.name}_{name}"] = getattr(field, name)
                np.savez_compressed(out / f"{code}.npz", **arrays)
                if code == "L01":
                    write_case(
                        out, model, component, next(f.metrics for f in fields if f.load.name == "REACH")
                    )
            del basis, model, fields
        summary = {
            "code": code,
            "part": part.label,
            "material": part.material,
            "E_MPa": material[0],
            "nu": material[1],
            "volume_mm3": part.solid.Volume(),
            "mass_kg": part.mass,
            "meshes": records,
        }
        (out / f"{code}.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        print(code, "complete", flush=True)
