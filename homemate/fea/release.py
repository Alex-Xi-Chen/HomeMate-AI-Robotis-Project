"""Bundle the review data, solver input decks, 3D fields and figures."""

import csv
import json
import shutil
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from .cases import SIZES
from .ccx import compare, deck
from .charts import component, convergence, fonts, selected


def tables(folder, records, support, checks):
    payload = {"components": records, "shoulder_support": support, "calculix": checks}
    (folder / "study.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    with (folder / "cases.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(
            [
                "零件",
                "名称",
                "工况",
                "网格",
                "目标尺寸 mm",
                "单元",
                "节点",
                "体积偏差 %",
                "最小 SICN",
                "最大位移 mm",
                "体积 P99 MPa",
                "积分点峰值 MPa",
                "弹性应变能 N mm",
                "合力残差 N",
                "合矩残差 N mm",
            ]
        )
        for row in records:
            for mesh in row["meshes"]:
                for case in mesh["results"]:
                    writer.writerow(
                        [
                            row["code"],
                            row["part"],
                            case["case"],
                            mesh["level"],
                            mesh["size_mm"],
                            mesh["elements"],
                            mesh["nodes"],
                            100 * mesh["volume_error"],
                            mesh["min_sicn"],
                            case["max_mm"],
                            case["vm_p99_MPa"],
                            case["vm_peak_MPa"],
                            case["energy_Nmm"],
                            case["balance_N"],
                            case["balance_Nmm"],
                        ]
                    )


def export(out, folder, font=None, ccx=None):
    from .report import report

    records = [json.loads((out / f"{code}.json").read_text(encoding="utf-8")) for code in SIZES]
    support = json.loads((out / "shoulder-support.json").read_text(encoding="utf-8"))
    reach = next(item for item in records if item["code"] == "L01")
    if support["reference"] not in reach["meshes"][-1]["results"]:
        raise ValueError("The two L01 supports must use the same study")
    executable = shutil.which(ccx) if ccx else None
    if ccx and not executable:
        raise FileNotFoundError(ccx)
    folder.mkdir(parents=True, exist_ok=True)
    fonts(font)
    checks = []
    with (
        ZipFile(folder / "HomeMate-VTU.zip", "w", compression=ZIP_DEFLATED) as fields,
        ZipFile(folder / "HomeMate-CalculiX.zip", "w", compression=ZIP_DEFLATED) as decks,
    ):
        for row in records:
            code = row["code"]
            choice = selected(row)
            case = choice["case"]
            name = f"{code}-{case}"
            with np.load(out / f"{code}.npz") as data:
                maximum = np.linalg.norm(data[f"{case}_displacement"], axis=1).max()
                peak = data[f"{case}_peak"].max()
                if not np.allclose(
                    [maximum, peak], [choice["max_mm"], choice["vm_peak_MPa"]], rtol=1e-10
                ):
                    raise ValueError(f"Inconsistent metrics for {name}")
                deck(out / f"{name}.inp", data, case, row)
                if executable:
                    with (out / f"{name}.log").open("w") as log:
                        subprocess.run(
                            [str(Path(executable).resolve()), "-i", name],
                            cwd=out,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            check=True,
                        )
                    checks.append(dict(code=code, **compare(out / f"{name}.dat", data, case)))
            component(out, folder, row)
            fields.write(out / f"{name}.vtu", arcname=f"{name}.vtu")
            decks.write(out / f"{name}.inp", arcname=f"{name}.inp")
            print(name, "exported", flush=True)
    convergence(folder, records)
    tables(folder, records, support, checks)
    report(folder, records, support, checks, font)
