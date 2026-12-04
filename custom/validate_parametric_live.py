"""Run the Solid Edge 2021 rectangular coupon validation using only the additive MCP server."""
import argparse
import asyncio
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys
from urllib.parse import quote

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

DRIVERS = ("CouponWidth", "CouponDepth", "CouponThickness")
NOMINAL = (.100, .080, .006)
INCREASED = (.110, .090, .008)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def near(actual, expected, tolerance=1e-8):
    return math.isclose(actual, expected, rel_tol=0, abs_tol=tolerance)


class Validation:
    def __init__(self, client, path, log):
        self.client = client
        self.path = path
        self.log = log

    def record(self, event, result, **request):
        self.log.write(json.dumps(dict(event=event, request=request, result=result), default=str) + "\n")
        self.log.flush()

    async def tool(self, tool, **args):
        reply = await self.client.call_tool(tool, args, raise_on_error=False)
        self.record(tool, dict(content=[item.model_dump(mode="json") for item in reply.content],
                               structured_content=reply.structured_content, is_error=reply.is_error), **args)
        result = reply.structured_content
        require(not reply.is_error and isinstance(result, dict) and "error" not in result,
                f"{tool}: {result}")
        return result

    async def read(self, path):
        contents = await self.client.read_resource("solidedge://" + path)
        self.record(path, [item.model_dump(mode="json") for item in contents])
        result = json.loads(contents[0].text)
        require("error" not in result, f"{path}: {result}")
        return result

    async def target(self):
        identity = await self.tool("se_identify_active_document")
        require(Path(identity["path"]).resolve() == self.path and identity["type"] == 1
                and not identity["read_only"], "Foreground test target changed")
        return identity

    async def create_rectangle(self):
        created = await self.tool("create_document", type="part")
        unsaved = await self.tool("se_identify_active_document")
        require(unsaved["name"] == created["name"] and unsaved["type"] == 1
                and not unsaved["read_only"] and not Path(unsaved["path"]).is_file(),
                "Expected the new unsaved part to be in the foreground")
        await self.tool("manage_feature_tree", action="set_mode", mode="ordered")
        await self.tool("save_document", file_path=str(self.path))
        identity = await self.target()
        result = await self.tool("se_create_parametric_rectangle", plane="XY",
                                 target_token=identity["target_token"], width=NOMINAL[0],
                                 height=NOMINAL[1], width_variable=DRIVERS[0],
                                 height_variable=DRIVERS[1])
        require(result["validation_code"] == 0, "Rectangle did not validate")
        await self.tool("se_get_sketch_geometry")
        await self.tool("se_get_sketch_constraints")

    async def measure(self, label, expected):
        await self.target()
        width, depth, thickness = expected
        bounds = await self.read("geometry/bounding-box")
        volume = await self.read("geometry/volume")
        bodies = await self.read("geometry/bodies")
        features = await self.read("model/features")
        mode = await self.read("model/mode")
        geometry = await self.tool("se_get_sketch_geometry", protrusion_index=1)
        constraints = await self.tool("se_get_sketch_constraints", protrusion_index=1)
        variables = [await self.read(f"model/variable/{name}") for name in DRIVERS]
        require(mode["mode"] == "ordered", "Expected Ordered mode")
        protrusions = [f for f in features["features"] if f["type"] == "extruded protrusion"]
        require(len(protrusions) == 1, "Expected one native Ordered protrusion")
        feature_status = await self.read("model/feature/" + quote(protrusions[0]["name"], safe="") + "/status")
        require(feature_status.get("status") == "ok", f"Feature status: {feature_status}")
        require(bodies["total_bodies"] == 1 and bodies["bodies"][0]["is_solid"]
                and bodies["bodies"][0]["shell_count"] == 1, "Expected one single-shell solid")

        actual_bounds = bounds["min"] + bounds["max"]
        target_bounds = [-width / 2, -depth / 2, 0, width / 2, depth / 2, thickness]
        require(all(near(x, y) for x, y in zip(actual_bounds, target_bounds)), f"Bounds: {bounds}")
        require(near(volume["volume_mm3"], width * depth * thickness * 1e9, .01), f"Volume: {volume}")
        require(all(v["name"] == name and near(v["value"], size)
                    for v, name, size in zip(variables, DRIVERS, expected)), f"Drivers: {variables}")

        perimeter = [line for line in geometry["lines"] if not line["construction"]]
        vertices = {(round(x, 8), round(y, 8)) for line in perimeter for x, y in (line["start"], line["end"])}
        corners = {(round(x, 8), round(y, 8)) for x in (-width / 2, width / 2)
                   for y in (-depth / 2, depth / 2)}
        require(len(perimeter) == 4 and vertices == corners, "Rectangle is not centred on the sketch origin")
        types = Counter(r["type"] for r in constraints["relations"])
        required = {"keypoint coincidence": 7, "horizontal": 2, "vertical": 2, "fix": 1}
        require(all(types[kind] >= count for kind, count in required.items()), f"Relations: {types}")
        dimensions = {d["name"]: d for d in constraints["dimensions"]}
        require(all(dimensions[name]["driving"] and near(dimensions[name]["value_m"], size)
                    for name, size in zip(DRIVERS[:2], expected[:2])), f"Sketch dimensions: {dimensions}")

        result = dict(label=label, min_mm=[v * 1000 for v in bounds["min"]],
                      max_mm=[v * 1000 for v in bounds["max"]], volume_mm3=volume["volume_mm3"],
                      variables=variables, feature_status=feature_status, constraints=constraints)
        self.record("measurement", result)
        print(label, result["min_mm"], result["max_mm"], result["volume_mm3"], flush=True)

    async def edit(self, name, size):
        await self.target()
        await self.tool("manage_variable", action="set_formula", name=name, formula=f"{size * 1000:g} mm")
        await self.tool("recompute", scope="document")

    async def exercise(self, phase):
        await self.measure(f"{phase} baseline", NOMINAL)
        for index, (name, increased) in enumerate(zip(DRIVERS, INCREASED)):
            sizes = list(NOMINAL)
            sizes[index] = increased
            try:
                await self.edit(name, increased)
                await self.measure(f"{phase} {name} increased", sizes)
            finally:
                await self.edit(name, NOMINAL[index])
            await self.measure(f"{phase} {name} restored", NOMINAL)

    async def run(self, direction):
        connection = await self.tool("manage_connection", action="connect", start_if_needed=False)
        require(connection["version"].startswith("221."), "This validation expects Solid Edge 2021")
        await self.create_rectangle()
        variables_before = await self.read("model/variables")
        await self.target()
        await self.tool("create_extrude", method="finite", distance=NOMINAL[2], direction=direction)
        bounds = await self.read("geometry/bounding-box")
        require(near(bounds["min"][2], 0) and near(bounds["max"][2], NOMINAL[2]),
                "Extrusion did not go along +Z. Retry in a fresh test directory with the other direction.")
        known = {value["name"] for value in variables_before["variables"]}
        after = await self.read("model/variables")
        thickness = [v["name"] for v in after["variables"] if v["name"] not in known
                     and "value" in v and near(v["value"], NOMINAL[2])]
        require(len(thickness) == 1, f"Could not uniquely identify the native extrusion depth: {thickness}")
        await self.target()
        await self.tool("manage_variable", action="rename", name=thickness[0], new_name=DRIVERS[2])
        await self.exercise("before reopening")
        await self.target()
        await self.tool("save_document")
        await self.target()
        await self.tool("close_document", scope="active", save=True)
        await self.tool("open_document", method="foreground", file_path=str(self.path))
        await self.exercise("after reopening")
        await self.target()
        await self.tool("save_document")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True, help="directory for the new model and log")
    parser.add_argument("--direction", choices=("Normal", "Reverse"), default="Reverse")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    path = (args.directory / "Parametric_Rectangle_Test.par").resolve()
    require(not path.exists(), f"Test model already exists: {path}")
    transport = StdioTransport(command=sys.executable,
                               args=["-B", str(Path(__file__).with_name("parametric_server.py").resolve())],
                               env=dict(os.environ))
    with path.with_suffix(".jsonl").open("x", encoding="utf-8") as log:
        async with Client(transport, timeout=30) as client:
            validation = Validation(client, path, log)
            try:
                await validation.run(args.direction)
            except Exception as exc:
                validation.record("validation_failed", str(exc))
                raise


if __name__ == "__main__":
    asyncio.run(main())
